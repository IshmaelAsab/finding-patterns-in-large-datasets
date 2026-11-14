"""Run the full reconciliation and write the audit outputs to _DaxValidation/results/."""
from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import reconcile as R

HERE = Path(__file__).resolve().parents[1]
RES = HERE / "results"

REMEDIATION_LOG = [
    # (phase, object, classification, finding, resolution)
    ("2", "pipeline: text columns", "Python engine defect",
     "VertiPaq compares and stores text case-insensitively; 15,596 raw zip spellings are 15,579 distinct values in the model (e.g. 'm5v' vs 'M5V').",
     "pipeline.canonical_text maps every case variant to the first spelling loaded."),
    ("2", "pipeline: bcp NUL marker", "Python engine defect",
     "The pandas C parser truncates strings at NUL, turning SQL empty strings (16,204 Customers[Gender]) into nulls.",
     "NUL is swapped for a private-use placeholder before parsing, then removed (empty string kept distinct from BLANK)."),
    ("2", "engine: unmatched customer keys", "Python engine defect",
     "Orders with CustomerId 0 mapped to NaN households; each NaN counted as a distinct household (+3,424).",
     "All related attributes are held as Python objects with None for BLANK."),
    ("2", "reference export: BLANK vs empty string", "Reference export defect",
     "BLANK and empty text were both written as an empty CSV field; pandas also coerced BLANK to NaN in integer columns.",
     "BLANK is written as \\N; results are read with object dtype."),
    ("4", "engine: Zip Analytics 1:1 bidirectional", "Python engine defect",
     "Census zips without a Zip Analytics row were dropped instead of sitting under Zip Analytics' blank row (Census Households, blank prospect row).",
     "Census rows carry Zip Analytics attributes with BLANK for unmatched zips, like order rows."),
    ("1", "Pred AOV - Month / Month x ZipCode", "DAX logic bug (fixed in Phase 1)",
     "[Orders Test] and [AOV Train] cleared Orders[OrderMonth], so the month key never reached the lookup (prediction 7x too high).",
     "Base measures no longer clear OrderMonth; re-tested in Phase 1 and reconciled here."),
    ("1", "Revenue PY / AOV PY", "DAX logic bug (fixed in Phase 1)",
     "Part-year 2016 was compared with all of 2015.", "PY window limited to dates up to the last order date; reconciled here."),
    ("1", "Households", "DAX performance (fixed in Phase 1)",
     "Bidirectional DISTINCTCOUNT per zip timed out at zip grain.", "Rewritten as COUNTROWS(SUMMARIZE(Orders, Customers[HouseholdId])) without blank; reconciled here."),
]


def run_all(queries=None, verbose=True):
    RES.mkdir(exist_ok=True)
    queries = queries or list(R.QUERY_SPECS)
    all_cells, issues, timing = [], [], []
    for q in queries:
        t0 = time.time()
        cells, row_issues = R.run_query(q)
        all_cells += cells
        issues += [{"query": q, "row": "|".join("" if k is None else str(k) for k in key), "issue": msg} for key, msg in row_issues]
        timing.append({"query": q, "seconds": round(time.time() - t0, 1)})
        if verbose:
            nf = sum(not c["pass"] for c in cells)
            print(f"{q:30s} cells={len(cells):6d} fail={nf:4d} row_issues={len(row_issues):3d} {timing[-1]['seconds']:7.1f}s")
    cells = pd.DataFrame(all_cells)
    return cells, pd.DataFrame(issues, columns=["query", "row", "issue"]), pd.DataFrame(timing)


def write_outputs(cells: pd.DataFrame, issues: pd.DataFrame, timing: pd.DataFrame):
    RES.mkdir(exist_ok=True)
    catalog = pd.read_csv(HERE / "reference" / "measures_catalog.csv")
    by_query = cells.groupby("query").agg(cells=("pass", "size"), passed=("pass", "sum")).reset_index()
    by_query["failed"] = by_query["cells"] - by_query["passed"]
    by_query = by_query.merge(timing, on="query", how="left")
    rows_issue = issues.groupby("query").size().rename("row_issues")
    by_query = by_query.merge(rows_issue, on="query", how="left").fillna({"row_issues": 0})
    by_query["row_issues"] = by_query["row_issues"].astype(int)
    by_query["pass_rate"] = by_query["passed"] / by_query["cells"]

    by_measure = cells.groupby("measure").agg(cells=("pass", "size"), passed=("pass", "sum"), grains=("query", "nunique"),
                                              max_abs_diff=("abs_diff", "max")).reset_index()
    by_measure["failed"] = by_measure["cells"] - by_measure["passed"]
    cov = catalog[["measure", "display_folder", "format_string"]].merge(by_measure, on="measure", how="left")
    cov[["cells", "passed", "failed", "grains"]] = cov[["cells", "passed", "failed", "grains"]].fillna(0).astype(int)
    cov["covered"] = cov["cells"] > 0
    cov["status"] = cov.apply(lambda r: "PASS" if r["covered"] and r["failed"] == 0 else ("NOT TESTED" if not r["covered"] else "FAIL"), axis=1)
    by_folder = cov.groupby("display_folder").agg(measures=("measure", "size"), passed=("status", lambda s: (s == "PASS").sum()),
                                                  cells=("cells", "sum")).reset_index()

    discrepancies = cells.loc[~cells["pass"]]
    by_query.to_csv(RES / "scorecard_by_query.csv", index=False)
    cov.to_csv(RES / "scorecard_by_measure.csv", index=False)
    by_folder.to_csv(RES / "scorecard_by_folder.csv", index=False)
    discrepancies.to_csv(RES / "discrepancy_log.csv", index=False)
    issues.to_csv(RES / "row_set_issues.csv", index=False)
    cells.to_csv(RES / "cell_results.csv.gz", index=False, compression="gzip")
    with open(RES / "remediation_log.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["phase", "object", "classification", "finding", "resolution"])
        w.writerows(REMEDIATION_LOG)
    summary = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
        "measures_in_model": int(len(catalog)),
        "measures_tested": int(cov["covered"].sum()),
        "measures_passed": int((cov["status"] == "PASS").sum()),
        "queries": int(len(by_query)),
        "cells_compared": int(len(cells)),
        "cells_failed": int(len(discrepancies)),
        "row_set_issues": int(len(issues)),
        "max_abs_diff": float(cells["abs_diff"].max(skipna=True)) if cells["abs_diff"].notna().any() else 0.0,
        "tolerance": f"abs <= {R.ABS_TOL} or rel <= {R.REL_TOL}",
        "result": "PASS" if len(discrepancies) == 0 and len(issues) == 0 and cov["covered"].all() else "FAIL",
    }
    (RES / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary, by_query, cov, by_folder
