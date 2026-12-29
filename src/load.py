import json
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv
from validate import validate_reading

load_dotenv()

RAW_DIR = Path("data/raw")

INSERT_SQL = """
    INSERT INTO measurement (station_id, parameter, measured_at, value, unit)
    VALUES %s
    ON CONFLICT (station_id, parameter, measured_at) DO NOTHING
    RETURNING 1
"""


REJECTED_DIR = Path("data/rejected")


def parse_file(path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    sensor = payload["sensor"]
    rows, rejects = [], []
    for item in payload["response"].get("results", []):
        row, reason = validate_reading(item, sensor)
        if row:
            rows.append(row)
        else:
            rejects.append({"reason": reason, "sensor": sensor, "item": item})
    return rows, rejects


def save_rejects(path, rejects):
    if not rejects:
        return
    REJECTED_DIR.mkdir(parents=True, exist_ok=True)
    out = REJECTED_DIR / f"{path.stem}.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for r in rejects:
            f.write(json.dumps(r) + "\n")


def load_rows(conn, rows):
    """Insert rows, return how many were actually new."""
    if not rows:
        return 0
    with conn.cursor() as cur:
        inserted = execute_values(cur, INSERT_SQL, rows, page_size=1000, fetch=True)
    conn.commit()
    return len(inserted)


def log_run(conn, source_file, started, rows_read, rows_loaded, rows_rejected, status):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO pipeline_runs
              (source_file, started_at, finished_at, rows_read, rows_loaded, rows_rejected, status)
            VALUES (%s, %s, now(), %s, %s, %s, %s)
        """, (source_file, started, rows_read, rows_loaded, rows_rejected, status))
    conn.commit()

if __name__ == "__main__":
    conn = psycopg2.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
)
    files = sorted(RAW_DIR.rglob("*.json"))
    print(f"Found {len(files)} raw files")

    total_read = total_new = total_rejected = 0
    for f in files:
        started = datetime.now(timezone.utc)
        try:
            rows, rejects = parse_file(f)
            save_rejects(f, rejects)
            new = load_rows(conn, rows)
            log_run(conn, f.name, started,
                    len(rows) + len(rejects), new, len(rejects), "success")
            total_read += len(rows)
            total_new += new
            total_rejected += len(rejects)
            print(f"{f.name}: {len(rows)} valid, {new} new, {len(rejects)} rejected")
        except Exception as e:
            conn.rollback()
            log_run(conn, f.name, started, 0, 0, 0, "failed")
            print(f"{f.name}: FAILED ({e})")

    conn.close()
    print(f"\nTotal: {total_read} valid, {total_new} new, {total_rejected} rejected")