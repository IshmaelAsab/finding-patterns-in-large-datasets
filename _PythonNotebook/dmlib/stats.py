"""Statistics used across notebooks: every function returns effect sizes with confidence intervals where relevant."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats as st

from .config import N_BOOT, SEED


# ------------------------------------------------------------------ bootstrap
def bootstrap(stat, *arrays, n_boot=N_BOOT, seed=SEED, alpha=0.05):
    """Percentile bootstrap CI of stat(*resampled arrays). Returns (estimate, low, high, replicates)."""
    rng = np.random.default_rng(seed)
    arrays = [np.asarray(a) for a in arrays]
    n = len(arrays[0])
    est = stat(*arrays)
    reps = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        reps[b] = stat(*[a[idx] for a in arrays])
    lo, hi = np.nanpercentile(reps, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(est), float(lo), float(hi), reps


def spearman_ci(x, y, **kw):
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = ~(np.isnan(x) | np.isnan(y))
    x, y = x[ok], y[ok]
    rho, p = st.spearmanr(x, y)
    est, lo, hi, _ = bootstrap(lambda a, b: st.spearmanr(a, b)[0], x, y, **kw)
    return {"rho": float(rho), "low": lo, "high": hi, "p": float(p), "n": int(len(x))}


# ------------------------------------------------------------------ AUC (Mann-Whitney / DeLong)
def _midrank(x):
    order = np.argsort(x, kind="mergesort")
    xs = x[order]
    n = len(x)
    ranks = np.empty(n)
    i = 0
    while i < n:
        j = i
        while j < n and xs[j] == xs[i]:
            j += 1
        ranks[i:j] = 0.5 * (i + j - 1) + 1
        i = j
    out = np.empty(n)
    out[order] = ranks
    return out


def _midrank_fast(x):
    """Midranks via pandas (average method) - O(n log n), handles millions of rows."""
    return pd.Series(x).rank(method="average").to_numpy()


def auc(y, s):
    """Mann-Whitney AUC with ties counted 1/2 (identical to the DAX measures)."""
    y = np.asarray(y).astype(bool)
    s = np.asarray(s, float)
    r = _midrank_fast(s)
    n1, n0 = y.sum(), (~y).sum()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def delong(y, *scores):
    """DeLong (1988) AUCs and covariance for one or more scores on the same cases (Sun & Xu fast algorithm)."""
    y = np.asarray(y).astype(bool)
    pos, neg = np.flatnonzero(y), np.flatnonzero(~y)
    m, n = len(pos), len(neg)
    aucs, v10s, v01s = [], [], []
    for s in scores:
        s = np.asarray(s, float)
        tx, ty, tz = _midrank_fast(s[pos]), _midrank_fast(s[neg]), _midrank_fast(np.concatenate([s[pos], s[neg]]))
        a = (tz[:m].sum() - m * (m + 1) / 2) / (m * n)
        aucs.append(a)
        v01s.append((tz[:m] - tx) / n)          # structural components for positives
        v10s.append(1.0 - (tz[m:] - ty) / m)    # for negatives
    v01, v10 = np.vstack(v01s), np.vstack(v10s)
    cov = np.atleast_2d(np.cov(v01)) / m + np.atleast_2d(np.cov(v10)) / n
    return np.array(aucs), cov


def auc_ci(y, s, alpha=0.05):
    a, cov = delong(y, s)
    se = math.sqrt(cov[0, 0])
    zq = st.norm.ppf(1 - alpha / 2)
    return {"auc": float(a[0]), "low": float(a[0] - zq * se), "high": float(a[0] + zq * se), "se": se}


def auc_diff(y, s1, s2, alpha=0.05):
    a, cov = delong(y, s1, s2)
    d = a[0] - a[1]
    se = math.sqrt(max(cov[0, 0] + cov[1, 1] - 2 * cov[0, 1], 1e-300))
    z = d / se
    zq = st.norm.ppf(1 - alpha / 2)
    return {"auc1": float(a[0]), "auc2": float(a[1]), "diff": float(d), "low": float(d - zq * se), "high": float(d + zq * se),
            "z": float(z), "p": float(2 * st.norm.sf(abs(z)))}


# ------------------------------------------------------------------ ranking: gains / lift / capture
def capture_curve(y, s, fractions):
    """Expected share of positives captured when contacting the top `f` of cases by score.
    Cases tied on score are taken pro rata (same rule as the DAX 'Reached' measures)."""
    y = np.asarray(y, float)
    s = np.asarray(s, float)
    df = pd.DataFrame({"s": s, "y": y}).groupby("s", sort=False).agg(t=("y", "size"), p=("y", "sum")).sort_index(ascending=False)
    t, p = df["t"].to_numpy(float), df["p"].to_numpy(float)
    ct = np.concatenate([[0], np.cumsum(t)])
    cp = np.concatenate([[0], np.cumsum(p)])
    N, P = ct[-1], cp[-1]
    out = []
    for f in fractions:
        budget = f * N
        i = np.searchsorted(ct, budget, side="right") - 1
        i = min(i, len(t) - 1)
        reached = cp[i] + (p[i] * (budget - ct[i]) / t[i] if i < len(t) and budget > ct[i] else 0.0)
        out.append(min(reached, P) / P)
    return np.array(out)


def lift_at(y, s, f):
    return float(capture_curve(y, s, [f])[0] / f)


# ------------------------------------------------------------------ calibration
def calibration(y, p, bins=10):
    """Decile calibration table, Brier score and expected calibration error."""
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    q = pd.qcut(pd.Series(p).rank(method="first"), bins, labels=False)
    t = pd.DataFrame({"bin": q, "p": p, "y": y}).groupby("bin").agg(n=("y", "size"), pred=("p", "mean"), actual=("y", "mean"))
    ece = float((t["n"] * (t["pred"] - t["actual"]).abs()).sum() / t["n"].sum())
    brier = float(np.mean((p - y) ** 2))
    return t.reset_index(), ece, brier


# ------------------------------------------------------------------ classification agreement
def kappa(pred, act):
    pred, act = np.asarray(pred), np.asarray(act)
    labels = np.union1d(pred, act)
    po = np.mean(pred == act)
    pe = sum(np.mean(pred == g) * np.mean(act == g) for g in labels)
    return float((po - pe) / (1 - pe))


def balanced_accuracy(pred, act):
    pred, act = np.asarray(pred), np.asarray(act)
    return float(np.mean([np.mean(pred[act == g] == g) for g in np.unique(act)]))


def cramers_v(a, b):
    t = pd.crosstab(a, b)
    chi2 = st.chi2_contingency(t, correction=False)[0]
    n = t.values.sum()
    k = min(t.shape) - 1
    return float(math.sqrt(chi2 / (n * k))) if k > 0 else float("nan")


# ------------------------------------------------------------------ trend
def mann_kendall(x):
    """Mann-Kendall trend test (no ties correction needed for continuous AOV) with Sen's slope."""
    x = np.asarray(x, float)
    n = len(x)
    s = sum(np.sign(x[j] - x[i]) for i in range(n - 1) for j in range(i + 1, n))
    var = n * (n - 1) * (2 * n + 5) / 18
    z = (s - np.sign(s)) / math.sqrt(var) if s != 0 else 0.0
    slopes = [(x[j] - x[i]) / (j - i) for i in range(n - 1) for j in range(i + 1, n)]
    tau = s / (n * (n - 1) / 2)
    return {"S": float(s), "tau": float(tau), "z": float(z), "p": float(2 * st.norm.sf(abs(z))), "sen_slope": float(np.median(slopes)), "n": n}


# ------------------------------------------------------------------ multiple testing
def holm(pvals):
    p = np.asarray(pvals, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    m = len(p)
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj
