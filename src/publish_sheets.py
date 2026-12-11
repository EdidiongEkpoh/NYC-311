"""Copy each gold mart and ML output into its own tab of a Google Sheet for Tableau Public syncing"""
import json 
import os 
from datetime import datetime, timezone 
from decimal import Decimal
import gspread 
from databricks import sql 
from dotenv import load_dotenv 

load_dotenv()

MARTS = ["mart_borough_adjusted", "mart_borough_complaint", "mart_community_board", "mart_monthly_volume", "mart_weekday_hour"]
ML = ["volume_forecast", "volume_decomposition", "borough_effects"]
TABLES = [f"nyc311_analytics.{t}" for t in MARTS] + [f"nyc311_ml.{t}" for t in ML]

def clean(v):
    if v is None: 
        return ""
    if isinstance(v, Decimal):
        return float(v)
    return v if isinstance(v, (int, float, bool)) else str(v)

creds = os.environ.get("GCP_SA_JSON")
gc = (gspread.service_account_from_dict(json.loads(creds)) if creds
      else gspread.service_account(filename="service_account.json"))
book = gc.open_by_key(os.environ["GOOGLE_SHEET_ID"])
with sql.connect(server_hostname=os.environ["DATABRICKS_SERVER_HOSTNAME"],
                 http_path=os.environ["DATABRICKS_HTTP_PATH"],
                 access_token=os.environ["DATABRICKS_TOKEN"]) as conn, conn.cursor() as cur:
    for table in TABLES:
        name = table.split(".")[1]
        cur.execute(f"SELECT * FROM workspace.{table}")
        header = [d[0] for d in cur.description]
        rows = [[clean(v) for v in r] for r in cur.fetchall()]
        try:
            tab = book.worksheet(name)
        except gspread.WorksheetNotFound:
            tab = book.add_worksheet(title=name, rows=1, cols=len(header))
        tab.clear()
        tab.resize(rows=len(rows) + 1, cols=len(header))
        tab.update([header] + rows, value_input_option="RAW")
        print(f"{name}: {len(rows):,} rows")
meta = [["refreshed_at_utc"], [datetime.now(timezone.utc).isofomrat(timespec="seconds")]]
try:
    book.worksheet("_meta").update(meta)
except gspread.WorksheetsNotFound:
    book.add_worksheet(title="_meta", rows=2, cols=1).update(meta)