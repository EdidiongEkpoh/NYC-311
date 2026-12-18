# Databricks notebook source
# MAGIC %pip install lightgbm holidays statsmodels
# COMMAND ----------
dbutils.library.restartPython()
# COMMAND ----------

import holidays
import lightgbm as lgb
import mlflow
import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tsa.seasonal import STL

H = 28
me = spark.sql("SELECT current_user()").first()[0]
mlflow.set_experiment(f"/Users/{me}/nyc311_volume_forecast")

df = spark.table("workspace.nyc311_analytics.ml_daily_volume").toPandas()
df["ds"] = pd.to_datetime(df["ds"])

# Drop recent days that have not fully arrived in the souce yet
df = df[df.ds <= df.ds.max() - pd.Timedelta(days=1)]
tot = (df[df.complaint_type == "ALL TYPES"]
       .set_index("ds")["requests"].sort_index())
while tot.iloc[-1] < 0.5 * tot.iloc[-29:-1].median():
    tot = tot.iloc[:-1]
df = df[df.ds <= tot.index[-1]]
last = df["ds"].max()

# --- Decomposition: Trends vs Weekly vs Yearly Cycle
total = df[df.complaint_type == 'ALL TYPES'].set_index("ds")["requests"].asfreq("D")

doy = total.index.dayofyear.values
yrs = np.arange(len(total)) / 365.25
four = np.column_stack([f(2 * np.pi * k * doy / 365.25)
                        for k in (1, 2, 3) for f in (np.sin, np.cos)])
dow = pd.get_dummies(total.index.dayofweek, drop_first=True).to_numpy(float)
X = sm.add_constant(np.column_stack([yrs, yrs ** 2, four, dow]))
coef = sm.RLM(total.to_numpy(float), X, M=sm.robust.norms.HuberT()).fit().params
yearly = four @ coef[3:9]
yearly -= yearly.mean()
stl = STL(total - yearly, period=7, seasonal=101, robust=True).fit()
decomp = pd.DataFrame({"ds": total.index, "observed": total.values,
                        "trend": stl.trend.values,
                        "weekly": stl.seasonal["seasonal_7"].values,
                        "yearly": stl.seasonal["seasonal_365"].values,
                        "residual": stl.resid.values})

# Features
future = pd.MultiIndex.from_product(
    [pd.date_range(last + pd.Timedelta(days=1), periods=H), df.complaint_type.unique()],
    names=["ds", "complaint_type"]).to_frame(index=False)
full = pd.concat([df, future], ignore_index=True).sort_values(["complaint_type", "ds"])
ny_hol = holidays.country_holidays("US", subdiv="NY")

g = full.groupby("complaint_type")["requests"]
full["lag_28"], full["lag_35"], full["lag_364"] = g.shift(28), g.shift(35), g.shift(364)
full["roll_28"] = g.transform(lambda s: s.shift(28).rolling(28).mean())
full["dow"], full["month"] = full.ds.dt.dayofweek, full.ds.dt.month
full["doy"] = full.ds.dt.dayofyear
full["is_holiday"] = full.ds.dt.date.map(lambda d: d in ny_hol).astype(int)

full["type_id"] = full.complaint_type.astype('category').cat.codes
FEATS = ["type_id", "lag_28", "lag_35", "lag_364", "roll_28", "dow", 'month', "doy", "is_holiday"]

hist = full[full.ds <= last].dropna(subset=["lag_364", "roll_28"])
train, test = hist[hist.ds <= last - pd.Timedelta(days=H)], hist[hist.ds > last - pd.Timedelta(days=H)] 

def fit(data, alpha=None):
    obj = {"objective": "quantile", "alpha": alpha} if alpha else {"objective": 'poisson'}
    m = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.03, num_leaves=31, verbose=-1, **obj)
    return m.fit(data[FEATS], data["requests"], categorical_feature=["type_id"])

wape = lambda y, p: float(np.abs(y - p).sum() / y.sum())


# COMMAND ----------
# Backtest on the last H days, compare with the seasonal-naive baseline, then reit
with mlflow.start_run(run_name="lgbm_direct_h28"):
    test = test.assign(p50=fit(train).predict(test[FEATS]))
    scores = {"wape_model": wape(test.requests, test.p50),
              "wape_seasonal_naive": wape(test.requests, test.lag_364)}
    mlflow.log_params({"horizon_days": H, "features": ",".join(FEATS)})
    mlflow.log_metrics(scores)
    print(scores)

    fut = full[full.ds > last].copy()
    for name, alpha in [("p50" , None), ("p10", 0.1), ("p90", 0.9)]:
        model = fit(hist, alpha)
        fut[name] = np.clip(model.predict(fut[FEATS]), 0, None)
        if name == "p50":
            mlflow.lightgbm.log_model(model, artifact_path="model")

    q = ["p10", "p50", "p90"]
    fut[q] = np.sort(fut[q].to_numpy(), axis=1)

out = pd.concat([test.assign(kind="backtest", p10=np.nan, p90=np.nan),
                 fut.assign(kind="forecast")])[["ds", "complaint_type", "requests", "p50", "p10", "p90", "kind", "lag_364"]]

# COMMAND ----------
for name, frame in [('volume_decomposition', decomp), ("volume_forecast", out)]:
    (spark.createDataFrame(frame).write.mode("overwrite")
     .option("overwriteSchema", "true").saveAsTable(f"workspace.nyc311_ml.{name }"))           
