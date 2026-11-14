"""Rebuild _Data/raw/_manifest.csv for every offline extract (rows, columns, bytes, SHA-256).

Rows exclude the header line. Run: python _Data/build_manifest.py
"""
import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

RAW = Path(__file__).resolve().parent / "raw"


def describe(path: Path):
    sha = hashlib.sha256()
    rows = -1
    header = b""
    with open(path, "rb") as f:
        for i, line in enumerate(f):
            sha.update(line)
            if i == 0:
                header = line
            rows += 1
    cols = header.rstrip(b"\r\n").count(b"\t") + 1
    mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return {"table": path.stem, "file": path.name, "rows": rows, "columns": cols,
            "bytes": path.stat().st_size, "sha256": sha.hexdigest().upper(), "extracted_utc": mtime}


def main():
    recs = [describe(p) for p in sorted(RAW.glob("*.tsv"))]
    with open(RAW / "_manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(recs[0].keys()), quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(recs)
    for r in recs:
        print(f"{r['table']:12s} rows={r['rows']:>9,} cols={r['columns']:>3} bytes={r['bytes']:>11,}")


if __name__ == "__main__":
    main()
