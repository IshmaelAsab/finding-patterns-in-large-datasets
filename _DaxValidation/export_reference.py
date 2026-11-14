"""Export DAX reference results from the open Power BI Desktop model.

1. Copies the TMDL-derived measure catalogue (_staging/catalog) into reference/measures_catalog.*
2. Generates q00_total_all_measures (every measure at grand total) from the catalogue
3. Runs every block in queries.dax
4. Writes reference/<query>.csv (UTF-8; exact decimal strings) and reference/_manifest.csv
   (rows, columns, seconds, SHA-256, port, timestamp)

Run with Power BI Desktop open on PBIReport.pbip:
    py -3.12 _DaxValidation/export_reference.py            (all queries)
    py -3.12 _DaxValidation/export_reference.py q04_by_zip (named queries only)
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REF = HERE / "reference"
BLANK = "\\N"  # DAX BLANK, written distinctly from an empty string
sys.path.insert(0, str(HERE))
from daxval.adomd import Connection  # noqa: E402


def parse_queries(text: str) -> dict[str, tuple[str, str]]:
    blocks = re.split(r"^-- @query ", text, flags=re.M)[1:]
    out = {}
    for b in blocks:
        head, _, body = b.partition("\n")
        name, _, desc = head.partition("|")
        out[name.strip()] = (desc.strip(), body.strip())
    return out


def dax_string(s: str) -> str:
    return '"' + s.replace('"', '""') + '"'


def total_query(catalog: list[dict]) -> str:
    pairs = ",\n    ".join(f'{dax_string(m["measure"])}, [{m["measure"].replace("]", "]]")}]' for m in catalog)
    return f"EVALUATE\nROW (\n    {pairs}\n)"


def main(selected: list[str]):
    REF.mkdir(exist_ok=True)
    # refresh the catalogue from the saved TMDL, then copy it
    subprocess.run([sys.executable, str(ROOT / "_staging" / "extract_tmdl_catalog.py")], check=True)
    for f in ("measures_catalog.csv", "measures_catalog.json", "columns_catalog.csv", "tables_catalog.csv", "relationships.csv"):
        shutil.copy2(ROOT / "_staging" / "catalog" / f, REF / f)
    catalog = json.loads((REF / "measures_catalog.json").read_text(encoding="utf-8"))

    queries = {"q00_total_all_measures": ("Grand total of every measure (generated from the catalogue)", total_query(catalog))}
    queries.update(parse_queries((HERE / "queries.dax").read_text(encoding="utf-8")))
    (REF / "_generated_q00.dax").write_text(queries["q00_total_all_measures"][1], encoding="utf-8")
    if selected:
        queries = {k: v for k, v in queries.items() if k in selected}

    conn = Connection()
    manifest_path = REF / "_manifest.csv"
    manifest = {}
    if manifest_path.exists():
        with open(manifest_path, encoding="utf-8") as f:
            manifest = {r["query"]: r for r in csv.DictReader(f)}
    for name, (desc, dax) in queries.items():
        t0 = time.time()
        df = conn.query(dax)
        secs = time.time() - t0
        out = REF / f"{name}.csv"
        # first row of the file records the engine data type of each column
        types = df.attrs.get("types", {})
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(df.columns)
            w.writerow([f"#type:{types.get(c, '')}" for c in df.columns])
            for row in df.itertuples(index=False):
                w.writerow([BLANK if v is None else (repr(v) if isinstance(v, float) else v) for v in row])
        sha = hashlib.sha256(out.read_bytes()).hexdigest().upper()
        manifest[name] = {"query": name, "description": desc, "rows": len(df), "columns": len(df.columns),
                          "seconds": f"{secs:.1f}", "sha256": sha, "port": conn.port,
                          "exported_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")}
        print(f"{name:32s} rows={len(df):>6} cols={len(df.columns):>3} {secs:6.1f}s")
    conn.close()
    with open(manifest_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["query", "description", "rows", "columns", "seconds", "sha256", "port", "exported_utc"])
        w.writeheader()
        for k in sorted(manifest):
            w.writerow(manifest[k])


if __name__ == "__main__":
    main(sys.argv[1:])
