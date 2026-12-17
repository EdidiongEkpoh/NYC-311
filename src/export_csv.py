"""
Export gold marts and ML outputs from Databricks to CSV files.
Run by executing `python src/export_csv.py` in terminal
"""
import csv
import os 
import logging
from datetime import datetime, timezone 
from pathlib import Path 
from databricks import sql 
from dotenv import load_dotenv
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


load_dotenv()
OUT = Path(__file__).resolve().parent.parent / "exports"
MARTS = ["mart_borough_adjusted", "mart_borough_complaint", "mart_community_board", "mart_monthly_volume",
         "mart_weekday_hour"]
ML = ["volume_forecast", "volume_decomposition", "borough_effects", "open_backlog_summary"]
TABLES = [("nyc311_analytics", t) for t in MARTS] + [("nyc311_ml", t) for t in ML]
BATCH = 10000

def existing_tables(cur):
    """(schema, table) pairs that currently exist in the Databricks Catalog."""
    cur.execute("SELECT table_schema, table_name FROM workspace.information_schema.tables "
                "WHERE table_schema IN ('nyc311_analytics', 'nyc311_ml')")
    return {(schema, name) for schema, name in cur.fetchall()}

def export(cur, schema, table):
    """Stream one table to exports/<table>.csv. Returns the row count."""
    cur.execute(f"SELECT * FROM workspace.{schema}.{table}")
    header = [col[0] for col in cur.description]
    tmp, final = OUT / f"{table}.csv.tmp", OUT / f"{table}.csv"
    rows = 0
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        while batch := cur.fetchmany(BATCH):
            writer.writerows(batch)
            rows += len(batch)
        tmp.replace(final)
    return rows 

def main():
    OUT.mkdir(exist_ok=True)
    with sql.connect(server_hostname=os.environ["DATABRICKS_SERVER_HOSTNAME"],
                     http_path=os.environ["DATABRICKS_HTTP_PATH"],
                     access_token=os.environ["DATABRICKS_TOKEN"]) as conn:
        with conn.cursor() as cur:
            available = existing_tables(cur)
            for schema, table in TABLES:
                if (schema, table) not in available:
                    log.info(f"{table} has not been created yet, skipping...")
                    continue 
                log.info(f"{table}: {export(cur, schema, table):,} rows")
    now = datetime.now(timezone.utc)
    ny = now.astimezone(ZoneInfo("America/New_York"))
    with open(OUT / "_meta.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["exported_at_utc", "exported_at_ny"], [now.strftime("%Y-%m-%d %H:%M:%S"), ny.strftime("%Y-%m-%d %H:%M:%S")]])
    log.info(f"Done: files in {OUT}")

if __name__ == "__main__":
    main()
