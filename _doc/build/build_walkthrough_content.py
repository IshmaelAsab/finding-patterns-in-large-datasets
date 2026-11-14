"""Profile each offline extract for the 'About the data' pages of the decision-science walkthrough.

    py -3.12 _doc/build/build_walkthrough_content.py  ->  _doc/build/walkthrough_content.json
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "_Data" / "raw"
OUT = Path(__file__).resolve().parent / "walkthrough_content.json"

SPEC = {  # table: (columns shown in the sample, date column for coverage)
    "Orders": (["OrderId", "CustomerId", "CampaignId", "OrderDate", "State", "ZipCode", "PaymentType", "TotalPrice", "NumUnits"], "OrderDate"),
    "OrderLines": (["OrderLineId", "OrderId", "ProductId", "ShipDate", "UnitPrice", "NumUnits", "TotalPrice"], "ShipDate"),
    "Products": (["ProductId", "Name", "GroupCode", "GroupName", "IsInStock", "FullPrice"], None),
    "Customers": (["CustomerId", "HouseholdId", "Gender"], None),
    "Campaigns": (["CampaignId", "CampaignName", "Channel", "Discount", "FreeShppingFlag"], None),
    "Subscribers": (["SubscriberId", "RatePlan", "MonthlyFee", "Market", "Channel", "StartDate", "StopDate", "StopType", "Tenure"], "StartDate"),
    "ZipCensus": (["zcta5", "ZIPName", "Stab", "TotHHs", "MedianHHInc", "pctBachelorsormore", "MedianAge"], None),
    "ZipCounty": (["ZipCode", "POName", "State", "CountyName", "CountyPop"], None),
    "Calendar": (["Date", "Year", "Month", "DOW", "HolidayName"], "Date"),
}


def main():
    man = pd.read_csv(RAW / "_manifest.csv").set_index("table")
    out = {}
    for t, (cols, dcol) in SPEC.items():
        f = RAW / man.loc[t, "file"]
        usecols = list(dict.fromkeys(cols + ([dcol] if dcol else [])))
        df = pd.read_csv(f, sep="\t", usecols=lambda c: c in usecols, dtype=str, keep_default_na=False, encoding="utf-8")
        info = {"rows": int(man.loc[t, "rows"]), "columns": int(man.loc[t, "columns"]), "file": man.loc[t, "file"],
                "sample_cols": [c for c in cols if c in df.columns]}
        if dcol:
            d = pd.to_datetime(df[dcol].replace({"": None, "\x00": None}), errors="coerce")
            info["from"], info["to"] = str(d.min().date()), str(d.max().date())
        sample = df.sample(3, random_state=7) if len(df) > 3 else df
        info["sample"] = sample[info["sample_cols"]].replace({"\x00": ""}).values.tolist()
        out[t] = info
        print(t, info["rows"], info.get("from"), info.get("to"))
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
