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
    A[NYC Open Data<br>Socrata API] -->|extract.py| B[Landing Volume<br>JSON files]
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
includes a 10th to 90th percentile band. A separate decomposition splits each day's citywide count into a long-run trend, a weekly pattern, a smooth yearly pattern and leftover noise to prevent one-off events like storms from distorting seasons. The backtest in the dashboard (as of December 16th, 2026) shows an error of 7.8%, compared to a 11.1% error at the same time last year.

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

*Data as of [12/18/2026]. Response times are measured from when a request's created to when it is closed.*

### Macro
- **311 is more active than last year** November 2026 featured 332,615 requests. 9.1% more than November 2025, and the model expects
278,314 over the next 28 days. 7.8% above the same period last year.
- **Almost all requests get closed eventually**: 97% of requests are closed. The issue is the speed: 77,475 open requests are already past their expected close time.
- **The biggest year-over-year shifts are in a few common types.** Residential noise fell 28.4% (43,928 to 31,456), while illegal parking rose 21% (47,373 to 57,299).
Housing complaints are also rising: unsanitary conditions +32.7%, plumbing 30.7% and water leaks +63.5%.

### Does response time differ by borough or district for the same complaints?

| Borough | Same complaint mix (SQL index) | Everything else equal (survival model) |
|---|---|---|
| Bronx | 17.3% slower | 3.8% slower |
| Queens | 7.6% slower | 2.1% slower |
| Brooklyn | 3.1% slower | 3.4% slower |
| Staten Island | 0.5% faster | 4.9% faster |
| Manhattan | 2.7% faster | 9.8% faster |

The Bronx's slower closures come mostly from the type of complaints it files and the agencies that handle them,
so the dashboard shows no strong sign of unequal service by borough. It still can't rule that out, however; remember: it measures
when tickets close, not how well problems are fixed.

### Which patterns in request volume are cyclical, and which are year-over-year trends?
- **Demand is rising graually underneath the cycles.** The one-year trend grew from [8,835] requests a day in early 2024 to nearly 11,000 by December 2026, roughly [24%] over three years.
- **The year has a spring dip and two busier seasons.** Volume bottoms out in March and April (about [500] a day below normal) and is highest in June (about [+450]) and again in October and November, as warm-weather complaints like noise give way to heating season.
- **Weekdays, and weekday mornings in particular, carry the load.** Mondays ([+588] a day) and Tuesdays ([+470]) are the busiest days, and Saturdays and Sundays the quietest. The busiest single hour is 10 AM on Mondays (108,769 requests since 2024), with Tuesday mornings close behind and other weekdays at about 96,000 to 100,000 in the same 9 to 11 AM window.
- **The biggest surprises were two winter storms:**
  - **February 2026 blizzard:** on Feb 24, the first full day after the storm, 22,805 requests arrived against about 10,800 expected, 11,979 extra and more than double a normal day.
  - **Late-January snowstorm and deep freeze:** Jan 27 to Feb 1, 2026 ran up to 8,267 above expected (19,226 on Jan 27), driven largely by no-heat complaints.
- **The forecast beats a simple baseline.** Over the last 28 days, its error (WAPE) was 7.8%, against 11.1% for "the same day last year". It also anticipates the late-December holiday dip.

The weekly and daily rhythms are stable enough to plan staffing around, and the yearly pattern is a reasonable guide but rests on only three years. The upward trend may mean more problems, or simply more people using 311 to report them, and storms show that the busiest days can't be predicted from the calendar alone.

### Which open requests are running late?
- **About two-thirds of recent open requests are past their predicted close time:** 77,475 of 112,393 requests opened in the last 90 days (68.9%), on average 596 hours (about 25 days) late.
- **Housing dominates the backlog.** HPD, the housing agency, holds 50,731 overdue requests, about 65% of the total. Parks (DPR, 8,010) and Health (DOHMH, 4,945) follow, while the NYPD has only 480.
- **Heat and hot water is the clearest case:** all 13,918 open heat complaints are overdue, by 541 hours on average. Unsanitary conditions follow (9,703 of 13,003 overdue), and damaged-tree requests run late the longest, at about 1,190 hours (50 days).
- **Tardiness builds with age.** Most overdue requests have been open for more than four weeks, and the Bronx has the highest overdue rate of the five boroughs.

The predicted close time is a median, so about half of all requests pass it by design, and requests that stay open are mostly the slow ones. The overdue figures are best used to compare agencies, complaint types, and boroughs, and they point clearly at housing complaints as where delays pile up.

## Limitations
- **Closed isn't fixed.** Response time measures when an agency closed a ticket, not whether the problem was solved; fast closures can mean the condition was gone on arrival.
- **311 measures just reporting.** Neighborhoods differ in how often residents call, so volume comparisons say as much about reporting habits as about problems.
- **Association, not cause.** The models show which factors go with slower closures and higher volume, not necessarily why.
- **Three years of history.** The yearly pattern and the trend rest on 2024 to 2026, so a single unusual season can still move them.
- **Source quirks.** Some records close before they were created, a [documented](https://council.nyc.gov/data/311-agency/) issue; tests flag them. Complaint categories are sometimes renamed, which can make a type appear to jump from nothing.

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
