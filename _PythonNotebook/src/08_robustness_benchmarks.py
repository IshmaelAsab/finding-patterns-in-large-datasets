# %% [markdown]
# # 08 · Robustness & Benchmarks — can we trust the simple models?
#
# **Introduction.** Lookup tables and Naive Bayes are transparent and cheap. Before recommending them, three
# questions need answers: are the lookup cells big enough to be stable, are the scores calibrated and stable across
# segments, and how much ranking power would a machine-learning model add on the same data?

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder
from sklearn.tree import DecisionTreeClassifier
from dmlib import config as C, io, stats as S, viz, report
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %%
report.hypotheses_table([
    ("H10", "Simple explainable models are within practical distance of machine-learning benchmarks.",
     "Out-of-time AUC (2005 starts) of the best explainable model (lookups, Naive Bayes) vs gradient boosting trained on the same 2004 starts and attributes; paired DeLong CI.",
     "Supported if the AUC gap is ≤ 0.03; Partly supported if ≤ 0.05; otherwise Rejected."),
])

# %% [markdown]
# ## Review
# Patterns 21-22 show the lookup's weakness: as attributes are added, most cells become tiny while a few huge cells
# hold most subscribers. Lookups and Naive Bayes also use only the start-time attributes; a flexible learner on the
# same attributes shows how much signal the simple models leave on the table. Because only start-time attributes
# exist, the ceiling is expected to be low for every model.
#
# ## Methodology
# * Sparsity: cumulative share of cells and of 2004 starts by cell size for Market × Channel × MonthlyFee.
# * Benchmarks trained on 2004 starts with Market, Channel, RatePlan, MonthlyFee (numeric) and start month:
#   logistic regression (one-hot, monthly fee as a category), decision tree (depth 8, min leaf 500), gradient boosting
#   (histogram GBM, native categorical splits, early stopping on a 10% validation split). Fixed seed.
# * Evaluation on 2005 starts: AUC with DeLong CIs, capture at 20%, ECE; AUC by market for stability; in-sample vs
#   out-of-time AUC for over-fitting.

# %% [markdown]
# ## Analysis
# ### 1 · Lookup-cell sparsity (patterns 21-22)

# %%
subs = io.read_layer("subscribers_model")
train, test = subs[subs["StartYear"] == C.TRAIN_YEAR].copy(), subs[subs["StartYear"] == C.TEST_YEAR].copy()
y_tr, y = train["Is1YrStop"].to_numpy(), test["Is1YrStop"].to_numpy()
cells = train.groupby(["Market", "Channel", "MonthlyFee"]).size().sort_values()
cdf = pd.DataFrame({"size": cells.values})
cdf["cum_cells"] = np.arange(1, len(cdf) + 1) / len(cdf)
cdf["cum_starts"] = cdf["size"].cumsum() / cdf["size"].sum()
small = cells < C.MIN_CELL
print(f"{len(cells)} cells; {small.sum()} ({small.mean():.0%}) below {C.MIN_CELL} starts holding {cells[small].sum() / cells.sum():.2%} of starts; "
      f"the 10 largest cells hold {cells.tail(10).sum() / cells.sum():.0%}")
cells.sort_values(ascending=False).head(10).rename("starts").reset_index().assign(share=lambda d: d["starts"] / cells.sum()).style.format({"starts": "{:,}", "share": "{:.1%}"})

# %%
fig, ax = plt.subplots(figsize=(8.5, 4.2))
ax.step(cdf["size"], cdf["cum_cells"], where="post", color=C.OKABE_ITO[0], lw=2)
ax.step(cdf["size"], cdf["cum_starts"], where="post", color=C.OKABE_ITO[1], lw=2)
ax.axvline(C.MIN_CELL, color=C.ALERT, lw=1, ls="--")
ax.text(C.MIN_CELL * 0.9, 0.9, f"minimum cell = {C.MIN_CELL}", color=C.ALERT, fontsize=8.5, ha="right")
ax.set_xscale("log")
ax.set_xlim(0.8, cdf["size"].max() * 8)
viz.pct(ax)
ax.grid(axis="x", visible=True)
ax.set_xlabel("Cell size (2004 starts, log scale)")
ax.set_ylabel("Cumulative share")
ax.set_title("Market x Channel x MonthlyFee: most cells are tiny, most starts sit in a few cells")
viz.direct_labels(ax, list(cdf["size"]), [cdf["cum_cells"].to_numpy(), cdf["cum_starts"].to_numpy()], ["share of cells", "share of starts"],
                  colors=[C.OKABE_ITO[0], C.OKABE_ITO[1]], dx_frac=0.02)
viz.save(fig, "08_cell_sparsity")

# %% [markdown]
# ### 2 · Machine-learning benchmarks on the same attributes

# %%
cat = ["Market", "Channel", "RatePlan", "StartMonth"]
X_tr, X_te = train[cat + ["MonthlyFee"]].copy(), test[cat + ["MonthlyFee"]].copy()
for d in (X_tr, X_te):
    d["MonthlyFee"] = d["MonthlyFee"].fillna(-1)
    d["FeeCat"] = d["MonthlyFee"].astype(str)
logit = make_pipeline(ColumnTransformer([("oh", OneHotEncoder(handle_unknown="ignore", min_frequency=50), cat + ["FeeCat"])]),
                      LogisticRegression(max_iter=300, C=1.0))
tree = make_pipeline(ColumnTransformer([("ord", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), cat)], remainder="passthrough"),
                     DecisionTreeClassifier(max_depth=8, min_samples_leaf=500, random_state=C.SEED))
gbm = make_pipeline(ColumnTransformer([("ord", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), cat)], remainder="passthrough"),
                    HistGradientBoostingClassifier(categorical_features=[0, 1, 2, 3], max_iter=400, learning_rate=0.1,
                                                   early_stopping=True, validation_fraction=0.1, random_state=C.SEED))
bench = {}
for name, mdl, cols in [("Logistic regression", logit, cat + ["FeeCat"]), ("Decision tree", tree, cat + ["MonthlyFee"]),
                        ("Gradient boosting", gbm, cat + ["MonthlyFee"])]:
    mdl.fit(X_tr[cols], y_tr)
    bench[name] = (mdl.predict_proba(X_te[cols])[:, 1], S.auc(y_tr, mdl.predict_proba(X_tr[cols])[:, 1]))
print("trained:", ", ".join(bench), f"| gradient boosting iterations used: {gbm[-1].n_iter_}")

# %% [markdown]
# ### 3 · All-model leaderboard (2005 starts, out of time)

# %%
sc = io.read_layer("churn_scores_test")
explainable = {c.replace("score_", ""): sc[c].to_numpy() for c in sc.columns if c.startswith("score_") and "recalibrated" not in c}
allm = {**explainable, **{k: v[0] for k, v in bench.items()}}
names = list(allm)
aucs, cov = S.delong(y, *[allm[n] for n in names])
se = np.sqrt(np.diag(cov))
lb = pd.DataFrame({"model": names, "family": ["machine learning" if n in bench else ("Naive Bayes" if "Naive" in n else "lookup") for n in names],
                   "AUC": aucs, "low": aucs - 1.96 * se, "high": aucs + 1.96 * se})
lb["capture@20%"] = [S.capture_curve(y, allm[n], [0.2])[0] for n in names]
lb["ECE (points)"] = [S.calibration(y, allm[n])[1] * 100 for n in names]
lb = lb.sort_values("AUC", ascending=False).reset_index(drop=True)
lb.style.format({"AUC": "{:.4f}", "low": "{:.4f}", "high": "{:.4f}", "capture@20%": "{:.1%}", "ECE (points)": "{:.2f}"})

# %%
fig, ax = plt.subplots(figsize=(9.5, 5))
b = lb.iloc[::-1].reset_index(drop=True)
fam_col = {"lookup": C.OKABE_ITO[0], "Naive Bayes": C.OKABE_ITO[2], "machine learning": C.OKABE_ITO[5]}
ax.scatter(b["AUC"], b.index, color=[fam_col[f] for f in b["family"]], s=55, zorder=3)
for i, a in enumerate(b["AUC"]):
    ax.text(a + 0.003, i, f"{a:.3f}", va="center", fontsize=8.5, color=C.NEUTRAL)
ax.set_yticks(b.index, b["model"])
ax.axvline(0.5, color=C.ALERT, lw=1, ls="--")
ax.set_xlim(0.49, b["AUC"].max() + 0.03)
ax.grid(axis="y", visible=False)
ax.grid(axis="x", visible=True)
ax.set_xlabel("AUC on 2005 starts (dashed red line = random)")
ax.set_title("Lookups (blue), Naive Bayes (green) and machine learning (vermilion)")
viz.save(fig, "08_model_leaderboard")

# %% [markdown]
# ### 4 · Stability by market and over-fitting

# %%
best_exp = lb[lb["family"] != "machine learning"].iloc[0]["model"]
rows = []
for m_, idx in test.groupby("Market").indices.items():
    for n_ in (best_exp, "Gradient boosting", "MonthlyFee"):
        rows.append({"market": m_, "model": n_, "AUC": S.auc(y[idx], allm[n_][idx]), "starts": len(idx)})
stab = pd.DataFrame(rows).pivot(index="market", columns="model", values="AUC")
ins = {n_: v[1] for n_, v in bench.items()}
print(f"in-sample (2004) vs out-of-time (2005) AUC for the benchmarks: " +
      "; ".join(f"{k} {ins[k]:.4f} -> {lb.set_index('model').loc[k, 'AUC']:.4f}" for k in bench))
stab.style.format("{:.4f}")

# %%
fig, ax = plt.subplots(figsize=(8, 3.8))
x = np.arange(len(stab))
for j, (n_, c, mk_) in enumerate(zip(stab.columns, [C.OKABE_ITO[5], C.OKABE_ITO[0], C.OKABE_ITO[2]], ["o", "s", "D"])):
    ax.scatter(x + (j - 1) * 0.12, stab[n_], color=c, marker=mk_, s=60, label=n_, zorder=3)
ax.set_xticks(x, stab.index)
ax.set_xlim(-0.5, len(x) - 0.5)
ax.set_ylim(0.495, stab.values.max() + 0.02)
ax.axhline(0.5, color=C.ALERT, lw=1, ls="--")
ax.set_ylabel("AUC within market, 2005")
ax.set_title("Ranking power holds within each market (dashed red line = random)")
ax.legend(loc="upper right", fontsize=8.5)
viz.save(fig, "08_auc_by_market")

# %% [markdown]
# ### 5 · Save benchmark scores and the leaderboard

# %%
for n_, v in bench.items():
    sc[f"score_{n_}"] = v[0]
io.write_layer(sc, "churn_scores_test")
io.write_layer(lb, "churn_model_leaderboard")
io.write_layer(cdf, "lookup_cell_sparsity")

# %% [markdown]
# ## Conclusion — hypothesis register

# %%
d10 = S.auc_diff(y, allm["Gradient boosting"], allm[best_exp])
gap = d10["diff"]
v10 = "Supported" if gap <= 0.03 else ("Partly supported" if gap <= 0.05 else "Rejected")
report.record("H10", "P6", "Simple explainable models are within practical distance of machine-learning benchmarks.",
              "AUC(gradient boosting) − AUC(best explainable) ≤ 0.03",
              f"gradient boosting {d10['auc1']:.4f} vs best explainable ({best_exp}) {d10['auc2']:.4f}: gap {gap:+.4f} (CI {d10['low']:+.4f} to {d10['high']:+.4f})",
              v10, "08", effect=gap, ci_low=d10["low"], ci_high=d10["high"],
              caveat=f"Best machine-learning model overall is {lb[lb['family'] == 'machine learning'].iloc[0]['model']} "
                     f"(AUC {lb[lb['family'] == 'machine learning'].iloc[0]['AUC']:.4f}, "
                     f"{lb[lb['family'] == 'machine learning'].iloc[0]['AUC'] - d10['auc2']:+.4f} vs best explainable). "
                     "All models use start-time attributes only; usage or billing data could raise the ceiling and the gap.")
report.show_register(["H10"])

# %% [markdown]
# ## Recommendations
# * **Deploy the explainable score**: the machine-learning benchmark adds little ranking power on these attributes,
#   and the explainable model is auditable and maintainable in Power BI.
# * **Retire fine-grained lookups** in favour of Naive Bayes (or a lookup with a minimum cell size): most fine cells
#   hold too few starts to estimate a rate.
# * **Invest in data, not algorithms**: the low ceiling (AUC ≈ 0.62) reflects that only start-time attributes exist;
#   early-life usage or billing signals are the next step for better retention targeting.
#
# **Data caveats.** Benchmarks were tuned lightly (fixed depth, early stopping) on purpose: the question is the gap
# on identical information, not the best possible model. Probabilities from all models drift between 2004 and 2005
# because the base rate fell (27.96% → 26.58%).
