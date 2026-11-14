# %% [markdown]
# # 07 · Naive Bayes — combining evidence without a cell for every combination
#
# **Introduction.** Lookup tables need a cell for every combination of attributes, and cells thin out fast. Naive
# Bayes combines one small table per attribute instead: each attribute value shifts the overall odds of stopping by a
# likelihood ratio. This notebook reproduces patterns 23-27, stress-tests the independence assumption and asks whether
# the cheaper model ranks as well as the multi-attribute lookup.

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.linear_model import LogisticRegression
from dmlib import config as C, io, stats as S, models, viz, report
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %%
report.hypotheses_table([
    ("H9", "Naive Bayes over four attributes (Channel, Market, RatePlan, start month) ranks as well as the three-attribute lookup with far fewer parameters, despite violated independence.",
     "Out-of-time AUC difference NB − lookup (Market × Channel × RatePlan) with a paired DeLong CI; independence stress test on Market × Channel cells; calibration (ECE) reported.",
     "Supported if the lower CI bound of the difference is above −0.01 (non-inferior); Partly supported if the point estimate is above −0.01 but the CI crosses it; otherwise Rejected."),
])

# %% [markdown]
# ## Review
# Pattern 23 computes stop probability, odds and counts by market; pattern 24 shows that overall odds × the market's
# likelihood ratio reproduces the market odds exactly (one attribute). Pattern 25 multiplies the likelihood ratios of
# two attributes, assuming they are independent given the outcome, and compares predicted with actual cell rates.
# Pattern 26 scores 2005 starts with several attributes; the chapter says missing evidence should count as a factor of
# 1, while the source SQL defaults it to 0 (which would zero the score). Pattern 27 builds gains charts from the scores.
#
# ## Methodology
# * Fit on 2004 starts, score 2005 starts. Likelihood ratio of a value = its odds / overall odds; unseen values = 1.
# * Independence: weighted mean absolute difference between Naive Bayes and actual 2004 rates across Market × Channel.
# * Ranking: AUC with DeLong; non-inferiority margin 0.01 against the H8 lookup.
# * Calibration: decile reliability, Brier score, expected calibration error (ECE); Platt recalibration fitted on 2004
#   log-odds and applied to 2005.

# %% [markdown]
# ## Analysis
# ### 1 · Odds and likelihood ratios (patterns 23-24)

# %%
subs = io.read_layer("subscribers_model")
train, test = subs[subs["StartYear"] == C.TRAIN_YEAR].copy(), subs[subs["StartYear"] == C.TEST_YEAR].copy()
y = test["Is1YrStop"].to_numpy()
attrs = ["Channel", "Market", "RatePlan", "StartMonth"]
nb = models.NaiveBayesOdds(attrs).fit(train, "Is1YrStop")
mk = train.groupby("Market")["Is1YrStop"].agg(stops="sum", starts="size")
mk["rate"] = mk["stops"] / mk["starts"]
mk["odds"] = mk["rate"] / (1 - mk["rate"])
mk["likelihood ratio"] = mk["odds"] / nb.overall_odds_
mk["odds x LR check"] = nb.overall_odds_ * mk["likelihood ratio"] - mk["odds"]
print(f"overall 2004 odds {nb.overall_odds_:.4f} (rate {train['Is1YrStop'].mean():.2%}); odds x LR reproduces market odds exactly: "
      f"max error {mk['odds x LR check'].abs().max():.1e}")
mk.drop(columns="odds x LR check").style.format({"stops": "{:,}", "starts": "{:,}", "rate": "{:.2%}", "odds": "{:.4f}", "likelihood ratio": "{:.3f}"})

# %%
lr = nb.lr_table()
lr["value"] = lr["value"].astype(str)
lr.loc[lr["attribute"] == "StartMonth", "value"] = lr.loc[lr["attribute"] == "StartMonth", "value"].map(lambda m: pd.Timestamp(2004, int(m), 1).strftime("%b"))
fig, axes = plt.subplots(1, 4, figsize=(13, 3.9), sharey=True, gridspec_kw={"width_ratios": [4, 3.6, 3, 12]})
for ax, a, c in zip(axes, attrs, C.OKABE_ITO):
    d = lr[lr["attribute"] == a]
    ax.bar(d["value"], d["likelihood_ratio"], color=[C.ALERT if v > 1 else C.POSITIVE for v in d["likelihood_ratio"]])
    ax.axhline(1, color=C.NEUTRAL, lw=1)
    ax.set_title("Start month" if a == "StartMonth" else a, fontsize=10)
    ax.tick_params(axis="x", labelsize=8)
axes[0].set_ylabel("Likelihood ratio (odds / overall odds)")
fig.suptitle("How each attribute value shifts first-year stop odds (red = raises risk, teal = lowers)", x=0.01, ha="left", fontweight="bold")
viz.save(fig, "07_likelihood_ratios")

# %% [markdown]
# ### 2 · Independence stress test: Market × Channel (pattern 25)

# %%
nb2 = models.NaiveBayesOdds(["Market", "Channel"]).fit(train, "Is1YrStop")
cell = train.groupby(["Market", "Channel"])["Is1YrStop"].agg(starts="size", actual="mean").reset_index()
cell["naive_bayes"] = nb2.predict_proba(cell)
cell["residual (points)"] = (cell["actual"] - cell["naive_bayes"]) * 100
wmae = np.average(np.abs(cell["actual"] - cell["naive_bayes"]), weights=cell["starts"])
print(f"starts-weighted mean absolute gap between Naive Bayes and actual cell rates: {wmae * 100:.2f} points")
cell.style.format({"starts": "{:,}", "actual": "{:.2%}", "naive_bayes": "{:.2%}", "residual (points)": "{:+.1f}"})

# %%
fig, ax = plt.subplots(figsize=(7.5, 5.8))
mcol = {"Gotham": C.OKABE_ITO[0], "Metropolis": C.OKABE_ITO[1], "Smallville": C.OKABE_ITO[2]}
for m_, g in cell.groupby("Market"):
    ax.scatter(g["naive_bayes"], g["actual"], s=30 + g["starts"] / 900, color=mcol[m_], alpha=0.8, edgecolor="white")
offsets = {"Chain": (8, -10), "Dealer": (8, 6), "Mail": (8, 6), "Store": (8, -10)}
for _, r in cell.iterrows():
    ax.annotate(r["Channel"], (r["naive_bayes"], r["actual"]), xytext=offsets[r["Channel"]], textcoords="offset points", fontsize=8, color=C.NEUTRAL)
lim = [0, 0.65]
ax.plot(lim, lim, color=C.NEUTRAL, ls="--", lw=1)
ax.set_xlim(lim)
ax.set_ylim(lim)
viz.pct(ax, "x")
viz.pct(ax, "y")
ax.grid(axis="x", visible=True)
ax.set_xlabel("Naive Bayes predicted stop rate (Market x Channel)")
ax.set_ylabel("Actual 2004 stop rate")
ax.set_title("Independence holds except Gotham Chain and Smallville Chain")
from matplotlib.lines import Line2D
ax.legend(handles=[Line2D([], [], marker="o", ls="", color=c, ms=8, label=m_) for m_, c in mcol.items()],
          title="Market (bubble area = starts)", loc="upper left")
viz.save(fig, "07_independence_test")

# %% [markdown]
# ### 3 · Scoring 2005 with four attributes; missing evidence = 1 (patterns 26-27)

# %%
unseen = {a: int((~test[a].isin(train[a].unique())).sum()) for a in attrs + ["MonthlyFee"]}
print("2005 starts with an attribute value not seen in 2004:", unseen)
p_nb = nb.predict_proba(test)
nb5 = models.NaiveBayesOdds(attrs + ["MonthlyFee"], alpha=0.5).fit(train, "Is1YrStop")  # Jeffreys: some fees have 1-2 starts
p_nb5 = nb5.predict_proba(test)
sc = io.read_layer("churn_scores_test")
assert (sc["SubscriberId"].to_numpy() == test["SubscriberId"].to_numpy()).all()
lookup3 = sc["score_Market x Channel x RatePlan"].to_numpy()
d9 = S.auc_diff(y, p_nb, lookup3)
d_fee = S.auc_diff(y, p_nb5, sc["score_MonthlyFee"].to_numpy())
params = {"Naive Bayes (4 attributes)": sum(train[a].nunique() for a in attrs) + 1,
          "Lookup Market x Channel x RatePlan": int(train.groupby(["Market", "Channel", "RatePlan"]).ngroups)}
print(f"AUC: Naive Bayes (4) {d9['auc1']:.4f} vs lookup (3) {d9['auc2']:.4f}: difference {d9['diff']:+.4f} (CI {d9['low']:+.4f} to {d9['high']:+.4f})")
print(f"Parameters: {params}")
print(f"Exploratory: Naive Bayes + MonthlyFee AUC {d_fee['auc1']:.4f} vs MonthlyFee lookup {d_fee['auc2']:.4f} ({d_fee['diff']:+.4f})")

# %% [markdown]
# ### 4 · Calibration and recalibration

# %%
lo_tr = np.log(nb.predict_odds(train)).reshape(-1, 1)
platt = LogisticRegression(C=1e6, max_iter=1000).fit(lo_tr, train["Is1YrStop"])
p_cal = platt.predict_proba(np.log(nb.predict_odds(test)).reshape(-1, 1))[:, 1]
cal = {}
for name, p in {"Naive Bayes (raw)": p_nb, "Naive Bayes (Platt recalibrated)": p_cal, "Lookup Market x Channel x RatePlan": lookup3}.items():
    t, ece, brier = S.calibration(y, p)
    cal[name] = (t, ece, brier)
pd.DataFrame({k: {"mean predicted": v[0]["pred"].mean(), "actual": y.mean(), "ECE (points)": v[1] * 100, "Brier": v[2]} for k, v in cal.items()}).T.style.format(
    {"mean predicted": "{:.2%}", "actual": "{:.2%}", "ECE (points)": "{:.2f}", "Brier": "{:.4f}"})

# %%
fig, ax = plt.subplots(figsize=(7.5, 5.2))
cc = [C.OKABE_ITO[0], C.OKABE_ITO[1], C.OKABE_ITO[2]]
series = []
for (name, (t, ece, _)), c in zip(cal.items(), cc):
    ax.plot(t["pred"], t["actual"], marker="o", color=c, lw=2, label=f"{name} (ECE {ece * 100:.1f} pts)")
ax.plot([0, 0.6], [0, 0.6], color=C.NEUTRAL, ls="--", lw=1, label="perfect calibration")
viz.pct(ax, "x")
viz.pct(ax, "y")
ax.grid(axis="x", visible=True)
ax.set_xlabel("Mean predicted stop rate (decile of score)")
ax.set_ylabel("Actual 2005 stop rate")
ax.set_title("Reliability by score decile, 2005 starts")
ax.legend(loc="upper left", fontsize=8.5)
viz.save(fig, "07_calibration")

# %% [markdown]
# ### 5 · Save Naive Bayes scores

# %%
sc["score_Naive Bayes (4 attributes)"] = p_nb
sc["score_Naive Bayes (4) recalibrated"] = p_cal
sc["score_Naive Bayes + MonthlyFee"] = p_nb5
io.write_layer(sc, "churn_scores_test")
io.write_layer(lr, "naive_bayes_likelihood_ratios")
io.write_layer(cell, "naive_bayes_market_channel")

# %% [markdown]
# ## Conclusion — hypothesis register

# %%
v9 = "Supported" if d9["low"] > -0.01 else ("Partly supported" if d9["diff"] > -0.01 else "Rejected")
report.record("H9", "P5", "Naive Bayes over four attributes ranks as well as the three-attribute lookup with far fewer parameters.",
              "Lower CI bound of AUC(NB) − AUC(lookup) above −0.01",
              f"AUC NB {d9['auc1']:.4f} vs lookup {d9['auc2']:.4f}: {d9['diff']:+.4f} (CI {d9['low']:+.4f} to {d9['high']:+.4f}); "
              f"parameters {params['Naive Bayes (4 attributes)']} vs {params['Lookup Market x Channel x RatePlan']}; independence gap {wmae * 100:.2f} pts; "
              f"ECE raw {cal['Naive Bayes (raw)'][1] * 100:.1f} pts, recalibrated {cal['Naive Bayes (Platt recalibrated)'][1] * 100:.1f} pts",
              v9, "07", effect=d9["diff"], ci_low=d9["low"], ci_high=d9["high"],
              caveat="Exploratory: adding MonthlyFee to Naive Bayes changes AUC by "
                     f"{d_fee['diff']:+.4f} vs the MonthlyFee lookup ({d_fee['auc1']:.4f}).")
report.show_register(["H9"])

# %% [markdown]
# ## Recommendations
# * **Naive Bayes is the practical way to combine attributes**: one small table per attribute, every subscriber scored,
#   no sparse cells, and evidence that is easy to explain ("Chain channel multiplies the odds by …").
# * **Include MonthlyFee** in the production score: it is the strongest single attribute (notebook 06).
# * **Recalibrate before using probabilities in money calculations**: raw Naive Bayes probabilities are distorted by
#   correlated attributes; the ranking is fine, the levels are not.
# * **Watch the dependent cells** (Gotham Chain, Smallville Chain), where Naive Bayes over- or under-states risk.
#
# **Data caveats.** Every 2005 attribute value was seen in 2004, so the missing-evidence rule does not change any 2005
# score here; it matters for new channels or plans. Independence is tested on Market × Channel only.
