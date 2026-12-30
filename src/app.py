import math

import pandas as pd
import streamlit as st
import requests
from db import get_connection
from fetch import geocode_place
from pipeline import ingest_city

st.set_page_config(page_title="Air Quality", layout="wide")
st.title("Air quality near you")


def category(pm25):
    """US EPA 24-hour PM2.5 bands (µg/m³)."""
    bands = [(12, "Good"), (35.4, "Moderate"),
             (55.4, "Unhealthy for sensitive groups"),
             (150.4, "Unhealthy"), (250.4, "Very unhealthy")]
    for limit, label in bands:
        if pm25 <= limit:
            return label
    return "Hazardous"


@st.cache_data(ttl=3600, show_spinner=False)
def refresh(lat, lon, radius_km):
    conn = get_connection()
    try:
        n_sensors, n_new = ingest_city(conn, lat, lon, radius_km * 1000)
    finally:
        conn.close()
    return n_sensors, n_new


API = "https://countriesnow.space/api/v0.1"


@st.cache_data(ttl=86400, show_spinner=False)
def get_countries():
    r = requests.get(f"{API}/countries/iso", timeout=30)
    r.raise_for_status()
    data = r.json()["data"]
    return {c["name"]: c["Iso2"] for c in sorted(data, key=lambda c: c["name"])}


@st.cache_data(ttl=86400, show_spinner=False)
def get_states(country):
    r = requests.post(f"{API}/countries/states", json={"country": country}, timeout=30)
    if not r.ok:
        return []
    return [s["name"] for s in r.json()["data"]["states"]]


@st.cache_data(ttl=86400, show_spinner=False)
def get_cities(country, state):
    r = requests.post(f"{API}/countries/state/cities",
                      json={"country": country, "state": state}, timeout=30)
    if not r.ok:
        return []
    return sorted(r.json()["data"])


def query(sql, params):
    conn = get_connection()
    try:
        return pd.read_sql(sql, conn, params=params)
    finally:
        conn.close()


STATIONS_SQL = """
SELECT s.station_id, s.name, s.lat, s.lon,
       round(avg(m.value), 1)::float AS avg_pm25,
       max(m.value)::float           AS peak_pm25,
       max(m.measured_at)            AS last_reading
FROM station s JOIN measurement m USING (station_id)
WHERE m.parameter = 'pm25'
  AND m.measured_at > now() - interval '24 hours'
  AND s.lat BETWEEN %(lat)s - %(dlat)s AND %(lat)s + %(dlat)s
  AND s.lon BETWEEN %(lon)s - %(dlon)s AND %(lon)s + %(dlon)s
GROUP BY s.station_id, s.name, s.lat, s.lon
ORDER BY avg_pm25 DESC
"""

HOURLY_SQL = """
SELECT date_trunc('hour', m.measured_at) AS hour,
       round(avg(m.value), 1)::float     AS pm25
FROM measurement m JOIN station s USING (station_id)
WHERE m.parameter = 'pm25'
  AND m.measured_at > now() - interval '24 hours'
  AND s.lat BETWEEN %(lat)s - %(dlat)s AND %(lat)s + %(dlat)s
  AND s.lon BETWEEN %(lon)s - %(dlon)s AND %(lon)s + %(dlon)s
GROUP BY 1 ORDER BY 1
"""

try:
    countries = get_countries()
except Exception as e:
    st.error(f"Could not load the country list: {e}")
    st.stop()

c1, c2, c3 = st.columns(3)
country = c1.selectbox("Country", list(countries), index=None,
                       placeholder="Select a country")

states = get_states(country) if country else []
state = c2.selectbox("State / region", states, index=None,
                     placeholder="Select a state", disabled=not country)

cities = get_cities(country, state) if state else []
city = c3.selectbox("City", cities, index=None,
                    placeholder="Select a city", disabled=not state)

radius_km = st.slider("Radius (km)", 5, 25, 25)

if not city:
    st.info("Choose a country, state and city to see its air quality.")
    st.stop()

try:
    lat, lon, name = geocode_place(city, state, countries[country])
    with st.spinner("Fetching the latest readings..."):
        n_sensors, n_new = refresh(lat, lon, radius_km)
except ValueError as e:
    st.error(str(e))
    st.stop()
except Exception as e:
    st.error(f"Could not fetch data: {e}")
    st.stop()