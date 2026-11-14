"""Reading and writing data layers and exports, with checksummed manifests."""
from __future__ import annotations

import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .config import DATA, DAXREF, OUT


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _update_manifest(folder: Path, path: Path, df: pd.DataFrame):
    man = folder / "_manifest.csv"
    rows = {}
    if man.exists():
        with open(man, encoding="utf-8") as f:
            rows = {r["file"]: r for r in csv.DictReader(f)}
    rows[path.name] = {"file": path.name, "rows": len(df), "columns": df.shape[1], "bytes": path.stat().st_size,
                       "sha256": sha256(path), "written_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")}
    with open(man, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["file", "rows", "columns", "bytes", "sha256", "written_utc"])
        w.writeheader()
        for k in sorted(rows):
            w.writerow(rows[k])


def write_layer(df: pd.DataFrame, name: str) -> Path:
    p = DATA / f"{name}.parquet"
    df.to_parquet(p, index=False)
    _update_manifest(DATA, p, df)
    return p


def read_layer(name: str, columns=None) -> pd.DataFrame:
    return pd.read_parquet(DATA / f"{name}.parquet", columns=columns)


def write_export(df: pd.DataFrame, name: str) -> Path:
    """UTF-8 CSV with ISO dates for Power BI (decimal point, no index)."""
    p = OUT / f"{name}.csv"
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
    out.to_csv(p, index=False, encoding="utf-8", lineterminator="\n")
    _update_manifest(OUT, p, out)
    return p


def dax_reference(query: str) -> pd.DataFrame:
    """Read a Phase 2 DAX reference export (row 2 holds engine types; \\N = BLANK)."""
    df = pd.read_csv(DAXREF / f"{query}.csv", skiprows=[1], na_values=["\\N"], keep_default_na=False, dtype=str)
    df.columns = [c.strip("[]") if c.startswith("[") else c for c in df.columns]
    return df
