"""
Loads new and updated NYC 311 requests data into a Databricks Volume as a gzipped JSON file.

To run this script use either:
    python src/extract.py for incremental (or first backfill if silver is empty)
    python src/extract.py --backfill-from 2024-01-01 [-backfill-to 2025-01-01] for a backfill of a month range even if silver has data
"""
import argparse
import gzip
import io
import json
import os
import time
import logging
from datetime import date, datetime, timezone
import requests
from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from dotenv import load_dotenv

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

load_dotenv()
API = 'https://data.cityofnewyork.us/resource/erm2-nwe9.json'
FIELDS = ["unique_key", "created_date", "closed_date", "agency", "agency_name"
          , "complaint_type", "descriptor", "location_type", "incident_zip", "borough",
          "status", "resolution_action_updated_date", "community_board", "open_data_channel_type", "latitude", "longitude"]

PAGE = 50000
VOLUME = "/Volumes/workspace/nyc311_lake/landing"
STATE = "/Volumes/workspace/nyc311_lake/state"
SILVER = "workspace.nyc311_lake.silver_service_requests"
START_DATE = os.getenv("START_DATE", "2024-01-01")

def last_loaded_cursor():
    """Returns the newest 'updated_at' value that's already in silver, or None if silver does not exist yet."""
    with sql.connect(server_hostname=os.environ["DATABRICKS_SERVER_HOSTNAME"],
                     http_path=os.environ["DATABRICKS_HTTP_PATH"],
                     access_token=os.environ["DATABRICKS_TOKEN"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SHOW TABLES IN workspace.nyc311_lake LIKE 'silver_service_requests'")
            if not cur.fetchall():
                return None
            cur.execute(f"SELECT MAX(TO_TIMESTAMP(updated_at)) FROM {SILVER}")
            latest = cur.fetchone()[0]
            return latest.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] if latest else None

def fetch_pages(where):
    """Returns pages of rows that matches a SoQL WHERE clause"""
    token = os.environ.get("SOCRATA_APP_TOKEN")
    headers = {"X-App-Token": token} if token else {}
    offset = 0
    while True:
        params = {"$select": ":updated_at," + ",".join(FIELDS), "$where": where,
        "$order": ":updated_at, unique_key", "$limit": PAGE, "$offset": offset}
        for attempt in range(1, 4):
            try:
                resp = requests.get(API, params=params, headers=headers, timeout=120)
                resp.raise_for_status()
                break
            except requests.RequestException as e:
                if attempt == 3:
                    raise
                log.error(f"Attempt {attempt} failed: {e}")
                time.sleep(10 * attempt)

        rows = resp.json()
        if not rows:
            return
        yield rows
        if len(rows) < PAGE:
            return 
        offset += PAGE 

def load(rows, ws):
    """Write one page to the Volume as a gzipped newline-delimited JSON file"""
    for row in rows:
        row["updated_at"] = row.pop(":updated_at", None)
    payload = gzip.compress("\n".join(json.dumps(r) for r in rows).encode())
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    ws.files.upload(f"{VOLUME}/batch_{stamp}.json.gz", io.BytesIO(payload), overwrite=True)
    return len(rows)

def load_window(ws, where):
    """Fetch every page for one WHERE clause and load it to the Volume. Returns the row count."""
    total = 0
    for page in fetch_pages(where):
        total += load(page, ws)
        log.info(f"Loaded {total:,} rows")
    return total

def month_windows(start, end=None):
    """Yield pairs of (start, end) dates for each month from start to today"""
    y, m = int(start[:4]), int(start[5:7])
    today = date.today()
    stop = (int(end[:4]), int(end[5:7])) if end else (today.year, today.month + 1)
    while (y, m) < stop:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        yield f"{y:04d}-{m:02d}-01", f"{ny:04d}-{nm:02d}-01"
        y, m = ny, nm

def month_done(ws, month):
    "True if a merker says this months was fully loaded by an earlier backfill."
    try:
        ws.files.get_metadata(f"{STATE}/backfill_{month}.done")
        return True
    except NotFound:
        return False

def mark_done(ws, month, rows):
    """Records a completed month, so a rerun skips it. The files holds the row count."""
    ws.files.upload(f"{STATE}/backfill_{month}.done", io.BytesIO(str(rows).encode()), overwrite=True)

def run_backfill(ws, start, end, freeze):
    """
    Land whole months by created_date. If silver already has data, then only the versions
    changed up to `freeze` (the current cursor) are loaded; anything newer is left to incremental runs.
    """
    note = f", changes up to {freeze}" if freeze else ""
    log.info(f"Backfill mode: {start} to {end or 'now'}{note}")
    total = 0
    for first, nxt in month_windows(start, end):
        month = first[:7]
        if month_done(ws, month):
            log.info(f"{month} already in Volume, skipping")
            continue
        where = f"created_date >= '{first}' AND created_date < '{nxt}'"
        if freeze:
            where += f" AND :updated_at <= '{freeze}'"
        rows = load_window(ws, where)
        mark_done(ws, month, rows)
        total += rows
        log.info(f"{month}: {rows:,} rows loaded, total so far: {total:,}")
    return total

def main():
    parser = argparse.ArgumentParser(description="Load NYC 311 data into Databricks.")
    parser.add_argument("--backfill-from", metavar="YYY-MM-01", help="Backfill months from this date, even if silver has data")
    parser.add_argument("--backfill-to", metavar="YYYY-MM-01", help="Stop backfill before this month (default: include the current month)")
    args = parser.parse_args()

    if args.backfill_to and not args.backfill_from:
        parser.error("--backfill-to requires --backfill-from")
    ws = WorkspaceClient()
    cursor = last_loaded_cursor()

    if args.backfill_from:
        total = run_backfill(ws, args.backfill_from, args.backfill_to, cursor)
    elif cursor is None:
        total = run_backfill(ws, START_DATE, None, None)
    else:
        log.info(f"Incremental mode starting from {cursor}")
        total = load_window(ws, f"created_date >= '{START_DATE}' AND :updated_at > '{cursor}'")
    log.info(f"Done: {total:,} rows loaded.")

if __name__ == "__main__":
    main()