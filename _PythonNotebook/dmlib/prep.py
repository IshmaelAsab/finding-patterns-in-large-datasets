"""Build the analysis layers from the offline extracts.

The Power Query rules live in one place, _DaxValidation/daxval/pipeline.py (validated in Phase 2 against the model),
so the notebooks start from exactly the tables Power BI uses. This module adds the analysis layers on top.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .config import ROOT, TEST_YEAR, TRAIN_YEAR

sys.path.insert(0, str(ROOT / "_DaxValidation"))
from daxval.pipeline import SCALE, build  # noqa: E402

GROUPS = ["APPAREL", "ARTWORK", "BOOK", "CALENDAR", "GAME", "OCCASION", "OTHER"]


def model_tables(use_cache=True) -> dict:
    return build(use_cache=use_cache)


def orders_layer(m: dict) -> pd.DataFrame:
    o = m["Orders"].copy()
    o["TotalPrice"] = o["TotalPrice"].astype("float64") / SCALE
    camp = m["Campaigns"][["CampaignId", "Channel"]].rename(columns={"Channel": "CampaignChannel"})
    cust = m["Customers"][["CustomerId", "HouseholdId", "Gender"]]
    o = o.merge(camp, on="CampaignId", how="left").merge(cust, on="CustomerId", how="left")
    z = m["ZipCensus"][["zcta5", "IsEligible", "Is Look-Alike Set"]].rename(columns={"zcta5": "ZipCode", "Is Look-Alike Set": "InLookAlikeSet"})
    o = o.merge(z, on="ZipCode", how="left")
    o["InCensus"] = o["IsEligible"].notna().astype(int)
    o["KnownCustomer"] = (o["CustomerId"] != 0).astype(int)
    return o


def lines_layer(m: dict, orders: pd.DataFrame) -> pd.DataFrame:
    ol = m["OrderLines"][["OrderLineId", "OrderId", "ProductId", "NumUnits", "TotalPrice"]].copy()
    ol["TotalPrice"] = ol["TotalPrice"].astype("float64") / SCALE
    p = m["Products"][["ProductId", "GroupName", "IsProfiled"]]
    ol = ol.merge(p, on="ProductId", how="left").merge(orders[["OrderId", "ZipCode", "OrderDate", "OrderYear"]], on="OrderId", how="left")
    return ol


def subscribers_layer(m: dict) -> pd.DataFrame:
    """2004 (train) and 2005 (test) starts with the start-time attributes used by the churn models."""
    s = m["Subscribers"]
    s = s.loc[s["StartYear"].isin([TRAIN_YEAR, TEST_YEAR])].copy()
    keep = ["SubscriberId", "StartDate", "StartYear", "StartMonth", "Market", "Channel", "RatePlan", "MonthlyFee", "FeeBand",
            "FeeBandSort", "Tenure", "StopType", "Is1YrStop", "ModelSet", "TenureValid"]
    s = s[keep].reset_index(drop=True)
    for c in ("StartYear", "StartMonth", "Is1YrStop", "FeeBandSort", "TenureValid"):
        s[c] = s[c].astype("int64")
    return s


def zip_layer(m: dict) -> pd.DataFrame:
    z = m["ZipCensus"].copy()
    for c in ("MedianHHInc", "AvgHHInc", "MedianFamInc", "MedianHValue"):
        z[c] = z[c].astype("float64") / SCALE
    return z


def data_dictionary(layers: dict, descriptions: dict) -> pd.DataFrame:
    rows = []
    for name, df in layers.items():
        for c in df.columns:
            s = df[c]
            rows.append({"layer": name, "column": c, "dtype": str(s.dtype), "non_null": int(s.notna().sum()),
                         "distinct": int(s.nunique(dropna=True)), "example": "" if s.dropna().empty else str(s.dropna().iloc[0])[:40],
                         "description": descriptions.get((name, c), descriptions.get(c, ""))})
    return pd.DataFrame(rows)
