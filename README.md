# NYC 311 Service Requests Lakehouse and Dashboard

Hello, this project is a cloud pipeline that ingests over 10 million NYC 311 service requests
from the city's public API, stores and transforms the data in a Databricks lakehouse, updates them every night, and trains two machine learning models
to predict request volume over the next 28 days and to determine how long a request should take to close.
The results feed a dashboard that illustrates just how busy New York City is how fast service requests are attended to, and
the factors that influence both.

**[Tableau Dashboard](https://public.tableau.com/app/profile/edidiong.ekpoh8227/viz/NYC311Dashboard_17974512109970/Overview?publish=yes)**

![NYC 311, Overview Tab](docs/img/overview.png)

[Overview](#overview) | [Pipeline](#pipeline) | [Data Modeling](#data-modeling) | [Machine Learning](#machine-learning) | [Dashboard](#dashboard)
| [Results](#results) | **[Run it Yourself](#run-it-yourself)**


---


## Overview

New Yorkers file millions of 311 requests year in hopes of seeing repairs of subtle to mostly not-so-subtle inconveniences such as
plumbing issues, loud residential noises, and heat outages during the winter. This data is publically available as a part of NYC Open Data's
Socrata API, and the goal of this project is to turn the raw jumble of JSON data from the API into a digestible, state of affairs dashboard
that illustrates the past, current, and predicted issues that have and will arise in The Big Apple.

The two biggest questions that this project aims to address are:
    1. **Geography**: Does response time differ by borough or district once the different types 
        of complaints that each area files are accounted for?
    2. **Seasonality**: Which patterns in request volume are cyclical (hour, weekday, month), 
        and which reflect a genuine trend over multiple years? 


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

- **Extract** - A GitHub Actions workflow runs once a day at midnight EST. `src/extract.py` requests only the records whose `:updated_at` is 
newer than the latest one already stored. History is loaded with a resumable month-by-month backfill.
- **Storage** - Files land in a Unity Catalog Volume. A Lakeflow declarative pipeline reads them into a **bronze** table (stoers every version of every record) and
a **silver** table that keeps exactly one current row per request.
- **Orchestration** - One workflow extracts all new and updated requests, updates the bronze and silver tables, then builds and tests the dbt layers, with the
marts being the tables that are reserved for BI use.

## Data Modeling

dbt builds three layers on top of the silver table:

| Layer | Materialized as | Purpose |
|---|---|---|
| Staging | Views | Rename, cast and clean the raw columns |
| Intermediate | Views | Response times, borough and district fields, calendar features |
| Marts and ML features | Tables | Five dashboard tables, plus daily volumes and model features |

Every layer features its own unique keys, accepted values, freshness checks, and tests that ensures that no requests somehow
closes before it's been created, a past [documented](https://council.nyc.gov/data/311-agency/) quirk of the NYC service request data.

## Machine Learning

**Request Volume Forecast**: A LightGBM model that predicts daily requests 28 days ahead, citywide and for the 15 most
common complaint types, with a 10th to 90th percentile band. A separate decomposition splits each day's citywide count into a long-run
trend, a weekly pattern, a smooth yearly pattern and leftover noise to prevent one-off events like storms from distorting the seasons.
On the latest backtest (December 18, 2026) the forecast's error is **7.8%** compared to **11.1%** for the same day of the previous year.

**Response Time Model**: An XGBoost accelerated failure time model that predicts how long a request should take to close, given the type
of complaint, agency it's filed towards, location, and timing. It's SHAP values give each borough's response a time multiplier with everything
else holding eqqual value. Every open request gets an expected close time, requests that are not fulfilled in time are flagged as late.


## Dashboard

![Dashboard Tabs](docs/img/tabs.png)

The NYC 311 dashboard has four tabs, each focused on one area pertaining to service requests.

| Tab | Question | Highlights |
|---|---|---|
| **Overview** | How busy is the city, and how fast does it respond? | KPIs, 28-day forecast, daily trend, most drastic changes in request volume |
| **Geography** | Is any borough or district slower for the same mix of problems? | Adjusted response index next to the model's borough effect; district map; borough × complaint heat map |
| **Seasonality** | How much is trend, weekly cycle and yearly cycle? | Decomposition charts, forecast with uncertainty band, model vs. baseline error, largest residuals |
| **Backlog** | Which open work is past its expected close? | Overdue counts and rate, worst agencies, backlog by request duration, borough rates compared to city rate |

## Results
*Figures as of [December 18, 2026].*

### Geography: Complaint Type Matters a Ton, Borough Not so Much

| Borough | Same complaint mix  | Everything else equal (model) |
|---|---|---|
| Bronx | 17.3% slower | 3.6% slower |
| Queens | 7.6% slower | 1.9% slower |
| Brooklyn | 3.1% slower | 3.1% slower |
| Staten Island | 0.5% faster | 3.5% faster |
| Manhattan | 3% faster | 10.1% faster |

- The **Bronx is the slowest** borough on both measures, but most of its gap disappears once agency, location and timing are held equal.
- **Complaint type dwarfs borough.** Unsanitary-condition complaints are the slowest everywhere, with medians up to 312 hours (13 days), while illegal parking, residential noise and blocked driveways close in 1 to 1.5 hours.
- The slowest community district is **[02 BRONX]** at a median of 28.8 hours.

The Bronx's laggier closures mostly comees from the types of complaints that people file there and how the agencies handle them,
not necessarily from the borough in a vacuum. The dashboard can't necessarily **prove** unequal services by borough,
but it's still up in the air. Remember, it measures when ticket closes, not how well the original problem was fixed.

### Seasonality: a slow rise under strong cycles

- **Trend:** underlying demand grew from about **[8,834]** requests a day in early 2024 to about **[10,918]** by December 2026.
- **Yearly:** volume bottoms out in March and April (about **[−500]** a day below normal) and peaks in June and October to November (about **[+450]**).
- **Weekly and daily:** Mondays (**[+588]**) and Tuesdays (**[+470]**) are the busiest days and weekends the quietest; the busiest hour is 10 AM on Mondays.
- **Unusual days:** the biggest departures were two winter storms: the day after the February 2026 blizzard (**+11,979** requests above expected on Feb 24) and the late-January snowstorm and deep freeze (up to **+8,267**, driven by heat complaints).

The weekly and daily rhythms are stable enough to plan staffing around, and the yearly pattern is a reasonable guide albeeit it only
incorporates ~3 years of data. The updward trend could mean more problems, or just that more people are privy of how 311 could provide
them support.

### Backlog: housing holds most of the late work

Of **112,393** requests opened in the last 90 days and still open, **77,475 (68.9%)** are past their predicted close time, and HPD, the housing agency, holds **50,731** of them (about 65%). Because the predicted close time is a median, about half of all requests pass it by design, so these figures are best used to compare agencies and boroughs.

### Limits

- **Closed does not automatically mean fixed:** Response time measures when a ticket closed, not whether the problem was solved.
- **311 just measures reporting:** Neighborhoods differ in how often residents call.
- **Association, not cause:** The models show which factors go with slower closures, not necessarily why.

## Run it yourself

You need: a free [Databricks Free Edition](https://www.databricks.com/learn/free-edition) workspace, a [Socrata app token](https://data.cityofnewyork.us/profile/edit/developer_settings), Python 3.12 and the Databricks CLI.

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
- Create the schemas `nyc311_lake`, `nyc311_analytics` and `nyc311_ml` in the `workspace` catalog, and the Volumes `landing` and `state` in `nyc311_lake`.
- Add this repo as a Git folder, create a Lakeflow pipeline from `pipelines/bronze.sql` and `pipelines/silver.sql`, and a job that runs it. Its ID goes in `DATABRICKS_JOB_ID`.

**4. Load history and build**
```bash
python src/extract.py --backfill-from 2024-01-01   # rerun to resume if it stops
databricks jobs run-now $DATABRICKS_JOB_ID          # bronze and silver
cd dbt && dbt build --profiles-dir .                # marts, ML features and tests
```

**5. Automate and train**
- Trigger the workflow once from the **Actions** tab. After that it runs every six hours.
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

[Back to the top](#nyc-311-service-requests-lakehouse-and-dashboard)
