# %% [markdown]
# # 09 · Targeting Economics — whom do we contact, and what is it worth?
#
# **Introduction.** A risk score earns its keep only when it changes a budget decision. This notebook converts the
# churn scores into a retention programme: how many new subscribers to contact, which ones, and the value at stake,
# using the economics approved for the project (offer £20, 20% of contacted would-be stoppers saved, a saved
# subscriber worth 12 months of their fee). All money figures are realised on 2005 starts (out of time).

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.isotonic import IsotonicRegression
from dmlib import config as C, io, models, stats as S, viz, report
viz.setup()
pd.set_option("display.width", 160, "display.max_columns", 30)

# %%
report.hypotheses_table([
    ("H11", "Targeting the top-risk 20% of new subscribers captures at least 1.5 times their share of first-year stoppers and pays back.",
     "Lift at 20% contact for the deployed explainable score (Naive Bayes + MonthlyFee) on 2005 starts; realised net value at the approved economics with a bootstrap CI.",
     "Supported if lift ≥ 1.5 and net value > 0 (CI above 0); Partly supported if one holds; otherwise Rejected."),
])

# %% [markdown]
# ## Review
# The chapter evaluates churn scores with cumulative gains and lift (patterns 15-17, 27) and notes that ROC curves
# support "threshold selection for intervention programmes with limited budget" (pattern 18). The missing piece is
# money: whether a contact pays back depends on the offer cost, the save rate and the value of the subscriber, so the
# best depth is where the marginal contact stops paying, not where lift looks good.
#
# ## Methodology
# * Score: Naive Bayes + MonthlyFee (best explainable model, notebook 08); comparison with the MonthlyFee lookup
#   (what Power BI computes natively) and random contact.
# * Realised value of contacting subscriber *i*: `stop_i × save rate × 12 × fee_i − offer cost`.
# * Two contact orders: by **risk** (score) and by **expected value** (calibrated probability × 12 × fee). Calibration:
#   isotonic regression fitted on 2004 scores, applied to 2005.
# * Net value curve over contact depth 1-100%; optimum and break-even; 1,000-replicate bootstrap CI at 20% and at the
#   optimum; sensitivity over offer cost × save rate.

# %% [markdown]
# ## Analysis
# ### 1 · Scores and calibrated probabilities

# %%
subs = io.read_layer("subscribers_model")
train, test = subs[subs["StartYear"] == C.TRAIN_YEAR].copy(), subs[subs["StartYear"] == C.TEST_YEAR].copy()
y = test["Is1YrStop"].to_numpy()
fee = test["MonthlyFee"].fillna(train["MonthlyFee"].median()).to_numpy()
value = C.VALUE_MONTHS * fee
nbf = models.NaiveBayesOdds(["Channel", "Market", "RatePlan", "StartMonth", "MonthlyFee"], alpha=0.5).fit(train, "Is1YrStop")
s_tr, s_te = nbf.predict_proba(train), nbf.predict_proba(test)
iso = IsotonicRegression(out_of_bounds="clip").fit(s_tr, train["Is1YrStop"])
p_cal = iso.predict(s_te)
sc = io.read_layer("churn_scores_test")
assert np.allclose(sc["score_Naive Bayes + MonthlyFee"].to_numpy(), s_te)
fee_lookup = sc["score_MonthlyFee"].to_numpy()
t, ece_raw, _ = S.calibration(y, s_te)
t2, ece_cal, _ = S.calibration(y, p_cal)
print(f"2005 starts {len(y):,}; stop rate {y.mean():.2%}; mean value of a saved subscriber £{value.mean():,.0f} "
      f"(stoppers £{value[y == 1].mean():,.0f}); calibration ECE {ece_raw * 100:.1f} → {ece_cal * 100:.1f} points after isotonic")

# %% [markdown]
# ### 2 · Lift and capture by contact depth

# %%
depths = np.round(np.arange(0.05, 1.0001, 0.05), 2)
cap = pd.DataFrame({"contact": depths, "Naive Bayes + MonthlyFee": S.capture_curve(y, s_te, depths),
                    "MonthlyFee lookup": S.capture_curve(y, fee_lookup, depths), "random": depths})
cap["lift (NB)"] = cap["Naive Bayes + MonthlyFee"] / cap["contact"]
cap[cap["contact"].isin([0.1, 0.2, 0.3, 0.5])].style.format({c: "{:.1%}" for c in cap.columns if c not in ("lift (NB)",)} | {"lift (NB)": "{:.2f}x"})

# %% [markdown]
# ### 3 · Realised net value by contact depth

# %%
def net_curve(order_key, y_, value_, depths_, cost=C.OFFER_COST, save=C.SAVE_RATE):
    order = np.argsort(-order_key, kind="stable")
    gain = (y_[order] * save * value_[order]) - cost
    cum = np.concatenate([[0], np.cumsum(gain)])
    n = len(y_)
    return np.array([cum[int(round(d * n))] for d in depths_])


fine = np.round(np.arange(0.01, 1.0001, 0.01), 2)
rng = np.random.default_rng(C.SEED)
curves = {"by risk (NB + MonthlyFee)": net_curve(s_te, y, value, fine),
          "by expected value": net_curve(p_cal * value, y, value, fine),
          "MonthlyFee lookup": net_curve(fee_lookup + rng.random(len(y)) * 1e-12, y, value, fine),
          "random": net_curve(rng.random(len(y)), y, value, fine)}
best = {k: (fine[np.argmax(v)], v.max()) for k, v in curves.items()}
summary = pd.DataFrame({k: {"net value at 20%": v[np.where(fine == 0.2)[0][0]], "optimal depth": best[k][0], "net value at optimum": best[k][1]}
                        for k, v in curves.items()}).T
summary.style.format({"net value at 20%": "£{:,.0f}", "optimal depth": "{:.0%}", "net value at optimum": "£{:,.0f}"})

# %%
def boot_net(order_key, depth, n_boot=1000):
    """Bootstrap the realised net value at a depth: resample subscribers, keep the model's ordering."""
    rng_ = np.random.default_rng(C.SEED)
    order = np.argsort(-order_key, kind="stable")
    yo, vo = y[order], value[order]
    k = int(round(depth * len(y)))
    reps = np.empty(n_boot)
    for b in range(n_boot):
        w = rng_.poisson(1.0, len(y))  # Poisson bootstrap (equivalent weights, fast on 1.3M rows)
        reps[b] = (w[:k] * (yo[:k] * C.SAVE_RATE * vo[:k] - C.OFFER_COST)).sum()
    return np.percentile(reps, [2.5, 97.5])


ci20 = boot_net(s_te, 0.2)
d_opt = best["by expected value"][0]
ci_opt = boot_net(p_cal * value, d_opt)
print(f"net value at 20% (risk order): £{curves['by risk (NB + MonthlyFee)'][19]:,.0f} (95% CI £{ci20[0]:,.0f} to £{ci20[1]:,.0f})")
print(f"best plan: contact the top {d_opt:.0%} by expected value → £{best['by expected value'][1]:,.0f} (95% CI £{ci_opt[0]:,.0f} to £{ci_opt[1]:,.0f})")

# %%
fig, ax = plt.subplots(figsize=(10, 4.5))
cols = [C.OKABE_ITO[0], C.OKABE_ITO[2], C.OKABE_ITO[1], C.NEUTRAL]
for (k, v), c in zip(curves.items(), cols):
    ax.plot(fine, v / 1e6, color=c, lw=2, ls="--" if k == "random" else "-")
    ax.scatter([best[k][0]], [best[k][1] / 1e6], color=c, s=30, zorder=3)
ax.axhline(0, color=C.NEUTRAL, lw=0.8)
ax.axvline(0.2, color=C.GRID, lw=1)
viz.pct(ax, "x")
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"£{v:,.1f}M"))
ax.set_xlim(0, 1.32)
ax.set_xticks(np.arange(0, 1.01, 0.2))
ax.set_xlabel("Share of 2005 starts contacted")
ax.set_ylabel("Realised net value")
ax.set_title("Net value of a retention programme by contact depth (dots = optimum)")
viz.direct_labels(ax, list(fine), [v / 1e6 for v in curves.values()], list(curves), colors=cols, min_gap_frac=0.06)
viz.save(fig, "09_net_value_curve")

# %% [markdown]
# ### 4 · Break-even risk and sensitivity

# %%
be = C.OFFER_COST / (C.SAVE_RATE * value)
above = (p_cal > be).mean()
print(f"break-even stop risk at the median fee: {np.median(be):.1%}; {above:.1%} of 2005 starts have a calibrated risk above their own break-even")
grid = []
for cost in (10, 20, 30, 50):
    for save in (0.10, 0.20, 0.30):
        v_ = net_curve(p_cal * value, y, value, fine, cost=cost, save=save)
        grid.append({"offer cost": cost, "save rate": save, "optimal depth": fine[np.argmax(v_)], "net value": v_.max(), "net value at 20%": v_[19]})
grid = pd.DataFrame(grid)
heat = grid.pivot(index="offer cost", columns="save rate", values="net value") / 1e6
depth = grid.pivot(index="offer cost", columns="save rate", values="optimal depth")

# %%
fig, ax = plt.subplots(figsize=(7.5, 4.2))
im = ax.imshow(heat.values, cmap="Greens", aspect="auto")
ax.set_xticks(range(heat.shape[1]), [f"{s:.0%}" for s in heat.columns])
ax.set_yticks(range(heat.shape[0]), [f"£{c}" for c in heat.index])
for i in range(heat.shape[0]):
    for j in range(heat.shape[1]):
        v = heat.values[i, j]
        ax.text(j, i, f"£{v:,.1f}M\ncontact {depth.values[i, j]:.0%}", ha="center", va="center", fontsize=8.5,
                color="white" if v > heat.values.max() * 0.6 else "black")
ax.set_xlabel("Save rate (share of contacted would-be stoppers retained)")
ax.set_ylabel("Offer cost per contact")
ax.grid(False)
ax.set_title("Best achievable net value and contact depth")
fig.colorbar(im, ax=ax, shrink=0.8, format=plt.FuncFormatter(lambda v, _: f"£{v:,.0f}M"))
viz.save(fig, "09_sensitivity")

# %% [markdown]
# ### 5 · Segment target list for the retention team

# %%
test["p_cal"], test["value"], test["score"] = p_cal, value, s_te
test["exp_net"] = test["p_cal"] * C.SAVE_RATE * test["value"] - C.OFFER_COST
seg = test.groupby(["Market", "Channel", "RatePlan", "FeeBand"], observed=True).agg(
    starts=("SubscriberId", "size"), predicted_risk=("p_cal", "mean"), actual_rate=("Is1YrStop", "mean"),
    avg_fee=("MonthlyFee", "mean"), expected_net_per_contact=("exp_net", "mean"), realised_net=("Is1YrStop", lambda s: 0)).reset_index()
real = (test["Is1YrStop"] * C.SAVE_RATE * test["value"] - C.OFFER_COST).groupby([test["Market"], test["Channel"], test["RatePlan"], test["FeeBand"]], observed=True).sum()
seg["realised_net"] = seg.set_index(["Market", "Channel", "RatePlan", "FeeBand"]).index.map(real)
seg["contact"] = (seg["expected_net_per_contact"] > 0).astype(int)
seg = seg.sort_values("expected_net_per_contact", ascending=False).reset_index(drop=True)
seg["priority"] = np.arange(1, len(seg) + 1)
print(f"{len(seg)} segments; {seg['contact'].sum()} recommended for contact covering {seg.loc[seg['contact'] == 1, 'starts'].sum():,} starts "
      f"({seg.loc[seg['contact'] == 1, 'starts'].sum() / len(test):.0%}); realised net value of that plan £{seg.loc[seg['contact'] == 1, 'realised_net'].sum():,.0f}")
seg.head(12).style.format({"starts": "{:,}", "predicted_risk": "{:.1%}", "actual_rate": "{:.1%}", "avg_fee": "£{:,.0f}",
                           "expected_net_per_contact": "£{:,.2f}", "realised_net": "£{:,.0f}"})

# %%
top = seg.head(15).iloc[::-1]
fig, ax = plt.subplots(figsize=(9.5, 5.2))
lab = top["Market"] + " · " + top["Channel"] + " · " + top["RatePlan"] + " · " + top["FeeBand"]
ax.barh(lab, top["expected_net_per_contact"], color=C.POSITIVE)
for i, (v, n_, r_) in enumerate(zip(top["expected_net_per_contact"], top["starts"], top["actual_rate"])):
    ax.text(v + 0.5, i, f"£{v:,.0f}  ({n_:,} starts, actual stop rate {r_:.0%})", va="center", fontsize=8, color=C.NEUTRAL)
ax.set_xlim(0, top["expected_net_per_contact"].max() * 1.7)
ax.grid(axis="y", visible=False)
ax.grid(axis="x", visible=True)
ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"£{v:,.0f}"))
ax.set_xlabel("Expected net value per contact (calibrated risk × 20% × 12 months' fee − £20)")
ax.set_title("Top 15 segments to contact first")
viz.save(fig, "09_segment_targets")

# %% [markdown]
# ### 6 · Save targeting outputs

# %%
io.write_layer(seg, "retention_segments")
io.write_layer(pd.DataFrame({"contact": fine, **{k: v for k, v in curves.items()}}), "retention_net_value_curves")
io.write_layer(cap, "retention_capture_curves")
io.write_layer(grid, "retention_sensitivity")

# %% [markdown]
# ## Conclusion — hypothesis register

# %%
lift20 = float(cap.loc[cap["contact"] == 0.2, "lift (NB)"].iloc[0])
net20 = float(curves["by risk (NB + MonthlyFee)"][19])
c1, c2 = lift20 >= 1.5, ci20[0] > 0
v11 = "Supported" if c1 and c2 else ("Partly supported" if c1 or c2 else "Rejected")
report.record("H11", "P7", "Targeting the top-risk 20% captures ≥ 1.5x their share of first-year stoppers and pays back.",
              "Lift at 20% ≥ 1.5 and net value CI above 0",
              f"lift at 20% {lift20:.2f}x (capture {lift20 * 0.2:.1%}); net value at 20% £{net20:,.0f} (CI £{ci20[0]:,.0f} to £{ci20[1]:,.0f}); "
              f"best plan: top {d_opt:.0%} by expected value, £{best['by expected value'][1]:,.0f}",
              v11, "09", effect=lift20, caveat="Save rate and offer cost are assumptions (decision OQ-10); value uses 12 months of the subscriber's own fee.")
report.show_register(["H11"])

# %% [markdown]
# ## Recommendations
# * **Rank by expected value, not by risk alone.** A high-fee subscriber at moderate risk is worth more than a low-fee
#   subscriber at high risk; ordering by calibrated risk × value raises the net value of the same programme.
# * **Size the programme from the net value curve.** At the approved economics the optimum is about twice the 20%
#   rule of thumb (around 40% of new starts): break-even risk at the median fee is close to the base stop rate, and
#   almost half of new starts are above their own break-even. The score decides the order; the economics decide
#   the depth.
# * **Re-run the sensitivity before committing budget**: the optimum moves sharply with the save rate; test the save
#   rate with a randomised hold-out before scaling.
# * **Hand the segment list to operations**: segments are ranked by expected net value per contact with their size,
#   so the team can stop at any budget.
#
# **Data caveats.** Realised value assumes the save rate applies equally to every contacted would-be stopper and that
# contacting a non-stopper only costs the offer. The save rate has not been measured; it must be tested. Fees are
# monthly list prices; the few 2005 starts with a missing fee use the 2004 median fee.
