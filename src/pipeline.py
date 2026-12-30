import time

from fetch import find_sensors, fetch_measurements, save_raw
from validate import validate_reading
from load import load_rows


def ingest_city(conn, lat, lon, radius_m=25000, hours=24, limit=10):
    """Fetch PM2.5 for stations near a point and load it. Returns (sensors, new_rows)."""
    sensors = [s for s in find_sensors(lat, lon, radius_m, limit)
               if s["parameter"] == "pm25"]

    with conn.cursor() as cur:
        for s in sensors:
            cur.execute("""
                INSERT INTO station (station_id, name, lat, lon)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (station_id) DO UPDATE
                SET name = EXCLUDED.name, lat = EXCLUDED.lat, lon = EXCLUDED.lon
            """, (s["location_id"], s["location_name"], s["lat"], s["lon"]))
    conn.commit()

    new_rows = 0
    for s in sensors:
        payload = fetch_measurements(s, hours)
        save_raw(payload)                      # keep the raw layer
        rows = []
        for item in payload["response"].get("results", []):
            row, _reason = validate_reading(item, s)
            if row:
                rows.append(row)
        new_rows += load_rows(conn, rows)
        time.sleep(1)
    return len(sensors), new_rows