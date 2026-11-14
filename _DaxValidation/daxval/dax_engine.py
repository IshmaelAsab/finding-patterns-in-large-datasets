"""Python re-implementation of every DAX measure in the semantic model.

The engine reproduces the DAX semantics the measures rely on:
  * Filter context: a set of column filters {"Table[Column]": allowed values}. Filters propagate along the
    model's single-direction relationships (one side -> many side), including the blank row for unmatched keys.
  * CALCULATE modifiers: REMOVEFILTERS (table / column / all), filter replacement, KEEPFILTERS (intersection);
    Calendar is a marked date table, so a filter on Calendar[Date] from time intelligence clears other Calendar filters.
  * BLANK: None. BLANK + x = x, DIVIDE by BLANK or 0 = BLANK, COUNTROWS / SUM of nothing = BLANK.
  * Fixed Decimal (currency): decimal.Decimal with 4 dp; Decimal / integer is rounded to 4 dp.
  * Time intelligence: DATEADD(dates, -1, YEAR) with the month-end extension rule.
  * FORMAT for the patterns used by the narrative measures.

Each measure is a function f(ctx) -> value registered in MEASURES under the exact DAX measure name.
"""
from __future__ import annotations

import calendar as _cal
import math
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

import numpy as np
import pandas as pd

from .pipeline import SCALE

D4 = Decimal("0.0001")
CUR_ROUNDING = ROUND_HALF_UP  # rounding used when a Fixed Decimal division is stored back to 4 dp


# ============================================================ BLANK-aware helpers ===
def isblank(v):
    return v is None


def nz(v):
    return 0 if v is None else v


def add(a, b):
    if a is None and b is None:
        return None
    return nz(a) + nz(b)


def sub(a, b):
    if a is None and b is None:
        return None
    return _num(nz(a)) - _num(nz(b)) if (isinstance(a, Decimal) != isinstance(b, Decimal)) else nz(a) - nz(b)


def _num(v):
    return float(v) if isinstance(v, Decimal) else v


def cur(units) -> Decimal:
    return (Decimal(int(units)) / SCALE).quantize(D4)


def divide(a, b, alt=None):
    """DAX DIVIDE. Decimal / integer keeps Fixed Decimal (rounded to 4 dp); anything else is double."""
    if a is None or b is None or b == 0:
        return alt
    if isinstance(a, Decimal) and isinstance(b, (int, np.integer)):
        return (a / Decimal(int(b))).quantize(D4, rounding=CUR_ROUNDING)
    if isinstance(a, Decimal) and isinstance(b, Decimal):
        return float(a) / float(b)
    return _num(a) / _num(b)


def round_half_away(x, digits=0):
    q = Decimal(1).scaleb(-digits)
    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP))


# ============================================================ FORMAT ===
def _fmt_number(x, decimals, thousands):
    d = Decimal(str(x)) if isinstance(x, Decimal) else Decimal(repr(float(x)))
    d = d.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    s = f"{abs(d):,.{decimals}f}" if thousands else f"{abs(d):.{decimals}f}"
    return ("-" if d < 0 else "") + s


def FORMAT(x, pattern):
    if x is None:
        return ""
    if isinstance(x, (datetime, date, pd.Timestamp)):
        if pattern == "d mmm yyyy":
            return f"{x.day} {x.strftime('%b')} {x.year}"
        raise ValueError(pattern)
    simple = {"#,0": (0, True, 1, ""), "#,0.0": (1, True, 1, ""), "0.0%": (1, False, 100, "%"), "0.00%": (2, False, 100, "%"),
              "0.000": (3, False, 1, ""), "0.00": (2, False, 1, ""), "0%": (0, False, 100, "%"), "0": (0, False, 1, "")}
    if pattern in simple:
        dec, th, mult, suf = simple[pattern]
        v = x * mult if not isinstance(x, Decimal) else x * Decimal(mult)
        return _fmt_number(v, dec, th) + suf
    if pattern == "+0.0%;-0.0%":
        v = x * 100 if not isinstance(x, Decimal) else float(x) * 100
        s = _fmt_number(v, 1, False)
        return ("+" + s if not s.startswith("-") else s) + "%"
    if pattern == "£#,0;-£#,0":
        s = _fmt_number(x, 0, True)
        return "-£" + s[1:] if s.startswith("-") else "£" + s
    raise ValueError(f"FORMAT pattern not implemented: {pattern}")


# ============================================================ filter context ===
class Ctx:
    """Immutable filter context: column key 'Table[Column]' -> frozenset of allowed values (None = BLANK)."""

    __slots__ = ("f", "_h")

    def __init__(self, f=None):
        self.f = dict(f or {})
        self._h = None

    def __hash__(self):
        if self._h is None:
            self._h = hash(frozenset((k, v) for k, v in self.f.items()))
        return self._h

    def __eq__(self, o):
        return isinstance(o, Ctx) and self.f == o.f

    def __repr__(self):
        return "Ctx(" + ", ".join(f"{k}={sorted(map(str, v))[:5]}" for k, v in self.f.items()) + ")"

    def set(self, key, values):
        g = dict(self.f)
        g[key] = frozenset(values)
        return Ctx(g)

    def keep(self, key, values):
        g = dict(self.f)
        g[key] = frozenset(values) if key not in g else g[key] & frozenset(values)
        return Ctx(g)

    def remove(self, *what):
        """REMOVEFILTERS on tables ('Calendar') or columns ('Orders[OrderYear]'); no args = everything."""
        if not what:
            return Ctx()
        g = {}
        for k, v in self.f.items():
            tbl = k.split("[")[0]
            if k in what or tbl in what:
                continue
            g[k] = v
        return Ctx(g)

    def tables(self):
        return {k.split("[")[0] for k in self.f}

    def get(self, key):
        return self.f.get(key)

    def only(self, *tables):
        return Ctx({k: v for k, v in self.f.items() if k.split("[")[0] in tables})


# relationships: fact table -> {key: attribute column name in the fact frame}
class Model:
    def __init__(self, m: dict):
        self.t = m
        cal = m["Calendar"]
        self.cal_dates = pd.to_datetime(cal["Date"]).dt.date.values
        cal_idx = pd.Series(range(len(cal)), index=pd.to_datetime(cal["Date"]))

        # ------------------------------------------------ Orders (wide)
        o = m["Orders"].copy()
        o["_cal"] = cal_idx.reindex(o["OrderDate"]).values
        census = m["ZipCensus"].set_index("zcta5")
        zc_cols = ["IsEligible", "Is Look-Alike Set", "Stab"]
        zmatch = o["ZipCode"].map(lambda z: z if z in census.index else None)
        o["ZipCensus[zcta5]"] = zmatch
        for c in zc_cols:
            o[f"ZipCensus[{c}]"] = zmatch.map(lambda z, c=c: None if z is None else _py(census.at[z, c]))
        camp = m["Campaigns"].set_index("CampaignId")
        o["Campaigns[Channel]"] = o["CampaignId"].map(lambda k: camp.at[k, "Channel"] if k in camp.index else None)
        cust = m["Customers"].set_index("CustomerId")
        o["Customers[CustomerId]"] = o["CustomerId"].map(lambda k: int(k) if k in cust.index else None)
        o["Customers[Gender]"] = o["CustomerId"].map(lambda k: cust.at[k, "Gender"] if k in cust.index else None)
        o["Customers[HouseholdId]"] = o["CustomerId"].map(lambda k: _py(cust.at[k, "HouseholdId"]) if k in cust.index else None)
        for c in [c for c in o.columns if "[" in c]:
            o[c] = _obj(o[c])  # BLANK as None, never NaN
        for c in ("Year", "Year Month", "Month"):
            o[f"Calendar[{c}]"] = cal[c].values[o["_cal"].astype(int)]
        o["Calendar[Date]"] = self.cal_dates[o["_cal"].astype(int)]
        for c in ["OrderId", "CustomerId", "CampaignId", "City", "State", "ZipCode", "PaymentType", "OrderYear", "OrderMonth", "IsJanSep", "IsZeroValue"]:
            o[f"Orders[{c}]"] = o[c]
        self.O = o
        self.o_price = o["TotalPrice"].astype("int64").values
        self.o_units = o["NumUnits"].astype("int64").values
        self.o_cust = o["CustomerId"].astype("int64").values
        self.o_hh = o["Customers[HouseholdId]"].values
        self.o_date = o["OrderDate"].values

        # ------------------------------------------------ OrderLines (wide)
        ol = m["OrderLines"].copy()
        oid_pos = pd.Series(range(len(o)), index=o["OrderId"].values)
        ol["_o"] = oid_pos.reindex(ol["OrderId"].values).values
        prod = m["Products"].set_index("ProductId")
        ol["Products[GroupName]"] = ol["ProductId"].map(lambda k: prod.at[k, "GroupName"] if k in prod.index else None)
        ol["Products[IsProfiled]"] = ol["ProductId"].map(lambda k: _py(prod.at[k, "IsProfiled"]) if k in prod.index else None)
        for c in ("Products[GroupName]", "Products[IsProfiled]"):
            ol[c] = _obj(ol[c])
        self.L = ol
        self.l_order = ol["_o"].astype("int64").values

        # ------------------------------------------------ Subscribers
        s = m["Subscribers"]
        self.S = s
        start_idx = cal_idx.reindex(s["StartDate"]).values
        stop_idx = cal_idx.reindex(s["StopDate"]).values
        self.s_cal_start = np.where(np.isnan(start_idx), -1, start_idx).astype(int)
        self.s_cal_stop = np.where(np.isnan(stop_idx), -1, stop_idx).astype(int)
        self.s_stop1 = s["Is1YrStop"].astype("int64").values
        self.s_active = s["IsActive"].astype("int64").values
        self.s_valid = s["TenureValid"].astype("int64").values
        self.s_hasstop = s["StopType"].notna().values
        self.s_fee = s["MonthlyFee"].values

        self.Z = m["ZipCensus"].reset_index(drop=True)
        self.helpers = {k: m[k] for k in ("Contact %", "Offer Cost", "Save Rate", "Value Months", "Target Zip",
                                          "Predicted Group", "Actual Group", "Churn Lookup Key", "Order Lookup Key")}
        # Phase 4 tables from the Python exports (absent before Phase 4)
        self.PY = {k: m[k].reset_index(drop=True) for k in ("Zip Analytics", "Segment Scores", "Model Results", "Hypothesis Results") if k in m}
        self._codes = {}
        self.last_order_date = pd.Timestamp(o["OrderDate"].max()).date()
        self.last_start_date = pd.Timestamp(s["StartDate"].max()).date()

    # ---------------------------------------------------------------- masks
    def _code(self, frame_name, arr_key, arr):
        key = (frame_name, arr_key)
        if key not in self._codes:
            vals = pd.Series(arr, dtype=object).map(lambda v: None if (v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA) else _py(v))
            codes, uniques = pd.factorize(vals, use_na_sentinel=True)
            inv = {}
            order = np.argsort(codes, kind="stable")
            sc = codes[order]
            bounds = np.flatnonzero(np.diff(sc)) + 1
            for grp in np.split(order, bounds):
                if len(grp):
                    inv[int(codes[grp[0]])] = grp
            self._codes[key] = (codes, {u: i for i, u in enumerate(uniques)}, inv, len(codes))
        return self._codes[key]

    def _mask_from(self, frame_name, arr_key, arr, allowed):
        codes, lut, inv, n = self._code(frame_name, arr_key, arr)
        want = [(-1 if v is None else lut.get(v)) for v in allowed]
        want = [w for w in want if w is not None]
        mask = np.zeros(n, dtype=bool)
        for w in want:
            idx = inv.get(w)
            if idx is not None:
                mask[idx] = True
        return mask

    def _related_attr(self, frame, frame_name, key, fact_key, dim, dim_key):
        """Attribute of a related one-side row for each fact row (None = blank row), added lazily."""
        if key not in frame.columns:
            col = key.split("[", 1)[1][:-1]
            lut = dict(zip(dim[dim_key], dim[col].map(_py)))
            frame[key] = pd.Series([lut.get(v) if v in lut else None for v in frame[fact_key].values], index=frame.index, dtype=object)
        return frame[key].values

    def py_mask(self, table, ctx: Ctx):
        """Rows of a Python-export table visible in ctx. Zip Analytics is 1:1 bidirectional with ZipCensus."""
        df = self.PY[table]
        mask = np.ones(len(df), dtype=bool)
        for k, allowed in ctx.f.items():
            if k.split("[")[0] == table:
                mask &= self._mask_from(table, k, df[k[len(table) + 1:-1]].values, allowed)
        if table == "Zip Analytics" and any(k.startswith("ZipCensus[") for k in ctx.f):
            zips = set(self.Z["zcta5"].values[self.census_mask(ctx, from_za=False)])
            mask &= df["ZipCode"].isin(zips).values
        return mask

    def orders_mask(self, ctx: Ctx):
        n = len(self.O)
        mask = np.ones(n, dtype=bool)
        for k, allowed in ctx.f.items():
            tbl = k.split("[")[0]
            if tbl == "Zip Analytics":  # Zip Analytics -> ZipCensus (1:1) -> Orders
                vals = self._related_attr(self.O, "O", k, "ZipCensus[zcta5]", self.PY[tbl], "ZipCode")
                mask &= self._mask_from("O", k, vals, allowed)
                continue
            if tbl not in ("Orders", "Calendar", "ZipCensus", "Campaigns", "Customers"):
                continue
            if tbl == "Calendar" and k not in ("Calendar[Year]", "Calendar[Year Month]", "Calendar[Month]", "Calendar[Date]"):
                raise KeyError(k)
            if k not in self.O.columns:
                raise KeyError(f"filter {k} not supported on Orders")
            mask &= self._mask_from("O", k, self.O[k].values, allowed)
        return mask

    def lines_mask(self, ctx: Ctx):
        om = self.orders_mask(ctx)
        mask = om[self.l_order]
        for k, allowed in ctx.f.items():
            tbl = k.split("[")[0]
            if tbl in ("Products", "OrderLines"):
                if k not in self.L.columns:
                    raise KeyError(f"filter {k} not supported on OrderLines")
                mask &= self._mask_from("L", k, self.L[k].values, allowed)
        return mask

    def subs_mask(self, ctx: Ctx, stopdate=False):
        n = len(self.S)
        mask = np.ones(n, dtype=bool)
        cal = self.t["Calendar"]
        for k, allowed in ctx.f.items():
            tbl = k.split("[")[0]
            if tbl == "Subscribers":
                col = k[len("Subscribers["):-1]
                mask &= self._mask_from("S", k, self.S[col].values, allowed)
            elif tbl == "Segment Scores":  # Segment Scores -> Subscribers via SegmentKey
                vals = self._related_attr(self.S, "S", k, "SegmentKey", self.PY[tbl], "SegmentKey")
                mask &= self._mask_from("S", k, vals, allowed)
            elif tbl == "Calendar":
                col = k[len("Calendar["):-1]
                calv = cal[col] if col != "Date" else pd.Series(self.cal_dates)
                ok = calv.isin([v for v in allowed if v is not None]).values
                idx = self.s_cal_stop if stopdate else self.s_cal_start
                okx = np.append(ok, None in allowed)  # index -1 -> blank row
                mask &= okx[idx]
        return mask

    def census_mask(self, ctx: Ctx, from_za=True):
        mask = np.ones(len(self.Z), dtype=bool)
        for k, allowed in ctx.f.items():
            if k.startswith("ZipCensus["):
                col = k[len("ZipCensus["):-1]
                mask &= self._mask_from("Z", k, self.Z[col].values, allowed)
        if from_za and "Zip Analytics" in self.PY:
            # 1:1 bidirectional: a census zip without a Zip Analytics row sits under Zip Analytics' blank row
            for k, allowed in ctx.f.items():
                if k.startswith("Zip Analytics["):
                    vals = self._related_attr(self.Z, "Z", k, "zcta5", self.PY["Zip Analytics"], "ZipCode")
                    mask &= self._mask_from("Z", k, vals, allowed)
        return mask

    # ---------------------------------------------------------------- domains
    @lru_cache(maxsize=None)
    def domain(self, key):
        tbl, col = key.split("[", 1)
        col = col[:-1]
        frames = {"Orders": self.t["Orders"], "Subscribers": self.S, "ZipCensus": self.Z, "Products": self.t["Products"],
                  "Customers": self.t["Customers"], "Campaigns": self.t["Campaigns"], "Calendar": self.t["Calendar"]}
        frames.update(self.helpers)
        frames.update(self.PY)
        vals = frames[tbl][col]
        return frozenset(_py(v) for v in pd.unique(vals))

    def visible(self, ctx: Ctx, key):
        """VALUES(column) under ctx (without blank row)."""
        tbl, col = key.split("[", 1)
        col = col[:-1]
        if tbl in self.helpers:
            allowed = ctx.get(key)
            return set(self.domain(key)) if allowed is None else set(allowed) & set(self.domain(key))
        if tbl == "Subscribers":
            m = self.subs_mask(ctx)
            return set(_py(v) for v in pd.unique(self.S[col].values[m]))
        if tbl == "ZipCensus":
            m = self.census_mask(ctx)
            return set(_py(v) for v in pd.unique(self.Z[col].values[m]))
        if tbl == "Orders":
            m = self.orders_mask(ctx)
            return set(_py(v) for v in pd.unique(self.O[col].values[m]))
        if tbl == "Products":
            p = self.t["Products"]
            m = np.ones(len(p), bool)
            for k, allowed in ctx.f.items():
                if k.startswith("Products["):
                    m &= p[k[9:-1]].map(_py).isin(list(allowed)).values
            return set(_py(v) for v in pd.unique(p[col].values[m]))
        if tbl in self.PY:
            m = self.py_mask(tbl, ctx)
            return set(_py(v) for v in pd.unique(self.PY[tbl][col].values[m]))
        raise KeyError(key)


def _obj(s: pd.Series) -> pd.Series:
    """Object series with Python scalars and None for BLANK (NaN / NA never leak into sets or equality)."""
    return pd.Series([_py(v) for v in s.values], index=s.index, dtype=object)


def _py(v):
    if v is None or v is pd.NA:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return v.date()
    return v


# ============================================================ measures ===
MEASURES: dict = {}
M: Model | None = None


def measure(name):
    def deco(fn):
        cache = {}

        def wrapped(ctx):
            k = ctx
            if k not in cache:
                cache[k] = fn(ctx)
            return cache[k]

        wrapped.__name__ = fn.__name__
        wrapped.cache = cache
        MEASURES[name] = wrapped
        return wrapped
    return deco


def V(name, ctx):
    return MEASURES[name](ctx)


def init(model: Model):
    global M
    M = model
    for f in MEASURES.values():
        f.cache.clear()
    _helper_cache.clear()


_helper_cache: dict = {}


def memo(key, fn):
    if key not in _helper_cache:
        _helper_cache[key] = fn()
    return _helper_cache[key]


def selectedvalue(ctx, key, alt=None):
    vals = M.visible(ctx, key)
    return next(iter(vals)) if len(vals) == 1 else alt


def hasonevalue(ctx, key):
    return len(M.visible(ctx, key)) == 1


def pred_set(key, fn):
    return {v for v in M.domain(key) if v is not None and fn(v)}


# ---------------------------------------------------------------- 00 Base
def _count(mask):
    n = int(mask.sum())
    return n if n else None


@measure("Orders")
def m_orders(ctx):
    return _count(M.orders_mask(ctx))


@measure("Order Lines")
def m_lines(ctx):
    return _count(M.lines_mask(ctx))


@measure("Revenue")
def m_revenue(ctx):
    mk = M.orders_mask(ctx)
    return cur(M.o_price[mk].sum()) if mk.any() else None


@measure("Units")
def m_units(ctx):
    mk = M.orders_mask(ctx)
    return int(M.o_units[mk].sum()) if mk.any() else None


@measure("Customers")
def m_customers(ctx):
    c = ctx.keep("Orders[CustomerId]", pred_set("Orders[CustomerId]", lambda v: v != 0))
    mk = M.orders_mask(c)
    n = len(np.unique(M.o_cust[mk]))
    return n or None


@measure("Households")
def m_households(ctx):
    mk = M.orders_mask(ctx)
    hh = M.o_hh[mk]
    s = {h for h in hh if h is not None}
    return len(s) or None


@measure("Subscriber Starts")
def m_starts(ctx):
    return _count(M.subs_mask(ctx))


@measure("Stops")
def m_stops(ctx):
    mk = M.subs_mask(ctx)
    return _count(mk & M.s_hasstop)


@measure("Stops by Stop Date")
def m_stops_stopdate(ctx):
    mk = M.subs_mask(ctx, stopdate=True)
    return _count(mk & M.s_hasstop)


@measure("Active Subscribers")
def m_active(ctx):
    mk = M.subs_mask(ctx)
    return int(M.s_active[mk].sum()) if mk.any() else None


@measure("Last Order Date")
def m_last_order(ctx):
    return datetime.combine(M.last_order_date, datetime.min.time())


@measure("Last Start Date")
def m_last_start(ctx):
    return datetime.combine(M.last_start_date, datetime.min.time())


@measure("Data As-Of")
def m_asof(ctx):
    return "Orders to " + FORMAT(V("Last Order Date", ctx), "d mmm yyyy") + "  ·  Subscribers to " + FORMAT(V("Last Start Date", ctx), "d mmm yyyy")


# ---------------------------------------------------------------- 02 Market Look-Alike
def _census_frame():
    return M.Z


@measure("Census Households")
def m_census_hh(ctx):
    c = ctx.keep("ZipCensus[IsEligible]", {1})
    mk = M.census_mask(c)
    if not mk.any():
        return None
    return int(M.Z["TotHHs"].values[mk].astype("float64").sum())


@measure("Ordering Households")
def m_ordering_hh(ctx):
    return V("Households", ctx.keep("ZipCensus[IsEligible]", {1}))


@measure("Household Penetration")
def m_pen(ctx):
    return divide(V("Ordering Households", ctx), V("Census Households", ctx))


@measure("Look-Alike Zips")
def m_la_zips(ctx):
    v = int(M.Z["Is Look-Alike Set"].sum())
    return v


def _zip_single(ctx, col):
    if not hasonevalue(ctx, "ZipCensus[zcta5]"):
        return None
    return selectedvalue(ctx, f"ZipCensus[{col}]")


@measure("Penetration Rank")
def m_pen_rank(ctx):
    return _zip_single(ctx, "LA Rank")


@measure("Penetration Tertile")
def m_pen_tertile(ctx):
    return _zip_single(ctx, "LA Tertile")


@measure("Avg Median HH Income")
def m_avg_inc(ctx):
    mk = M.census_mask(ctx) & (M.Z["IsEligible"].values == 1)
    if not mk.any():
        return None
    hh = M.Z["TotHHs"].values[mk]
    inc = M.Z["MedianHHInc"].values[mk]
    tot = sum(int(h) * int(i) for h, i in zip(hh, inc) if h is not pd.NA and i is not pd.NA)
    return divide(cur(tot), V("Census Households", ctx))


@measure("Avg College Share")
def m_avg_col(ctx):
    mk = M.census_mask(ctx) & (M.Z["IsEligible"].values == 1)
    if not mk.any():
        return None
    hh = M.Z["TotHHs"].values[mk].astype("float64")
    pc = M.Z["pctBachelorsormore"].values[mk]
    tot = float(np.nansum(hh * pc))
    return divide(tot, V("Census Households", ctx))


def _la_members():
    z = M.Z
    return z.loc[z["Is Look-Alike Set"] == 1]


def _la_stat(which):
    def calc():
        z = _la_members()
        inc = z["MedianHHInc"].dropna().astype("float64") / SCALE
        col = z["pctBachelorsormore"].dropna()
        return {"im": float(inc.mean()), "isd": float(inc.std(ddof=1)), "cm": float(col.mean()), "csd": float(col.std(ddof=1))}
    return memo("la_stats", calc)[which]


@measure("Income Mean (LA)")
def m_inc_mean(ctx):
    return _la_stat("im")


@measure("Income SD (LA)")
def m_inc_sd(ctx):
    return _la_stat("isd")


@measure("College Mean (LA)")
def m_col_mean(ctx):
    return _la_stat("cm")


@measure("College SD (LA)")
def m_col_sd(ctx):
    return _la_stat("csd")


@measure("Target Zip Code")
def m_target(ctx):
    return selectedvalue(ctx, "Target Zip[Target Zip]", "10021")


@measure("Income Z")
def m_inc_z(ctx):
    return _zip_single(ctx, "LA Income Z")


@measure("College Z")
def m_col_z(ctx):
    return _zip_single(ctx, "LA College Z")


def _zip_row(z):
    def calc():
        r = M.Z.loc[M.Z["zcta5"] == z]
        return None if r.empty else r.iloc[0]
    return memo(("ziprow", z), calc)


def _maxcol(z, col):
    r = _zip_row(z)
    return None if r is None else _py(r[col])


@measure("Raw Distance to Target")
def m_raw_dist(ctx):
    t = V("Target Zip Code", ctx)
    ti = _maxcol(t, "MedianHHInc")
    ti = None if ti is None else ti / SCALE
    tc = _maxcol(t, "pctBachelorsormore")
    if not (hasonevalue(ctx, "ZipCensus[zcta5]") and selectedvalue(ctx, "ZipCensus[Is Look-Alike Set]") == 1):
        return None
    i = selectedvalue(ctx, "ZipCensus[MedianHHInc]")
    i = None if i is None else i / SCALE
    c = selectedvalue(ctx, "ZipCensus[pctBachelorsormore]")
    return math.sqrt(sub(i, ti) ** 2 + sub(c, tc) ** 2)


@measure("Z Distance to Target")
def m_z_dist(ctx):
    t = V("Target Zip Code", ctx)
    tz, tc = _maxcol(t, "LA Income Z"), _maxcol(t, "LA College Z")
    iz = selectedvalue(ctx, "ZipCensus[LA Income Z]")
    cz = selectedvalue(ctx, "ZipCensus[LA College Z]")
    if hasonevalue(ctx, "ZipCensus[zcta5]") and None not in (iz, cz, tz, tc):
        return math.sqrt((iz - tz) ** 2 + (cz - tc) ** 2)
    return None


@measure("Target Penetration")
def m_target_pen(ctx):
    return _maxcol(V("Target Zip Code", ctx), "LA Penetration")


@measure("Target Neighbour Penetration (k=5)")
def m_target_nbr(ctx):
    t = V("Target Zip Code", ctx)

    def calc():
        tz, tc = _maxcol(t, "LA Income Z"), _maxcol(t, "LA College Z")
        if tz is None or tc is None:
            return None
        z = _la_members()
        z = z.loc[z["LA Income Z"].notna() & z["LA College Z"].notna() & (z["zcta5"] != t)]
        d = np.sqrt((z["LA Income Z"].values - tz) ** 2 + (z["LA College Z"].values - tc) ** 2)
        order = np.lexsort((z["zcta5"].values, d))[:5]
        return float(np.mean(z["LA Penetration"].values[order]))
    return memo(("nbr", t), calc)


@measure("Target Penetration Gap")
def m_target_gap(ctx):
    return sub(V("Target Penetration", ctx), V("Target Neighbour Penetration (k=5)", ctx))


# ---------------------------------------------------------------- 03 Product Profiling
PROFILE_RESET = ("Calendar", "Orders[OrderYear]", "Orders[OrderMonth]", "Orders[IsJanSep]")


@measure("Profiled Lines")
def m_prof_lines(ctx):
    return _count(M.lines_mask(ctx.keep("Products[IsProfiled]", {1})))


@measure("Group Line Share")
def m_group_share(ctx):
    return divide(V("Profiled Lines", ctx), V("Profiled Lines", ctx.remove("Products")))


def _group_counts(ctx):
    """{group: profiled line count} over VALUES(Products[GroupName]) visible in ctx."""
    groups = M.visible(ctx.keep("Products[IsProfiled]", {1}), "Products[GroupName]")
    c = ctx.keep("Products[IsProfiled]", {1})
    mk = M.lines_mask(c)
    g = M.L["Products[GroupName]"].values[mk]
    vc = pd.Series(g).value_counts()
    return {grp: int(vc.get(grp, 0)) for grp in groups}


@measure("Dominant Group")
def m_dom(ctx):
    cnt = {g: n for g, n in _group_counts(ctx).items() if n > 0}
    if not cnt:
        return None
    best = max(cnt.values())
    return sorted(g for g, n in cnt.items() if n == best)[0]


@measure("Dominant Group Share")
def m_dom_share(ctx):
    cnt = _group_counts(ctx)
    tot = sum(cnt.values())
    return divide(max(cnt.values()) if cnt else None, tot if cnt else None)


def _period(ctx, pre):
    yrs = pred_set("Orders[OrderYear]", (lambda y: y < 2016) if pre else (lambda y: y >= 2016))
    return ctx.remove(*PROFILE_RESET).set("Orders[OrderYear]", yrs)


@measure("Dominant Group Pre-2016")
def m_dom_pre(ctx):
    return V("Dominant Group", _period(ctx, True))


@measure("Dominant Group 2016")
def m_dom_2016(ctx):
    return V("Dominant Group", _period(ctx, False))


@measure("Dominant Binary Group")
def m_dom_bin(ctx):
    b = V("Profiled Lines", ctx.keep("Products[GroupName]", {"BOOK"}))
    nb = V("Profiled Lines", ctx.keep("Products[GroupName]", pred_set("Products[GroupName]", lambda g: g != "BOOK")))
    if nz(b) + nz(nb) > 0:
        return "BOOK" if nz(b) >= nz(nb) else "Not-BOOK"
    return None


def _zip_dominants(ctx, binary=False):
    """Vectorised: per non-blank Orders[ZipCode] visible in ctx (without period filters) -> (pred, act)."""
    def calc():
        base = ctx.remove(*PROFILE_RESET)
        zips = {z for z in M.visible(base, "Orders[ZipCode]") if z is not None}
        res = {}
        for pre in (True, False):
            c = _period(ctx, pre).keep("Products[IsProfiled]", {1})
            # Products filters in ctx restrict VALUES(GroupName) as well as the counted lines
            groups = M.visible(c, "Products[GroupName]")
            mk = M.lines_mask(c)
            df = pd.DataFrame({"z": M.O["ZipCode"].values[M.l_order[mk]], "g": M.L["Products[GroupName]"].values[mk]})
            df = df[df["g"].isin(groups)]
            if binary:
                df["g"] = np.where(df["g"] == "BOOK", "BOOK", "Not-BOOK")
            cnt = df.groupby(["z", "g"]).size().reset_index(name="n")
            cnt = cnt.sort_values(["z", "n", "g"], ascending=[True, False, True])
            top = cnt.drop_duplicates("z")
            res[pre] = dict(zip(top["z"], top["g"]))
        return [(z, res[True].get(z), res[False].get(z)) for z in zips]
    return memo(("zipdom", binary, ctx), calc)


def _scored(ctx, binary=False):
    return [(z, p, a) for z, p, a in _zip_dominants(ctx, binary) if p is not None and a is not None]


@measure("Profiling Zips Scored")
def m_prof_scored(ctx):
    return len(_scored(ctx)) or None


@measure("Profiling Accuracy")
def m_prof_acc(ctx):
    s = _scored(ctx)
    return divide(sum(p == a for _, p, a in s) or None, len(s) or None)


@measure("Profiling Majority Baseline")
def m_prof_base(ctx):
    s = _scored(ctx)
    if not s:
        return None
    vc = pd.Series([a for _, _, a in s]).value_counts()
    return divide(int(vc.max()), len(s))


@measure("Profiling Kappa")
def m_prof_kappa(ctx):
    s = _scored(ctx)
    n = len(s)
    if not n:
        return None
    po = divide(sum(p == a for _, p, a in s) or None, n)
    pe = 0.0
    for g in M.helpers["Predicted Group"]["Predicted Group"]:
        pe += nz(divide(sum(p == g for _, p, _ in s) or None, n)) * nz(divide(sum(a == g for _, _, a in s) or None, n))
    return divide(sub(po, pe), 1 - pe)


def _balanced(s):
    if not s:
        return None
    df = pd.DataFrame(s, columns=["z", "p", "a"])
    df["hit"] = (df["p"] == df["a"]).astype(int)
    g = df.groupby("a")["hit"].agg(["sum", "count"])
    return float(np.mean([h / k for h, k in zip(g["sum"], g["count"])]))


@measure("Profiling Balanced Accuracy")
def m_prof_bal(ctx):
    return _balanced(_scored(ctx))


@measure("Confusion Zips")
def m_confusion(ctx):
    pg = selectedvalue(ctx, "Predicted Group[Predicted Group]")
    ag = selectedvalue(ctx, "Actual Group[Actual Group]")
    base = ctx.remove("Predicted Group", "Actual Group")
    s = _scored(base)
    n = sum(1 for _, p, a in s if (pg is None or p == pg) and (ag is None or a == ag))
    return n or None


@measure("Confusion Row %")
def m_confusion_row(ctx):
    return divide(V("Confusion Zips", ctx), V("Confusion Zips", ctx.remove("Actual Group")))


@measure("Binary Accuracy")
def m_bin_acc(ctx):
    s = _scored(ctx, binary=True)
    return divide(sum(p == a for _, p, a in s) or None, len(s) or None)


@measure("Binary Balanced Accuracy")
def m_bin_bal(ctx):
    return _balanced(_scored(ctx, binary=True))


# ---------------------------------------------------------------- 04 Order Value
@measure("AOV")
def m_aov(ctx):
    return divide(V("Revenue", ctx), V("Orders", ctx))


def _shift_dates_back_one_year(dates):
    """DATEADD(dates, -1, YEAR) including the month-end extension."""
    out = set()
    for d in dates:
        y, mth, day = d.year - 1, d.month, d.day
        last_src = _cal.monthrange(d.year, mth)[1]
        last_tgt = _cal.monthrange(y, mth)[1]
        nd = date(y, mth, min(day, last_tgt))
        out.add(nd)
        if day == last_src:
            for extra in range(nd.day + 1, last_tgt + 1):
                out.add(date(y, mth, extra))
    return out


def _visible_dates(ctx):
    cal = M.t["Calendar"]
    m = np.ones(len(cal), bool)
    for k, allowed in ctx.f.items():
        if k.startswith("Calendar["):
            col = k[9:-1]
            vals = cal[col] if col != "Date" else pd.Series(M.cal_dates)
            m &= vals.isin([v for v in allowed if v is not None]).values
    return M.cal_dates[m]


def _py_measure(name, ctx):
    lastd = M.last_order_date
    dates = _visible_dates(ctx)
    if len(dates) == 0 or min(dates) > lastd:
        return None
    d = [x for x in dates if x <= lastd]
    shifted = _shift_dates_back_one_year(d)
    c = ctx.remove("Calendar").set("Calendar[Date]", shifted)
    return V(name, c)


@measure("Revenue PY")
def m_rev_py(ctx):
    return _py_measure("Revenue", ctx)


@measure("Revenue YoY %")
def m_rev_yoy(ctx):
    py = V("Revenue PY", ctx)
    return None if py is None else divide(sub(V("Revenue", ctx), py), py)


@measure("AOV PY")
def m_aov_py(ctx):
    return _py_measure("AOV", ctx)


@measure("AOV YoY %")
def m_aov_yoy(ctx):
    py = V("AOV PY", ctx)
    return None if py is None else divide(sub(V("AOV", ctx), py), py)


def _otrain(ctx, year, keep_month=True):
    cols = ("Orders[OrderYear]", "Orders[IsJanSep]") if keep_month else ("Orders[OrderYear]", "Orders[OrderMonth]", "Orders[IsJanSep]")
    c = ctx.remove("Calendar", *cols).set("Orders[OrderYear]", {year})
    return c.set("Orders[IsJanSep]", {1}) if keep_month else c


@measure("Orders Train")
def m_orders_train(ctx):
    return V("Orders", _otrain(ctx, 2015))


@measure("Orders Test")
def m_orders_test(ctx):
    return V("Orders", _otrain(ctx, 2016))


@measure("AOV Train")
def m_aov_train(ctx):
    return V("AOV", _otrain(ctx, 2015))


@measure("AOV Test")
def m_aov_test(ctx):
    return V("AOV", _otrain(ctx, 2016))


@measure("AOV Full Year 2015")
def m_aov_fy(ctx):
    return V("AOV", _otrain(ctx, 2015, keep_month=False))


@measure("AOV LfL Growth %")
def m_aov_lfl(ctx):
    return divide(sub(V("AOV Test", ctx), V("AOV Train", ctx)), V("AOV Train", ctx))


@measure("AOV Train (All)")
def m_aov_train_all(ctx):
    return V("AOV Train", Ctx())


def _pred_aov(ctx, keys, known=False):
    """Average predicted AOV of test orders under ctx for a lookup on `keys` (pattern 8-12)."""
    dflt = V("AOV Train (All)", ctx)
    tctx = _otrain(ctx, 2016)
    if known:
        tctx = tctx.keep("Orders[CustomerId]", pred_set("Orders[CustomerId]", lambda v: v != 0))
    mk = M.orders_mask(tctx)
    df = pd.DataFrame({k: M.O[k].values[mk] for k in keys})
    if known:
        df = df[df["Campaigns[Channel]"].map(lambda v: v is not None)]
    if df.empty:
        n_test = V("Orders Test (Known Customer)" if known else "Orders Test", ctx)
        return divide(None, n_test)
    grp = df.groupby(keys, dropna=False).size()
    # training lookup on the full population (REMOVEFILTERS())
    trctx = _otrain(Ctx(), 2015)
    if known:
        trctx = trctx.keep("Orders[CustomerId]", pred_set("Orders[CustomerId]", lambda v: v != 0))
    tm = M.orders_mask(trctx)
    tr = pd.DataFrame({k: M.O[k].values[tm] for k in keys})
    tr["p"] = M.o_price[tm]
    agg = tr.groupby(keys, dropna=False)["p"].agg(["sum", "count"])
    lut = {}
    for idx, row in agg.iterrows():
        key = idx if isinstance(idx, tuple) else (idx,)
        key = tuple(_py(v) for v in key)
        lut[key] = divide(cur(row["sum"]), int(row["count"]))
    total = Decimal(0)
    blank_key_col = {"Orders[State]": 0, "Orders[ZipCode]": 0, "Campaigns[Channel]": 0, "Orders[PaymentType]": 0}
    for idx, n in grp.items():
        key = idx if isinstance(idx, tuple) else (idx,)
        key = tuple(_py(v) for v in key)
        if known:
            blank = key[keys.index("Orders[PaymentType]")] is None
        else:
            blank = any(key[i] is None for i, k in enumerate(keys) if k in blank_key_col)
        pred = dflt if blank else (lut.get(key) if lut.get(key) is not None else dflt)
        total += int(n) * pred
    n_test = V("Orders Test (Known Customer)" if known else "Orders Test", ctx)
    return divide(total, n_test)


@measure("Pred AOV - State")
def m_pa_state(ctx):
    return _pred_aov(ctx, ["Orders[State]"])


@measure("Pred AOV - ZipCode")
def m_pa_zip(ctx):
    return _pred_aov(ctx, ["Orders[ZipCode]"])


@measure("Pred AOV - Channel")
def m_pa_channel(ctx):
    return _pred_aov(ctx, ["Campaigns[Channel]"])


@measure("Pred AOV - Month")
def m_pa_month(ctx):
    return _pred_aov(ctx, ["Orders[OrderMonth]"])


@measure("Pred AOV - PaymentType")
def m_pa_pay(ctx):
    return _pred_aov(ctx, ["Orders[PaymentType]"])


@measure("Pred AOV - Month x ZipCode")
def m_pa_month_zip(ctx):
    return _pred_aov(ctx, ["Orders[OrderMonth]", "Orders[ZipCode]"])


@measure("Orders Test (Known Customer)")
def m_orders_test_known(ctx):
    c = ctx.keep("Orders[CustomerId]", pred_set("Orders[CustomerId]", lambda v: v != 0))
    c = c.keep("Campaigns[Channel]", M.domain("Campaigns[Channel]") - {None})
    return V("Orders Test", c)


@measure("AOV Test (Known Customer)")
def m_aov_test_known(ctx):
    c = ctx.keep("Orders[CustomerId]", pred_set("Orders[CustomerId]", lambda v: v != 0))
    c = c.keep("Campaigns[Channel]", M.domain("Campaigns[Channel]") - {None})
    return V("AOV Test", c)


@measure("Pred AOV - Channel x Payment x Gender")
def m_pa_cpg(ctx):
    return _pred_aov(ctx, ["Campaigns[Channel]", "Orders[PaymentType]", "Customers[Gender]"], known=True)


ORDER_KEYS = {"State": "Pred AOV - State", "ZipCode": "Pred AOV - ZipCode", "Channel": "Pred AOV - Channel",
              "Month": "Pred AOV - Month", "PaymentType": "Pred AOV - PaymentType", "Month x ZipCode": "Pred AOV - Month x ZipCode",
              "Channel x Payment x Gender": "Pred AOV - Channel x Payment x Gender"}


@measure("Predicted AOV (Selected Key)")
def m_pa_sel(ctx):
    k = selectedvalue(ctx, "Order Lookup Key[Order Key]", "Overall")
    if k == "Overall":
        return V("AOV Train (All)", ctx) if nz(V("Orders Test", ctx)) > 0 else None
    return V(ORDER_KEYS[k], ctx) if k in ORDER_KEYS else None


@measure("Actual AOV (Selected Key)")
def m_actual_sel(ctx):
    k = selectedvalue(ctx, "Order Lookup Key[Order Key]", "Overall")
    return V("AOV Test (Known Customer)", ctx) if k == "Channel x Payment x Gender" else V("AOV Test", ctx)


@measure("AOV Prediction Bias %")
def m_bias(ctx):
    a = V("Actual AOV (Selected Key)", ctx)
    return divide(sub(V("Predicted AOV (Selected Key)", ctx), a), a)


# ---------------------------------------------------------------- 05 Churn Lookup
SUB_RESET = ("Calendar", "Subscribers[StartYear]", "Subscribers[ModelSet]", "Subscribers[ModelSetSort]")


def _sy(ctx, year):
    return ctx.remove(*SUB_RESET).set("Subscribers[StartYear]", {year})


@measure("First-Year Stops")
def m_fys(ctx):
    mk = M.subs_mask(ctx)
    return int(M.s_stop1[mk].sum()) if mk.any() else None


@measure("First-Year Stop Rate")
def m_fyr(ctx):
    return divide(V("First-Year Stops", ctx), V("Subscriber Starts", ctx))


@measure("Starts Train")
def m_starts_train(ctx):
    return V("Subscriber Starts", _sy(ctx, 2004))


@measure("Stop Rate Train")
def m_rate_train(ctx):
    return V("First-Year Stop Rate", _sy(ctx, 2004))


@measure("Starts Test")
def m_starts_test(ctx):
    return V("Subscriber Starts", _sy(ctx, 2005))


@measure("First-Year Stops Test")
def m_fys_test(ctx):
    return V("First-Year Stops", _sy(ctx, 2005))


@measure("Stop Rate Test")
def m_rate_test(ctx):
    return divide(V("First-Year Stops Test", ctx), V("Starts Test", ctx))


@measure("Overall Stop Rate Train")
def m_overall_train(ctx):
    return V("Stop Rate Train", Ctx())


CHURN_COLS = {"Channel": "Channel", "Market": "Market", "RatePlan": "RatePlan", "MonthlyFee": "MonthlyFee", "Start Month": "StartMonth"}


def _churn_table(key, ctx):
    """Rows of VALUES(key) among 2005 starts in ctx with score s (2004 lookup, default fallback), stops p, starts t."""
    col = CHURN_COLS[key]
    sub_ctx = ctx.only("Subscribers", "Calendar")

    def calc():
        dflt = V("Overall Stop Rate Train", Ctx())
        # training lookup on the full population
        trm = M.subs_mask(_sy(Ctx(), 2004))
        tr = pd.DataFrame({"k": M.S[col].values[trm], "y": M.s_stop1[trm]})
        g = tr.groupby("k", dropna=True)["y"].agg(["sum", "count"])
        lut = {_py(k): divide(int(r["sum"]), int(r["count"])) for k, r in g.iterrows()}
        tm = M.subs_mask(_sy(sub_ctx, 2005))
        te = pd.DataFrame({"k": M.S[col].values[tm], "y": M.s_stop1[tm]})
        te["k"] = te["k"].map(_py)
        gt = te.groupby("k", dropna=False)["y"].agg(["sum", "count"])
        rows = []
        for k, r in gt.iterrows():
            k = _py(k)
            s = dflt if k is None else (lut.get(k) if lut.get(k) is not None else dflt)
            rows.append((k, s, int(r["sum"]), int(r["count"])))
        return rows
    return memo(("churn", key, sub_ctx), calc)


def _pred_rate(key, ctx):
    rows = _churn_table(key, ctx)
    if not rows:
        return None
    tot = sum(t * s for _, s, _, t in rows)
    return divide(tot, V("Starts Test", ctx))


def _auc(key, ctx):
    rows = _churn_table(key, ctx)
    if not rows:
        return None
    P = sum(p for _, _, p, _ in rows)
    N = sum(t - p for _, _, p, t in rows)
    num = 0.0
    for _, si, pi, ti in rows:
        higher = sum(p for _, s, p, _ in rows if s > si)
        tie = sum(p for _, s, p, _ in rows if s == si)
        num += (ti - pi) * (higher + 0.5 * tie)
    return divide(num, P * N)


def _reached(key, ctx):
    budget = V("Contacted", ctx)
    rows = _churn_table(key, ctx)
    if not rows:
        return None
    total = 0.0
    for _, si, pi, ti in rows:
        higher = sum(t for _, s, _, t in rows if s > si)
        tie = sum(t for _, s, _, t in rows if s == si)
        take = max(0, min(tie, nz(budget) - higher))
        total += pi * nz(divide(take, tie))
    return total


for _k in CHURN_COLS:
    MEASURES  # noqa
    measure(f"Pred Stop Rate - {_k}")(lambda ctx, _k=_k: _pred_rate(_k, ctx))
    measure(f"AUC - {_k}")(lambda ctx, _k=_k: _auc(_k, ctx))
    measure(f"Reached - {_k}")(lambda ctx, _k=_k: _reached(_k, ctx))


@measure("Selected Churn Key")
def m_sel_key(ctx):
    return selectedvalue(ctx, "Churn Lookup Key[Lookup Key]", "Channel")


@measure("Predicted Stop Rate (Selected Key)")
def m_pred_sel(ctx):
    return V(f"Pred Stop Rate - {V('Selected Churn Key', ctx)}", ctx)


@measure("Calibration Gap (Selected Key)")
def m_calib(ctx):
    return sub(V("Predicted Stop Rate (Selected Key)", ctx), V("Stop Rate Test", ctx))


@measure("AUC (Selected Key)")
def m_auc_sel(ctx):
    return V(f"AUC - {V('Selected Churn Key', ctx)}", ctx)


@measure("Best Single-Key AUC")
def m_best_auc(ctx):
    vals = [V(f"AUC - {k}", ctx) for k in CHURN_COLS]
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None


@measure("Best Single-Key")
def m_best_key(ctx):
    vals = {k: V(f"AUC - {k}", ctx) for k in CHURN_COLS}
    best = max(v for v in vals.values() if v is not None)
    return max(k for k, v in vals.items() if v == best)


# ---------------------------------------------------------------- 06 Bayesian Evidence
@measure("Stops Train")
def m_stops_train(ctx):
    return V("First-Year Stops", _sy(ctx, 2004))


@measure("Non-Stops Train")
def m_nonstops_train(ctx):
    return sub(V("Starts Train", ctx), V("Stops Train", ctx))


@measure("Stop Odds (Train)")
def m_odds(ctx):
    p = V("Stop Rate Train", ctx)
    return divide(p, 1 - nz(p))


@measure("Overall Odds (Train)")
def m_overall_odds(ctx):
    return V("Stop Odds (Train)", Ctx())


@measure("Likelihood Ratio")
def m_lr(ctx):
    return divide(V("Stop Odds (Train)", ctx), V("Overall Odds (Train)", ctx))


@measure("NB Predicted Odds (Market x Channel)")
def m_nb_odds(ctx):
    if not (hasonevalue(ctx, "Subscribers[Market]") and hasonevalue(ctx, "Subscribers[Channel]")):
        return None
    m = selectedvalue(ctx, "Subscribers[Market]")
    c = selectedvalue(ctx, "Subscribers[Channel]")
    om = V("Stop Odds (Train)", Ctx().set("Subscribers[Market]", {m}))
    oc = V("Stop Odds (Train)", Ctx().set("Subscribers[Channel]", {c}))
    return divide(nz(om) * nz(oc), V("Overall Odds (Train)", ctx))


@measure("NB Predicted Probability (Market x Channel)")
def m_nb_prob(ctx):
    o = V("NB Predicted Odds (Market x Channel)", ctx)
    return None if o is None else divide(o, 1 + o)


@measure("NB Residual (Market x Channel)")
def m_nb_resid(ctx):
    p = V("NB Predicted Probability (Market x Channel)", ctx)
    return None if p is None else sub(V("Stop Rate Train", ctx), p)


# ---------------------------------------------------------------- 07 Robustness
@measure("Min Cell Size")
def m_min_cell(ctx):
    return 500


def _cells(ctx):
    sub_ctx = ctx.only("Subscribers", "Calendar")

    def calc():
        mk = M.subs_mask(_sy(sub_ctx, 2004))
        df = pd.DataFrame({"m": M.S["Market"].values[mk], "c": M.S["Channel"].values[mk], "f": M.s_fee[mk]})
        return df.groupby(["m", "c", "f"], dropna=False).size().values
    return memo(("cells", sub_ctx), calc)


@measure("Lookup Cells (Train)")
def m_cells(ctx):
    return len(_cells(ctx)) or None


@measure("Small Cells (Train)")
def m_small(ctx):
    return int((_cells(ctx) < 500).sum())


@measure("Small Cells %")
def m_small_pct(ctx):
    return divide(V("Small Cells (Train)", ctx), V("Lookup Cells (Train)", ctx))


@measure("Starts in Small Cells %")
def m_small_starts(ctx):
    c = _cells(ctx)
    return nz(divide(int(c[c < 500].sum()) if (c < 500).any() else None, int(c.sum()) if len(c) else None))


@measure("Largest Cell Share")
def m_largest(ctx):
    c = _cells(ctx)
    return divide(int(c.max()) if len(c) else None, int(c.sum()) if len(c) else None)


# ---------------------------------------------------------------- 08 Targeting
@measure("Contact % Value")
def m_contact(ctx):
    return selectedvalue(ctx, "Contact %[Contact %]", 0.2)


@measure("Offer Cost Value")
def m_offer(ctx):
    return selectedvalue(ctx, "Offer Cost[Offer Cost]", 20)


@measure("Save Rate Value")
def m_save(ctx):
    return selectedvalue(ctx, "Save Rate[Save Rate]", 0.2)


@measure("Value Months Value")
def m_vmonths(ctx):
    return selectedvalue(ctx, "Value Months[Value Months]", 12)


@measure("Value per Saved Subscriber")
def m_value_saved_sub(ctx):
    sub_ctx = ctx.only("Subscribers", "Calendar")

    def calc():
        mk = M.subs_mask(_sy(sub_ctx, 2005).set("Subscribers[Is1YrStop]", {1}))
        f = M.s_fee[mk]
        f = f[~np.isnan(f)]
        return float(f.mean()) if len(f) else None
    avg = memo(("avgfee", sub_ctx), calc)
    return None if avg is None else V("Value Months Value", ctx) * avg


@measure("Contacted")
def m_contacted(ctx):
    st = V("Starts Test", ctx)
    return round_half_away(V("Contact % Value", ctx) * nz(st), 0)


@measure("Programme Cost")
def m_cost(ctx):
    return V("Contacted", ctx) * V("Offer Cost Value", ctx)


@measure("Break-even Stop Risk")
def m_breakeven(ctx):
    v = V("Value per Saved Subscriber", ctx)
    return divide(V("Offer Cost Value", ctx), V("Save Rate Value", ctx) * nz(v) if v is not None else None)


@measure("Stoppers Reached (Random)")
def m_reach_rand(ctx):
    r = V("Stop Rate Test", ctx)
    return None if r is None else V("Contacted", ctx) * r


@measure("Stoppers Reached (Model)")
def m_reach_model(ctx):
    return V(f"Reached - {V('Selected Churn Key', ctx)}", ctx)


@measure("Targeting Lift")
def m_lift(ctx):
    return divide(V("Stoppers Reached (Model)", ctx), V("Stoppers Reached (Random)", ctx))


@measure("Capture Rate (Model)")
def m_capture(ctx):
    return divide(V("Stoppers Reached (Model)", ctx), V("First-Year Stops Test", ctx))


@measure("Expected Saves (Model)")
def m_saves(ctx):
    r = V("Stoppers Reached (Model)", ctx)
    return None if r is None else r * V("Save Rate Value", ctx)


@measure("Value Saved (Model)")
def m_value_saved(ctx):
    s, v = V("Expected Saves (Model)", ctx), V("Value per Saved Subscriber", ctx)
    return None if s is None or v is None else s * v


@measure("Net Value (Model)")
def m_net_model(ctx):
    return sub(V("Value Saved (Model)", ctx), V("Programme Cost", ctx))


@measure("Net Value (Random)")
def m_net_rand(ctx):
    r, v = V("Stoppers Reached (Random)", ctx), V("Value per Saved Subscriber", ctx)
    first = None if r is None or v is None else r * V("Save Rate Value", ctx) * v
    return sub(first, V("Programme Cost", ctx))


# ---------------------------------------------------------------- 10 Data Quality
@measure("Anonymous Orders")
def m_anon(ctx):
    return nz(V("Orders", ctx.keep("Orders[CustomerId]", {0})))


@measure("Zero-Value Orders")
def m_zero(ctx):
    mk = M.orders_mask(ctx)
    return int(M.O["IsZeroValue"].values[mk].astype("int64").sum())


@measure("Orders Without Census Zip")
def m_no_census(ctx):
    return nz(V("Orders", ctx.set("ZipCensus[zcta5]", {None})))


@measure("Unmatched Order Zips")
def m_unmatched(ctx):
    vis = M.visible(ctx, "Orders[ZipCode]")
    return len(vis - set(M.Z["zcta5"].values))


@measure("Excluded Lines (Not Profiled)")
def m_excluded(ctx):
    return nz(V("Order Lines", ctx.keep("Products[IsProfiled]", {0})))


@measure("Eligible Census Zips")
def m_elig(ctx):
    mk = M.census_mask(ctx)
    return int(M.Z["IsEligible"].values[mk].astype("int64").sum()) if mk.any() else None


@measure("Invalid Tenure Rows")
def m_invalid(ctx):
    mk = M.subs_mask(ctx)
    st = _count(mk)
    sv = int(M.s_valid[mk].sum()) if mk.any() else None
    return sub(st, sv)


# ---------------------------------------------------------------- 01 Narrative
@measure("Headline - Executive")
def m_h_exec(ctx):
    rev = V("Revenue", Ctx())
    return ("Revenue £" + FORMAT(float(rev) / 1000000, "#,0.0") + "M from " + FORMAT(V("Orders", Ctx()), "#,0")
            + " orders; first-year stop rate " + FORMAT(V("Overall Stop Rate Train", ctx), "0.0%")
            + " for 2004 starts. Best single-attribute churn model: " + V("Best Single-Key", ctx)
            + " (AUC " + FORMAT(V("Best Single-Key AUC", ctx), "0.000") + ").")


@measure("Headline - Look-Alike")
def m_h_la(ctx):
    g = V("Target Penetration Gap", ctx)
    return ("Zip " + V("Target Zip Code", ctx) + ": penetration " + FORMAT(V("Target Penetration", ctx), "0.00%") + " vs "
            + FORMAT(V("Target Neighbour Penetration (k=5)", ctx), "0.00%") + " implied by its 5 nearest look-alikes — "
            + ("under-penetrated: a growth prospect." if nz(g) < 0 else "at or above its look-alike potential."))


@measure("Headline - Profiling")
def m_h_prof(ctx):
    return ("The pre-2016 lookup predicts each zip's 2016 dominant product group correctly in " + FORMAT(V("Profiling Accuracy", ctx), "0.0%")
            + " of " + FORMAT(V("Profiling Zips Scored", ctx), "#,0") + " zips (baseline " + FORMAT(V("Profiling Majority Baseline", ctx), "0.0%")
            + ", kappa " + FORMAT(V("Profiling Kappa", ctx), "0.00") + ").")


@measure("Headline - Order Value")
def m_h_ov(ctx):
    return ("Average order value rose " + FORMAT(V("AOV LfL Growth %", ctx), "0.0%") + " Jan-Sep 2016 vs 2015; the "
            + selectedvalue(ctx, "Order Lookup Key[Order Key]", "Overall") + " lookup is off by "
            + FORMAT(V("AOV Prediction Bias %", ctx), "+0.0%;-0.0%") + " because value is drifting upward.")


@measure("Headline - Churn")
def m_h_churn(ctx):
    return ("The " + V("Selected Churn Key", ctx) + " lookup trained on 2004 predicts a " + FORMAT(V("Predicted Stop Rate (Selected Key)", ctx), "0.0%")
            + " first-year stop rate for 2005 starts (actual " + FORMAT(V("Stop Rate Test", ctx), "0.0%") + ") and ranks risk with AUC "
            + FORMAT(V("AUC (Selected Key)", ctx), "0.000") + ".")


@measure("Headline - Targeting")
def m_h_target(ctx):
    return ("Contacting the riskiest " + FORMAT(V("Contact % Value", ctx), "0%") + " of new starts reaches "
            + FORMAT(V("Stoppers Reached (Model)", ctx), "#,0") + " would-be stoppers (" + FORMAT(V("Targeting Lift", ctx), "0.00")
            + "x random) for a net value of " + FORMAT(V("Net Value (Model)", ctx), "£#,0;-£#,0") + ".")


# ---------------------------------------------------------------- 11 Helpers
@measure("Colour Alert")
def m_c_alert(ctx):
    return "#E60000"


@measure("Colour Positive")
def m_c_pos(ctx):
    return "#007C92"


@measure("Colour Neutral")
def m_c_neu(ctx):
    return "#4A4D4E"


@measure("Colour Penetration Gap")
def m_c_gap(ctx):
    return V("Colour Alert", ctx) if nz(V("Target Penetration Gap", ctx)) < 0 else V("Colour Positive", ctx)


@measure("Colour Net Value")
def m_c_net(ctx):
    return V("Colour Positive", ctx) if nz(V("Net Value (Model)", ctx)) >= 0 else V("Colour Alert", ctx)



# ================================================================ Phase 4: Python-fed measures (09, 12, 01)
def _py_rows(table, ctx, **keep):
    c = ctx
    for col, vals in keep.items():
        c = c.keep(f"{table}[{col}]", vals)
    return M.PY[table].loc[M.py_mask(table, c)]


def _sum(df, col):
    v = df[col].dropna()
    return float(v.sum()) if len(v) else None


def _cnt(df):
    return len(df) or None


@measure("Hypotheses Tested")
def m_hyp_tested(ctx):
    return _cnt(_py_rows("Hypothesis Results", ctx))


for _v, _n in (("Supported", "Hypotheses Supported"), ("Partly supported", "Hypotheses Partly Supported"), ("Rejected", "Hypotheses Rejected")):
    measure(_n)(lambda ctx, _v=_v: nz(_cnt(_py_rows("Hypothesis Results", ctx, Verdict={_v}))))


@measure("Hypothesis Verdict")
def m_hyp_verdict(ctx):
    return selectedvalue(ctx, "Hypothesis Results[Verdict]")


@measure("Hypothesis Evidence")
def m_hyp_evidence(ctx):
    return selectedvalue(ctx, "Hypothesis Results[Evidence]")


@measure("Verdict Colour")
def m_verdict_colour(ctx):
    return {"Supported": V("Colour Positive", ctx), "Partly supported": "#E69F00", "Rejected": V("Colour Alert", ctx)}.get(
        V("Hypothesis Verdict", ctx), V("Colour Neutral", ctx))


for _n in ("Result Value", "Result Value %", "Result Value \u00a3"):
    measure(_n)(lambda ctx: _sum(_py_rows("Model Results", ctx), "Value"))


@measure("Result Value 2")
def m_result_value2(ctx):
    return _sum(_py_rows("Model Results", ctx), "Value 2")


for _s, _n in (("AUC", "Model AUC (Python)"), ("AUC 95% CI low", "Model AUC CI Low"), ("AUC 95% CI high", "Model AUC CI High")):
    measure(_n)(lambda ctx, _s=_s: _sum(_py_rows("Model Results", ctx, **{"Result Set": {"Churn model leaderboard"}, "Series": {_s}}), "Value"))


def _leaderboard():
    mr = M.PY["Model Results"]
    return mr[(mr["Result Set"] == "Churn model leaderboard") & (mr["Series"] == "AUC")]


@measure("Best Model AUC (Python)")
def m_best_auc_py(ctx):
    return float(_leaderboard()["Value"].max())


@measure("Best Model (Python)")
def m_best_model_py(ctx):
    lb = _leaderboard()
    return max(lb.loc[lb["Value"] == lb["Value"].max(), "Item"])


@measure("Look-Alike Zips (Python)")
def m_za_zips(ctx):
    return _cnt(_py_rows("Zip Analytics", ctx))


@measure("Prospect Zips")
def m_prospects(ctx):
    return nz(_cnt(_py_rows("Zip Analytics", ctx, Prospect={1})))


@measure("Prospect Share")
def m_prospect_share(ctx):
    return divide(V("Prospect Zips", ctx), V("Look-Alike Zips (Python)", ctx))


@measure("Households At Stake")
def m_at_stake(ctx):
    return _sum(_py_rows("Zip Analytics", ctx, Prospect={1}), "HouseholdsAtStake")


@measure("Observed Penetration (Python)")
def m_obs_pen(ctx):
    d = _py_rows("Zip Analytics", ctx)
    return divide(None if d.empty else int(d["OrderingHouseholds"].sum()), None if d.empty else int(d["CensusHouseholds"].sum()))


@measure("Implied Penetration")
def m_impl_pen(ctx):
    d = _py_rows("Zip Analytics", ctx)
    if d.empty:
        return None
    return divide(float((d["ImpliedPenetration"] * d["CensusHouseholds"].astype("float64")).sum()), int(d["CensusHouseholds"].sum()))


@measure("Penetration Gap (Python)")
def m_pen_gap_py(ctx):
    return sub(V("Observed Penetration (Python)", ctx), V("Implied Penetration", ctx))


@measure("Retention Segments")
def m_segments(ctx):
    return _cnt(_py_rows("Segment Scores", ctx))


@measure("Segments To Contact")
def m_seg_contact(ctx):
    return nz(_cnt(_py_rows("Segment Scores", ctx, Contact={1})))


@measure("Starts In Contact Segments")
def m_starts_contact(ctx):
    d = _py_rows("Segment Scores", ctx, Contact={1})
    return int(d["Starts2005"].sum()) if len(d) else 0


@measure("Contact Share of Starts")
def m_contact_share(ctx):
    d = _py_rows("Segment Scores", ctx)
    return divide(V("Starts In Contact Segments", ctx), int(d["Starts2005"].sum()) if len(d) else None)


@measure("Realised Net Value (Contact Plan)")
def m_realised_plan(ctx):
    return _sum(_py_rows("Segment Scores", ctx, Contact={1}), "RealisedNet")


@measure("Expected Net Value (Contact Plan)")
def m_expected_plan(ctx):
    d = _py_rows("Segment Scores", ctx, Contact={1})
    return float((d["Starts2005"].astype("float64") * d["ExpectedNetPerContact"]).sum()) if len(d) else None


def _seg_weighted(ctx, col):
    d = _py_rows("Segment Scores", ctx)
    if d.empty:
        return None
    return divide(float((d["Starts2005"].astype("float64") * d[col]).sum()), int(d["Starts2005"].sum()))


@measure("Segment Predicted Risk")
def m_seg_risk(ctx):
    return _seg_weighted(ctx, "PredictedRisk")


@measure("Segment Actual Stop Rate")
def m_seg_actual(ctx):
    return _seg_weighted(ctx, "ActualStopRate")


@measure("Headline - Prospects")
def m_h_prospects(ctx):
    return (FORMAT(V("Prospect Zips", ctx), "#,0") + " prospect zips (" + FORMAT(V("Prospect Share", ctx), "0.0%")
            + " of look-alike zips) sit well below the penetration of their nearest look-alikes; reaching it would add "
            + FORMAT(V("Households At Stake", ctx), "#,0") + " ordering households.")


@measure("Headline - Retention Plan")
def m_h_plan(ctx):
    return ("Contact " + FORMAT(V("Segments To Contact", ctx), "0") + " of " + FORMAT(V("Retention Segments", ctx), "0") + " segments ("
            + FORMAT(V("Contact Share of Starts", ctx), "0%") + " of new starts): realised net value "
            + FORMAT(V("Realised Net Value (Contact Plan)", ctx), "\u00a3#,0;-\u00a3#,0") + " on 2005 starts at a \u00a320 offer and 20% save rate.")


@measure("Headline - Hypotheses")
def m_h_hyp(ctx):
    return (FORMAT(V("Hypotheses Supported", ctx), "0") + " of " + FORMAT(V("Hypotheses Tested", ctx), "0") + " hypotheses supported, "
            + FORMAT(V("Hypotheses Partly Supported", ctx), "0") + " partly supported, " + FORMAT(V("Hypotheses Rejected", ctx), "0")
            + " rejected under rules fixed before the analysis.")
