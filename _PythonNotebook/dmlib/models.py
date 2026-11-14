"""Data-mining models from the reference chapter, implemented once and reused by every notebook."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors


class LookupModel:
    """Lookup (profiling) model: the prediction for a case is the training mean of its key cell.

    keys      : list of columns forming the cell (e.g. ["Market", "Channel", "RatePlan"])
    min_cell  : cells with fewer training rows are not used (pattern 20 / OQ-08)
    fallback  : list of coarser key lists tried in order when a cell is missing or too small
    The overall training mean is the final default (patterns 8, 13).
    """

    def __init__(self, keys, min_cell=0, fallback=()):
        self.keys = list(keys)
        self.min_cell = min_cell
        self.fallback = [list(f) for f in fallback]

    def fit(self, df, target):
        self.default_ = float(df[target].mean())
        self.tables_ = []
        for ks in [self.keys] + self.fallback:
            g = df.groupby(ks, dropna=False)[target].agg(["mean", "size"])
            g = g[g["size"] >= self.min_cell]
            self.tables_.append((ks, g["mean"].rename(f"_p{len(self.tables_)}"), g["size"]))
        return self

    def predict(self, df):
        pred = pd.Series(np.nan, index=df.index)
        self.level_ = pd.Series(len(self.tables_), index=df.index)
        for lvl, (ks, means, _) in enumerate(self.tables_):
            need = pred.isna()
            if not need.any():
                break
            m = df.loc[need, ks].merge(means.reset_index(), on=ks, how="left")[means.name].to_numpy()
            idx = pred.index[need]
            pred.loc[idx] = m
            self.level_.loc[idx[~np.isnan(m)]] = lvl
        return pred.fillna(self.default_).to_numpy()

    def n_cells(self):
        return len(self.tables_[0][1])


class NaiveBayesOdds:
    """Naive Bayes in odds form (patterns 23-27): odds = overall odds x prod(likelihood ratio of each attribute value).

    The likelihood ratio of a value is its odds / overall odds. Unseen or missing values contribute a factor of 1
    (no evidence), as the chapter text intends (the source SQL's default of 0 would zero the score).
    """

    def __init__(self, attrs, alpha=0.0):
        """alpha = 0 reproduces the chapter (and the DAX measures); alpha = 0.5 applies Jeffreys smoothing,
        (stops + 0.5) / (n + 1), which keeps odds finite for tiny values with a 0% or 100% stop rate."""
        self.attrs = list(attrs)
        self.alpha = alpha

    def fit(self, df, target):
        p = df[target].mean()
        self.overall_odds_ = p / (1 - p)
        self.lr_ = {}
        for a in self.attrs:
            agg = df.groupby(a, dropna=True)[target].agg(["sum", "size"])
            g = (agg["sum"] + self.alpha) / (agg["size"] + 2 * self.alpha)
            odds = g / (1 - g)
            self.lr_[a] = (odds / self.overall_odds_).to_dict()
        return self

    def predict_odds(self, df):
        log_odds = np.full(len(df), np.log(self.overall_odds_))
        for a in self.attrs:
            lr = df[a].map(self.lr_[a]).astype(float).fillna(1.0).clip(lower=1e-12).to_numpy()
            log_odds += np.log(lr)
        return np.exp(log_odds)

    def predict_proba(self, df):
        o = self.predict_odds(df)
        return o / (1 + o)

    def lr_table(self):
        rows = [(a, k, v) for a, d in self.lr_.items() for k, v in d.items()]
        return pd.DataFrame(rows, columns=["attribute", "value", "likelihood_ratio"])


def knn_neighbours(X, k=5, exclude_self=True):
    """Indices and distances of the k nearest rows (Euclidean) for every row of X."""
    nn = NearestNeighbors(n_neighbors=k + (1 if exclude_self else 0)).fit(X)
    d, i = nn.kneighbors(X)
    if exclude_self:
        d, i = d[:, 1:], i[:, 1:]
    return i, d


def knn_estimate(X, y, k=5):
    """Leave-one-out k-NN estimate of y (mean of the k nearest other rows)."""
    i, _ = knn_neighbours(X, k=k, exclude_self=True)
    return np.asarray(y)[i].mean(axis=1)
