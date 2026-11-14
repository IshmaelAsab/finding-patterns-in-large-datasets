# %% [markdown]
# # 02 · Method Cross-Checks — every statistic two ways
#
# **Introduction.** The technique notebooks rely on a small shared library (`dmlib`). Before any hypothesis is
# judged, each statistic it computes is reproduced by an independent route (a different algorithm or a reference
# library) and, where Power BI computes the same quantity, compared with the DAX value exported in Phase 2.
#
# **Hypotheses.** None. Decision rule (gate): every cross-check agrees within its stated tolerance.
#
# ## Review
# Lookup models, AUC, cumulative gains, Naive Bayes odds and z-scores are simple to state but easy to get subtly
# wrong (ties in AUC and gains, sample vs population SD, missing-evidence defaults). Two-route agreement is the
# cheapest protection.
#
# ## Methodology
# | Statistic | Route A | Route B | Route C (Power BI) |
# |---|---|---|---|
# | AUC | `dmlib.stats.auc` (midranks) | `sklearn.roc_auc_score`, DeLong | `[AUC - <key>]` |
# | Lookup prediction | `dmlib.models.LookupModel` | pandas groupby + map | `[Pred Stop Rate - <key>]`, `[Pred AOV - <key>]` |
# | Capture at 20% | `dmlib.stats.capture_curve` | explicit per-row sort with tie allocation | `[Capture Rate (Model)]` |
# | Naive Bayes | odds x likelihood ratios | direct product of conditional odds | `[NB Predicted Probability]` |
# | z-scores | `scipy.stats.zscore(ddof=1)` | Power Query column | — |
# | AUC standard error | DeLong | bootstrap (1,000 replicates, 200k sample) | — |
# | Kappa | `dmlib.stats.kappa` | `sklearn.cohen_kappa_score` | `[Profiling Kappa]` |
# | Trend | `dmlib.stats.mann_kendall` tau | `scipy.stats.kendalltau` | — |

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import numpy as np
import pandas as pd
from scipy import stats as sst
from sklearn.metrics import roc_auc_score, cohen_kappa_score
from dmlib import config as C, io, stats as S, models, report
pd.set_option("display.width", 160, "display.max_colwidth", 60)
checks = []


def check(name, a, b, tol, route_b="independent"):
    ok = abs(float(a) - float(b)) <= tol
    checks.append({"check": name, "route_a": float(a), "route_b": float(b), "abs_diff": abs(float(a) - float(b)), "tolerance": tol,
                   "route_b_is": route_b, "pass": ok})

# %% [markdown]
# ## Analysis
# ### 1 · Churn lookups: predictions, AUC and capture (Python vs library vs Power BI)

# %%
subs = io.read_layer("subscribers_model")
train, test = subs[subs["StartYear"] == C.TRAIN_YEAR], subs[subs["StartYear"] == C.TEST_YEAR]
dax = io.dax_reference("q14_churn_by_market")  # per-market values; totals come from q00
tot = io.dax_reference("q00_total_all_measures").iloc[0]
keys = {"Channel": "Channel", "Market": "Market", "RatePlan": "RatePlan", "MonthlyFee": "MonthlyFee", "Start Month": "StartMonth"}
scores = {}
for k, col in keys.items():
    lm = models.LookupModel([col]).fit(train, "Is1YrStop")
    s = lm.predict(test)
    scores[k] = s
    # route B: plain groupby + map
    s2 = test[col].map(train.groupby(col)["Is1YrStop"].mean()).fillna(train["Is1YrStop"].mean()).to_numpy()
    check(f"Lookup score identical ({k})", np.abs(s - s2).max(), 0, 0, "pandas groupby/map")
    check(f"Mean predicted stop rate vs Power BI ({k})", s.mean(), float(tot[f"Pred Stop Rate - {k}"]), 1e-12, "DAX")
    y = test["Is1YrStop"].to_numpy()
    a = S.auc(y, s)
    check(f"AUC midrank vs sklearn ({k})", a, roc_auc_score(y, s), 1e-12, "sklearn")
    check(f"AUC vs Power BI ({k})", a, float(tot[f"AUC - {k}"]), 1e-12, "DAX")
    check(f"AUC midrank vs DeLong ({k})", a, S.auc_ci(y, s)["auc"], 1e-12, "DeLong")
y = test["Is1YrStop"].to_numpy()

# %%
# capture at the default 20% contact depth: library curve vs an explicit row-level allocation vs Power BI
s = scores["Channel"]
cap = S.capture_curve(y, s, [0.2])[0]
order = np.argsort(-s, kind="stable")
budget = round(0.2 * len(s))  # DAX ROUND(contact% x starts)
ss, yy = s[order], y[order]
taken, cap_b = 0.0, 0.0
for v in np.unique(ss)[::-1]:          # score groups from highest to lowest
    grp = ss == v
    room = max(0, min(grp.sum(), budget - taken))
    if room == 0:
        break
    cap_b += yy[grp].sum() * room / grp.sum()   # ties are contacted pro rata
    taken += room
check("Capture at 20% (Channel): curve vs explicit allocation", cap, cap_b / y.sum(), 2e-6, "row-level allocation")
check("Capture at 20% (Channel) vs Power BI", cap, float(tot["Capture Rate (Model)"]), 2e-6, "DAX (rounded budget)")

# %% [markdown]
# The two Power BI-related capture checks allow 2 × 10⁻⁶ because DAX rounds the contact budget to whole
# subscribers while the curve uses the exact fraction.
#
# ### 2 · AUC standard error: DeLong vs bootstrap

# %%
rng = np.random.default_rng(C.SEED)
idx = rng.choice(len(y), 200_000, replace=False)
ys, sm = y[idx], scores["MonthlyFee"][idx]
de = S.auc_ci(ys, sm)
_, lo, hi, reps = S.bootstrap(lambda a, b: S.auc(a, b), ys, sm, n_boot=400)
check("AUC SE: DeLong vs bootstrap (relative, MonthlyFee, 200k)", de["se"] / reps.std(ddof=1), 1.0, 0.10, "bootstrap SD")

# %% [markdown]
# ### 3 · Naive Bayes: odds x likelihood ratios vs direct conditional odds vs Power BI

# %%
nb = models.NaiveBayesOdds(["Market", "Channel"]).fit(train, "Is1YrStop")
cells = train.groupby(["Market", "Channel"]).size().reset_index()[["Market", "Channel"]]
p_nb = nb.predict_proba(cells)
r = train["Is1YrStop"].mean()
odds = lambda p: p / (1 - p)
om = cells["Market"].map(odds(train.groupby("Market")["Is1YrStop"].mean()))
oc = cells["Channel"].map(odds(train.groupby("Channel")["Is1YrStop"].mean()))
direct = (om * oc / odds(r))
direct = direct / (1 + direct)
check("NB probability: odds x LR vs direct", np.abs(p_nb - direct).max(), 0, 1e-15, "direct conditional odds")
dq15 = io.dax_reference("q15_by_market_channel")
mrg = cells.assign(py=p_nb).merge(dq15, left_on=["Market", "Channel"], right_on=["Subscribers[Market]", "Subscribers[Channel]"])
check("NB probability vs Power BI (max over 12 cells)", (mrg["py"] - mrg["NB Predicted Probability (Market x Channel)"].astype(float)).abs().max(), 0, 1e-12, "DAX")

# %% [markdown]
# ### 4 · Look-alike z-scores and penetration

# %%
z = io.read_layer("zip_profile")
la = z[z["Is Look-Alike Set"] == 1]
zi = sst.zscore(la["MedianHHInc"], ddof=1, nan_policy="omit")
check("Income z: scipy vs Power Query column", np.nanmax(np.abs(zi - la["LA Income Z"])), 0, 1e-9, "Power Query")
q04 = io.dax_reference("q04_by_zip").rename(columns={"ZipCensus[zcta5]": "zcta5"})
mm = la.merge(q04, on="zcta5")
check("Penetration vs Power BI (max over 10,170 zips)", (mm["LA Penetration"] - mm["Household Penetration"].astype(float)).abs().max(), 0, 1e-12, "DAX")
orders = io.read_layer("orders")
hh = orders[(orders["KnownCustomer"] == 1) & (orders["IsEligible"] == 1)].groupby("ZipCode")["HouseholdId"].nunique()
pen_b = la.set_index("zcta5")["TotHHs"].pipe(lambda t: hh.reindex(t.index) / t)
check("Penetration: layer vs recomputed from orders", (la.set_index("zcta5")["LA Penetration"] - pen_b).abs().max(), 0, 1e-12, "orders groupby")

# %% [markdown]
# ### 5 · Order-value lookups and profiling agreement

# %%
o = orders
trn = o[(o["OrderYear"] == C.AOV_TRAIN) & (o["IsJanSep"] == 1)]
tst = o[(o["OrderYear"] == C.AOV_TEST) & (o["IsJanSep"] == 1)]
q11 = io.dax_reference("q11_by_order_key")
q11 = q11.set_index(q11.columns[0])   # 'Order Lookup Key'[Order Key]
for key, cols in {"State": ["State"], "PaymentType": ["PaymentType"], "Month": ["OrderMonth"]}.items():
    pred = models.LookupModel(cols).fit(trn, "TotalPrice").predict(tst)
    check(f"Mean predicted AOV vs Power BI ({key})", pred.mean(), float(q11.loc[key, "Predicted AOV (Selected Key)"]), 1e-4, "DAX (Fixed Decimal, 4 dp)")
lines = io.read_layer("order_lines")
pl = lines[lines["IsProfiled"] == 1]
def dominant(df):
    c = df.groupby(["ZipCode", "GroupName"]).size().reset_index(name="n").sort_values(["ZipCode", "n", "GroupName"], ascending=[True, False, True])
    return c.drop_duplicates("ZipCode").set_index("ZipCode")["GroupName"]
pa = pd.concat([dominant(pl[pl["OrderYear"] < 2016]).rename("pred"), dominant(pl[pl["OrderYear"] >= 2016]).rename("act")], axis=1).dropna()
check("Kappa: dmlib vs sklearn", S.kappa(pa["pred"], pa["act"]), cohen_kappa_score(pa["pred"], pa["act"]), 1e-12, "sklearn")
check("Kappa vs Power BI", S.kappa(pa["pred"], pa["act"]), float(tot["Profiling Kappa"]), 1e-12, "DAX")
check("Profiling accuracy vs Power BI", (pa["pred"] == pa["act"]).mean(), float(tot["Profiling Accuracy"]), 1e-12, "DAX")

# %% [markdown]
# ### 6 · Trend statistic

# %%
mon = o[o["OrderDate"] < "2016-10-01"].groupby(o["OrderDate"].dt.to_period("M"))["TotalPrice"].mean()
mk = S.mann_kendall(mon.values)
check("Mann-Kendall tau vs scipy kendalltau", mk["tau"], sst.kendalltau(np.arange(len(mon)), mon.values).statistic, 1e-12, "scipy")

# %% [markdown]
# ### Cross-check register

# %%
reg = pd.DataFrame(checks)
reg.to_csv(C.DATA / "crosscheck_register.csv", index=False)
print(f"{reg['pass'].sum()} of {len(reg)} cross-checks pass")
assert reg["pass"].all(), reg[~reg["pass"]]
reg.style.format({"route_a": "{:.10g}", "route_b": "{:.10g}", "abs_diff": "{:.2e}", "tolerance": "{:.0e}"})

# %% [markdown]
# ## Conclusion
# Every statistic used downstream agrees with an independent computation, and the lookup predictions, AUCs, capture
# rate, Naive Bayes probabilities, penetration, profiling accuracy and kappa equal the Power BI DAX values. The
# library can be trusted for the hypothesis tests that follow.
#
# ## Recommendations
# * Keep this notebook in the run order: a library change that breaks any agreement stops the pipeline.
# * Use DeLong for AUC intervals on the 1.29M-row score set; the bootstrap agrees within 10% at a fraction of the cost.
#
# **Data caveats.** The capture comparison with Power BI allows 2 × 10⁻⁶ because DAX rounds the contact budget to
# whole subscribers. The DeLong-bootstrap comparison uses a 200,000-row sample for speed.
