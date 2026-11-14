"""Reconcile Python measure values against the DAX reference exports.

For every reference query:
  1. Build the query-level filter context (CALCULATETABLE / TREATAS filters).
  2. Generate the candidate grouping rows exactly like SUMMARIZECOLUMNS (cross join across tables, existing
     combinations within a table, blank row where unmatched keys exist) and drop rows where every measure is BLANK.
  3. Compare row sets, then every cell: BLANK = BLANK; numbers |a - b| <= 1e-9 (or relative <= 1e-12 for
     magnitudes above 1,000, where double summation order alone can move the 10th decimal); text exact.
"""
from __future__ import annotations

import csv
import itertools
import math
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from . import dax_engine as E
from .dax_engine import Ctx, _py

HERE = Path(__file__).resolve().parents[1]
REF = HERE / "reference"
BLANK = "\\N"
ABS_TOL = 1e-9
REL_TOL = 1e-12

YRS_14_17 = {2014, 2015, 2016, 2017}
QUERY_SPECS = {
    "q00_total_all_measures": {"groups": [], "filters": {}},
    "q01_by_year": {"groups": ["Calendar[Year]"], "filters": {}},
    "q02_by_year_month": {"groups": ["Calendar[Year Month]"], "filters": {"Calendar[Year]": YRS_14_17}},
    "q03_by_state": {"groups": ["Orders[State]"], "filters": {}},
    "q04_by_zip": {"groups": ["ZipCensus[zcta5]"], "filters": {"ZipCensus[Is Look-Alike Set]": {1}}},
    "q05_by_target_zip": {"groups": ["Target Zip[Target Zip]"],
                          "filters": {"Target Zip[Target Zip]": {"10021", "10128", "94301", "60614", "02138", "30327", "98112", "10956"}}},
    "q06_zip_x_target": {"groups": ["Target Zip[Target Zip]", "ZipCensus[zcta5]"],
                         "filters": {"Target Zip[Target Zip]": {"10021", "94301"}, "ZipCensus[Stab]": {"NY", "CA"}}},
    "q07_by_product_group": {"groups": ["Products[GroupName]"], "filters": {}},
    "q08_by_order_zip": {"groups": ["Orders[ZipCode]"], "filters": {}},
    "q09_confusion": {"groups": ["Predicted Group[Predicted Group]", "Actual Group[Actual Group]"], "filters": {}},
    "q10_profiling_by_state": {"groups": ["Orders[State]"], "filters": {"Orders[State]": {"NY", "CA", "NJ", "TX", "FL"}}},
    "q11_by_order_key": {"groups": ["Order Lookup Key[Order Key]"], "filters": {}},
    "q12_order_value_by_channel": {"groups": ["Campaigns[Channel]"], "filters": {}},
    "q13_by_churn_key": {"groups": ["Churn Lookup Key[Lookup Key]"], "filters": {}},
    "q14_churn_by_market": {"groups": ["Subscribers[Market]"], "filters": {}},
    "q15_by_market_channel": {"groups": ["Subscribers[Market]", "Subscribers[Channel]"], "filters": {}},
    "q16_by_feeband_modelset": {"groups": ["Subscribers[FeeBand]", "Subscribers[ModelSet]"], "filters": {}},
    "q17_targeting_grid": {"groups": ["Contact %[Contact %]", "Churn Lookup Key[Lookup Key]"], "filters": {}},
    "q18_economics_grid": {"groups": ["Offer Cost[Offer Cost]", "Save Rate[Save Rate]", "Value Months[Value Months]"],
                           "filters": {"Offer Cost[Offer Cost]": {10, 20, 50}, "Value Months[Value Months]": {6, 12, 24}}},
    "q19_by_gender": {"groups": ["Customers[Gender]"], "filters": {}},
    "q20_by_ratetplan_startmonth": {"groups": ["Subscribers[RatePlan]", "Subscribers[StartMonth]"],
                                    "filters": {"Subscribers[StartYear]": {2004, 2005}}},
    # Phase 4: Python-fed tables
    "q21_by_prospect": {"groups": ["Zip Analytics[ProspectLabel]"], "filters": {}},
    "q22_by_census_segment": {"groups": ["Zip Analytics[SegmentLabel]", "ZipCensus[Stab]"], "filters": {"ZipCensus[Stab]": {"NY", "CA", "TX"}}},
    "q23_by_contact": {"groups": ["Segment Scores[ContactLabel]"], "filters": {}},
    "q24_by_segment_market": {"groups": ["Segment Scores[Market]", "Segment Scores[RatePlan]"], "filters": {}},
    "q25_model_results": {"groups": ["Model Results[Result Set]", "Model Results[Series]"], "filters": {}},
    "q26_by_hypothesis": {"groups": ["Hypothesis Results[Hypothesis Id]"], "filters": {}},
}

# dimensions that have a blank row because a fact table holds unmatched keys
BLANK_ROW = {"Calendar", "Customers", "ZipCensus", "Zip Analytics"}


def read_reference(name):
    with open(REF / f"{name}.csv", encoding="utf-8", newline="") as f:
        r = list(csv.reader(f))
    header, types, rows = r[0], [t.replace("#type:", "") for t in r[1]], r[2:]
    return header, types, rows


def parse(v, typ):
    if v == BLANK:
        return None
    if typ in ("Int64", "Int32", "Int16"):
        return int(v)
    if typ == "Double":
        return float(v)
    if typ == "Decimal":
        return Decimal(v)
    if typ == "Boolean":
        return v == "True"
    if typ == "DateTime":
        return datetime.fromisoformat(v)
    return v


def ref_col_to_key(c):
    """'Calendar[Year]' -> key; \"'Target Zip'[Target Zip]\" -> 'Target Zip[Target Zip]'; '[Orders]' -> measure."""
    if c.startswith("["):
        return None, c[1:-1]
    tbl, col = c.split("[", 1)
    return f"{tbl.strip(chr(39))}[{col}", None


def candidates(groups, base_ctx):
    """Grouping rows as SUMMARIZECOLUMNS would produce them before removing all-blank rows."""
    by_table = {}
    for g in groups:
        by_table.setdefault(g.split("[")[0], []).append(g)
    parts = []
    for tbl, cols in by_table.items():
        if len(cols) == 1 and tbl != "Subscribers":
            k = cols[0]
            dom = set(E.M.domain(k))
            allowed = base_ctx.get(k)
            if allowed is not None:
                dom &= set(allowed)
            if tbl in BLANK_ROW and (allowed is None or None in allowed):
                dom.add(None)
            if tbl == "ZipCensus":
                dom = set(_py(v) for v in E.M.Z[cols[0][10:-1]].values[E.M.census_mask(base_ctx)])
            parts.append([(v,) for v in dom])
        elif tbl in E.M.PY:
            mk = E.M.py_mask(tbl, base_ctx)
            df = pd.DataFrame({c: E.M.PY[tbl][c[len(tbl) + 1:-1]].values[mk] for c in cols}).drop_duplicates()
            parts.append([tuple(_py(v) for v in row) for row in df.itertuples(index=False)])
        elif tbl == "Subscribers":
            mk = E.M.subs_mask(base_ctx)
            df = pd.DataFrame({c: E.M.S[c[12:-1]].values[mk] for c in cols}).drop_duplicates()
            parts.append([tuple(_py(v) for v in row) for row in df.itertuples(index=False)])
        else:
            raise NotImplementedError(cols)
    rows = []
    order = [c for t in by_table.values() for c in t]
    for combo in itertools.product(*parts) if parts else [()]:
        flat = [v for part in combo for v in part]
        rows.append(dict(zip(order, flat)))
    return rows


def ctx_for(row, base_ctx):
    c = base_ctx
    for k, v in row.items():
        c = c.set(k, {v})
    return c


def same(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return str(a) == str(b)
    if isinstance(a, datetime) or isinstance(b, datetime):
        return a == b
    fa, fb = float(a), float(b)
    if math.isnan(fa) or math.isnan(fb):
        return False
    d = abs(fa - fb)
    return d <= ABS_TOL or d <= REL_TOL * max(abs(fa), abs(fb))


def run_query(name):
    spec = QUERY_SPECS[name]
    header, types, rows = read_reference(name)
    keys, measures = [], []
    for c, t in zip(header, types):
        k, m = ref_col_to_key(c)
        (keys if k else measures).append((k or m, t))
    base = Ctx({k: frozenset(v) for k, v in spec["filters"].items()})
    group_keys = [k for k, _ in keys]
    assert group_keys == spec["groups"], (name, group_keys)

    ref = {}
    for r in rows:
        vals = [parse(v, t) for v, (_, t) in zip(r, keys + measures)]
        ref[tuple(vals[: len(keys)])] = vals[len(keys):]

    cand = candidates(spec["groups"], base) if spec["groups"] else [{}]
    cells, row_issues = [], []
    eng_keys = set()
    for row in cand:
        key = tuple(row[g] for g in spec["groups"])
        ctx = ctx_for(row, base)
        vals = [E.MEASURES[m](ctx) for m, _ in measures]
        if spec["groups"] and all(v is None for v in vals):
            if key in ref:
                row_issues.append((key, "row in DAX but all-blank in Python"))
            continue
        eng_keys.add(key)
        if key not in ref:
            row_issues.append((key, "row in Python but missing in DAX"))
            continue
        for (m, t), pv, dv in zip(measures, vals, ref[key]):
            ok = same(pv, dv)
            cells.append({"query": name, "row": "|".join("" if k is None else str(k) for k in key), "measure": m,
                          "dax_type": t, "dax": "" if dv is None else str(dv), "python": "" if pv is None else str(pv),
                          "abs_diff": _absdiff(pv, dv), "pass": ok})
    for key in ref:
        if key not in eng_keys and not any(k == key for k, _ in row_issues):
            row_issues.append((key, "row in DAX but not generated by Python"))
    return cells, row_issues


def _absdiff(a, b):
    try:
        return abs(float(a) - float(b))
    except (TypeError, ValueError):
        return None
