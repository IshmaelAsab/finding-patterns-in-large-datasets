"""Parse the saved semantic model TMDL (not the live model) into catalogues.

Outputs (UTF-8 CSV + JSON) in _staging/catalog/:
  measures_catalog.csv/.json  - name, folder, format, description, DAX expression
  columns_catalog.csv         - table, column, data type, kind (data/calculated), source, folder, description
  tables_catalog.csv          - table, kind (M / calculated), column and measure counts, description
  relationships.csv           - from, to, active, cross-filter

Run:  python _staging/extract_tmdl_catalog.py
"""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEF = ROOT / "PBIReport.SemanticModel" / "definition"
OUT = ROOT / "_staging" / "catalog"


def unquote(name: str) -> str:
    name = name.strip()
    if name.startswith("'") and name.endswith("'"):
        name = name[1:-1].replace("''", "'")
    return name


def indent(line: str) -> int:
    return len(line) - len(line.lstrip("\t"))


def parse_table(path: Path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    table = {"name": None, "description": "", "kind": "", "columns": [], "measures": []}
    doc = []  # pending /// description lines
    obj = None
    mode = None  # 'expr' while collecting a multi-line expression
    expr_indent = 0
    i = 0
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        lvl = indent(raw)
        if mode == "expr":
            # multi-line expressions are indented two levels below the object; properties one level
            if s == "" or lvl >= expr_indent + 2:
                obj["expression"].append(raw.strip("\t") if s else "")
                i += 1
                continue
            mode = None
            obj["expression"] = "\n".join(obj["expression"]).strip()
        if s.startswith("///"):
            doc.append(s[3:].strip())
        elif lvl == 0 and s.startswith("table "):
            table["name"] = unquote(s[6:])
            table["description"] = " ".join(doc)
            doc = []
        elif lvl == 1 and (s.startswith("measure ") or s.startswith("column ")):
            kind = "measure" if s.startswith("measure ") else "column"
            body = s[len(kind) + 1:]
            m = re.match(r"^('(?:[^']|'')+'|[^=]+?)\s*(=\s*(.*))?$", body)
            name = unquote(m.group(1))
            obj = {"kind": kind, "name": name, "description": " ".join(doc), "props": {}, "expression": []}
            doc = []
            (table["measures"] if kind == "measure" else table["columns"]).append(obj)
            if m.group(2) is not None:
                first = (m.group(3) or "").strip()
                obj["calculated"] = True
                if first and first != "```":
                    obj["expression"].append(first)
                mode, expr_indent = "expr", 1
        elif lvl == 1 and s.startswith("partition "):
            obj = None
            table["kind"] = "calculated" if "= calculated" in s else "M"
        elif lvl == 2 and obj is not None and ":" in s and not s.startswith("annotation"):
            k, v = s.split(":", 1)
            obj["props"][k.strip()] = v.strip()
        elif lvl <= 1 and s and not s.startswith("///"):
            obj = None if not (s.startswith("measure ") or s.startswith("column ")) else obj
            doc = []
        i += 1
    if mode == "expr" and obj is not None and isinstance(obj["expression"], list):
        obj["expression"] = "\n".join(obj["expression"]).strip()
    for o in table["columns"] + table["measures"]:
        if isinstance(o["expression"], list):
            o["expression"] = "\n".join(o["expression"]).strip()
    return table


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tables = [parse_table(p) for p in sorted((DEF / "tables").glob("*.tmdl"))]

    measures = []
    for t in tables:
        for m in t["measures"]:
            measures.append({
                "table": t["name"], "measure": m["name"],
                "display_folder": m["props"].get("displayFolder", ""),
                "format_string": m["props"].get("formatString", ""),
                "description": m["description"], "expression": m["expression"],
            })
    measures.sort(key=lambda r: (r["display_folder"], r["measure"]))
    with open(OUT / "measures_catalog.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(measures[0].keys()))
        w.writeheader()
        w.writerows(measures)
    (OUT / "measures_catalog.json").write_text(json.dumps(measures, indent=2, ensure_ascii=False), encoding="utf-8")

    cols = []
    for t in tables:
        for c in t["columns"]:
            cols.append({
                "table": t["name"], "column": c["name"],
                "data_type": c["props"].get("dataType", ""),
                "kind": "calculated" if c.get("calculated") else ("calculated-table" if t["kind"] == "calculated" else "data"),
                "source_column": c["props"].get("sourceColumn", ""),
                "format_string": c["props"].get("formatString", ""),
                "sort_by": c["props"].get("sortByColumn", ""),
                "is_hidden": "isHidden" in c["props"] or c["props"].get("isHidden", "") == "true",
                "display_folder": c["props"].get("displayFolder", ""),
                "description": c["description"],
            })
    with open(OUT / "columns_catalog.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cols[0].keys()))
        w.writeheader()
        w.writerows(cols)

    with open(OUT / "tables_catalog.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["table", "kind", "columns", "measures", "description"])
        for t in tables:
            w.writerow([t["name"], t["kind"], len(t["columns"]), len(t["measures"]), t["description"]])

    rels, cur = [], None
    for line in (DEF / "relationships.tmdl").read_text(encoding="utf-8-sig").splitlines():
        s = line.strip()
        if s.startswith("relationship "):
            cur = {"name": s[13:], "from": "", "to": "", "active": True, "cross_filter": "single"}
            rels.append(cur)
        elif cur and s.startswith("fromColumn:"):
            cur["from"] = s.split(":", 1)[1].strip()
        elif cur and s.startswith("toColumn:"):
            cur["to"] = s.split(":", 1)[1].strip()
        elif cur and s.startswith("isActive:"):
            cur["active"] = s.split(":", 1)[1].strip() != "false"
        elif cur and s.startswith("crossFilteringBehavior:"):
            cur["cross_filter"] = s.split(":", 1)[1].strip()
    with open(OUT / "relationships.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["name", "from", "to", "active", "cross_filter"])
        w.writeheader()
        w.writerows(rels)

    folders = {}
    for m in measures:
        folders[m["display_folder"]] = folders.get(m["display_folder"], 0) + 1
    print(f"tables={len(tables)} columns={len(cols)} measures={len(measures)} relationships={len(rels)}")
    for k in sorted(folders):
        print(f"  {k:28s} {folders[k]}")
    missing = [m["measure"] for m in measures if not m["description"] or not m["expression"]]
    print("measures missing description/expression:", missing or "none")


if __name__ == "__main__":
    main()
