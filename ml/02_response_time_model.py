# Databricks notebook source
# MAGIC %pip install xgboost lifelines
# COMMAND ----------
dbutils.library.restartPython()
# COMMAND ----------
import mlflow
import numpy as np
import pandas as pd
import xgboost as xgb
from lifelines.utils import concordance_index

me = spark.sql("SELECT current_user()").first()[0]
mlflow.set_experiment(f"/Users/{me}/nyc311_response_time")

src = (spark.table("workspace.nyc311_analytics.ml_response_features").where("created_at >= add_months(CURRENT_DATE(), -18)"))
frac = min(1.0, 400000 / src.count())
df = src.sample(fraction=frac, seed=42).toPandas()

CATS = ["borough", "agency", "complaint_type", "descriptor", "location_type", "channel"]
NUMS = ["hour_of_day", "day_of_week_num", "month_of_year", "is_weekend"]
top_desc = df.descriptor.value_counts().index[:200]
df["descriptor"] = df["descriptor"].where(df["descriptor"].isin(top_desc), "OTHER")
for c in CATS:
    df[c] = df[c].fillna("UNKNOWN").astype("category")
df[NUMS] = df[NUMS].astype(float)

cut = df.created_at.max() - pd.DateOffset(months=3)
vcut = cut - pd.DateOffset(months=2)
train, test = df[df.created_at < cut], df[df.created_at >= cut]
fit_part, valid = train[train.created_at < vcut], train[train.created_at >= vcut]

def dmatrix(d):
    m = xgb.DMatrix(d[CATS + NUMS], enable_categorical=True)
    m.set_float_info("label_lower_bound", d.duration_hours.values)
    m.set_float_info("label_upper_bound", np.where(d.event_observed, d.duration_hours, np.inf))
    return m

# COMMAND ----------
params = {"objective": "survival:aft", "eval_metric": "aft-nloglik",
          "aft_loss_distribution": "normal", "aft_loss_distribution_scale": 1.2,
          "tree_method": "hist", "learning_rate": 0.05, "max_depth": 8,
          "min_child_weight": 20, "subsample": 0.8, "colsample_bytree": 0.8}

with mlflow.start_run(run_name="xgb_aft"):
    dfit, dvalid, dtest = dmatrix(fit_part), dmatrix(valid), dmatrix(test)
    booster = xgb.train(params, dfit, num_boost_round=2000, evals=[(dvalid, "valid")],
                        early_stopping_rounds=50, verbose_eval=200)
    best = (0, booster.best_iteration + 1)
    pred = booster.predict(dtest, iteration_range=best)

    baseline = test.complaint_type.map(
        train[train.event_observed].groupby("complaint_type", observed=True)
        .duration_hours.median()).astype(float).fillna(train.duration_hours.median())
    scores = {
        "c_index_model": concordance_index(test.duration_hours, pred, test.event_observed),
        "c_index_baseline": concordance_index(test.duration_hours, baseline, test.event_observed)
    }
    
    mlflow.log_params({**params, "best_iteration": booster.best_iteration})
    mlflow.log_metrics(scores)
    mlflow.xgboost.log_model(booster, artifact_path="model")
    print(scores)

# COMMAND ----------
# Borough effect: SHAP contributions are in log-hours, so exp() turns them into a 
# multiplier on response time. 1.00 = the average borough, everything else equal.
dall = dmatrix(df)
contrib = booster.predict(dall, pred_contribs=True, iteration_range=best)
col = (CATS + NUMS).index("borough")
effects = (pd.DataFrame({"borough": df.borough.astype(str), "shap": contrib[:, col]})
           .groupby("borough").agg(requests=("shap", "size"), mean_shap=("shap", "mean")).reset_index())
center = np.average(effects.mean_shap, weights=effects.requests)
effects["time_multiplier"] = np.exp(effects.mean_shap - center)

# Expeted close time for requests that are still open (created in the last 90 days)
open_now = (spark.table("workspace.nyc311_analytics.ml_response_features")
            .where("NOT event_observed AND created_at >= DATE_SUB(CURRENT_DATE(), 90)").toPandas()
)
open_now["descriptor"] = open_now.descriptor.where(open_now.descriptor.isin(top_desc), "OTHER")
for c in CATS:
    open_now[c] = pd.Categorical(open_now[c].fillna("UNKNOWN"), categories=df[c].cat.categories)
open_now[NUMS] = open_now[NUMS].astype(float)
open_now["predicted_hours"] = booster.predict(
    xgb.DMatrix(open_now[CATS + NUMS], enable_categorical=True), iteration_range=best
)
open_now["expected_close_at"] = (pd.to_datetime(open_now.created_at)
                                 + pd.to_timedelta(open_now.predicted_hours, unit="h"))
open_now["is_overdue"] = open_now.duration_hours > open_now.predicted_hours
scored = open_now[["unique_key", "created_at", "borough", "complaint_type", "agency",
                   "duration_hours", "predicted_hours", "expected_close_at", "is_overdue"]].copy()
for c in ["borough", "complaint_type", "agency"]:
    scored[c] = scored[c].astype(str)

# Aggregated Backlog
edges = [0, 24, 72, 168, 336, 672, np.inf]
bands = ["<1 day", "1-3 days", "3-7 days", "1-2 weeks", "2-4 weeks", "4+ weeks"]
scored["age_band"] = pd.cut(scored.duration_hours, edges, labels=bands, right=False).astype(str)
scored["age_band_order"] = pd.cut(scored.duration_hours, edges, labels=False, right=False)
scored["hours_past_due"] = (scored.duration_hours.astype(float) - scored.predicted_hours).clip(lower=0)
backlog = (scored.groupby(["borough", "agency", "complaint_type", "age_band", "age_band_order"])
            .agg(open_requests=("unique_key", "size"), overdue_requests=("is_overdue", "sum"),
                total_hours_past_due=("hours_past_due", "sum"))
            .reset_index())
backlog["snapshot_at"] = pd.Timestamp.now(tz="UTC").tz_localize(None)
# COMMAND ----------
for name, frame in [("borough_effects", effects), ("open_request_predictions", scored),
                    ("open_backlog_summary", backlog)]:
    (spark.createDataFrame(frame).write.mode("overwrite")
     .option("overwriteSchema", "true").saveAsTable(f"workspace.nyc311_ml.{name}"))
