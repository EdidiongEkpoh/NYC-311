# NYC 311 Service Requests Lakehouse and Dashboard

Hello, this is a project that features a cloud pipeline that ingests over 10 million NYC 311 service requests
from its public API, stores and transforms the data in a Databricks lakehouse, incrementally updates it daily, and makes machine learning models
to predict request volume over the next 28 days and how long a request should take to resolve.
This all sets up a dashboard that helps the city better understand just how (and when) busy the city is, how fast
their services respond to requested services (if at all), and what factors influence these behaviors.

**[Tableau Dashboard](https://public.tableau.com/app/profile/edidiong.ekpoh8227/viz/NYC311Dashboard_17974512109970/Overview?publish=yes)**

![NYC 311, Overview Tab](docs/img/overview.png)

[Overview](#overview) | [Pipeline](#pipeline) | [Data Modeling](#data-modeling) | [Machine Learning](#machine-learning) | [Dashboard](#dashboard)
| [Results](#results) | **[Run it Yourself](#run-it-yourself)**


---


## Overview

New Yorkers file millions of 311 requests each year in hopes of seeing repairs of subtle to mostly not-so-subtle inconveniences such as
plumbing issues, loud residential noises, and heat outages during the winter. This data is publicly available as a part of NYC Open Data's
Socrata API, and the goal of this project is to turn the raw jumble of JSON data from the API into a digestible state-of-affairs dashboard
that illustrates the past, current, and predicted issues that have arisen and will arise in The Big Apple.


**Stack:** Socrata API · GitHub Actions · Databricks Free Edition (Unity Catalog, Lakeflow, SQL warehouse) · dbt · LightGBM · XGBoost · MLflow · Tableau Public · Power BI (soon)

## Pipeline

```mermaid
flowchart LR
    A[NYC Open Data<br>Socrata API] -->|ingest.py| B[Landing Volume<br>JSON files]
    B -->|Auto Loader| C[Bronze<br>raw history]
    C -->|AUTO CDC upsert| D[Silver<br>one row per request]
    D -->|dbt| E[Gold marts<br>+ ML features]
    E --> F[ML notebooks<br>forecast + survival]
    E --> G[Dashboards]
    F --> G
```

- **Extract** - A GitHub Actions workflow runs every day, once a day at midnight EST. `src/extract.py` requests only the records whose `:updated_at` is 
newer than the latest one already stored. History is loaded with a resumable month-by-month backfill.
- **Storage** - Files land in a Unity Catalog Volume. A Lakeflow declarative pipeline reads them into a **bronze** table (stores every version of every record) and
a **silver** table that keeps exactly one current row per request.
- **Orchestration** - One GitHub Actions workflow extracts all new and updated requests, updates the bronze and silver tables, then builds and tests the mdbt layers, with the
marts being the tables that are reserved for BI use.

## Data Modeling

dbt builds three layers on top of the silver table:

| Layer | Materialized as | Purpose |
|---|---|---|
| Staging | Views | Rename, cast, and clean the raw columns |
| Intermediate | Views | Response times, borough and district fields, calendar features |
| Marts and ML features | Tables | Five dashboard tables, plus daily volumes and model features |

Every layer features its own unique keys, accepted values, freshness checks, and tests that ensure that no requests somehow
close before they've been created, a past [documented](https://council.nyc.gov/data/311-agency/) deficiency of the NYC service request data.

## Machine Learning

**Request Volume Forecast**: A LightGBM model that predicts daily requests 28 days ahead. It factors in all boroughs in NYC and the 15 most common complaint types, and 
includes a 10th to 90th percentile band. Before forecasting, an MSTL decomposition splits each day's count into a long-run trend, weekly pattern, yearly pattern, and
the leftover noise. The backtest in the dashboard (as of December 16th, 2026) shows an error of 12.7%, compared to a 15% error at the same time last year.

**Response Time Model**: An XGBoost accelerated failure time model that predicts how long a request should take to close, given the type
of complaint, agency it's filed with, location, and timing. Its SHAP values give each borough's response time multiplier with an equal
combination of complaint types. Every open request gets an expected close time; requests that are not fulfilled in time are flagged as late.


## Dashboard

![Dashboard Tabs](docs/img/tabs.png)

The NYC 311 dashboard has four tabs, each focused on one area pertaining to service requests.

| Tab | Question | Highlights |
|---|---|---|
| **Overview** | How busy is the city, and how fast does it respond? | KPIs, 28-day forecast, daily trend, most drastic changes in request volume |
| **Geography** | Is any borough or district slower for the same mix of problems? | Adjusted response index next to the model's borough effect; district map; borough × complaint heat map |
| **Seasonality** | How much is trend, weekly cycle, and yearly cycle? | Decomposition charts, forecast with uncertainty band, model vs. baseline error, largest residuals |
| **Backlog** | Which open work is past its expected close? | Overdue counts and rate, worst agencies, backlog by request duration, borough rates compared to city rate |

## Results

**Findings** *(from the live data)*
Here are some findings from the dashboard:
- Mornings during weekdays are by far the most active, with Mondays and Tuesdays standing out as the busiest in the group. From 9-11 AM on Mondays, there have
been about 105k-108k total requests submitted dating back to 2024; the peak is 108,476 requests at 10 AM on Mondays, and 107,360 for Tuesdays. The rest of the weekdays
hover closer to 96k-100k during the same timeframe.
- Manhattan is by far the slowest borough in responding to requests after adjusting for complaint mix, responding 9.8% slower than average.
- According to my model, nearly 73% of requests are not fulfilled in time. All boroughs hover around this average, with the Bronx having an 80.1% overdue rate
and Staten Island having about 76%.

## Run it yourself

You need a free [Databricks Free Edition](https://www.databricks.com/learn/free-edition) workspace, a [Socrata app token (optional)](https://data.cityofnewyork.us/profile/edit/developer_settings), Python 3.12, and the Databricks CLI.

**1. Clone and install**
```bash
git clone https://github.com/EdidiongEkpoh/nyc311.git
cd nyc311
pip install -r requirements.txt
cp .env.example .env       
```

**2. Fill in `.env`** (and add the same names as GitHub repository secrets)
```bash
SOCRATA_APP_TOKEN=
DATABRICKS_HOST=https://<workspace>.cloud.databricks.com
DATABRICKS_SERVER_HOSTNAME=<workspace>.cloud.databricks.com
DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/<id>
DATABRICKS_TOKEN=
DATABRICKS_JOB_ID=
DATABRICKS_REPO_PATH=/Workspace/Users/<your@email>/nyc311
```

**3. Set up Databricks**
- Create the schemas `nyc311_lake`, `nyc311_analytics`, and `nyc311_ml` in the `workspace` catalog, and the Volumes `landing` and `state` in `nyc311_lake`.
- Add this repo as a Git folder, create a Lakeflow pipeline from `pipelines/bronze.sql` and `pipelines/silver.sql`, and a job that runs it. Its ID goes in `DATABRICKS_JOB_ID`.

**4. Load history and build**
```bash
python src/extract.py --backfill-from 2024-01-01   # rerun to resume if it stops
databricks jobs run-now $DATABRICKS_JOB_ID          # bronze and silver
cd dbt && dbt build --profiles-dir .                # marts, ML features and tests
```

**5. Automate and train**
- Trigger the workflow once from the **Actions** tab. After that, it runs every night.
- Create a Databricks job with the two notebooks in `ml/` and give it a daily schedule.

**6. Dashboards**
```bash
python src/export_csv.py    # writes exports/*.csv for Tableau Public
```
Power BI connects directly to the SQL warehouse with the Azure Databricks connector.

### Repository layout
```
.github/workflows/pipeline.yml   scheduled end-to-end run
src/extract.py                    API -> Databricks Volume (incremental + backfill)
src/export_csv.py                gold marts + ML outputs -> exports/*.csv
pipelines/                       Lakeflow bronze and silver SQL
dbt/                             staging, intermediate, marts, ML feature models, tests
ml/                              forecast and survival-model notebooks
```

[Back to top](#nyc-311-service-requests-lakehouse-and-dashboard)
