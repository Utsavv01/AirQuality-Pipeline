import argparse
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


def geocode(city):
    """Turn a city name into (lat, lon, display_name)."""
    r = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                     params={"name": city, "count": 1}, timeout=30)
    r.raise_for_status()
    results = r.json().get("results")
    if not results:
        raise ValueError(f"City not found: {city}")
    c = results[0]
    return c["latitude"], c["longitude"], f"{c['name']}, {c.get('country', '')}"


def geocode_place(city, state, country_code):
    """Find coordinates for a city, using state and country to disambiguate."""
    r = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                     params={"name": city, "count": 20,
                             "country_code": country_code}, timeout=30)
    r.raise_for_status()
    results = r.json().get("results") or []
    if not results:
        raise ValueError(f"Could not locate {city}")
    state_l = (state or "").lower()
    match = next((c for c in results
                  if state_l and state_l in (c.get("admin1") or "").lower()),
                 results[0])
    return match["latitude"], match["longitude"], \
        f"{match['name']}, {match.get('admin1', '')}, {match.get('country', '')}"


def find_sensors(lat, lon, radius_m=25000, limit=5):
    data = get("/locations", {
        "coordinates": f"{lat},{lon}",
        "radius": radius_m,
        "limit": limit,
    })
    sensors = []
    for loc in data["results"]:
        coords = loc.get("coordinates") or {}
        for s in loc.get("sensors", []):
            sensors.append({
                "location_id": loc["id"],
                "location_name": loc.get("name"),
                "lat": coords.get("latitude"),
                "lon": coords.get("longitude"),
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
    now = datetime.now(timezone.utc)
    folder = RAW_DIR / now.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (f"loc{s['location_id']}_sensor{s['sensor_id']}_"
                     f"{now.strftime('%Y%m%dT%H%M%S')}.json")
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Fetch raw OpenAQ data for a city")
    p.add_argument("--city", default="Ahmedabad")
    p.add_argument("--radius", type=int, default=25000, help="search radius in metres")
    p.add_argument("--hours", type=int, default=24, help="how many hours back")
    p.add_argument("--limit", type=int, default=5, help="max stations")
    args = p.parse_args()

    lat, lon, name = geocode(args.city)
    print(f"Using {name} ({lat}, {lon})")

    sensors = find_sensors(lat, lon, args.radius, args.limit)
    print(f"Found {len(sensors)} sensors")

    for sensor in sensors:
        payload = fetch_measurements(sensor, args.hours)
        n = len(payload["response"].get("results", []))
        path = save_raw(payload)
        print(f"{sensor['parameter']:>6} sensor {sensor['sensor_id']}: {n} readings -> {path}")
        time.sleep(0.1)   # be polite to the API