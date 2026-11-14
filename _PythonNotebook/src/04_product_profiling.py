# %% [markdown]
# # 04 · Product Profiling — what should we promote where?
#
# **Introduction.** A profiling lookup model assigns each zip code the product group it buys most. If that preference
# is stable, it can localise promotions: show each market the group it is most likely to want. This notebook builds
# the lookup on orders before 2016 (patterns 5-7), scores the 2016 orders and asks whether it beats simply promoting
# the most common group everywhere.

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from dmlib import config as C, io, stats as S, viz, report
from dmlib.prep import GROUPS
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %%
report.hypotheses_table([
    ("H3", "The pre-2016 dominant product group of a zip predicts its 2016 dominant group better than always predicting the commonest group.",
     "Out-of-time accuracy vs the majority baseline and Cohen's κ over zips with both periods; 1,000 bootstrap replicates.",
     "Supported if accuracy exceeds the baseline by ≥ 5 points and κ ≥ 0.10; Partly supported if one holds; otherwise Rejected."),
    ("H4", "Collapsing to BOOK vs not-BOOK gives a more useful classifier than seven classes.",
     "Balanced accuracy (mean recall per actual class) of the binary vs the multi-class lookup; bootstrap CI of the difference.",
     "Supported if binary balanced accuracy is higher by ≥ 5 points; Partly supported if higher by less; otherwise Rejected."),
])

# %% [markdown]
# ## Review
# The chapter counts order lines by zip and product group (excluding FREEBIE), keeps the top group per zip with
# `ROW_NUMBER()` (ties to the alphabetically first group), builds that lookup on orders before 2016 and compares it
# with the 2016 winner in a classification matrix. It then simplifies the seven-class problem to BOOK vs not-BOOK,
# where the binary lookup counts BOOK lines against all other lines combined. A matrix alone hides whether the model
# beats the trivial rule of always predicting the commonest class; κ and the majority baseline answer that.
#
# ## Methodology
# * Unit: zip codes with profiled lines in both periods (the same 4,727 zips as Power BI).
# * Accuracy, majority baseline, κ, per-class precision and recall, balanced accuracy; 1,000 zip-level bootstrap
#   replicates for every interval.
# * Volume analysis: accuracy by the number of pre-2016 profiled lines in the zip, to find where the lookup is usable.

# %% [markdown]
# ## Analysis
# ### 1 · Product mix (pattern 5)

# %%
lines = io.read_layer("order_lines")
pl = lines[lines["IsProfiled"] == 1]
mix = pl.groupby("GroupName").agg(lines=("OrderLineId", "size"), revenue=("TotalPrice", "sum"))
mix["line_share"], mix["revenue_share"] = mix["lines"] / mix["lines"].sum(), mix["revenue"] / mix["revenue"].sum()
mix = mix.sort_values("line_share", ascending=False)
mix.style.format({"lines": "{:,}", "revenue": "£{:,.0f}", "line_share": "{:.1%}", "revenue_share": "{:.1%}"})

# %%
fig, ax = plt.subplots(figsize=(9, 3.8))
x = np.arange(len(mix))
ax.bar(x - 0.2, mix["line_share"], 0.4, color=C.OKABE_ITO[0], label="Share of order lines")
ax.bar(x + 0.2, mix["revenue_share"], 0.4, color=C.OKABE_ITO[1], label="Share of revenue")
ax.set_xticks(x, [g.title() for g in mix.index])
viz.pct(ax)
ax.legend(loc="upper right")
ax.set_title("BOOK dominates order lines; ARTWORK dominates revenue")
viz.save(fig, "04_group_mix")

# %% [markdown]
# ### 2 · Lookup built before 2016, scored on 2016 (pattern 6)

# %%
def dominant(df, binary=False):
    d = df.assign(g=np.where(df["GroupName"] == "BOOK", "BOOK", "Not-BOOK") if binary else df["GroupName"])
    c = d.groupby(["ZipCode", "g"]).size().reset_index(name="n").sort_values(["ZipCode", "n", "g"], ascending=[True, False, True])
    return c.drop_duplicates("ZipCode").set_index("ZipCode")["g"]


pre, post = pl[pl["OrderYear"] < 2016], pl[pl["OrderYear"] >= 2016]
z = pd.concat([dominant(pre).rename("pred"), dominant(post).rename("act"), dominant(pre, True).rename("pred_bin"),
               dominant(post, True).rename("act_bin"), pre.groupby("ZipCode").size().rename("pre_lines"),
               post.groupby("ZipCode").size().rename("post_lines")], axis=1).dropna(subset=["pred", "act"])
z["pre_lines"] = z["pre_lines"].astype(int)
n = len(z)
acc = (z["pred"] == z["act"]).mean()
base_class = z["act"].value_counts().idxmax()
base = (z["act"] == base_class).mean()
kap = S.kappa(z["pred"], z["act"])
pred_a, act_a = z["pred"].to_numpy(), z["act"].to_numpy()
_, d_lo, d_hi, _ = S.bootstrap(lambda p, a: np.mean(p == a) - np.max(pd.Series(a).value_counts(normalize=True)), pred_a, act_a)
_, k_lo, k_hi, _ = S.bootstrap(S.kappa, pred_a, act_a)
print(f"{n:,} zips scored | accuracy {acc:.1%} | majority baseline ({base_class}) {base:.1%} | "
      f"difference {acc - base:+.1%} (CI {d_lo:+.1%} to {d_hi:+.1%}) | kappa {kap:.3f} (CI {k_lo:.3f}-{k_hi:.3f})")

# %%
cm = pd.crosstab(z["pred"], z["act"]).reindex(index=GROUPS, columns=GROUPS, fill_value=0)
row_pct = cm.div(cm.sum(axis=1).replace(0, np.nan), axis=0)
fig, ax = plt.subplots(figsize=(8.5, 5.6))
im = ax.imshow(row_pct.values, cmap="Blues", vmin=0, vmax=0.6)
ax.set_xticks(range(7), [g.title() for g in GROUPS])
ax.set_yticks(range(7), [f"{g.title()} (n={cm.loc[g].sum():,})" for g in GROUPS])
for i in range(7):
    for j in range(7):
        v = row_pct.values[i, j]
        if not np.isnan(v) and cm.values[i, j] > 0:
            ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=8.5, color="white" if v > 0.35 else "black")
ax.set_xlabel("Actual 2016 dominant group")
ax.set_ylabel("Predicted (pre-2016 lookup)")
ax.grid(False)
ax.set_title("Classification matrix, row % (diagonal = precision)")
fig.colorbar(im, ax=ax, shrink=0.75, format=plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
fig.tight_layout()
viz.save(fig, "04_confusion_matrix")

# %%
pc = pd.DataFrame({"zips_actual": cm.sum(axis=0), "zips_predicted": cm.sum(axis=1),
                   "precision": np.diag(cm) / cm.sum(axis=1).replace(0, np.nan), "recall": np.diag(cm) / cm.sum(axis=0).replace(0, np.nan)})
pc.style.format({"precision": "{:.1%}", "recall": "{:.1%}", "zips_actual": "{:,}", "zips_predicted": "{:,}"}, na_rep="—")

# %% [markdown]
# ### 3 · H4 — binary BOOK vs not-BOOK (pattern 7)

# %%
bal_multi = S.balanced_accuracy(z["pred"], z["act"])
bal_bin = S.balanced_accuracy(z["pred_bin"], z["act_bin"])
acc_bin = (z["pred_bin"] == z["act_bin"]).mean()
d4, d4_lo, d4_hi, _ = S.bootstrap(lambda pm, am, pb, ab: S.balanced_accuracy(pb, ab) - S.balanced_accuracy(pm, am),
                                  pred_a, act_a, z["pred_bin"].to_numpy(), z["act_bin"].to_numpy())
kap_bin = S.kappa(z["pred_bin"], z["act_bin"])
print(f"balanced accuracy: multi-class {bal_multi:.1%} (7 classes, chance 14.3%), binary {bal_bin:.1%} (chance 50%); "
      f"difference {d4:+.1%} (CI {d4_lo:+.1%} to {d4_hi:+.1%}); binary accuracy {acc_bin:.1%}, binary kappa {kap_bin:.3f}")
print(f"lift over chance: multi-class {bal_multi / (1 / 7):.2f}x, binary {bal_bin / 0.5:.2f}x")

# %% [markdown]
# ### 4 · Where is the lookup reliable? Accuracy by zip order volume

# %%
bands = pd.cut(z["pre_lines"], [0, 1, 3, 10, 30, np.inf], labels=["1", "2-3", "4-10", "11-30", "31+"])
rows = []
for b, g in z.groupby(bands, observed=True):
    p, a = g["pred"].to_numpy(), g["act"].to_numpy()
    est, lo, hi, _ = S.bootstrap(lambda p_, a_: np.mean(p_ == a_), p, a, n_boot=500)
    rows.append({"pre-2016 lines": str(b), "zips": len(g), "accuracy": est, "low": lo, "high": hi,
                 "baseline": (g["act"] == base_class).mean(), "kappa": S.kappa(p, a) if len(set(a)) > 1 else np.nan})
vol = pd.DataFrame(rows)
vol.style.format({"zips": "{:,}", "accuracy": "{:.1%}", "low": "{:.1%}", "high": "{:.1%}", "baseline": "{:.1%}", "kappa": "{:.3f}"})

# %%
fig, ax = plt.subplots(figsize=(8.5, 4))
xx = np.arange(len(vol))
ax.bar(xx, vol["accuracy"], 0.55, color=C.OKABE_ITO[0], label="Lookup accuracy (95% CI)")
ax.errorbar(xx, vol["accuracy"], yerr=[vol["accuracy"] - vol["low"], vol["high"] - vol["accuracy"]], fmt="none", ecolor=C.NEUTRAL, capsize=4)
ax.plot(xx, vol["baseline"], color=C.ALERT, marker="_", ms=28, mew=2.5, lw=0, label=f"Always predict {base_class.title()}")
ax.set_xticks(xx, [f"{a}\n({b:,} zips)" for a, b in zip(vol["pre-2016 lines"], vol["zips"])])
ax.set_xlabel("Profiled order lines in the zip before 2016")
viz.pct(ax)
ax.set_ylim(0, 0.8)
ax.legend(loc="upper left")
ax.set_title("Lookup accuracy against the baseline, by the zip's order history")
fig.tight_layout()
viz.save(fig, "04_accuracy_by_volume")

# %% [markdown]
# ### 5 · Save zip-level profiling results

# %%
out = z.reset_index().rename(columns={"index": "ZipCode"})
out["Correct"] = (out["pred"] == out["act"]).astype(int)
out["CorrectBinary"] = (out["pred_bin"] == out["act_bin"]).astype(int)
out = out.rename(columns={"pred": "PredictedGroup", "act": "ActualGroup", "pred_bin": "PredictedBinary", "act_bin": "ActualBinary",
                          "pre_lines": "PreLines", "post_lines": "PostLines"})
out["VolumeBand"] = bands.astype(str).values
io.write_layer(out, "profiling_zip_results")
print(f"{len(out):,} zips saved")

# %% [markdown]
# ## Conclusion — hypothesis register

# %%
c1, c2 = (acc - base) >= 0.05, kap >= 0.10
v3 = "Supported" if c1 and c2 else ("Partly supported" if c1 or c2 else "Rejected")
report.record("H3", "P2", "The pre-2016 dominant group of a zip predicts its 2016 dominant group better than the majority baseline.",
              "Accuracy ≥ baseline + 5 points and κ ≥ 0.10",
              f"accuracy {acc:.1%} vs baseline {base:.1%} ({acc - base:+.1%}, CI {d_lo:+.1%} to {d_hi:+.1%}); κ {kap:.3f} (CI {k_lo:.3f}-{k_hi:.3f}); {n:,} zips",
              v3, "04", effect=acc - base, ci_low=d_lo, ci_high=d_hi,
              caveat="Most zips have very few lines, so a single order decides their dominant group.")
v4 = "Supported" if d4 >= 0.05 else ("Partly supported" if d4 > 0 else "Rejected")
report.record("H4", "P2", "Collapsing to BOOK vs not-BOOK gives a more useful classifier than seven classes.",
              "Binary balanced accuracy higher by ≥ 5 points",
              f"balanced accuracy binary {bal_bin:.1%} vs multi-class {bal_multi:.1%} ({d4:+.1%}, CI {d4_lo:+.1%} to {d4_hi:+.1%}); binary κ {kap_bin:.3f}",
              v4, "04", effect=d4, ci_low=d4_lo, ci_high=d4_hi,
              caveat="Rule met, but weak: balanced accuracy has different chance levels (50% vs 14.3%). Chance-adjusted, both "
                     f"are near zero (binary κ {kap_bin:.3f} vs multi-class κ {kap:.3f}; lift over chance 1.06x vs 1.27x).")
report.show_register(["H3", "H4"])

# %% [markdown]
# ## Recommendations
# * **Do not localise promotions with the zip-level lookup as it stands.** Out of time it does not beat promoting the
#   commonest group everywhere; κ is close to zero.
# * **History volume does not rescue it.** Accuracy rises with a zip's order history, but even zips with 31+ lines
#   only match the always-BOOK baseline. Use the national mix, or test a regional (state or segment) profile with
#   more data per cell, before any localisation.
# * **Promote by revenue mix, not line mix.** BOOK leads lines but ARTWORK leads revenue, so the commercial choice of
#   group depends on whether the goal is reach or value.
#
# **Data caveats.** The median zip has only one or two profiled lines in each period, so "dominant group" is often a
# single order. 2016 covers January to 20 September. FREEBIE and `#N/A` lines are excluded.
