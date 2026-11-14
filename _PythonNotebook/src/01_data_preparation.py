# %% [markdown]
# # 01 · Data Preparation — analysis layers from the offline extracts
#
# **Introduction.** Every analysis notebook starts from the same governed data. This notebook rebuilds the model
# tables from `_Data\raw` with the Power Query rules validated in Phase 2, derives the analysis layers the
# reference SQL listings need, reconciles counts and totals to the Power BI DAX outputs, and writes parquet layers
# plus a data dictionary to `_PythonNotebook\_Data`.
#
# **Hypotheses.** None are tested here; the decision rule for this notebook is a *gate*: every reconciled figure
# must equal the DAX reference exactly, otherwise no later notebook runs.

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from dmlib import config as C, io, prep, viz, report
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %% [markdown]
# ## Review — rules carried from the reference SQL listings
#
# | Rule | Source pattern | Implementation |
# |---|---|---|
# | Household penetration = distinct ordering households / census households, zips with ≥ 1,000 households | CP1-CP4 | `LA Households`, `IsEligible`, `InLookAlikeSet` |
# | FREEBIE lines excluded from product profiling (and the 9 `#N/A` lines, decision recorded in Phase 1) | CP5-CP7 | `IsProfiled` |
# | Profiling lookup built before 2016, scored on 2016 | CP6-CP7 | `OrderYear` |
# | Order-value lookup trained Jan-Sep 2015, scored Jan-Sep 2016 (decision OQ-09) | CP8-CP12 | `OrderYear`, `IsJanSep` |
# | First-year stop = Tenure < 365 and StopType present; model set 2004 starts, score set 2005 starts | CP13-CP27 | `Is1YrStop`, `ModelSet` |
# | Unmatched or missing lookup evidence falls back to the overall rate / a likelihood ratio of 1 | CP8, CP13, CP26 | `dmlib.models` |
#
# ## Methodology
# 1. Rebuild the model tables (`daxval.pipeline.build`, the Phase 2-validated replica of Power Query).
# 2. Derive four layers: **orders** (header + campaign channel, customer, census flags), **order_lines**
#    (+ product group, order zip and year), **subscribers_model** (2004/2005 starts with start-time attributes),
#    **zip_profile** (census + static look-alike columns).
# 3. Reconcile against `_DaxValidation\reference\q00_total_all_measures.csv`.
# 4. Save parquet layers (checksummed manifest) and a data dictionary.

# %% [markdown]
# ## Analysis
# ### 1 · Build the layers

# %%
m = prep.model_tables()
orders = prep.orders_layer(m)
lines = prep.lines_layer(m, orders)
subs = prep.subscribers_layer(m)
zips = prep.zip_layer(m)
layers = {"orders": orders, "order_lines": lines, "subscribers_model": subs, "zip_profile": zips}
pd.DataFrame([(k, len(v), v.shape[1]) for k, v in layers.items()], columns=["layer", "rows", "columns"])

# %% [markdown]
# ### 2 · Reconcile to the Power BI DAX outputs

# %%
ref = io.dax_reference("q00_total_all_measures").iloc[0]
checks = [
    ("Orders", len(orders), int(ref["Orders"])),
    ("Revenue (£)", round(orders["TotalPrice"].sum(), 2), float(ref["Revenue"])),
    ("Order Lines", len(lines), int(ref["Order Lines"])),
    ("Households", orders.loc[orders["KnownCustomer"] == 1, "HouseholdId"].nunique(), int(ref["Households"])),
    ("Profiled Lines", int((lines["IsProfiled"] == 1).sum()), int(ref["Profiled Lines"])),
    ("Subscriber Starts (all years)", len(m["Subscribers"]), int(ref["Subscriber Starts"])),
    ("Starts Train (2004)", int((subs["StartYear"] == 2004).sum()), int(ref["Starts Train"])),
    ("Starts Test (2005)", int((subs["StartYear"] == 2005).sum()), int(ref["Starts Test"])),
    ("Stop Rate Train", subs.loc[subs["StartYear"] == 2004, "Is1YrStop"].mean(), float(ref["Stop Rate Train"])),
    ("Stop Rate Test", subs.loc[subs["StartYear"] == 2005, "Is1YrStop"].mean(), float(ref["Stop Rate Test"])),
    ("Look-Alike Zips", int(zips["Is Look-Alike Set"].sum()), int(ref["Look-Alike Zips"])),
    ("Eligible Census Zips", int(zips["IsEligible"].sum()), int(ref["Eligible Census Zips"])),
    ("Anonymous Orders", int((orders["CustomerId"] == 0).sum()), int(ref["Anonymous Orders"])),
]
recon = pd.DataFrame(checks, columns=["figure", "python", "dax"])
recon["match"] = [abs(float(a) - float(b)) <= 1e-9 * max(1, abs(float(b))) for a, b in zip(recon["python"], recon["dax"])]
assert recon["match"].all(), recon[~recon["match"]]
recon

# %% [markdown]
# Every figure equals the DAX reference, so the layers are the same data the report uses.
#
# ### 3 · Data quality profile

# %%
dq = pd.DataFrame([
    ("Orders with anonymous customer (CustomerId 0)", int((orders["CustomerId"] == 0).sum()), len(orders)),
    ("Orders whose zip is not in the census", int((orders["InCensus"] == 0).sum()), len(orders)),
    ("Zero-value orders", int((orders["TotalPrice"] == 0).sum()), len(orders)),
    ("Order lines excluded from profiling (FREEBIE, #N/A)", int((lines["IsProfiled"] == 0).sum()), len(lines)),
    ("2004-05 starts with inconsistent tenure", int((subs["TenureValid"] == 0).sum()), len(subs)),
    ("2004-05 starts with unknown monthly fee", int(subs["MonthlyFee"].isna().sum()), len(subs)),
], columns=["check", "rows", "of"])
dq["share"] = dq["rows"] / dq["of"]
dq.style.format({"rows": "{:,}", "of": "{:,}", "share": "{:.2%}"})

# %%
yr_o = orders.groupby("OrderYear").agg(orders=("OrderId", "size"))
yr_s = m["Subscribers"].dropna(subset=["StartYear"]).groupby("StartYear").size().loc[1995:]
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
axes[0].bar(yr_o.index.astype(int), yr_o["orders"], color=C.OKABE_ITO[0])
axes[0].set_title("Retail orders by year")
axes[0].set_ylabel("Orders")
axes[0].yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v / 1e3:,.0f}K"))
axes[0].text(2016, yr_o.loc[2016, "orders"] + 900, "Jan-20 Sep", ha="center", va="bottom", fontsize=9, color=C.NEUTRAL)
cols = [C.ALERT if y in (2004, 2005) else C.OKABE_ITO[4] for y in yr_s.index]
axes[1].bar(yr_s.index.astype(int), yr_s.values, color=cols)
axes[1].set_title("Subscriber starts by year (model years in red)")
axes[1].set_ylabel("Starts")
axes[1].yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v / 1e6:,.1f}M"))
fig.tight_layout()
viz.save(fig, "01_data_coverage")

# %% [markdown]
# ### 4 · Save layers and the data dictionary

# %%
desc = {
    "OrderId": "Order key", "CustomerId": "Customer key (0 = anonymous)", "OrderDate": "Order date",
    "TotalPrice": "Order or line value in GBP", "OrderYear": "Calendar year of the order", "OrderMonth": "Month of the order",
    "IsJanSep": "1 if the order is in January-September (like-for-like window)", "IsZeroValue": "1 if TotalPrice = 0",
    "CampaignChannel": "Acquisition channel of the order's campaign", "HouseholdId": "Household of the customer",
    "Gender": "Customer gender ('' = recorded as empty)", "InCensus": "1 if the order zip matches a census zcta5",
    "InLookAlikeSet": "1 if the order zip is in the look-alike set", "KnownCustomer": "1 if CustomerId <> 0",
    "GroupName": "Product group", "IsProfiled": "1 if the line counts for product profiling",
    "Is1YrStop": "1 if the subscriber stopped within 365 days (Tenure < 365 and StopType present)",
    "ModelSet": "Train 2004 / Test 2005", "FeeBand": "Monthly fee band", "StartMonth": "Month of the start",
    "LA Households": "Distinct ordering households (eligible zips)", "LA Penetration": "Household penetration (look-alike set)",
    "LA Rank": "Penetration rank (1 = highest)", "LA Tertile": "Penetration NTILE(3), 1 = high",
    "LA Income Z": "z-score of median household income in the look-alike set", "LA College Z": "z-score of college share",
    "IsEligible": "1 if the zip has at least 1,000 households", "Is Look-Alike Set": "1 if eligible and with ordering households",
}
for name, df in layers.items():
    io.write_layer(df, name)
dd = prep.data_dictionary(layers, desc)
dd.to_csv(C.DATA / "data_dictionary.csv", index=False)
print(f"{len(layers)} layers and a {len(dd)}-row data dictionary written to {C.DATA.name}")
pd.read_csv(C.DATA / "_manifest.csv")

# %% [markdown]
# ## Conclusion
# The four analysis layers reproduce the Power BI model exactly (13 reconciled figures, all equal). The gate for the
# technique notebooks is passed.
#
# ## Recommendations
# * Use `subscribers_model` (2004 train / 2005 test) for every churn model so results are comparable with Power BI.
# * Treat 2016 order figures as Jan-20 Sep only; compare like-for-like months.
#
# **Data caveats.** Stops are recorded only from 2004 (left truncation), so earlier start years cannot be used as
# model sets. 3,424 orders (1.8%) have no customer and are excluded from household measures; 6,513 orders (3.4%)
# have a zip outside the census. Every customer has exactly one order, so repeat-purchase models are not possible.
