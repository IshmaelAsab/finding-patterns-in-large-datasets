"""Rebuild every semantic-model table from the offline extracts with the model's Power Query rules.

Mirrors PBIReport.SemanticModel (expressions.tmdl + table partitions):
  fnLoadTsv  : tab-separated UTF-8 with header; keep listed columns; "" -> null; bcp NUL marker -> ""
               (removed from text); typed with en-US culture.
  Currency.Type columns are held as exact integers in units of 1/10,000 (Fixed Decimal, 4 dp).
  Added Power Query columns and the static look-alike columns of ZipCensus are reproduced step by step.
Calculated (DAX) helper tables are rebuilt here too.

Usage:
    from daxval.pipeline import build
    m = build()            # dict of DataFrames, cached as parquet in _DaxValidation/_cache
"""
from __future__ import annotations

import csv
import io
import math
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
RAW = HERE.parent / "_Data" / "raw"
CACHE = HERE / "_cache"
NUL = "\x00"
MARK = ""  # placeholder for NUL while parsing
SCALE = 10_000  # Fixed Decimal scale

# column specs: name -> type (text | int | number | date | currency)
SPECS = {
    "Calendar": {"Date": "date", "ISO": "text", "datenum": "int", "DOW": "text", "DOWint": "int", "Year": "int",
                 "Month": "int", "DOM": "int", "MonthAbbr": "text", "DOY": "int", "NumHolidays": "int",
                 "HolidayName": "text", "HolidayType": "text"},
    "Campaigns": {"CampaignId": "int", "CampaignName": "text", "Channel": "text", "Discount": "int", "FreeShppingFlag": "text"},
    "Customers": {"CustomerId": "int", "HouseholdId": "int", "Gender": "text"},
    "OrderLines": {"OrderLineId": "int", "OrderId": "int", "ProductId": "int", "ShipDate": "date", "BillDate": "date",
                   "UnitPrice": "currency", "NumUnits": "int", "TotalPrice": "currency"},
    "Orders": {"OrderId": "int", "CustomerId": "int", "CampaignId": "int", "OrderDate": "date", "City": "text", "State": "text",
               "ZipCode": "text", "PaymentType": "text", "TotalPrice": "currency", "NumOrderLines": "int", "NumUnits": "int"},
    "Products": {"ProductId": "int", "Name": "text", "GroupCode": "text", "GroupName": "text", "IsInStock": "text", "FullPrice": "currency"},
    "Subscribers": {"SubscriberId": "int", "RatePlan": "text", "MonthlyFee": "number", "Market": "text", "Channel": "text",
                    "StartDate": "date", "StopDate": "date", "StopType": "text", "Tenure": "int", "IsActive": "int"},
    "ZipCensus": {"state": "text", "zcta5": "text", "ZIPName": "text", "County": "text", "Stab": "text", "Latitude": "number",
                  "Longitude": "number", "LandSQMI": "number", "TotPop": "int", "TotHHs": "int", "MedianAge": "number",
                  "pctUnder18": "number", "pctOver65": "number", "pctWhite1": "number", "MedianHHInc": "currency",
                  "AvgHHInc": "currency", "MedianFamInc": "currency", "pctBachelorsormore": "number", "pctForeignBorn": "number",
                  "pctOwnerOcc": "number", "pctRenterOcc": "number", "MedianHValue": "currency"},
    "ZipCounty": {"ZipCode": "text", "Latitude": "number", "Longitude": "number", "POName": "text", "ZipClass": "text",
                  "CountyFIPS": "text", "State": "text", "CountyName": "text", "CountyPop": "int", "Countyhu": "int",
                  "CountyLandAreaMiles": "number", "CountyWaterAreaMiles": "number"},
}


def _to_currency(s: pd.Series) -> pd.Series:
    """Exact Fixed Decimal (4 dp) as Int64 units of 1/10,000 (Power Query Currency.Type rounds half to even)."""
    def conv(v):
        if v is None:
            return pd.NA
        d = Decimal(v).quantize(Decimal("0.0001"))  # default context rounding = ROUND_HALF_EVEN
        return int(d * SCALE)
    return s.map(conv).astype("Int64")


def canonical_text(s: pd.Series) -> pd.Series:
    """VertiPaq stores text case-insensitively: every case variant takes the first spelling loaded."""
    first = {}
    for v in s.values:
        if isinstance(v, str):
            first.setdefault(v.casefold(), v)
    if all(first[v.casefold()] == v for v in first.values()) and len(first) == s.dropna().nunique():
        return s
    return s.map(lambda v: first[v.casefold()] if isinstance(v, str) else v)


def load_tsv(file_name: str, spec: dict[str, str]) -> pd.DataFrame:
    """fnLoadTsv equivalent."""
    path = RAW / file_name
    raw = path.read_bytes()
    if b"\x00" in raw:
        # the C parser truncates strings at NUL, so swap the bcp NUL marker for a private-use placeholder first
        src = io.StringIO(raw.decode("utf-8").replace(NUL, MARK))
    else:
        src = io.BytesIO(raw)
    del raw
    df = pd.read_csv(src, sep="\t", dtype=str, keep_default_na=False, na_filter=False,
                     quoting=csv.QUOTE_NONE, usecols=list(spec), encoding="utf-8", engine="c")
    df = df[list(spec)]
    out = {}
    for col, typ in spec.items():
        s = df[col]
        s = s.where(s != "", None)                      # "" -> null
        s = s.map(lambda v: v.replace(MARK, "") if isinstance(v, str) and MARK in v else v)  # NUL marker -> removed
        if typ == "text":
            out[col] = canonical_text(s.astype(object))
        elif typ == "int":
            out[col] = pd.to_numeric(s, errors="raise").astype("Int64")
        elif typ == "number":
            out[col] = pd.to_numeric(s, errors="raise").astype("float64")
        elif typ == "date":
            out[col] = pd.to_datetime(s, format="%Y-%m-%d", errors="raise")
        elif typ == "currency":
            out[col] = _to_currency(s)
        else:
            raise ValueError(typ)
    return pd.DataFrame(out)


# ------------------------------------------------------------------ tables ----
def t_calendar():
    c = load_tsv("Calendar.tsv", SPECS["Calendar"])
    c["Year Month"] = c["Year"].astype(str) + "-" + c["Month"].astype(str).str.zfill(2)
    c["YearMonthKey"] = (c["Year"] * 100 + c["Month"]).astype("Int64")
    return c


def t_orders():
    o = load_tsv("Orders.tsv", SPECS["Orders"])
    o["OrderYear"] = o["OrderDate"].dt.year.astype("Int64")
    o["OrderMonth"] = o["OrderDate"].dt.month.astype("Int64")
    o["IsJanSep"] = (o["OrderMonth"] <= 9).astype("Int64")
    o["IsZeroValue"] = (o["TotalPrice"].fillna(-1) == 0).astype("Int64")
    return o


def t_products():
    p = load_tsv("Products.tsv", SPECS["Products"])
    g = p["GroupName"]
    p["IsProfiled"] = np.where(g.isna() | g.isin(["FREEBIE", "#N/A"]), 0, 1)
    p["IsProfiled"] = p["IsProfiled"].astype("Int64")
    return p


def t_subscribers():
    s = load_tsv("Subscribers.tsv", SPECS["Subscribers"])
    s["StartYear"] = s["StartDate"].dt.year.astype("Int64")
    s["StartMonth"] = s["StartDate"].dt.month.astype("Int64")
    s["Is1YrStop"] = (s["Tenure"].notna() & (s["Tenure"].fillna(10**9) < 365) & s["StopType"].notna()).astype("Int64")
    sy = s["StartYear"].fillna(0).astype("int64")
    s["ModelSet"] = np.where(sy == 2004, "Train 2004", np.where(sy == 2005, "Test 2005", "Other"))
    s["ModelSetSort"] = pd.Series(np.where(sy == 2004, 1, np.where(sy == 2005, 2, 3)), index=s.index).astype("Int64")
    f = s["MonthlyFee"]
    band = np.select([f.isna(), f < 30, f < 40, f < 50, f < 70, f < 100], [0, 1, 2, 3, 4, 5], default=6)
    s["FeeBandSort"] = pd.Series(band, index=s.index).astype("Int64")
    names = ["Unknown", "Under £30", "£30-39", "£40-49", "£50-69", "£70-99", "£100+"]
    s["FeeBand"] = s["FeeBandSort"].map(lambda k: names[int(k)])
    end = s["StopDate"].fillna(pd.Timestamp("2006-12-28"))
    days = (end - s["StartDate"]).dt.days
    valid = s["StartDate"].notna() & s["Tenure"].notna() & (s["Tenure"].fillna(-1) >= 0) & (s["Tenure"] == days)
    s["TenureValid"] = valid.fillna(False).astype("Int64")
    s["ModelSet"] = s["ModelSet"].astype(object)
    return s


def t_customers():
    return load_tsv("Customers.tsv", SPECS["Customers"])


def t_zipcounty():
    z = load_tsv("ZipCounty.tsv", SPECS["ZipCounty"])
    for c in ("CountyFIPS", "ZipClass"):
        z[c] = z[c].map(lambda v: v.strip() if isinstance(v, str) else v)
    return z


def t_zipcensus(orders: pd.DataFrame, customers: pd.DataFrame):
    """stgCensus + stgZipHouseholds + ZipCensus partition."""
    z = load_tsv("ZipCensus.tsv", SPECS["ZipCensus"])
    z["IsEligible"] = ((z["TotHHs"].notna()) & (z["TotHHs"].fillna(0) >= 1000)).astype("Int64")
    ok = orders.loc[(orders["CustomerId"] != 0) & orders["ZipCode"].notna(), ["CustomerId", "ZipCode"]]
    j = ok.merge(customers[["CustomerId", "HouseholdId"]], on="CustomerId", how="inner")
    pairs = j.loc[j["HouseholdId"].notna(), ["ZipCode", "HouseholdId"]].drop_duplicates()
    hh = pairs.groupby("ZipCode").size().rename("OrderHH").reset_index()
    z = z.merge(hh, how="left", left_on="zcta5", right_on="ZipCode").drop(columns=["ZipCode"])
    z["LA Households"] = z["OrderHH"].where((z["IsEligible"] == 1) & z["OrderHH"].notna() & (z["OrderHH"] > 0)).astype("Int64")
    z = z.drop(columns=["OrderHH"])
    z["Is Look-Alike Set"] = z["LA Households"].notna().astype("Int64")
    inset = z["Is Look-Alike Set"] == 1
    z["LA Penetration"] = np.where(inset, z["LA Households"].astype("float64") / z["TotHHs"].astype("float64"), np.nan)
    members = z.loc[inset]
    n = len(members)
    q, r = n // 3, n % 3
    inc = members["MedianHHInc"].astype("float64") / SCALE
    inc_mean = inc.dropna().mean()  # List.Average ignores nulls
    inc_sd = inc.dropna().std(ddof=1)
    col = members["pctBachelorsormore"]
    col_mean = col.dropna().mean()
    col_sd = col.dropna().std(ddof=1)
    # competition rank, descending
    rank = members["LA Penetration"].rank(method="min", ascending=False).astype("int64")
    z["LA Rank"] = pd.Series(pd.NA, index=z.index, dtype="Int64")
    z.loc[inset, "LA Rank"] = rank.values

    def tert(k):
        if pd.isna(k):
            return pd.NA
        k = int(k)
        return math.ceil(k / (q + 1)) if k <= r * (q + 1) else r + math.ceil((k - r * (q + 1)) / q)

    z["LA Tertile"] = z["LA Rank"].map(tert).astype("Int64")
    z["LA Income Z"] = np.where(inset & z["MedianHHInc"].notna(), (z["MedianHHInc"].astype("float64") / SCALE - inc_mean) / inc_sd, np.nan)
    z["LA College Z"] = np.where(inset & z["pctBachelorsormore"].notna(), (z["pctBachelorsormore"] - col_mean) / col_sd, np.nan)
    z.attrs["la_stats"] = {"n": n, "inc_mean": inc_mean, "inc_sd": inc_sd, "col_mean": col_mean, "col_sd": col_sd}
    return z


def helper_tables(z: pd.DataFrame, orders: pd.DataFrame):
    groups = ["APPAREL", "ARTWORK", "BOOK", "CALENDAR", "GAME", "OCCASION", "OTHER"]
    zips_with_orders = set(orders["ZipCode"].dropna())
    tz = z.loc[(z["IsEligible"] == 1) & z["zcta5"].isin(zips_with_orders), ["zcta5", "ZIPName", "Stab"]]
    return {
        "Contact %": pd.DataFrame({"Contact %": [v / 20 for v in range(1, 21)]}),
        "Offer Cost": pd.DataFrame({"Offer Cost": list(range(0, 101, 5))}),
        "Save Rate": pd.DataFrame({"Save Rate": [v / 40 for v in range(0, 21)]}),
        "Value Months": pd.DataFrame({"Value Months": list(range(3, 37, 3))}),
        "Target Zip": pd.DataFrame({"Target Zip": tz["zcta5"].values,
                                    "Target Label": (tz["zcta5"] + " - " + tz["ZIPName"].fillna(tz["Stab"])).values}),
        "Predicted Group": pd.DataFrame({"Predicted Group": groups}),
        "Actual Group": pd.DataFrame({"Actual Group": groups}),
        "Churn Lookup Key": pd.DataFrame({"Lookup Key": ["Channel", "Market", "RatePlan", "MonthlyFee", "Start Month"]}),
        "Order Lookup Key": pd.DataFrame({"Order Key": ["Overall", "State", "ZipCode", "Channel", "Month", "PaymentType",
                                                        "Month x ZipCode", "Channel x Payment x Gender"]}),
    }


PY_OUT = HERE.parent / "_PythonNotebook" / "outputs"
PY_SPECS = {
    "Zip Analytics": ("zip_analytics.csv", {
        "ZipCode": "text", "Stab": "text", "ZIPName": "text", "CensusHouseholds": "int", "OrderingHouseholds": "int",
        "Penetration": "number", "PenetrationRank": "int", "TertileLabel": "text", "TertileSort": "int", "MedianHHIncome": "number",
        "CollegeShare": "number", "IncomeZ": "number", "CollegeZ": "number", "ImpliedPenetration": "number", "Residual": "number",
        "StdResidual": "number", "Prospect": "int", "ProspectLabel": "text", "ProspectSort": "int", "HouseholdsAtStake": "number",
        "SegmentId": "number", "SegmentLabel": "text", "SegmentSort": "int", "PredictedGroup": "text", "ActualGroup": "text",
        "Correct": "number", "VolumeBand": "text", "VolumeBandSort": "int", "PreLines": "number", "PostLines": "number"}, {}),
    "Segment Scores": ("segment_scores.csv", {
        "SegmentKey": "text", "Market": "text", "Channel": "text", "RatePlan": "text", "FeeBand": "text", "Starts2005": "int",
        "PredictedRisk": "number", "ActualStopRate": "number", "AvgMonthlyFee": "number", "ExpectedNetPerContact": "number",
        "RealisedNet": "number", "Contact": "int", "ContactLabel": "text", "ContactSort": "int", "Priority": "int"}, {}),
    "Model Results": ("model_results.csv", {
        "result_set": "text", "item": "text", "item_sort": "int", "series": "text", "series_sort": "int", "value": "number",
        "value2": "number", "note": "text"},
        {"result_set": "Result Set", "item": "Item", "item_sort": "Item Sort", "series": "Series", "series_sort": "Series Sort",
         "value": "Value", "value2": "Value 2", "note": "Note"}),
    "Hypothesis Results": ("hypothesis_results.csv", {
        "id": "text", "sort": "int", "pillar": "text", "hypothesis": "text", "decision_rule": "text", "evidence": "text",
        "effect": "number", "ci_low": "number", "ci_high": "number", "verdict": "text", "verdict_sort": "int", "caveat": "text",
        "notebook": "text"},
        {"id": "Hypothesis Id", "sort": "Hypothesis Sort", "pillar": "Pillar", "hypothesis": "Hypothesis", "decision_rule": "Decision Rule",
         "evidence": "Evidence", "effect": "Effect", "ci_low": "CI Low", "ci_high": "CI High", "verdict": "Verdict",
         "verdict_sort": "Verdict Sort", "caveat": "Caveat", "notebook": "Notebook"}),
}


def python_tables() -> dict:
    """fnLoadCsv equivalent for the Python exports (comma, quoted fields, "" -> null, en-US typing, renames)."""
    out = {}
    for table, (file, spec, rename) in PY_SPECS.items():
        df = pd.read_csv(PY_OUT / file, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")
        cols = {}
        for col, typ in spec.items():
            s = df[col].where(df[col] != "", None)
            if typ == "text":
                cols[col] = canonical_text(s.astype(object))
            elif typ == "int":
                cols[col] = pd.to_numeric(s).astype("Int64")
            else:
                cols[col] = pd.to_numeric(s).astype("float64")
        out[table] = pd.DataFrame(cols).rename(columns=rename)
    return out


def build(use_cache: bool = True) -> dict:
    CACHE.mkdir(exist_ok=True)
    names = ["Calendar", "Campaigns", "Customers", "OrderLines", "Orders", "Products", "Subscribers", "ZipCensus", "ZipCounty"]
    if use_cache and all((CACHE / f"{n}.parquet").exists() for n in names):
        m = {n: pd.read_parquet(CACHE / f"{n}.parquet") for n in names}
    else:
        m = {
            "Calendar": t_calendar(),
            "Campaigns": load_tsv("Campaigns.tsv", SPECS["Campaigns"]),
            "Customers": t_customers(),
            "OrderLines": load_tsv("OrderLines.tsv", SPECS["OrderLines"]),
            "Orders": t_orders(),
            "Products": t_products(),
            "Subscribers": t_subscribers(),
            "ZipCounty": t_zipcounty(),
        }
        m["ZipCensus"] = t_zipcensus(m["Orders"], m["Customers"])
        for n in names:
            m[n].to_parquet(CACHE / f"{n}.parquet", index=False)
    m.update(helper_tables(m["ZipCensus"], m["Orders"]))
    s = m["Subscribers"]
    # DAX calculated column Subscribers[SegmentKey] (Phase 4); BLANK parts concatenate as empty text
    s["SegmentKey"] = (s["Market"].fillna("") + "|" + s["Channel"].fillna("") + "|" + s["RatePlan"].fillna("") + "|" + s["FeeBand"].fillna(""))
    if PY_OUT.exists():
        m.update(python_tables())
    return m


def row_counts(m: dict) -> pd.DataFrame:
    return pd.DataFrame([{"table": k, "rows": len(v), "columns": v.shape[1]} for k, v in m.items()])
