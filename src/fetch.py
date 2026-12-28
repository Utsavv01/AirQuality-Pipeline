import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.openaq.org/v3"
HEADERS = {"X-API-Key": os.getenv("OPENAQ_API_KEY")}
RAW_DIR = Path("data/raw")

# Ahmedabad; change to any city
LAT, LON = 23.02, 72.57
RADIUS_M = 25000


def get(path, params=None, retries=3):
    """GET with simple retry and backoff."""
    for attempt in range(retries):
        r = requests.get(f"{BASE_URL}{path}", params=params,
                         headers=HEADERS, timeout=30)
        if r.status_code == 429:          # rate limited
            time.sleep(2 ** attempt * 5)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Failed after {retries} tries: {path}")


def find_sensors(limit=5):
    data = get("/locations", {
        "coordinates": f"{LAT},{LON}",
        "radius": RADIUS_M,
        "limit": limit,
    })
    sensors = []
    for loc in data["results"]:
        for s in loc.get("sensors", []):
            sensors.append({
                "location_id": loc["id"],
                "location_name": loc.get("name"),
                "sensor_id": s["id"],
                "parameter": s["parameter"]["name"],
                "units": s["parameter"]["units"],
            })
    return sensors


def fetch_measurements(sensor, hours=24):
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=hours)
    data = get(f"/sensors/{sensor['sensor_id']}/measurements", {
        "datetime_from": start.isoformat(),
        "datetime_to": now.isoformat(),
        "limit": 1000,
    })
    return {
        "fetched_at": now.isoformat(),
        "sensor": sensor,
        "response": data,
    }


def save_raw(payload):
    s = payload["sensor"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    folder = RAW_DIR / datetime.now(timezone.utc).strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"loc{s['location_id']}_sensor{s['sensor_id']}_{stamp}.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    sensors = find_sensors()
    print(f"Found {len(sensors)} sensors")
    for sensor in sensors:
        payload = fetch_measurements(sensor)
        n = len(payload["response"].get("results", []))
        path = save_raw(payload)
        print(f"{sensor['parameter']:>6} sensor {sensor['sensor_id']}: {n} readings -> {path}")
        time.sleep(1)   # be polite to the API