# %% [markdown]
# # 03 · Market Look-Alike — which untapped markets resemble our best?
#
# **Introduction.** Household penetration varies widely across zip codes. If penetration follows measurable market
# characteristics, a market that looks like our best markets but under-performs them is a growth prospect. This
# notebook reproduces the chapter's look-alike models (patterns 1-4) on this data, validates them out of sample and
# turns them into a ranked prospect list.

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats as sst
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from dmlib import config as C, io, stats as S, models, viz, report
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %%
report.hypotheses_table([
    ("H1", "Zip household penetration rises with affluence and education.", "Spearman ρ of penetration with median household income and with college share (zips ≥ 1,000 households), 95% bootstrap CI, Holm-adjusted p.",
     "Supported if both ρ ≥ 0.30 and both CIs exclude 0; Partly supported if one does; otherwise Rejected."),
    ("H2", "Z-score nearest neighbours (k = 5) estimate penetration better than raw-distance neighbours and the global mean.", "Leave-one-out mean absolute error (MAE) of the three estimators; bootstrap CI of the MAE ratios.",
     "Supported if z-score k-NN MAE is ≥ 10% below both baselines; Partly supported if ≥ 10% below one; otherwise Rejected."),
])

# %% [markdown]
# ## Review
# The chapter ranks zips by **household penetration** (distinct ordering households ÷ census households, zips with
# at least 1,000 households), compares the best zip with all others by **Euclidean distance on median income and
# college share**, shows that raw distance is dominated by income because of its scale, fixes this with **z-scores**,
# and finally estimates a zip's penetration as the **average of its 5 nearest neighbours**. The same estimate,
# compared with the observed penetration, flags markets that under-perform their look-alikes.
#
# ## Methodology
# * Unit: the 10,170 look-alike zips (eligible, at least one ordering household); static all-time penetration.
# * H1: Spearman (robust to the heavy right skew of penetration); 1,000 bootstrap replicates; Holm across the two tests.
# * H2: leave-one-out k-NN (the zip itself is never its own neighbour); estimators compared on MAE; 1,000 bootstrap
#   replicates of the MAE ratio; k sensitivity 1-25.
# * Prospects: residual = observed − z-score k-NN estimate; standardised residual ≤ −1 flags an under-penetrated market;
#   **households at stake** = (estimate − observed) × census households.
# * Segmentation (T06): k-means on 8 standardised census attributes, k chosen by silhouette (3-8).

# %% [markdown]
# ## Analysis
# ### 1 · Penetration by zip (pattern 1)

# %%
z = io.read_layer("zip_profile")
la = z[z["Is Look-Alike Set"] == 1].dropna(subset=["MedianHHInc", "pctBachelorsormore"]).reset_index(drop=True)
print(f"{len(la):,} look-alike zips with income and education; median penetration {la['LA Penetration'].median():.3%}, "
      f"90th percentile {la['LA Penetration'].quantile(0.9):.3%}, max {la['LA Penetration'].max():.2%}")
top = la.nsmallest(10, "LA Rank")[["zcta5", "Stab", "ZIPName", "TotHHs", "LA Households", "LA Penetration", "MedianHHInc", "pctBachelorsormore"]]
top.style.format({"TotHHs": "{:,}", "LA Households": "{:,}", "LA Penetration": "{:.2%}", "MedianHHInc": "£{:,.0f}", "pctBachelorsormore": "{:.1%}"})

# %% [markdown]
# ### 2 · H1 — penetration against income and education (pattern 2 tiers)

# %%
r_inc = S.spearman_ci(la["MedianHHInc"], la["LA Penetration"])
r_col = S.spearman_ci(la["pctBachelorsormore"], la["LA Penetration"])
p_adj = S.holm([r_inc["p"], r_col["p"]])
h1 = pd.DataFrame([dict(attribute="Median household income", **r_inc, p_holm=p_adj[0]),
                   dict(attribute="College share", **r_col, p_holm=p_adj[1])])
h1.style.format({"rho": "{:.3f}", "low": "{:.3f}", "high": "{:.3f}", "p": "{:.1e}", "p_holm": "{:.1e}", "n": "{:,}"})

# %%
fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.3), sharey=True)
names = {1: "High tier", 2: "Middle tier", 3: "Low tier"}
cols = {1: C.OKABE_ITO[0], 2: C.OKABE_ITO[1], 3: C.OKABE_ITO[2]}
for ax, (x, lab, r) in zip(axes, [("MedianHHInc", "Median household income", r_inc), ("pctBachelorsormore", "Share with bachelor's degree or more", r_col)]):
    for t in (3, 2, 1):
        d = la[la["LA Tertile"] == t]
        ax.scatter(d[x], d["LA Penetration"], s=5, alpha=0.35, color=cols[t], label=names[t], linewidths=0)
    ax.set_yscale("log")
    ax.set_xlabel(lab)
    ax.set_title(f"ρ = {r['rho']:.2f} (95% CI {r['low']:.2f}-{r['high']:.2f})")
axes[0].set_ylabel("Household penetration (log scale)")
axes[0].yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.2%}" if v < 0.01 else f"{v:.0%}"))
viz.money(axes[0], "x", "K")
viz.pct(axes[1], "x")
axes[1].legend(title="Penetration tier", markerscale=3, loc="lower right")
fig.suptitle("Penetration rises with affluence and education across 10,170 zips", x=0.01, ha="left", fontweight="bold")
fig.tight_layout()
viz.save(fig, "03_penetration_vs_income_education")

# %% [markdown]
# ### 3 · Look-alikes for the best zip: raw vs z-score distance (patterns 3-4)

# %%
t = la.loc[la["LA Rank"].idxmin()]
raw = np.sqrt((la["MedianHHInc"] - t["MedianHHInc"]) ** 2 + (la["pctBachelorsormore"] - t["pctBachelorsormore"]) ** 2)
zd = np.sqrt((la["LA Income Z"] - t["LA Income Z"]) ** 2 + (la["LA College Z"] - t["LA College Z"]) ** 2)
cmp = pd.DataFrame({
    "raw_neighbour": la.loc[raw.drop(t.name).nsmallest(10).index, "zcta5"].values,
    "raw_college": la.loc[raw.drop(t.name).nsmallest(10).index, "pctBachelorsormore"].values,
    "z_neighbour": la.loc[zd.drop(t.name).nsmallest(10).index, "zcta5"].values,
    "z_college": la.loc[zd.drop(t.name).nsmallest(10).index, "pctBachelorsormore"].values,
    "z_penetration": la.loc[zd.drop(t.name).nsmallest(10).index, "LA Penetration"].values})
share_income = ((la["MedianHHInc"] - t["MedianHHInc"]) ** 2 / raw.replace(0, np.nan) ** 2).median()
print(f"Target {t['zcta5']} ({t['ZIPName']}): income £{t['MedianHHInc']:,.0f}, college {t['pctBachelorsormore']:.1%}, penetration {t['LA Penetration']:.2%}")
print(f"Income explains {share_income:.4%} of squared raw distance for the median zip: raw distance ignores education.")
cmp.style.format({"raw_college": "{:.1%}", "z_college": "{:.1%}", "z_penetration": "{:.2%}"})

# %% [markdown]
# ### 4 · H2 — leave-one-out k-NN validation

# %%
y = la["LA Penetration"].to_numpy()
Xz = la[["LA Income Z", "LA College Z"]].to_numpy()
Xr = la[["MedianHHInc", "pctBachelorsormore"]].to_numpy()
est_z = models.knn_estimate(Xz, y, k=5)
est_r = models.knn_estimate(Xr, y, k=5)
loo_mean = (y.sum() - y) / (len(y) - 1)
ae = pd.DataFrame({"z": np.abs(y - est_z), "raw": np.abs(y - est_r), "mean": np.abs(y - loo_mean)})
mae = ae.mean()
r_raw = S.bootstrap(lambda a, b: a.mean() / b.mean(), ae["z"].to_numpy(), ae["raw"].to_numpy())
r_mean = S.bootstrap(lambda a, b: a.mean() / b.mean(), ae["z"].to_numpy(), ae["mean"].to_numpy())
h2 = pd.DataFrame([("z-score k-NN (k=5)", mae["z"], np.nan, np.nan, np.nan),
                   ("raw-distance k-NN (k=5)", mae["raw"], r_raw[0], r_raw[1], r_raw[2]),
                   ("global mean", mae["mean"], r_mean[0], r_mean[1], r_mean[2])],
                  columns=["estimator", "MAE", "z MAE / this MAE", "CI low", "CI high"])
h2.style.format({"MAE": "{:.4%}", "z MAE / this MAE": "{:.3f}", "CI low": "{:.3f}", "CI high": "{:.3f}"}, na_rep="—")

# %%
ks = [1, 2, 3, 5, 8, 10, 15, 20, 25]
curve = {"z-score k-NN": [], "raw k-NN": []}
for k in ks:
    curve["z-score k-NN"].append(np.abs(y - models.knn_estimate(Xz, y, k=k)).mean())
    curve["raw k-NN"].append(np.abs(y - models.knn_estimate(Xr, y, k=k)).mean())
fig, ax = plt.subplots(figsize=(8.5, 4))
series = [curve["z-score k-NN"], curve["raw k-NN"], [mae["mean"]] * len(ks)]
labels = ["z-score k-NN", "raw-distance k-NN", "global mean"]
for s_, c, ls in zip(series, [C.OKABE_ITO[0], C.OKABE_ITO[1], C.NEUTRAL], ["-", "-", "--"]):
    ax.plot(ks, s_, color=c, lw=2, ls=ls, marker="o" if ls == "-" else None, ms=4)
ax.set_xlim(0, 31)
viz.pct(ax, "y", 2)
ax.set_xlabel("Neighbours (k)")
ax.set_ylabel("Leave-one-out MAE of penetration")
ax.set_title("Out-of-sample error by number of neighbours")
ax.axvline(5, color=C.GRID, lw=1)
viz.direct_labels(ax, ks, series, labels, colors=[C.OKABE_ITO[0], C.OKABE_ITO[1], C.NEUTRAL])
viz.save(fig, "03_knn_validation")

# %% [markdown]
# ### 5 · Under-penetrated look-alike markets (prospects)

# %%
la["Implied Penetration"] = est_z
la["Residual"] = y - est_z
la["Std Residual"] = (la["Residual"] - la["Residual"].mean()) / la["Residual"].std(ddof=1)
la["Households At Stake"] = np.clip(est_z - y, 0, None) * la["TotHHs"]
la["Prospect"] = (la["Std Residual"] <= -1).astype(int)
pros = la[la["Prospect"] == 1].sort_values("Households At Stake", ascending=False)
print(f"{len(pros):,} prospect zips ({len(pros) / len(la):.1%}); households at stake if they reached look-alike penetration: "
      f"{pros['Households At Stake'].sum():,.0f} (current ordering households in all look-alike zips: {la['LA Households'].sum():,.0f})")
pros.head(10)[["zcta5", "Stab", "ZIPName", "TotHHs", "LA Penetration", "Implied Penetration", "Households At Stake"]].style.format(
    {"TotHHs": "{:,}", "LA Penetration": "{:.2%}", "Implied Penetration": "{:.2%}", "Households At Stake": "{:,.0f}"})

# %%
top15 = pros.head(15).iloc[::-1]
fig, ax = plt.subplots(figsize=(8.5, 5))
lab = top15["zcta5"] + " " + top15["Stab"]
ax.barh(lab, top15["Households At Stake"], color=C.POSITIVE)
for i, (v, o_, e_) in enumerate(zip(top15["Households At Stake"], top15["LA Penetration"], top15["Implied Penetration"])):
    ax.text(v + 1, i, f"{v:,.0f}  ({o_:.2%} → {e_:.2%})", va="center", fontsize=8.5, color=C.NEUTRAL)
ax.set_xlim(0, top15["Households At Stake"].max() * 1.55)
ax.grid(axis="y", visible=False)
ax.grid(axis="x", visible=True)
ax.set_xlabel("Additional ordering households at look-alike penetration")
ax.set_title("Top 15 prospect zips: households at stake (observed → implied penetration)")
viz.save(fig, "03_prospects")

# %% [markdown]
# ### 6 · Market segments from the census profile (T06)

# %%
feat = ["MedianHHInc", "pctBachelorsormore", "MedianAge", "pctUnder18", "pctOver65", "pctOwnerOcc", "pctForeignBorn", "LogDensity"]
la["LogDensity"] = np.log1p(la["TotPop"] / la["LandSQMI"].replace(0, np.nan))
seg = la.dropna(subset=feat).copy()
X = StandardScaler().fit_transform(seg[feat])
rng = np.random.default_rng(C.SEED)
samp = rng.choice(len(X), min(5000, len(X)), replace=False)
sil = {}
for k in range(3, 9):
    km = KMeans(n_clusters=k, n_init=10, random_state=C.SEED).fit(X)
    sil[k] = silhouette_score(X[samp], km.labels_[samp])
k_best = max(sil, key=sil.get)
km = KMeans(n_clusters=k_best, n_init=10, random_state=C.SEED).fit(X)
seg["Cluster"] = km.labels_
order = seg.groupby("Cluster")["LA Penetration"].median().sort_values(ascending=False).index
remap = {c: i + 1 for i, c in enumerate(order)}
seg["Cluster"] = seg["Cluster"].map(remap)
kw = sst.kruskal(*[g["LA Penetration"] for _, g in seg.groupby("Cluster")])
eps2 = (kw.statistic - k_best + 1) / (len(seg) - k_best)
print(f"silhouette by k: { {k: round(v, 3) for k, v in sil.items()} } -> k = {k_best}")
print(f"Penetration differs across segments: Kruskal-Wallis H = {kw.statistic:,.0f}, p = {kw.pvalue:.1e}, epsilon² = {eps2:.3f}")
prof = seg.groupby("Cluster").agg(zips=("zcta5", "size"), median_penetration=("LA Penetration", "median"),
                                  prospects=("Prospect", "sum"), **{f: (f, "mean") for f in feat})
prof.style.format({"median_penetration": "{:.3%}", "MedianHHInc": "£{:,.0f}", "pctBachelorsormore": "{:.1%}", "MedianAge": "{:.1f}",
                   "pctUnder18": "{:.1%}", "pctOver65": "{:.1%}", "pctOwnerOcc": "{:.1%}", "pctForeignBorn": "{:.1%}", "LogDensity": "{:.2f}"})

# %%
zprof = pd.DataFrame(X, columns=feat).assign(Cluster=seg["Cluster"].to_numpy()).groupby("Cluster").mean()
fig, ax = plt.subplots(figsize=(10.5, 4.2))
im = ax.imshow(zprof.values, cmap="RdBu_r", vmin=-1.5, vmax=1.5, aspect="auto")
ax.set_xticks(range(len(feat)), ["Income", "College", "Age", "Under 18", "Over 65", "Owner-\noccupied", "Foreign-\nborn", "Density"])
ax.set_yticks(range(len(zprof)), [f"Segment {c}  ({prof.loc[c, 'median_penetration']:.2%})" for c in zprof.index])
for i in range(zprof.shape[0]):
    for j in range(zprof.shape[1]):
        v = zprof.values[i, j]
        ax.text(j, i, f"{v:+.1f}", ha="center", va="center", fontsize=8, color="white" if abs(v) > 1.0 else "black")
ax.grid(False)
ax.set_title("Census segments (mean z-score; label = median penetration)")
fig.colorbar(im, ax=ax, shrink=0.8, label="z-score")
fig.tight_layout()
viz.save(fig, "03_segments")

# %% [markdown]
# ### 7 · Save zip-level results

# %%
out = la[["zcta5", "Stab", "ZIPName", "TotHHs", "LA Households", "LA Penetration", "LA Rank", "LA Tertile", "MedianHHInc",
          "pctBachelorsormore", "LA Income Z", "LA College Z", "Implied Penetration", "Residual", "Std Residual", "Prospect",
          "Households At Stake"]].merge(seg[["zcta5", "Cluster"]], on="zcta5", how="left")
io.write_layer(out, "lookalike_zip_results")
print(f"{len(out):,} zips saved")

# %% [markdown]
# ## Conclusion — hypothesis register

# %%
both = all(r["rho"] >= 0.30 and r["low"] > 0 for r in (r_inc, r_col))
one = any(r["rho"] >= 0.30 and r["low"] > 0 for r in (r_inc, r_col))
v1 = "Supported" if both else ("Partly supported" if one else "Rejected")
report.record("H1", "P1", "Zip household penetration rises with affluence and education.",
              "Both Spearman ρ ≥ 0.30 with CIs excluding 0 (Holm-adjusted)",
              f"ρ income {r_inc['rho']:.3f} (CI {r_inc['low']:.3f}-{r_inc['high']:.3f}); ρ college {r_col['rho']:.3f} (CI {r_col['low']:.3f}-{r_col['high']:.3f}); n = {r_inc['n']:,}",
              v1, "03", effect=min(r_inc["rho"], r_col["rho"]), ci_low=min(r_inc["low"], r_col["low"]), ci_high=min(r_inc["high"], r_col["high"]),
              caveat="Correlation, not causation; penetration is all-time and households are counted once.")
imp_raw, imp_mean = 1 - mae["z"] / mae["raw"], 1 - mae["z"] / mae["mean"]
v2 = "Supported" if imp_raw >= 0.10 and imp_mean >= 0.10 else ("Partly supported" if max(imp_raw, imp_mean) >= 0.10 else "Rejected")
report.record("H2", "P1", "Z-score k-NN (k=5) estimates penetration better than raw-distance k-NN and the global mean.",
              "z-score MAE ≥ 10% below both baselines",
              f"MAE z {mae['z']:.4%}, raw {mae['raw']:.4%} ({imp_raw:+.1%} better), mean {mae['mean']:.4%} ({imp_mean:+.1%} better); ratio CIs {r_raw[1]:.3f}-{r_raw[2]:.3f}, {r_mean[1]:.3f}-{r_mean[2]:.3f}",
              v2, "03", effect=imp_mean, ci_low=1 - r_mean[2], ci_high=1 - r_mean[1],
              caveat="Two census attributes only; leave-one-out on all-time penetration.")
report.show_register(["H1", "H2"])

# %% [markdown]
# ## Recommendations
# * **Prioritise the prospect list** (standardised residual ≤ −1, ranked by households at stake) for acquisition
#   tests; each prospect looks like markets that already convert better.
# * **Use z-scored attributes** for any look-alike work: raw distance on income and education is effectively an
#   income-only match.
# * **Use the census segments** to plan creative and channel by market type rather than one zip at a time.
#
# **Data caveats.** Penetration is cumulative over 2009-2016 and a household is counted once; the census is a
# single snapshot. Two attributes (income, education) drive the look-alike model, as in the reference; the segment
# model uses eight. Zips with fewer than 1,000 households and orders outside the census are excluded.
