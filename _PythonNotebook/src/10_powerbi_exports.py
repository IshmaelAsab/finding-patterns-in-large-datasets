# %% [markdown]
# # 10 · Power BI Exports — consolidated outputs for the semantic model
#
# **Introduction.** Phase 4 brings the Python results into Power BI. This notebook assembles them into a few tidy,
# documented CSV files in `outputs\`, each with a stable key and pre-computed sort orders (Power Query will create the
# sort columns from them; DAX sort columns are avoided to prevent circular dependencies).
#
# | File | Grain | Joins to |
# |---|---|---|
# | `zip_analytics.csv` | one row per look-alike zip (10,170) | `ZipCensus[zcta5]` (1:1) |
# | `segment_scores.csv` | one row per retention segment (Market × Channel × RatePlan × FeeBand) | `Subscribers` via a segment key built in Power Query |
# | `model_results.csv` | one row per plotted point (long: result_set, item, series, value) | disconnected; filtered per visual |
# | `hypothesis_results.csv` | one row per hypothesis H1-H11 | disconnected |
#
# **Hypotheses.** None. Gate: every key is unique, every item and series text has exactly one sort order, and the
# exports reconcile to the analysis layers.

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
from dmlib import config as C, io, report
pd.set_option("display.width", 160, "display.max_columns", 30)

# %% [markdown]
# ## Review and methodology
# * Keys: zip codes as 5-character text (leading zeros kept); segment key `Market|Channel|RatePlan|FeeBand`.
# * Labels and sort orders for ordinal attributes (tertile, prospect flag, segment, volume band, priority) are written
#   next to each label.
# * `model_results.csv` uses one row per point so a single table feeds every Python chart in the report. Sort orders
#   are global: an item or series text gets the same sort number wherever it appears.
# * UTF-8 CSV, ISO dates, decimal point; manifest with rows and SHA-256 in `outputs\_manifest.csv`.

# %% [markdown]
# ## Analysis
# ### 1 · Zip analytics (one row per look-alike zip)

# %%
la = io.read_layer("lookalike_zip_results")
prof = io.read_layer("profiling_zip_results").rename(columns={"ZipCode": "zcta5"})
za = la.merge(prof[["zcta5", "PredictedGroup", "ActualGroup", "Correct", "VolumeBand", "PreLines", "PostLines"]], on="zcta5", how="left")
za["TertileLabel"] = za["LA Tertile"].map({1: "High", 2: "Middle", 3: "Low"})
za["ProspectLabel"] = np.where(za["Prospect"] == 1, "Prospect", "At or above look-alikes")
za["ProspectSort"] = np.where(za["Prospect"] == 1, 1, 2)
za["SegmentLabel"] = za["Cluster"].map(lambda c: f"Segment {int(c)}" if pd.notna(c) else "Unsegmented")
za["SegmentSort"] = za["Cluster"].fillna(99).astype(int)
za["VolumeBandSort"] = za["VolumeBand"].map({"1": 1, "2-3": 2, "4-10": 3, "11-30": 4, "31+": 5}).fillna(9).astype(int)
za["VolumeBand"] = za["VolumeBand"].fillna("Not scored")
za = za.rename(columns={"zcta5": "ZipCode", "LA Households": "OrderingHouseholds", "LA Penetration": "Penetration", "LA Rank": "PenetrationRank",
                        "LA Tertile": "TertileSort", "LA Income Z": "IncomeZ", "LA College Z": "CollegeZ", "Implied Penetration": "ImpliedPenetration",
                        "Std Residual": "StdResidual", "Households At Stake": "HouseholdsAtStake", "TotHHs": "CensusHouseholds",
                        "MedianHHInc": "MedianHHIncome", "pctBachelorsormore": "CollegeShare", "Cluster": "SegmentId"})
za = za[["ZipCode", "Stab", "ZIPName", "CensusHouseholds", "OrderingHouseholds", "Penetration", "PenetrationRank", "TertileLabel", "TertileSort",
         "MedianHHIncome", "CollegeShare", "IncomeZ", "CollegeZ", "ImpliedPenetration", "Residual", "StdResidual", "Prospect", "ProspectLabel",
         "ProspectSort", "HouseholdsAtStake", "SegmentId", "SegmentLabel", "SegmentSort", "PredictedGroup", "ActualGroup", "Correct",
         "VolumeBand", "VolumeBandSort", "PreLines", "PostLines"]]
assert za["ZipCode"].is_unique and za["ZipCode"].str.len().eq(5).all()
za.head(3)

# %% [markdown]
# ### 2 · Retention segment scores

# %%
seg = io.read_layer("retention_segments")
seg["SegmentKey"] = seg["Market"] + "|" + seg["Channel"] + "|" + seg["RatePlan"] + "|" + seg["FeeBand"]
seg["ContactLabel"] = np.where(seg["contact"] == 1, "Contact", "Do not contact")
seg["ContactSort"] = np.where(seg["contact"] == 1, 1, 2)
seg = seg.rename(columns={"starts": "Starts2005", "predicted_risk": "PredictedRisk", "actual_rate": "ActualStopRate", "avg_fee": "AvgMonthlyFee",
                          "expected_net_per_contact": "ExpectedNetPerContact", "realised_net": "RealisedNet", "contact": "Contact", "priority": "Priority"})
assert seg["SegmentKey"].is_unique
seg.head(3)

# %% [markdown]
# ### 3 · Long model-results table

# %%
parts = []


def add(result_set, df, item, series, value, value2=None, note=""):
    d = pd.DataFrame({"result_set": result_set, "item": df[item].astype(str), "series": df[series].astype(str) if series in df else series,
                      "value": df[value].astype(float)})
    d["value2"] = df[value2].astype(float) if value2 else np.nan
    d["note"] = note
    d["_order"] = np.arange(len(d))
    parts.append(d)


lb = io.read_layer("churn_model_leaderboard")
for col, ser in [("AUC", "AUC"), ("low", "AUC 95% CI low"), ("high", "AUC 95% CI high"), ("capture@20%", "Capture at 20%"), ("ECE (points)", "ECE (points)")]:
    add("Churn model leaderboard", lb.assign(s=ser), "model", "s", col, note="2005 starts, out of time")
g = io.read_layer("churn_gains_curves")
g = g[g["model"].isin(["MonthlyFee", "Market x Channel x RatePlan", "Market x Channel x MonthlyFee", "Market", "Channel", "Start Month"])]
g = g.assign(item=(g["contact"] * 100).round().astype(int).astype(str) + "%")
add("Cumulative gains", g, "item", "model", "capture", note="share of 2005 stoppers captured")
nv = io.read_layer("retention_net_value_curves").melt(id_vars="contact", var_name="series", value_name="net")
nv["item"] = (nv["contact"] * 100).round().astype(int).astype(str) + "%"
add("Retention net value", nv, "item", "series", "net", note="realised on 2005 starts; £20 offer, 20% save, 12 months' fee")
dec = io.read_layer("order_value_deciles")
dec["item"] = "D" + dec["decile"].astype(str)
add("Average value chart (actual)", dec, "item", "key", "act", value2="pred", note="Jan-Sep 2016 orders; value2 = predicted")
ov = io.read_layer("order_value_scorecard")
for col, ser in [("bias", "Bias"), ("bias_drift_adjusted", "Bias (drift adjusted)"), ("decile_monotonicity", "Decile monotonicity"),
                 ("top_bottom_ratio", "Top / bottom decile ratio")]:
    add("Order-value lookup scorecard", ov.assign(s=ser), "key", "s", col)
aov = io.read_layer("aov_monthly")
aov["item"] = aov["OrderMonth"].dt.strftime("%Y-%m")
add("Monthly AOV", aov.assign(s="AOV"), "item", "s", "aov", value2="orders", note="value2 = orders")
pz = io.read_layer("profiling_zip_results")
cm = pz.groupby(["PredictedGroup", "ActualGroup"]).size().rename("zips").reset_index()
add("Profiling confusion matrix", cm, "PredictedGroup", "ActualGroup", "zips", note="item = predicted, series = actual")
vb = pz.groupby("VolumeBand").agg(accuracy=("Correct", "mean"), zips=("Correct", "size")).reindex(["1", "2-3", "4-10", "11-30", "31+"]).reset_index()
add("Profiling accuracy by volume", vb.assign(s="Lookup accuracy"), "VolumeBand", "s", "accuracy", value2="zips", note="value2 = zips")
lr = io.read_layer("naive_bayes_likelihood_ratios")
lr["item"] = lr["attribute"].replace({"StartMonth": "Start month"}) + ": " + lr["value"]
add("Naive Bayes likelihood ratios", lr.assign(s=lr["attribute"].replace({"StartMonth": "Start month"})), "item", "s", "likelihood_ratio")
nbc = io.read_layer("naive_bayes_market_channel")
nbc["item"] = nbc["Market"] + " · " + nbc["Channel"]
add("Naive Bayes independence (actual)", nbc.assign(s="Actual 2004 rate"), "item", "s", "actual", value2="naive_bayes", note="value2 = Naive Bayes")
sens = io.read_layer("retention_sensitivity")
sens["item"] = "£" + sens["offer cost"].astype(int).astype(str)
sens["series"] = (sens["save rate"] * 100).round().astype(int).astype(str) + "% save"
add("Retention sensitivity", sens, "item", "series", "net value", value2="optimal depth", note="value2 = optimal contact depth")
mr = pd.concat(parts, ignore_index=True)


def global_sort(df, col):
    """One sort number per text across the whole table, preserving each result set's intended order."""
    pct = df[col].str.fullmatch(r"\d+%")
    order = {}
    for v in df.loc[~pct].sort_values(["result_set", "_order"], kind="stable")[col]:
        order.setdefault(v, len(order) + 1)
    s = df[col].map(order)
    s[pct] = 100000 + df.loc[pct, col].str.rstrip("%").astype(int)
    return s.astype(int)


mr["item_sort"] = global_sort(mr, "item")
mr["series_sort"] = global_sort(mr, "series")
for col in ("item", "series"):
    assert mr.groupby(col)[f"{col}_sort"].nunique().max() == 1, col
mr = mr.drop(columns="_order")
mr.groupby("result_set").size().rename("rows").to_frame()

# %% [markdown]
# ### 4 · Hypothesis results

# %%
hyp = pd.read_parquet(report.REGISTER)
hyp["sort"] = hyp["id"].str[1:].astype(int)
hyp["verdict_sort"] = hyp["verdict"].map({"Supported": 1, "Partly supported": 2, "Rejected": 3})
hyp = hyp.drop(columns=["recorded_utc"])
hyp[["id", "pillar", "verdict", "evidence"]]

# %% [markdown]
# ### 5 · Write exports, data dictionary and manifest

# %%
paths = {"zip_analytics": io.write_export(za, "zip_analytics"), "segment_scores": io.write_export(seg, "segment_scores"),
         "model_results": io.write_export(mr, "model_results"), "hypothesis_results": io.write_export(hyp, "hypothesis_results")}
dd_rows = []
for name, df in {"zip_analytics": za, "segment_scores": seg, "model_results": mr, "hypothesis_results": hyp}.items():
    for c in df.columns:
        dd_rows.append({"file": f"{name}.csv", "column": c, "dtype": str(df[c].dtype), "non_null": int(df[c].notna().sum()),
                        "example": "" if df[c].dropna().empty else str(df[c].dropna().iloc[0])[:50]})
dd = pd.DataFrame(dd_rows)
dd.to_csv(C.OUT / "data_dictionary.csv", index=False)
man = pd.read_csv(C.OUT / "_manifest.csv")
man

# %% [markdown]
# ### 6 · Reconciliation of exports to the analysis layers

# %%
rec = pd.DataFrame([
    ("zip_analytics rows = look-alike zips", len(za), int(io.read_layer("zip_profile")["Is Look-Alike Set"].sum())),
    ("segment_scores starts = 2005 starts", int(seg["Starts2005"].sum()), int((io.read_layer("subscribers_model")["StartYear"] == C.TEST_YEAR).sum())),
    ("hypotheses recorded", len(hyp), 11),
    ("profiling zips in confusion matrix", int(cm["zips"].sum()), len(pz)),
], columns=["check", "export", "source"])
rec["match"] = rec["export"] == rec["source"]
assert rec["match"].all()
rec

# %% [markdown]
# ## Conclusion
# Four exports with unique keys, global sort orders and a data dictionary are ready for Power Query (Phase 4). Every
# export reconciles to the analysis layers, and all eleven hypotheses have a recorded verdict.
#
# ## Recommendations
# * Load the four files through one Power Query folder parameter pointing at `_PythonNotebook\outputs`.
# * Relate `zip_analytics` 1:1 to `ZipCensus[zcta5]` (bidirectional) so look-alike slicers filter order measures;
#   keep `model_results` and `hypothesis_results` disconnected and filter them per visual.
# * Re-run notebooks 01-10 (`run_notebooks.py`) after each data refresh, then refresh only these tables.
#
# **Data caveats.** Zip-level profiling columns are filled only for look-alike zips that were also scored by the
# profiling model; the full profiling result (including zips outside the census) is in `model_results.csv`.
