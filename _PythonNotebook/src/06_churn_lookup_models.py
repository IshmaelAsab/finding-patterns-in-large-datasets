# %% [markdown]
# # 06 · Churn Lookup Models — who leaves in year one, and which attribute tells us?
#
# **Introduction.** About a quarter of new subscribers stop within their first year. A retention team can only act on
# a ranked list: who to call first. This notebook reproduces the chapter's first-year stop models (patterns 13-22):
# lookup tables built on 2004 starts, scored on 2005 starts, evaluated by calibration, cumulative gains, ROC and AUC,
# then extended to a three-attribute lookup with a minimum cell size.

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.metrics import roc_curve
from dmlib import config as C, io, stats as S, models, viz, report
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %%
report.hypotheses_table([
    ("H7", "MonthlyFee is the strongest single-variable predictor of first-year stops.", "Out-of-time AUC on 2005 starts for Channel, Market, RatePlan, MonthlyFee and start month; DeLong 95% CI and paired DeLong test against the runner-up.",
     "Supported if MonthlyFee has the highest AUC and its paired difference CI excludes 0; Partly supported if highest but the CI includes 0; otherwise Rejected."),
    ("H8", "A three-attribute lookup (Market × Channel × RatePlan) beats the best single attribute.", "Out-of-time AUC gain over the best single-attribute lookup; cells with < 500 training starts fall back to Market × Channel, then Market, then overall.",
     "Supported if the gain is ≥ 0.02; Partly supported if 0.01-0.02; Rejected if < 0.01."),
])

# %% [markdown]
# ## Review
# The chapter defines a first-year stop as tenure under 365 days with a stop recorded, builds the stop rate by one
# attribute on 2004 starts, applies it to 2005 starts (defaulting unseen values to the overall 2004 rate), and checks
# calibration overall and by channel (pattern 13). It compares attributes by distinct values and predicted vs actual
# rates (pattern 14), by cumulative gains (patterns 15-17) and ROC / AUC (patterns 18-19), extends to three attributes
# (pattern 20) and warns about sparse cells (patterns 21-22). With a million rows every difference is "significant",
# so this notebook judges models on AUC differences with confidence intervals and on capture at realistic contact depths.
#
# ## Methodology
# * Model set: 1,112,707 starts in 2004; score set: 1,292,819 starts in 2005 (out of time).
# * Scores: lookup stop rate of the subscriber's attribute value; ties are frequent and handled as ½ in AUC and pro rata
#   in gains, exactly as in the Power BI measures.
# * AUC: Mann-Whitney with DeLong standard errors; paired DeLong for differences; Holm across the 4 comparisons
#   against the leader. In-sample (2004 on 2004) AUC reported to show over-fitting.
# * Gains: share of 2005 stoppers captured when contacting the top 10/20/30% by score; lift = capture / contact share.

# %% [markdown]
# ## Analysis
# ### 1 · First-year stop rate and period stability (pattern 13)

# %%
subs = io.read_layer("subscribers_model")
train, test = subs[subs["StartYear"] == C.TRAIN_YEAR].copy(), subs[subs["StartYear"] == C.TEST_YEAR].copy()
y_tr, y = train["Is1YrStop"].to_numpy(), test["Is1YrStop"].to_numpy()
ref = io.dax_reference("q01_by_year").rename(columns={"Calendar[Year]": "Year"})
ref = ref[ref["Year"].isin(["2003", "2004", "2005", "2006"])][["Year", "Subscriber Starts", "First-Year Stops", "First-Year Stop Rate"]]
print(f"2004 rate {y_tr.mean():.2%} vs 2005 rate {y.mean():.2%}: difference {y.mean() - y_tr.mean():+.2%}. "
      f"Channel mix shift 2004→2005: Cramér's V = {S.cramers_v(subs['StartYear'], subs['Channel']):.3f}")
ref.assign(note=["stops observed only from 2004 (understated)", "model set", "score set", "incomplete first year (censored)"])

# %% [markdown]
# 2004 and 2005 have similar stop rates and an almost unchanged channel mix (Cramér's V close to 0), so 2004 is a
# reasonable model set for 2005. 2003 is understated because stops before 2004 are not in the data; 2006 is censored.
#
# ### 2 · Single-attribute lookups (pattern 14)

# %%
keys = {"Channel": ["Channel"], "Market": ["Market"], "RatePlan": ["RatePlan"], "MonthlyFee": ["MonthlyFee"], "Start Month": ["StartMonth"]}
scores, ins = {}, {}
rows = []
for k, cols in keys.items():
    lm = models.LookupModel(cols).fit(train, "Is1YrStop")
    scores[k] = lm.predict(test)
    ins[k] = S.auc(y_tr, lm.predict(train))
    rows.append({"model": k, "distinct values": train[cols[0]].nunique(), "predicted rate": scores[k].mean(), "actual rate": y.mean()})
calib = pd.DataFrame(rows).set_index("model")
calib["gap (points)"] = (calib["predicted rate"] - calib["actual rate"]) * 100
calib.style.format({"predicted rate": "{:.2%}", "actual rate": "{:.2%}", "gap (points)": "{:+.2f}"})

# %%
by_ch = test.assign(pred=scores["Channel"]).groupby("Channel").agg(starts=("Is1YrStop", "size"), predicted=("pred", "mean"), actual=("Is1YrStop", "mean"))
by_ch["gap (points)"] = (by_ch["predicted"] - by_ch["actual"]) * 100
print("Channel lookup calibration within each channel (pattern 13, block 5):")
by_ch.style.format({"starts": "{:,}", "predicted": "{:.2%}", "actual": "{:.2%}", "gap (points)": "{:+.2f}"})

# %% [markdown]
# ### 3 · Three-attribute lookup with a minimum cell size (patterns 20-22)

# %%
m3 = models.LookupModel(["Market", "Channel", "RatePlan"], min_cell=C.MIN_CELL, fallback=[["Market", "Channel"], ["Market"]]).fit(train, "Is1YrStop")
scores["Market x Channel x RatePlan"] = m3.predict(test)
ins["Market x Channel x RatePlan"] = S.auc(y_tr, m3.predict(train))
lvl = pd.Series(m3.level_).map({0: "3-attribute cell", 1: "Market x Channel", 2: "Market", 3: "overall"}).value_counts(normalize=True)
mfee = models.LookupModel(["Market", "Channel", "MonthlyFee"], min_cell=C.MIN_CELL, fallback=[["Market", "Channel"], ["Market"]]).fit(train, "Is1YrStop")
scores["Market x Channel x MonthlyFee"] = mfee.predict(test)
ins["Market x Channel x MonthlyFee"] = S.auc(y_tr, mfee.predict(train))
cells = train.groupby(["Market", "Channel", "MonthlyFee"]).size()
print(f"Market x Channel x RatePlan: {m3.n_cells()} usable cells; 2005 starts scored at each level: " + ", ".join(f"{k} {v:.1%}" for k, v in lvl.items()))
print(f"Market x Channel x MonthlyFee (pattern 21): {len(cells)} cells, {int((cells < C.MIN_CELL).sum())} below {C.MIN_CELL} starts "
      f"holding {cells[cells < C.MIN_CELL].sum() / cells.sum():.2%} of 2004 starts; largest cell {cells.max() / cells.sum():.1%}")

# %% [markdown]
# ### 4 · AUC leaderboard with DeLong intervals (patterns 18-19)

# %%
names = list(scores)
aucs, cov = S.delong(y, *[scores[n] for n in names])
se = np.sqrt(np.diag(cov))
board = pd.DataFrame({"model": names, "AUC (2005, out of time)": aucs, "low": aucs - 1.96 * se, "high": aucs + 1.96 * se,
                      "AUC (2004, in sample)": [ins[n] for n in names]}).sort_values("AUC (2005, out of time)", ascending=False).reset_index(drop=True)
board["capture@20%"] = [S.capture_curve(y, scores[n], [0.2])[0] for n in board["model"]]
board["lift@20%"] = board["capture@20%"] / 0.2
board.style.format({c: "{:.4f}" for c in ["AUC (2005, out of time)", "low", "high", "AUC (2004, in sample)"]} | {"capture@20%": "{:.1%}", "lift@20%": "{:.2f}x"})

# %%
singles = board[board["model"].isin(keys)].reset_index(drop=True)
leader = singles.loc[0, "model"]
comps = []
for other in singles["model"][1:]:
    d = S.auc_diff(y, scores[leader], scores[other])
    comps.append({"leader": leader, "vs": other, **d})
comps = pd.DataFrame(comps)
comps["p_holm"] = S.holm(comps["p"])
comps.style.format({"auc1": "{:.4f}", "auc2": "{:.4f}", "diff": "{:+.4f}", "low": "{:+.4f}", "high": "{:+.4f}", "z": "{:.1f}", "p": "{:.1e}", "p_holm": "{:.1e}"})

# %%
fig, ax = plt.subplots(figsize=(9, 4.2))
b = board.iloc[::-1]
cols = [C.OKABE_ITO[0] if m in keys else C.OKABE_ITO[2] for m in b["model"]]
ax.errorbar(b["AUC (2005, out of time)"], np.arange(len(b)), xerr=[b["AUC (2005, out of time)"] - b["low"], b["high"] - b["AUC (2005, out of time)"]],
            fmt="none", ecolor=C.NEUTRAL, capsize=3)
ax.scatter(b["AUC (2005, out of time)"], np.arange(len(b)), color=cols, s=50, zorder=3)
for i, (a, m_) in enumerate(zip(b["AUC (2005, out of time)"], b["model"])):
    ax.text(a + 0.004, i, f"{a:.3f}", va="center", fontsize=8.5, color=C.NEUTRAL)
ax.set_yticks(np.arange(len(b)), b["model"])
ax.axvline(0.5, color=C.ALERT, lw=1, ls="--")
ax.set_xlim(0.49, max(b["high"]) + 0.03)
ax.grid(axis="y", visible=False)
ax.grid(axis="x", visible=True)
ax.set_xlabel("AUC on 2005 starts (95% DeLong CIs are narrower than the markers; dashed red line = random, 0.5)")
ax.set_title("Out-of-time AUC: single attributes (blue) and three-attribute lookups (green)")
viz.save(fig, "06_auc_leaderboard")

# %% [markdown]
# ### 5 · Cumulative gains and ROC (patterns 15-18)

# %%
frac = np.linspace(0, 1, 101)
show = list(board["model"][:4])
fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
pal = viz.palette(len(show))
for n_, c in zip(show, pal):
    axes[0].plot(frac, S.capture_curve(y, scores[n_], frac), color=c, lw=2, label=n_)
    fpr, tpr, _ = roc_curve(y, scores[n_])
    axes[1].plot(fpr, tpr, color=c, lw=2, label=f"{n_} ({S.auc(y, scores[n_]):.3f})")
for ax in axes:
    ax.plot([0, 1], [0, 1], color=C.NEUTRAL, ls="--", lw=1, label="random")
    viz.pct(ax, "x")
    viz.pct(ax, "y")
    ax.grid(axis="x", visible=True)
axes[0].set_xlabel("Share of 2005 starts contacted (highest risk first)")
axes[0].set_ylabel("Share of first-year stoppers captured")
axes[0].set_title("Cumulative gains")
axes[1].set_xlabel("False-positive rate (non-stoppers contacted)")
axes[1].set_ylabel("True-positive rate")
axes[1].set_title("ROC")
axes[0].legend(loc="lower right", fontsize=8.5)
axes[1].legend(loc="lower right", fontsize=8.5)
viz.save(fig, "06_gains_roc")

# %%
lifts = pd.DataFrame({n_: {f"lift@{int(f * 100)}%": S.lift_at(y, scores[n_], f) for f in (0.1, 0.2, 0.3)} for n_ in board["model"]}).T
lifts.style.format("{:.2f}x")

# %% [markdown]
# ### 6 · Save 2005 scores for the following notebooks

# %%
sc = pd.DataFrame({"SubscriberId": test["SubscriberId"].to_numpy(), "Is1YrStop": y})
for n_, s_ in scores.items():
    sc[f"score_{n_}"] = s_.astype("float64")
io.write_layer(sc, "churn_scores_test")
io.write_layer(board, "churn_lookup_leaderboard")
gains = pd.concat([pd.DataFrame({"model": n_, "contact": frac, "capture": S.capture_curve(y, scores[n_], frac)}) for n_ in scores])
io.write_layer(gains, "churn_gains_curves")
print(f"saved scores for {len(sc):,} 2005 starts and {len(scores)} models")

# %% [markdown]
# ## Conclusion — hypothesis register

# %%
top = singles.loc[0]
mf = comps.set_index("vs")
if leader == "MonthlyFee":
    runner = comps.iloc[comps["auc2"].idxmax()]
    sep = runner["low"] > 0
    v7 = "Supported" if sep else "Partly supported"
    ev = f"MonthlyFee AUC {top['AUC (2005, out of time)']:.4f} (CI {top['low']:.4f}-{top['high']:.4f}); vs runner-up {runner['vs']} diff {runner['diff']:+.4f} (CI {runner['low']:+.4f} to {runner['high']:+.4f}, Holm p {comps.loc[comps['auc2'].idxmax(), 'p_holm']:.1e})"
else:
    v7 = "Rejected"
    ev = f"Leader is {leader} (AUC {top['AUC (2005, out of time)']:.4f}); MonthlyFee AUC {board.set_index('model').loc['MonthlyFee', 'AUC (2005, out of time)']:.4f}"
report.record("H7", "P4", "MonthlyFee is the strongest single-variable predictor of first-year stops.",
              "Highest out-of-time AUC and paired DeLong CI vs runner-up excluding 0", ev, v7, "06",
              effect=float(top["AUC (2005, out of time)"]), ci_low=float(top["low"]), ci_high=float(top["high"]),
              caveat="All single-attribute AUCs are modest (≤ 0.60): useful for ranking, weak for individual prediction.")
best_single = float(singles.loc[0, "AUC (2005, out of time)"])
a3 = float(board.set_index("model").loc["Market x Channel x RatePlan", "AUC (2005, out of time)"])
d8 = S.auc_diff(y, scores["Market x Channel x RatePlan"], scores[leader])
gain = a3 - best_single
v8 = "Supported" if gain >= 0.02 else ("Partly supported" if gain >= 0.01 else "Rejected")
report.record("H8", "P4", "A three-attribute lookup (Market x Channel x RatePlan) beats the best single attribute.",
              "AUC gain ≥ 0.02 (Supported), 0.01-0.02 (Partly), < 0.01 (Rejected)",
              f"3-attribute AUC {a3:.4f} vs best single ({leader}) {best_single:.4f}: gain {gain:+.4f} (CI {d8['low']:+.4f} to {d8['high']:+.4f}); "
              f"{m3.n_cells()} cells with ≥ {C.MIN_CELL} starts",
              v8, "06", effect=gain, ci_low=d8["low"], ci_high=d8["high"],
              caveat="Exploratory (not pre-registered): Market x Channel x MonthlyFee reaches AUC "
                     f"{board.set_index('model').loc['Market x Channel x MonthlyFee', 'AUC (2005, out of time)']:.4f} "
                     f"(gain {board.set_index('model').loc['Market x Channel x MonthlyFee', 'AUC (2005, out of time)'] - best_single:+.4f}); "
                     "in-sample AUCs show the multi-attribute lookups over-fit (0.67-0.71 in 2004).")
report.show_register(["H7", "H8"])

# %% [markdown]
# ## Recommendations
# * **Score new subscribers on their monthly fee band first**: it is the single most informative start-time attribute.
# * **Combine attributes, but protect sparse cells** with a minimum cell size and fallback, or move to Naive Bayes
#   (notebook 07) which combines evidence without needing every cell.
# * **Do not use start month alone**: it ranks barely better than random.
# * **Contact depth matters more than model polish**: capture at 20% contact is the operational number (notebook 09).
#
# **Data caveats.** 2005 starts made late in December have just under a year of observation before the data ends on
# 28 December 2006 (a negligible censoring). Stops are only observed from 2004, so earlier start years cannot be used.
# AUC differences of 0.001 are statistically significant with this many rows but commercially irrelevant.
