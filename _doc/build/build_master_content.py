"""Collect every fact the master documentation needs into _doc/build/master_content.json.

    py -3.12 _doc/build/build_master_content.py

Sources (all saved artefacts, nothing typed by hand):
  _staging/catalog/*              TMDL catalogue (run _staging/extract_tmdl_catalog.py first)
  PBIReport.SemanticModel         partitions (lineage) and parameters
  _DaxValidation/reference/q00    grand total of every measure, as exported from the model
  _DaxValidation/results          validation summary and scorecards
  _PythonNotebook/outputs         hypotheses, model results, data dictionary, manifest
  _Data/raw/_manifest.csv         offline extracts
  PBIReport.Report                pages and visual counts
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "master_content.json"
CAT = ROOT / "_staging" / "catalog"
DEF = ROOT / "PBIReport.SemanticModel" / "definition"


def records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records", force_ascii=False))


def q00_totals() -> dict:
    with open(ROOT / "_DaxValidation" / "reference" / "q00_total_all_measures.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    heads = [h.strip("[]") for h in rows[0]]
    vals = rows[-1]
    return {h: (None if v == "\\N" else v) for h, v in zip(heads, vals)}


def lineage() -> list[dict]:
    out = []
    for f in sorted((DEF / "tables").glob("*.tmdl")):
        txt = f.read_text(encoding="utf-8")
        table = f.stem
        src = re.findall(r'fnLoad(Tsv|Csv)\("([^"]+)"', txt)
        if src:
            kind = "Offline TSV (_Data\\raw)" if src[0][0] == "Tsv" else "Python output CSV (_PythonNotebook\\outputs)"
            out.append({"table": table, "source": src[0][1], "via": f"fnLoad{src[0][0]}", "kind": kind})
        elif "partition" in txt and "= calculated" in txt:
            out.append({"table": table, "source": "DAX calculated table", "via": "DAX", "kind": "Calculated (helper / What-if)"})
        elif "stg" in txt:
            m = re.search(r"Source = (stg\w+)", txt)
            out.append({"table": table, "source": m.group(1) if m else "staging query", "via": "Power Query", "kind": "Offline TSV via staging query"})
        else:
            out.append({"table": table, "source": "-", "via": "-", "kind": "Measures home table" if table == "_Measures" else "Other"})
    return out


def expressions() -> list[dict]:
    txt = (DEF / "expressions.tmdl").read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"^expression (\w+) =", txt, flags=re.M):
        name = m.group(1)
        block = txt[m.end(): txt.find("\nexpression ", m.end()) if txt.find("\nexpression ", m.end()) > 0 else len(txt)]
        role = {"DataFolder": "Parameter: folder holding the offline extracts (_Data\\raw)",
                "PythonOutputFolder": "Parameter: folder holding the notebook exports (_PythonNotebook\\outputs)",
                "fnLoadTsv": "Function: loads a UTF-8 TSV with headers, typed with the en-US culture; empty field -> null",
                "fnLoadCsv": "Function: loads a UTF-8 CSV (quoted fields) typed with the en-US culture",
                }.get(name, "Staging query: one file per query so the formula firewall never combines sources")
        out.append({"name": name, "role": role, "is_parameter": "IsParameterQuery" in block})
    return out


def report_pages() -> list[dict]:
    pages_dir = ROOT / "PBIReport.Report" / "definition" / "pages"
    order = json.loads((pages_dir / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    out = []
    for pid in order:
        pj = json.loads((pages_dir / pid / "page.json").read_text(encoding="utf-8"))
        vis = list((pages_dir / pid / "visuals").glob("*/visual.json"))
        types: dict[str, int] = {}
        for v in vis:
            t = json.loads(v.read_text(encoding="utf-8"))["visual"]["visualType"]
            types[t] = types.get(t, 0) + 1
        out.append({"name": pj["displayName"], "hidden": pj.get("visibility") == "HiddenInViewMode",
                    "drillthrough": "pageBinding" in pj, "visuals": len(vis), "types": types})
    return out


def main():
    measures = pd.read_csv(CAT / "measures_catalog.csv")
    columns = pd.read_csv(CAT / "columns_catalog.csv")
    tables = pd.read_csv(CAT / "tables_catalog.csv")
    rels = pd.read_csv(CAT / "relationships.csv")
    raw_man = pd.read_csv(ROOT / "_Data" / "raw" / "_manifest.csv")
    py_man = pd.read_csv(ROOT / "_PythonNotebook" / "outputs" / "_manifest.csv")
    dd = pd.read_csv(ROOT / "_PythonNotebook" / "outputs" / "data_dictionary.csv")
    hyp = pd.read_csv(ROOT / "_PythonNotebook" / "outputs" / "hypothesis_results.csv")
    mr = pd.read_csv(ROOT / "_PythonNotebook" / "outputs" / "model_results.csv")
    seg = pd.read_csv(ROOT / "_PythonNotebook" / "outputs" / "segment_scores.csv")
    zips = pd.read_csv(ROOT / "_PythonNotebook" / "outputs" / "zip_analytics.csv", dtype={"ZipCode": str})
    val = json.loads((ROOT / "_DaxValidation" / "results" / "summary.json").read_text(encoding="utf-8"))
    val_folder = pd.read_csv(ROOT / "_DaxValidation" / "results" / "scorecard_by_folder.csv")
    val_query = pd.read_csv(ROOT / "_DaxValidation" / "results" / "scorecard_by_query.csv")
    remed = pd.read_csv(ROOT / "_DaxValidation" / "results" / "remediation_log.csv")

    lb = mr[mr.result_set == "Churn model leaderboard"].pivot_table(index="item", columns="series", values="value").reset_index()
    lb = lb.sort_values("AUC", ascending=False)
    netv = mr[mr.result_set == "Retention net value"]
    best_net = netv.loc[netv.groupby("series")["value"].idxmax()][["series", "item", "value"]]
    sens = mr[mr.result_set == "Retention sensitivity"][["item", "series", "value", "value2"]]
    lr = mr[mr.result_set == "Naive Bayes likelihood ratios"][["series", "item", "value"]]
    ovs = mr[mr.result_set == "Order-value lookup scorecard"].pivot_table(index="item", columns="series", values="value").reset_index()
    acc_vol = mr[mr.result_set == "Profiling accuracy by volume"][["item", "value", "value2"]]
    top_prospects = zips[zips.Prospect == 1].sort_values("HouseholdsAtStake", ascending=False).head(10)[
        ["ZipCode", "ZIPName", "Stab", "Penetration", "ImpliedPenetration", "HouseholdsAtStake"]]
    top_segments = seg[seg.Contact == 1].sort_values("Priority").head(10)[
        ["Priority", "Market", "Channel", "RatePlan", "FeeBand", "Starts2005", "PredictedRisk", "ActualStopRate", "ExpectedNetPerContact", "RealisedNet"]]

    content = {
        "totals": q00_totals(),
        "measures": records(measures[["measure", "display_folder", "format_string", "description", "expression"]]),
        "columns": records(columns[["table", "column", "data_type", "kind", "format_string", "sort_by", "is_hidden", "description"]]),
        "tables": records(tables),
        "relationships": records(rels),
        "lineage": lineage(),
        "expressions": expressions(),
        "raw_manifest": records(raw_man[["table", "file", "rows", "columns", "bytes", "sha256"]]),
        "py_manifest": records(py_man[["file", "rows", "columns", "bytes", "sha256"]]),
        "data_dictionary": records(dd),
        "hypotheses": records(hyp),
        "validation": val,
        "validation_folders": records(val_folder),
        "validation_queries": records(val_query[["query", "cells", "passed", "failed"]]),
        "remediation": records(remed),
        "leaderboard": records(lb),
        "best_net": records(best_net),
        "sensitivity": records(sens),
        "likelihood_ratios": records(lr),
        "order_value_scorecard": records(ovs),
        "accuracy_by_volume": records(acc_vol),
        "top_prospects": records(top_prospects),
        "top_segments": records(top_segments),
        "segments": {"total": int(len(seg)), "contact": int(seg.Contact.sum()), "starts": int(seg.Starts2005.sum()),
                     "contact_starts": int(seg.loc[seg.Contact == 1, "Starts2005"].sum()),
                     "realised": float(seg.loc[seg.Contact == 1, "RealisedNet"].sum())},
        "zips": {"lookalike": int(len(zips)), "prospects": int(zips.Prospect.sum()), "at_stake": int(round(zips.loc[zips.Prospect == 1, "HouseholdsAtStake"].sum()))},
        "pages": report_pages(),
        "measure_folders": records(measures.groupby("display_folder").size().rename("measures").reset_index()),
    }
    OUT.write_text(json.dumps(content, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {OUT} | measures {len(measures)} | columns {len(columns)} | tables {len(tables)} | pages {len(content['pages'])}")


if __name__ == "__main__":
    main()
