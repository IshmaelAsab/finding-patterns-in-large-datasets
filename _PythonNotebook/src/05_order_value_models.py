# %% [markdown]
# # 05 · Order-Value Models — can we predict high-value orders while value is drifting?
#
# **Introduction.** Knowing which orders (and therefore which campaigns, payment types and customer groups) will be
# large lets the business focus premium offers and service. The chapter builds numeric lookup models for order size
# and shows two things: average order value is drifting upward, and a model can be wrong on the level yet still
# useful for **ranking**. This notebook tests both on this data with the like-for-like design agreed for the project
# (train January-September 2015, score January-September 2016).

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats as sst
from dmlib import config as C, io, stats as S, models, viz, report
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %%
report.hypotheses_table([
    ("H5", "Average order value is non-stationary (trending upward).", "Mann-Kendall trend test on monthly AOV (Oct 2009-Sep 2016) and the Jan-Sep 2016 / Jan-Sep 2015 AOV ratio.",
     "Supported if p < 0.05 and ratio ≥ 1.10; Partly supported if one holds; otherwise Rejected."),
    ("H6", "A behavioural lookup (Channel × PaymentType × Gender) ranks 2016 orders better than geographic lookups (State, Zip, Month × Zip).",
     "On a common score set: Spearman ρ between decile rank and actual decile mean (decile monotonicity) and the top / bottom decile ratio of actual AOV.",
     "Supported if the behavioural lookup is best on both measures; Partly supported if best on one; otherwise Rejected."),
])

# %% [markdown]
# ## Review
# Patterns 8-9 predict order size with the prior period's average, overall or by one or two lookup keys, with the
# overall average as the default. Pattern 10 shows the average rising year after year, which explains why every
# lookup under-predicts the following year. Patterns 11-12 rank the score set into deciles of predicted value (an
# *average value chart*): a useful model shows actual value falling steadily from the top decile to the bottom one,
# even if every prediction is too low.
#
# ## Methodology
# * Trend: monthly AOV, Mann-Kendall test with Sen's slope; annual AOV with year-on-year growth (pattern 10).
# * Lookups trained Jan-Sep 2015, scored Jan-Sep 2016; eight keys (overall, State, ZipCode, Channel, Month,
#   PaymentType, Month × ZipCode, Channel × PaymentType × Gender).
# * Common score set for ranking comparisons: 2016 test orders with a known customer and campaign (the behavioural
#   model's inner joins), so every model is ranked on the same orders.
# * Ranking: deciles by predicted value (ties broken by a seeded random order), Spearman ρ of decile index vs actual
#   decile mean, top/bottom decile ratio; order-level Spearman ρ with a bootstrap CI as supporting evidence.
# * Level: bias = mean predicted / mean actual − 1; a drift-adjusted variant multiplies predictions by the trailing
#   year-on-year growth known at training time (Jan-Sep 2015 vs Jan-Sep 2014).

# %% [markdown]
# ## Analysis
# ### 1 · H5 — drift in average order value (pattern 10)

# %%
o = io.read_layer("orders")
yr = o.groupby("OrderYear").agg(orders=("OrderId", "size"), aov=("TotalPrice", "mean"))
yr["yoy"] = yr["aov"].pct_change()
mon = o.groupby(o["OrderDate"].dt.to_period("M")).agg(orders=("OrderId", "size"), aov=("TotalPrice", "mean"))
mk = S.mann_kendall(mon["aov"].to_numpy())
lfl = o[o["IsJanSep"] == 1].groupby("OrderYear")["TotalPrice"].mean()
ratio = lfl.loc[2016] / lfl.loc[2015]
print(f"Mann-Kendall over {mk['n']} months: tau = {mk['tau']:.3f}, z = {mk['z']:.2f}, p = {mk['p']:.1e}; Sen slope £{mk['sen_slope']:.2f} per month "
      f"(£{12 * mk['sen_slope']:.2f} per year). Jan-Sep AOV 2016/2015 = {ratio:.3f}")
yr.style.format({"orders": "{:,}", "aov": "£{:,.2f}", "yoy": "{:+.1%}"}, na_rep="—")

# %%
fig, ax = plt.subplots(figsize=(10, 4))
ts = mon.index.to_timestamp()
ax.plot(ts, mon["aov"], color=C.OKABE_ITO[4], lw=1.2, label="Monthly AOV")
xi = np.arange(len(mon))
trend = np.median(mon["aov"].to_numpy() - mk["sen_slope"] * xi) + mk["sen_slope"] * xi
ax.plot(ts, trend, color=C.ALERT, lw=2.2, label=f"Sen trend (+£{12 * mk['sen_slope']:.0f} a year)")
for y, v in yr["aov"].items():
    ax.hlines(v, pd.Timestamp(f"{y}-01-01").to_datetime64() if y > 2009 else ts[0], pd.Timestamp(f"{y}-12-31") if y < 2016 else ts[-1],
              color=C.NEUTRAL, lw=1, ls="--")
viz.money(ax)
ax.set_ylabel("Average order value")
ax.set_title(f"Average order value is drifting upward (Mann-Kendall p = {mk['p']:.0e}); dashed = annual average")
ax.legend(loc="upper left")
viz.save(fig, "05_aov_trend")

# %% [markdown]
# ### 2 · Lookup models trained Jan-Sep 2015, scored Jan-Sep 2016 (patterns 8-9, 11-12)

# %%
trn = o[(o["OrderYear"] == C.AOV_TRAIN) & (o["IsJanSep"] == 1)].copy()
tst = o[(o["OrderYear"] == C.AOV_TEST) & (o["IsJanSep"] == 1)].copy()
keys = {"Overall": [], "State": ["State"], "ZipCode": ["ZipCode"], "Channel": ["CampaignChannel"], "Month": ["OrderMonth"],
        "PaymentType": ["PaymentType"], "Month x ZipCode": ["OrderMonth", "ZipCode"], "Channel x Payment x Gender": ["CampaignChannel", "PaymentType", "Gender"]}
kind = {"State": "geographic", "ZipCode": "geographic", "Month x ZipCode": "geographic", "Channel": "behavioural",
        "PaymentType": "behavioural", "Channel x Payment x Gender": "behavioural", "Month": "calendar"}
known = lambda d: d[(d["KnownCustomer"] == 1) & d["CampaignChannel"].notna()]
common = known(tst).copy()
trend_factor = trn["TotalPrice"].mean() / o[(o["OrderYear"] == 2014) & (o["IsJanSep"] == 1)]["TotalPrice"].mean()
rng = np.random.default_rng(C.SEED)
common["_tie"] = rng.random(len(common))
rows, deciles = [], {}
for name, ks in keys.items():
    if ks:
        train_set = known(trn) if name == "Channel x Payment x Gender" else trn
        lm = models.LookupModel(ks).fit(train_set.dropna(subset=ks) if name != "Channel x Payment x Gender" else train_set, "TotalPrice")
        lm.default_ = trn["TotalPrice"].mean()  # default = overall training average (pattern 8)
        pred = lm.predict(common)
    else:
        pred = np.full(len(common), trn["TotalPrice"].mean())
    act = common["TotalPrice"].to_numpy()
    rank = pd.DataFrame({"p": pred, "t": common["_tie"].to_numpy()}).rank(method="first", ascending=False)
    order = np.lexsort((common["_tie"].to_numpy(), -pred))
    dec = np.empty(len(pred), int)
    dec[order] = np.arange(len(pred)) * 10 // len(pred) + 1
    dt = pd.DataFrame({"decile": dec, "pred": pred, "act": act}).groupby("decile").agg(pred=("pred", "mean"), act=("act", "mean"), n=("act", "size"))
    deciles[name] = dt
    mono = sst.spearmanr(dt.index, dt["act"]).statistic if dt["pred"].nunique() > 1 else np.nan
    rho = sst.spearmanr(pred, act).statistic if np.ptp(pred) > 0 else np.nan
    rows.append({"key": name, "type": kind.get(name, "other"), "cells": (lm.n_cells() if ks else 1), "pred_mean": pred.mean(), "act_mean": act.mean(),
                 "bias": pred.mean() / act.mean() - 1, "bias_drift_adjusted": pred.mean() * trend_factor / act.mean() - 1,
                 "decile_monotonicity": -mono if not np.isnan(mono) else np.nan,
                 "top_bottom_ratio": dt["act"].iloc[0] / dt["act"].iloc[-1], "order_rho": rho})
score = pd.DataFrame(rows).set_index("key")
print(f"common score set: {len(common):,} Jan-Sep 2016 orders with a known customer and campaign; drift factor (2015/2014) = {trend_factor:.3f}")
score.style.format({"cells": "{:,}", "pred_mean": "£{:,.2f}", "act_mean": "£{:,.2f}", "bias": "{:+.1%}", "bias_drift_adjusted": "{:+.1%}",
                    "decile_monotonicity": "{:.3f}", "top_bottom_ratio": "{:.2f}", "order_rho": "{:.3f}"}, na_rep="—")

# %% [markdown]
# `decile_monotonicity` is the Spearman correlation between decile position (1 = highest predicted) and actual decile
# AOV, signed so that 1.0 means actual value falls perfectly from top to bottom decile.

# %%
rho_ci = {}
for name in ["State", "ZipCode", "Month x ZipCode", "Channel x Payment x Gender"]:
    ks = keys[name]
    train_set = known(trn) if name == "Channel x Payment x Gender" else trn
    p = models.LookupModel(ks).fit(train_set, "TotalPrice").predict(common)
    est, lo, hi, _ = S.bootstrap(lambda a, b: sst.spearmanr(a, b).statistic, p, common["TotalPrice"].to_numpy(), n_boot=300)
    rho_ci[name] = (est, lo, hi)
ci = pd.DataFrame(rho_ci, index=["order_rho", "low", "high"]).T
ci.style.format("{:.3f}")

# %%
fig, ax = plt.subplots(figsize=(9.5, 4.3))
best_geo = score.loc[["State", "ZipCode", "Month x ZipCode"], "top_bottom_ratio"].idxmax()
show = {"Channel x Payment x Gender": C.OKABE_ITO[0], best_geo: C.OKABE_ITO[1]}
x = np.arange(1, 11)
for name, col in show.items():
    ax.plot(x, deciles[name]["act"], marker="o", color=col, lw=2)
    ax.plot(x, deciles[name]["pred"], marker="", color=col, lw=1.2, ls=":")
ax.axhline(common["TotalPrice"].mean(), color=C.NEUTRAL, lw=1, ls="--")
ax.set_xticks(x, [f"D{i}" for i in x])
ax.set_xlim(0.6, 12.6)
viz.money(ax)
ax.set_xlabel("Decile of predicted order value (D1 = highest)")
ax.set_ylabel("Average order value, Jan-Sep 2016")
ax.set_title("Average value chart: solid = actual, dotted = predicted (dashed = overall actual)")
viz.direct_labels(ax, list(x), [deciles[n]["act"].to_numpy() for n in show], [f"{n} (actual)" for n in show], colors=list(show.values()))
viz.save(fig, "05_average_value_chart")

# %%
fig, ax = plt.subplots(figsize=(9.5, 4))
sc = score.drop("Overall").sort_values("top_bottom_ratio")
colors = [{"behavioural": C.OKABE_ITO[0], "geographic": C.OKABE_ITO[1]}.get(kind.get(k), C.GRID) for k in sc.index]
ax.barh(sc.index, sc["top_bottom_ratio"], color=colors)
for i, (v, m_) in enumerate(zip(sc["top_bottom_ratio"], sc["decile_monotonicity"])):
    ax.text(v + 0.05, i, f"{v:.2f}x   monotonicity {m_:.2f}", va="center", fontsize=8.5, color=C.NEUTRAL)
ax.set_xlim(0, sc["top_bottom_ratio"].max() * 1.6)
ax.grid(axis="y", visible=False)
ax.grid(axis="x", visible=True)
ax.set_xlabel("Actual AOV, top decile / bottom decile")
ax.set_title("Ranking power by lookup key (blue = behavioural, orange = geographic, grey = calendar)")
viz.save(fig, "05_lookup_ranking")

# %% [markdown]
# ### 3 · Save order-value results

# %%
dec_long = pd.concat([d.assign(key=k) for k, d in deciles.items()]).reset_index()
io.write_layer(dec_long, "order_value_deciles")
io.write_layer(score.reset_index(), "order_value_scorecard")
io.write_layer(mon.reset_index().assign(OrderMonth=lambda d: d["OrderDate"].dt.to_timestamp()).drop(columns="OrderDate"), "aov_monthly")

# %% [markdown]
# ## Conclusion — hypothesis register

# %%
c1, c2 = mk["p"] < 0.05, ratio >= 1.10
v5 = "Supported" if c1 and c2 else ("Partly supported" if c1 or c2 else "Rejected")
report.record("H5", "P3", "Average order value is non-stationary (trending upward).", "Mann-Kendall p < 0.05 and Jan-Sep 2016/2015 ratio ≥ 1.10",
              f"Mann-Kendall tau {mk['tau']:.3f}, p {mk['p']:.1e}, Sen slope +£{12 * mk['sen_slope']:.2f}/year; Jan-Sep AOV ratio {ratio:.3f}",
              v5, "05", effect=ratio - 1, caveat="2016 is January to 20 September; monthly AOV is noisy in 2009-2010 (low volumes).")
cand = score.loc[["State", "ZipCode", "Month x ZipCode", "Channel x Payment x Gender"]]
best_mono, best_ratio = cand["decile_monotonicity"].idxmax(), cand["top_bottom_ratio"].idxmax()
b = "Channel x Payment x Gender"
hits = (best_mono == b) + (best_ratio == b)
v6 = "Supported" if hits == 2 else ("Partly supported" if hits == 1 else "Rejected")
report.record("H6", "P3", "A behavioural lookup (Channel x Payment x Gender) ranks 2016 orders better than geographic lookups.",
              "Best decile monotonicity and best top/bottom decile ratio among State, Zip, Month x Zip and the behavioural key",
              f"monotonicity: behavioural {cand.loc[b, 'decile_monotonicity']:.3f}, best geographic {cand.drop(b)['decile_monotonicity'].max():.3f} ({cand.drop(b)['decile_monotonicity'].idxmax()}); "
              f"top/bottom: behavioural {cand.loc[b, 'top_bottom_ratio']:.2f}x, best geographic {cand.drop(b)['top_bottom_ratio'].max():.2f}x ({cand.drop(b)['top_bottom_ratio'].idxmax()})",
              v6, "05", effect=cand.loc[b, "top_bottom_ratio"] - cand.drop(b)["top_bottom_ratio"].max(),
              caveat="Evaluated on orders with a known customer and campaign (the behavioural model's score set).")
report.show_register(["H5", "H6"])

# %% [markdown]
# ## Recommendations
# * **Never deploy an order-value lookup without re-levelling it.** Every key under-predicts 2016 by roughly a fifth;
#   multiplying by the trailing year-on-year growth known at training time removes most of the bias.
# * **Use the model for ranking, not forecasting.** Prioritise premium offers on the top predicted deciles; judge
#   models on the average value chart, not on the overall mean.
# * **Prefer behavioural keys** (campaign channel, payment type, customer) over fine-grained geography: zip-level and
#   month × zip cells are sparse and add little ranking power.
#
# **Data caveats.** 2016 runs to 20 September (hence the Jan-Sep design). Every customer has one order, so the
# behavioural key describes the order context, not a repeat customer. The behavioural model scores only orders with
# a known customer (98% of the test window).
