"""Generate the leadership report (PBIR) for PBIReport.Report.

    py -3.12 _staging/build_report.py            build into _staging/stage/PBIReport.Report and check fields
    py -3.12 _staging/build_report.py --install  copy the staged definition into PBIReport.Report
                                                 (Power BI Desktop must be closed)

Every page follows one standard on a 1280 x 720 canvas: red header band with the title and the business question,
page navigator, slicers plus a computed headline, a KPI card row, 3-4 core visuals and a method footer. Visual names
are derived from page + slot, so re-running the build replaces visuals in place instead of duplicating them.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "PBIReport.Report"
STAGE = ROOT / "_staging" / "stage" / "PBIReport.Report"
DOC_CONTEXT = "--doc-context" in sys.argv
THEME_SRC = ROOT / "_staging" / "theme" / "CorporateRed.base.json"
CATALOG = ROOT / "_staging" / "catalog"
PYOUT = ROOT / "_PythonNotebook" / "outputs"

SCH = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
VC_SCHEMA = SCH + "visualContainer/2.9.0/schema.json"
PAGE_SCHEMA = SCH + "page/2.1.0/schema.json"
PAGES_SCHEMA = SCH + "pagesMetadata/1.1.0/schema.json"

RED, INK, GREY, MID, TEAL, AMBER, WHITE, LINE = "#E60000", "#25282B", "#4A4D4E", "#7E7E7E", "#007C92", "#EB9700", "#FFFFFF", "#E0E0E0"
W, H, G = 1280, 720, 16           # canvas and side gutter
TOP = 278                          # first content row
ROW_H, ROW2_Y, ROW2_H = 200, 486, 198
FULL_H = 406


# ----------------------------------------------------------------------------------------------- literal encoders
def lit(v: str) -> dict:
    return {"expr": {"Literal": {"Value": v}}}


def s(v: str) -> dict:
    return lit("'" + v.replace("'", "''") + "'")


def d(n) -> dict:
    return lit(f"{n}D")


def ll(n) -> dict:
    return lit(f"{n}L")


def b(v: bool) -> dict:
    return lit("true" if v else "false")


def solid(hex_: str) -> dict:
    return {"solid": {"color": s(hex_)}}


def hid(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:20]


# ----------------------------------------------------------------------------------------------- field expressions
def M(name: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}


def C(table: str, column: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


USED_FIELDS: set[tuple[str, str, str]] = set()


def parse(spec: str):
    """'m:Revenue' | 'c:Calendar|Year' with optional '~Display name'."""
    disp = None
    if "~" in spec:
        spec, disp = spec.split("~", 1)
    kind, ref = spec.split(":", 1)
    if kind == "m":
        USED_FIELDS.add(("m", "_Measures", ref))
        return M(ref), f"_Measures.{ref}", ref, disp
    t, c = ref.split("|")
    USED_FIELDS.add(("c", t, c))
    return C(t, c), f"{t}.{c}", c, disp


def proj(spec: str) -> dict:
    field, qref, native, disp = parse(spec)
    p = {"field": field, "queryRef": qref, "nativeQueryRef": native}
    if disp:
        p["displayName"] = disp
    return p


def qref(spec: str) -> str:
    return parse(spec)[1]


def cat_filter(table: str, column: str, values: list, key: str) -> dict:
    USED_FIELDS.add(("c", table, column))
    vals = [[{"Literal": {"Value": ("'" + str(v).replace("'", "''") + "'") if isinstance(v, str) else f"{v}L"}}] for v in values]
    return {
        "name": hid("filter", key, table, column)[:20],
        "field": C(table, column),
        "type": "Categorical",
        "filter": {"Version": 2, "From": [{"Name": "f", "Entity": table, "Type": 0}],
                   "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": column}}],
                                                   "Values": vals}}}]},
        "howCreated": "User",
    }


def pad(t=0, b_=0, l=0, r=0) -> list:
    return [{"properties": {"top": d(t), "bottom": d(b_), "left": d(l), "right": d(r)}}]


NO_BG = {"background": [{"properties": {"show": b(False)}}], "border": [{"properties": {"show": b(False)}}]}


# ----------------------------------------------------------------------------------------------- page builder
class Page:
    def __init__(self, pid: str, title: str, question: str, method: str, hidden=False):
        self.pid, self.title, self.question, self.method, self.hidden = pid, title, question, method, hidden
        self.name = hid("page", pid)
        self.visuals: list[dict] = []
        self.z = 0
        self.drill = None
        self.doc_value = None
        self.no_filter: list[tuple[str, str]] = []

    def add(self, key, vtype, x, y, w, h, roles=None, objects=None, vco=None, title=None, filters=None, sort=None,
            extra=None, howCreated=None):
        self.z += 1000
        v = {"visualType": vtype}
        if roles:
            v["query"] = {"queryState": {r: {"projections": [proj(sp) for sp in specs]} for r, specs in roles.items()}}
            if sort:
                spec, direction = sort
                v["query"]["sortDefinition"] = {"sort": [{"field": parse(spec)[0], "direction": direction}], "isDefaultSort": True}
        if objects:
            v["objects"] = objects
        vco = dict(vco or {})
        if vtype not in ("textbox", "shape", "pageNavigator", "actionButton"):
            vco.setdefault("subTitle", [{"properties": {"show": b(False)}}])
        if title is not None:
            vco["title"] = [{"properties": {"show": b(True), "text": s(title)}}]
        elif vtype in ("tableEx", "pivotTable", "lineChart", "clusteredBarChart", "clusteredColumnChart", "scatterChart"):
            vco["title"] = [{"properties": {"show": b(False)}}]
        if vco:
            v["visualContainerObjects"] = vco
        if extra:
            v.update(extra)
        vc = {"$schema": VC_SCHEMA, "name": hid(self.pid, key),
              "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z}, "visual": v}
        if filters:
            for i, f in enumerate(filters):
                f["name"] = hid("filter", self.pid, key, i)
            vc["filterConfig"] = {"filters": filters}
        if howCreated:
            vc["howCreated"] = howCreated
        assert x >= 0 and y >= 0 and x + w <= W and y + h <= H, (self.pid, key, x, y, w, h)
        self.visuals.append(vc)
        return vc

    def page_json(self) -> dict:
        p = {"$schema": PAGE_SCHEMA, "name": self.name, "displayName": self.title, "displayOption": "FitToPage",
             "height": H, "width": W}
        if self.hidden:
            p["visibility"] = "HiddenInViewMode"
        if self.no_filter:
            p["visualInteractions"] = [{"source": hid(self.pid, a), "target": hid(self.pid, t), "type": "NoFilter"}
                                       for a, t in self.no_filter]
        if self.drill:
            t, c = self.drill
            USED_FIELDS.add(("c", t, c))
            fname = "Filter" + hid("drill", self.pid)
            p["filterConfig"] = {"filters": [{"name": fname, "field": C(t, c), "type": "Categorical", "howCreated": "Drillthrough"}]}
            p["pageBinding"] = {"name": "Pod", "type": "Drillthrough",
                                "parameters": [{"name": "Param_" + fname, "boundFilter": fname, "fieldExpr": C(t, c)}]}
            if DOC_CONTEXT and self.doc_value is not None:
                # documentation screenshots only: preset the drill-through field to one example value
                f = cat_filter(t, c, [self.doc_value], "doc")
                f["name"] = "Filter" + hid("doc", self.pid)
                p["filterConfig"]["filters"].append(f)
        return p


# ----------------------------------------------------------------------------------------------- reusable visuals
def textbox(pg: Page, key, x, y, w, h, paragraphs, vco=None):
    return pg.add(key, "textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paragraphs}}]},
                  vco=vco or {**NO_BG, "padding": pad()})


def run(text, size="10pt", color=INK, font="Segoe UI", weight=None):
    st = {"fontFamily": font, "fontSize": size, "color": color}
    if weight:
        st["fontWeight"] = weight
    return {"value": text, "textStyle": st}


def shape(pg: Page, key, x, y, w, h, fill):
    return pg.add(key, "shape", x, y, w, h, objects={
        "shape": [{"properties": {"tileShape": s("rectangle")}}],
        "fill": [{"properties": {"fillColor": solid(fill), "transparency": d(0)}, "selector": {"id": "default"}}],
        "outline": [{"properties": {"show": b(False)}, "selector": {"id": "default"}}],
    }, vco={**NO_BG, "padding": pad()})


def cards(pg: Page, key, x, y, w, h, measures, value_size=20, label_size=10, title=None, units=None):
    vp = {"fontSize": d(value_size), "fontColor": solid(INK)}
    if units is not None:
        vp["labelDisplayUnits"] = d(units)
    return pg.add(key, "cardVisual", x, y, w, h, roles={"Data": measures}, title=title, objects={
        "value": [{"properties": vp, "selector": {"id": "default"}}],
        "label": [{"properties": {"fontSize": d(label_size), "fontColor": solid(GREY)}, "selector": {"id": "default"}}],
        "accentBar": [{"properties": {"show": b(True), "position": s("Top"), "color": solid(RED), "width": d(3)}, "selector": {"id": "default"}}],
        "padding": [{"properties": {"paddingUniform": d(6)}, "selector": {"id": "default"}}],
        "layout": [{"properties": {"paddingUniform": d(0)}, "selector": {"id": "default"}}],
    }, vco={"padding": pad(4, 4, 4, 4), "spacing": [{"properties": {"customizeSpacing": b(True), "verticalSpacing": d(2)}, "selector": {"id": "default"}}]})


def text_panel(pg: Page, key, x, y, w, h, measure, size=11, font="Segoe UI Semibold", title=None, accent=RED):
    """Shape whose text is bound to a text measure: wraps over as many lines as the box allows."""
    USED_FIELDS.add(("m", "_Measures", measure))
    shape(pg, key + "_accent", x, y, 4, h, accent)
    vco = {"background": [{"properties": {"show": b(False)}}], "border": [{"properties": {"show": b(False)}}], "padding": pad()}
    return pg.add(key, "shape", x + 4, y, w - 4, h, title=title, vco=vco, objects={
        "shape": [{"properties": {"tileShape": s("rectangle")}}],
        "fill": [{"properties": {"show": b(True), "fillColor": solid(WHITE), "transparency": d(0)}, "selector": {"id": "default"}}],
        "outline": [{"properties": {"show": b(True), "lineColor": solid(LINE), "weight": d(1)}, "selector": {"id": "default"}}],
        "text": [{"properties": {"show": b(True)}},
                 {"properties": {"text": {"expr": M(measure)}, "fontFamily": s(font), "fontSize": d(size), "fontColor": solid(INK),
                                 "horizontalAlignment": s("left"), "verticalAlignment": s("middle"),
                                 "leftMargin": ll(12), "rightMargin": ll(12), "topMargin": ll(4), "bottomMargin": ll(4)},
                  "selector": {"id": "default"}}],
    })


def headline_card(pg: Page, key, x, y, w, h, measure):
    return text_panel(pg, key, x, y, w, h, measure)


def headline_text(pg: Page, key, x, y, w, h, text):
    shape(pg, key + "_accent", x, y, 4, h, RED)
    return textbox(pg, key, x + 4, y, w - 4, h, [{"textRuns": [run(text, "12pt", INK, "Segoe UI Semibold")]}],
                   vco={"background": [{"properties": {"show": b(True), "color": solid(WHITE), "transparency": d(0)}}],
                        "border": [{"properties": {"show": b(True), "color": solid(LINE), "radius": d(4)}}],
                        "padding": pad(10, 6, 12, 12)})


def slicer(pg: Page, key, x, y, w, h, spec, header, single=True, search=False, select=None):
    objects = {"data": [{"properties": {"mode": s("Dropdown")}}],
               "header": [{"properties": {"show": b(True), "text": s(header)}}],
               "selection": [{"properties": {"strictSingleSelect": b(single)}}]}
    gen = {}
    if search:
        gen["selfFilterEnabled"] = b(True)
    if select is not None:
        field = parse(spec)[0]["Column"]
        gen["filter"] = {"filter": {"Version": 2, "From": [{"Name": "t", "Entity": field["Expression"]["SourceRef"]["Entity"], "Type": 0}],
                                    "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}},
                                                                                                 "Property": field["Property"]}}],
                                                                    "Values": [[{"Literal": {"Value": select}}]]}}}]}}
    if gen:
        objects["general"] = [{"properties": gen}]
    return pg.add(key, "slicer", x, y, w, h, roles={"Values": [spec]}, objects=objects, vco={"padding": pad(8, 8, 8, 8)})


def axis_objects(labels=True, label_units=None, precision=None, value_axis=True, legend=None, label_size=8):
    o = {"categoryAxis": [{"properties": {"showAxisTitle": b(False), "fontSize": d(9), "gridlineShow": b(False)}}],
         "valueAxis": [{"properties": {"show": b(value_axis), "showAxisTitle": b(False), "fontSize": d(8), "gridlineShow": b(value_axis)}}]}
    if labels:
        lp = {"show": b(True), "fontSize": d(label_size)}
        if label_units is not None:
            lp["labelDisplayUnits"] = d(label_units)
        if precision is not None:
            lp["labelPrecision"] = ll(precision)
        o["labels"] = [{"properties": lp}]
    if legend is not None:
        o["legend"] = [{"properties": {"show": b(bool(legend)), "position": s(legend or "Top"), "fontSize": d(8), "showTitle": b(False)}}]
    return o


def bar(pg: Page, key, x, y, w, h, cat, ys, title, *, kind="clusteredBarChart", series=None, sort=None, filters=None,
        units=None, precision=None, legend=None, value_axis=False, color=None, extra_objects=None, series_colors=None):
    roles = {"Category": [cat], "Y": ys}
    if series:
        roles["Series"] = [series]
    o = axis_objects(True, units, precision, value_axis, legend if (series or len(ys) > 1) else None)
    if color:
        o["dataPoint"] = [{"properties": {"defaultColor": solid(color)}}]
    if series_colors:
        o["dataPoint"] = series_fill(series, series_colors)
    if extra_objects:
        o.update(extra_objects)
    return pg.add(key, kind, x, y, w, h, roles=roles, objects=o, title=title, sort=sort, filters=filters)


def series_fill(series_spec: str, colors: dict) -> list:
    field = parse(series_spec)[0]
    return [{"properties": {"fill": solid(c)},
             "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": field,
                                                               "Right": {"Literal": {"Value": "'" + v.replace("'", "''") + "'"}}}}}]}}
            for v, c in colors.items()]


def line(pg: Page, key, x, y, w, h, cat, ys, title, *, series=None, filters=None, sort=None, legend="Top", labels=False,
         units=None, precision=None, dense=False, series_colors=None, color=None):
    roles = {"Category": [cat], "Y": ys}
    if series:
        roles["Series"] = [series]
    o = axis_objects(labels, units, precision, True, legend if (series or len(ys) > 1) else None)
    o["lineStyles"] = [{"properties": {"strokeWidth": d(2)}}]
    if dense:
        o["categoryAxis"][0]["properties"].update({"preferredCategoryWidth": d(2), "show": b(False)})
    if color:
        o["dataPoint"] = [{"properties": {"defaultColor": solid(color)}}]
    if series_colors:
        o["dataPoint"] = series_fill(series, series_colors)
    return pg.add(key, "lineChart", x, y, w, h, roles=roles, objects=o, title=title, filters=filters, sort=sort)


def table(pg: Page, key, x, y, w, h, cols, title, *, filters=None, sort=None, value_objects=None, widths=None):
    o = {"columnHeaders": [{"properties": {"columnAdjustment": s("growToFit"), "autoSizeColumnWidth": b(True)}}],
         "grid": [{"properties": {"rowPadding": d(2)}}],
         "total": [{"properties": {"totals": b(False)}}]}
    if widths:
        o["columnHeaders"] = [{"properties": {"autoSizeColumnWidth": b(False), "wordWrap": b(True)}}]
        o["columnWidth"] = [{"properties": {"value": d(wd)}, "selector": {"metadata": qref(sp)}} for sp, wd in zip(cols, widths)]
    if value_objects:
        o["values"] = value_objects
    return pg.add(key, "tableEx", x, y, w, h, roles={"Values": cols}, objects=o, title=title, filters=filters, sort=sort)


def heat(pg: Page, key, x, y, w, h, rows, cols, value, title, *, diverging=False, low=None, high=None):
    vr = qref(value)
    if diverging:
        rule = {"linearGradient3": {"min": {"color": {"Literal": {"Value": f"'{TEAL}'"}}},
                                    "mid": {"color": {"Literal": {"Value": "'#FFFFFF'"}}, "value": {"Literal": {"Value": "0D"}}},
                                    "max": {"color": {"Literal": {"Value": f"'{RED}'"}}},
                                    "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}
    else:
        rule = {"linearGradient2": {"min": {"color": {"Literal": {"Value": f"'{low or '#FFFFFF'}'"}}},
                                    "max": {"color": {"Literal": {"Value": f"'{high or RED}'"}}},
                                    "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}
    fill = {"backColor": {"solid": {"color": {"expr": {"FillRule": {"Input": {"SelectRef": {"ExpressionName": vr}}, "FillRule": rule}}}}}}
    o = {"columnHeaders": [{"properties": {"columnAdjustment": s("growToFit"), "autoSizeColumnWidth": b(True)}}],
         "values": [{"properties": fill, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": vr}}],
         "subTotals": [{"properties": {"rowSubtotals": b(False), "columnSubtotals": b(False)}}],
         "grid": [{"properties": {"rowPadding": d(3)}}]}
    return pg.add(key, "pivotTable", x, y, w, h, roles={"Rows": rows, "Columns": cols, "Values": [value]}, objects=o, title=title,
                  vco={"stylePreset": [{"properties": {"name": s("None")}}]})


def year_range(lo: int, hi: int) -> dict:
    USED_FIELDS.add(("c", "Calendar", "Year"))
    return {"name": "", "field": C("Calendar", "Year"), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "c", "Entity": "Calendar", "Type": 0}],
                       "Where": [{"Condition": {"Between": {"Expression": {"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": "Year"}},
                                                            "LowerBound": {"Literal": {"Value": f"{lo}L"}},
                                                            "UpperBound": {"Literal": {"Value": f"{hi}L"}}}}}]},
            "howCreated": "User"}


PCT5 = [f"{k}%" for k in range(0, 101, 5)]


def mr(result_set, *series):
    """Visual filters for the long Model Results table."""
    f = [cat_filter("Model Results", "Result Set", [result_set], result_set)]
    if series:
        f.append(cat_filter("Model Results", "Series", list(series), result_set + "|" + "|".join(series)))
    return f


# ----------------------------------------------------------------------------------------------- page chrome
NAV_KEY = "nav"


def chrome(pg: Page, slicers=(), headline=None, headline_static=None, kpis=None, back=False, kpi_units=None):
    shape(pg, "hdr_band", 0, 0, W, 56, RED)
    textbox(pg, "hdr_title", G, 4, 860, 50, [
        {"textRuns": [run(pg.title, "16pt", WHITE, "Segoe UI Semibold")]},
        {"textRuns": [run(pg.question, "10pt", WHITE)]},
    ])
    pg.add("hdr_asof", "cardVisual", 900, 10, 364, 36, roles={"Data": ["m:Data As-Of"]}, objects={
        "value": [{"properties": {"fontSize": d(9), "fontColor": solid(GREY), "horizontalAlignment": s("center"), "fontFamily": s("Segoe UI")},
                   "selector": {"id": "default"}}],
        "label": [{"properties": {"show": b(False)}, "selector": {"id": "default"}}],
        "fillCustom": [{"properties": {"show": b(False)}, "selector": {"id": "default"}}],
        "outline": [{"properties": {"show": b(False)}, "selector": {"id": "default"}}],
        "padding": [{"properties": {"paddingUniform": d(0)}, "selector": {"id": "default"}}],
    }, vco={**NO_BG, "padding": pad()})
    pg.add(NAV_KEY, "pageNavigator", G, 62, W - 2 * G, 30, objects={
        "pages": [{"properties": {"showHiddenPages": b(False), "showTooltipPages": b(False)}}],
        "fill": [{"properties": {"show": b(True)}},
                 {"properties": {"fillColor": solid(WHITE), "transparency": d(0)}, "selector": {"id": "default"}},
                 {"properties": {"fillColor": solid("#F2F2F2"), "transparency": d(0)}, "selector": {"id": "hover"}},
                 {"properties": {"fillColor": solid(RED), "transparency": d(0)}, "selector": {"id": "selected"}}],
        "text": [{"properties": {"show": b(True)}},
                 {"properties": {"fontSize": d(8), "fontColor": solid(GREY), "fontFamily": s("Segoe UI Semibold"), "leftMargin": ll(2), "rightMargin": ll(2)},
                  "selector": {"id": "default"}},
                 {"properties": {"fontColor": solid(WHITE), "fontSize": d(8), "leftMargin": ll(2), "rightMargin": ll(2)}, "selector": {"id": "selected"}}],
        "outline": [{"properties": {"show": b(True)}},
                    {"properties": {"lineColor": solid(LINE), "weight": d(1)}, "selector": {"id": "default"}},
                    {"properties": {"lineColor": solid(RED)}, "selector": {"id": "selected"}}],
    }, vco={**NO_BG, "padding": pad()}, howCreated="InsertVisualButton")
    x = G
    if back:
        pg.add("back", "actionButton", x, 120, 140, 40, objects={
            "text": [{"properties": {"show": b(True)}},
                     {"properties": {"text": s("Back"), "fontSize": d(11), "fontColor": solid(WHITE), "horizontalAlignment": s("center")},
                      "selector": {"id": "default"}}],
            "icon": [{"properties": {"show": b(True)}},
                     {"properties": {"shapeType": s("leftArrow"), "placement": s("left"), "lineColor": solid(WHITE)}, "selector": {"id": "default"}}],
            "fill": [{"properties": {"show": b(True)}},
                     {"properties": {"fillColor": solid(GREY), "transparency": d(0)}, "selector": {"id": "default"}},
                     {"properties": {"fillColor": solid(RED), "transparency": d(0)}, "selector": {"id": "hover"}}],
            "outline": [{"properties": {"show": b(False)}}],
            "shape": [{"properties": {"tileShape": s("rectangleRounded"), "roundEdge": ll(4)}},
                      {"properties": {"tileShape": s("rectangleRounded")}, "selector": {"id": "default"}}],
        }, vco={**NO_BG, "visualLink": [{"properties": {"show": b(True), "type": s("Back")}}]},
            extra={"drillFilterOtherVisuals": True}, howCreated="InsertVisualButton")
        x += 148
    for i, (spec, header, opts) in enumerate(slicers):
        w = opts.get("w", 170)
        slicer(pg, f"slicer{i}", x, 100, w, 80, spec, header, single=opts.get("single", True), search=opts.get("search", False),
               select=opts.get("select"))
        x += w + 8
    if headline:
        headline_card(pg, "headline", x, 100, W - G - x, 80, headline)
    elif headline_static:
        headline_text(pg, "headline", x, 100, W - G - x, 80, headline_static)
    if kpis:
        cards(pg, "kpis", G, 188, W - 2 * G, 82, [f"m:{k}" for k in kpis], units=kpi_units)
    textbox(pg, "footer", G, 692, W - 2 * G, 24, [{"textRuns": [run("Method: " + pg.method, "8pt", MID)]}])


# ----------------------------------------------------------------------------------------------- data-driven static headlines
def static_headlines() -> dict:
    out = {}
    summ = json.loads((ROOT / "_DaxValidation" / "results" / "summary.json").read_text(encoding="utf-8"))
    man = pd.read_csv(ROOT / "_Data" / "raw" / "_manifest.csv")
    out["quality"] = (f"All {len(man)} offline extracts ({man['rows'].sum():,} rows) load with the manifest row counts; "
                      f"{summ['measures_passed']} of {summ['measures_in_model']} measures re-computed in Python agree on "
                      f"{summ['cells_compared']:,} cells ({summ['cells_failed']} differences).")
    m = pd.read_csv(PYOUT / "model_results.csv", encoding="utf-8")
    lr = m[m.result_set == "Naive Bayes likelihood ratios"].sort_values("value")
    nb = m[m.result_set == "Naive Bayes independence (actual)"].copy()
    nb["gap"] = (nb["value2"] - nb["value"]).abs()
    worst = nb.sort_values("gap").iloc[-1]
    out["bayes"] = (f"{lr.iloc[-1]['item']} multiplies first-year stop odds by {lr.iloc[-1]['value']:.2f}; {lr.iloc[0]['item']} "
                    f"cuts them to {lr.iloc[0]['value']:.2f}. Assuming independence, Naive Bayes misses the {worst['item']} cell by "
                    f"{worst['gap'] * 100:.1f} points.")
    lb = m[m.result_set == "Churn model leaderboard"]
    auc = lb[lb.series == "AUC"].sort_values("value")
    ece = lb[lb.series == "ECE (points)"]
    out["robust"] = (f"Out-of-time AUC ranges from {auc.iloc[0]['value']:.3f} ({auc.iloc[0]['item']}) to {auc.iloc[-1]['value']:.3f} "
                     f"({auc.iloc[-1]['item']}); expected calibration error from {ece['value'].min():.1f} to {ece['value'].max():.1f} points.")
    return out


# ----------------------------------------------------------------------------------------------- pages
L2 = (G, 616)            # left half  (x, w)
R2 = (648, 616)          # right half


def build_pages() -> list[Page]:
    sh = static_headlines()
    P = []

    # 1 Executive Summary ------------------------------------------------------------------------------------------
    p = Page("exec", "Executive Summary", "What patterns matter in the data, and what should we do about them?",
             "orders and subscribers from the offline extracts; churn models trained on 2004 starts and tested on 2005 starts (out of time); "
             "Python results loaded from _PythonNotebook\\outputs.")
    chrome(p, headline="Headline - Executive",
           kpis=["Revenue", "Orders", "AOV", "First-Year Stop Rate~First-year stop rate (all)", "Best Model AUC (Python)~Best model AUC",
                 "Prospect Zips~Prospect zips", "Realised Net Value (Contact Plan)~Net value of plan"])
    bar(p, "rev_year", G, TOP, 404, ROW_H, "c:Calendar|Year", ["m:Revenue"], "Revenue by year", kind="clusteredColumnChart",
        units=1000000, precision=1, color=TEAL)
    line(p, "aov_year", G, ROW2_Y, 404, ROW2_H, "c:Calendar|Year", ["m:AOV"], "Average order value by year", labels=True, precision=0)
    bar(p, "leader", 428, TOP, 420, FULL_H, "c:Model Results|Item", ["m:Result Value~AUC"], "Churn models ranked by out-of-time AUC",
        filters=mr("Churn model leaderboard", "AUC"), sort=("m:Result Value", "Descending"), precision=3, color=TEAL)
    for i, (hm, ttl) in enumerate([("Headline - Prospects", "Grow: look-alike prospects"),
                                   ("Headline - Retention Plan", "Retain: contact plan"),
                                   ("Headline - Hypotheses", "Evidence: hypotheses")]):
        y = TOP + i * 138
        textbox(p, f"action{i}_title", 856, y, 408, 24, [{"textRuns": [run(ttl, "10pt", INK, "Segoe UI Semibold")]}])
        text_panel(p, f"action{i}", 856, y + 26, 408, 104, hm, size=10, font="Segoe UI", accent=TEAL)
    P.append(p)

    # 2 Data & Quality ---------------------------------------------------------------------------------------------
    p = Page("quality", "Data & Quality", "Can we trust the data behind every model?",
             "row counts reconciled to _Data\\raw\\_manifest.csv; exclusions counted by DAX measures; every measure re-computed in Python "
             "(_DaxValidation, tolerance 1e-9).")
    chrome(p, headline_static=sh["quality"],
           kpis=["Orders", "Order Lines", "Customers", "Households", "Subscriber Starts", "Eligible Census Zips", "Look-Alike Zips"],
           kpi_units=1)
    bar(p, "orders_year", *L2[:1], TOP, L2[1], ROW_H, "c:Calendar|Year", ["m:Orders"], "Orders by year", kind="clusteredColumnChart",
        units=1000, precision=0, color=TEAL)
    bar(p, "starts_stops", *R2[:1], TOP, R2[1], ROW_H, "c:Calendar|Year", ["m:Subscriber Starts~Starts", "m:Stops by Stop Date~Stops"],
        "Starts and stops by year (stops recorded only from 2004)", kind="clusteredColumnChart", legend="Top", value_axis=True,
        extra_objects={"labels": [{"properties": {"show": b(False)}}]},
        filters=[year_range(1988, 2006)])
    table(p, "dq_year", *L2[:1], ROW2_Y, L2[1], ROW2_H,
          ["c:Calendar|Year", "m:Orders", "m:Anonymous Orders~Anonymous", "m:Zero-Value Orders~Zero value", "m:Orders Without Census Zip~No census zip",
           "m:Unmatched Order Zips~Unmatched zips"],
          "Order exclusions by year", sort=("c:Calendar|Year", "Ascending"), filters=[year_range(2009, 2016)])
    cards(p, "dq_cards", *R2[:1], ROW2_Y, R2[1], ROW2_H,
          ["m:Profiled Lines~Profiled lines", "m:Excluded Lines (Not Profiled)~Excluded lines", "m:Invalid Tenure Rows~Bad tenure",
           "m:Active Subscribers~Active subs", "m:Stops"],
          value_size=14, title="Coverage and exclusions", units=1)
    P.append(p)

    # 3 Market Look-Alike ------------------------------------------------------------------------------------------
    p = Page("lookalike", "Market Look-Alike", "Which untapped markets resemble our best ones?",
             "look-alike set = eligible census zips; distance on z-scored income and college share; implied penetration = mean of the 5 nearest "
             "look-alikes (Python, notebook 03); prospects sit well below their implied penetration.")
    chrome(p, slicers=[("c:Target Zip|Target Label", "Target zip", {"w": 220, "search": True, "select": "'10021 - New York NY'"}),
                       ("c:ZipCensus|Stab", "State", {"single": False, "search": True})],
           headline="Headline - Look-Alike",
           kpis=["Look-Alike Zips~Look-alike zips", "Household Penetration~Penetration (all)", "Target Penetration~Target penetration",
                 "Target Neighbour Penetration (k=5)~Neighbours (k=5)", "Target Penetration Gap~Gap to neighbours", "Prospect Zips~Prospect zips",
                 "Households At Stake~Households at stake"])
    p.add("scatter", "scatterChart", *L2[:1], TOP, L2[1], FULL_H,
          roles={"Category": ["c:ZipCensus|zcta5"], "Series": ["c:Zip Analytics|ProspectLabel"], "X": ["m:Avg Median HH Income"],
                 "Y": ["m:Household Penetration"]},
          title="Look-alike zips: penetration vs median household income (right-click a zip to drill through)",
          filters=[cat_filter("ZipCensus", "Is Look-Alike Set", [1], "scatter")],
          objects={"legend": [{"properties": {"show": b(True), "position": s("Top"), "showTitle": b(False), "fontSize": d(8)}}],
                   "categoryAxis": [{"properties": {"showAxisTitle": b(True), "fontSize": d(8)}}],
                   "valueAxis": [{"properties": {"showAxisTitle": b(True), "fontSize": d(8)}}]})
    table(p, "neighbours", *R2[:1], TOP, R2[1], ROW_H,
          ["c:ZipCensus|zcta5~Zip", "c:ZipCensus|ZIPName~Place", "c:ZipCensus|Stab~State", "m:Z Distance to Target~Distance",
           "m:Household Penetration~Penetration", "m:Avg Median HH Income~Median income"],
          "Nearest look-alikes to the target zip", sort=("m:Z Distance to Target", "Ascending"),
          filters=[cat_filter("ZipCensus", "Is Look-Alike Set", [1], "neighbours")])
    table(p, "prospects", *R2[:1], ROW2_Y, R2[1], ROW2_H,
          ["c:ZipCensus|zcta5~Zip", "c:Zip Analytics|ZIPName~Place", "c:Zip Analytics|Stab~State", "m:Observed Penetration (Python)~Observed",
           "m:Implied Penetration~Implied", "m:Households At Stake~Households at stake"],
          "Prospect zips ranked by households at stake", filters=[cat_filter("Zip Analytics", "ProspectLabel", ["Prospect"], "prospects")],
          sort=("m:Households At Stake", "Descending"))
    P.append(p)

    # 4 Product Profiling ------------------------------------------------------------------------------------------
    p = Page("profiling", "Product Profiling", "What should we promote where?",
             "lookup of each zip's dominant product group from orders before 2016, scored on 2016 orders (out of time); "
             "accuracy compared with the majority-class baseline and Cohen's kappa.")
    chrome(p, slicers=[("c:ZipCensus|Stab", "State", {"single": False, "search": True})], headline="Headline - Profiling",
           kpis=["Profiled Lines~Profiled lines", "Profiling Zips Scored~Zips scored", "Profiling Accuracy~Accuracy",
                 "Profiling Majority Baseline~Majority baseline", "Profiling Kappa~Kappa", "Profiling Balanced Accuracy~Balanced accuracy",
                 "Binary Accuracy~BOOK vs other accuracy"])
    heat(p, "confusion", *L2[:1], TOP, L2[1], FULL_H, ["c:Predicted Group|Predicted Group"], ["c:Actual Group|Actual Group"],
         "m:Confusion Row %", "Confusion matrix: share of zips by predicted (rows) and actual 2016 group", low="#FFFFFF", high=TEAL)
    bar(p, "group_share", *R2[:1], TOP, R2[1], ROW_H, "c:Products|GroupName", ["m:Group Line Share~Share of lines"],
        "Share of profiled order lines by product group", sort=("m:Group Line Share", "Descending"), precision=1, color=TEAL)
    bar(p, "acc_volume", *R2[:1], ROW2_Y, R2[1], ROW2_H, "c:Model Results|Item", ["m:Result Value %~Accuracy"],
        "Lookup accuracy by number of pre-2016 order lines in the zip", kind="clusteredColumnChart",
        filters=mr("Profiling accuracy by volume"), sort=("c:Model Results|Item", "Ascending"), precision=1, color=TEAL)
    P.append(p)

    # 5 Order-Value Models -----------------------------------------------------------------------------------------
    p = Page("ordervalue", "Order-Value Models", "Can we predict high-value orders while order value is drifting?",
             "lookup models trained on Jan-Sep 2015 and scored on Jan-Sep 2016 (like for like); bias = predicted / actual - 1; "
             "deciles rank 2016 orders by predicted value (Python, notebook 05).")
    chrome(p, slicers=[("c:Order Lookup Key|Order Key", "Lookup key", {"w": 200})], headline="Headline - Order Value",
           kpis=["AOV", "AOV PY~AOV prior year", "AOV YoY %~AOV YoY", "AOV LfL Growth %~Jan-Sep growth", "AOV Test~AOV Jan-Sep 2016",
                 "Predicted AOV (Selected Key)~Predicted (key)", "AOV Prediction Bias %~Prediction bias"])
    p.no_filter.append(("slicer0", "key_compare"))
    line(p, "aov_month", *L2[:1], TOP, L2[1], ROW_H, "c:Calendar|MonthAbbr", ["m:AOV"], "Average order value by month and year",
         series="c:Calendar|Year", sort=("c:Calendar|MonthAbbr", "Ascending"), legend="Right",
         filters=[year_range(2009, 2016)])
    bar(p, "key_compare", *R2[:1], TOP, R2[1], ROW_H, "c:Order Lookup Key|Order Key",
        ["m:Actual AOV (Selected Key)~Actual", "m:Predicted AOV (Selected Key)~Predicted"], "Actual vs predicted 2016 AOV by lookup key",
        legend="Top", kind="clusteredColumnChart", value_axis=True, sort=("c:Order Lookup Key|Order Key", "Ascending"),
        extra_objects={"labels": [{"properties": {"show": b(False)}}]})
    line(p, "deciles", *L2[:1], ROW2_Y, L2[1], ROW2_H, "c:Model Results|Item", ["m:Result Value £~Actual AOV"],
         "Actual AOV by predicted-value decile (D1 = lowest)", series="c:Model Results|Series",
         filters=mr("Average value chart (actual)", "Overall", "ZipCode", "Month x ZipCode", "Channel x Payment x Gender"),
         sort=("c:Model Results|Item", "Ascending"), legend="Top",
         series_colors={"Overall": "#AFAFAF", "ZipCode": GREY, "Month x ZipCode": AMBER, "Channel x Payment x Gender": TEAL})
    bar(p, "bias", *R2[:1], ROW2_Y, R2[1], ROW2_H, "c:Model Results|Item", ["m:Result Value %~Bias"],
        "Prediction bias by lookup key (negative = under-prediction)", filters=mr("Order-value lookup scorecard", "Bias"),
        kind="clusteredColumnChart", sort=("c:Model Results|Item", "Ascending"), precision=1, color=RED)
    P.append(p)

    # 6 Churn Lookup Models ----------------------------------------------------------------------------------------
    p = Page("churn", "Churn Lookup Models", "Who leaves in the first year, and which attribute tells us?",
             "first-year stop = tenure < 365 days with a stop type; lookups trained on 2004 starts, tested on 2005 starts; "
             "cells under 500 starts fall back to the overall rate; AUC by Mann-Whitney, 95% CI by DeLong (Python).")
    chrome(p, slicers=[("c:Churn Lookup Key|Lookup Key", "Lookup key", {"w": 180}),
                       ("c:Subscribers|Market", "Market", {"single": False})],
           headline="Headline - Churn",
           kpis=["Subscriber Starts~Starts (all years)", "First-Year Stop Rate~Stop rate (all)", "Stop Rate Train~Stop rate 2004",
                 "Stop Rate Test~Stop rate 2005", "Predicted Stop Rate (Selected Key)~Predicted 2005 (key)", "AUC (Selected Key)~AUC (key)",
                 "Best Single-Key AUC~Best single-key AUC"])
    p.no_filter.append(("slicer0", "auc_key"))
    heat(p, "stop_heat", G, TOP, 404, ROW_H, ["c:Subscribers|Market"], ["c:Subscribers|Channel"], "m:First-Year Stop Rate",
         "First-year stop rate by market and channel", low="#FFFFFF", high=RED)
    bar(p, "auc_key", 428, TOP, 404, ROW_H, "c:Churn Lookup Key|Lookup Key", ["m:AUC (Selected Key)~AUC"],
        "Out-of-time AUC by single lookup key", sort=("m:AUC (Selected Key)", "Descending"), precision=3, color=TEAL)
    table(p, "auc_table", 840, TOP, 424, FULL_H,
          ["c:Model Results|Item~Model", "m:Model AUC (Python)~AUC", "m:Model AUC CI Low~95% CI low", "m:Model AUC CI High~95% CI high"],
          "All churn models with 95% confidence intervals", filters=mr("Churn model leaderboard"),
          sort=("m:Model AUC (Python)", "Descending"))
    line(p, "gains", G, ROW2_Y, 816, ROW2_H, "c:Model Results|Item", ["m:Result Value %~Stoppers captured"],
         "Cumulative gains on 2005 starts: share of stoppers captured by % of starts contacted", series="c:Model Results|Series",
         filters=mr("Cumulative gains") + [cat_filter("Model Results", "Item", PCT5, "gains5")], sort=("c:Model Results|Item", "Ascending"),
         legend="Top",
         series_colors={"Channel": "#00B0CA", "Market": "#A8B400", "MonthlyFee": TEAL, "Start Month": "#AFAFAF",
                        "Market x Channel x RatePlan": AMBER, "Market x Channel x MonthlyFee": "#9C2AA0"})
    P.append(p)

    # 7 Bayesian Evidence ------------------------------------------------------------------------------------------
    p = Page("bayes", "Bayesian Evidence", "How does each attribute shift the odds of a first-year stop?",
             "odds and likelihood ratios from 2004 starts; Naive Bayes multiplies prior odds by each attribute's likelihood ratio, "
             "assuming independence; residual = actual - Naive Bayes rate (Python, notebook 07; DAX in folder 06).")
    chrome(p, slicers=[("c:Subscribers|Market", "Market", {"single": False}), ("c:Subscribers|Channel", "Channel", {"single": False})],
           headline_static=sh["bayes"],
           kpis=["Stops Train~Stops (2004 starts)", "Non-Stops Train~Non-stops (2004)", "Stop Odds (Train)~Stop odds (selection)",
                 "Overall Odds (Train)~Overall odds", "Likelihood Ratio~Likelihood ratio"])
    bar(p, "lr", *L2[:1], TOP, L2[1], FULL_H, "c:Model Results|Item", ["m:Result Value~Likelihood ratio"],
        "Likelihood ratio of a first-year stop by attribute value (1 = no effect)", series="c:Model Results|Series",
        filters=mr("Naive Bayes likelihood ratios"), sort=("c:Model Results|Item", "Ascending"), precision=2, legend="Top",
        series_colors={"Channel": TEAL, "Market": GREY, "RatePlan": AMBER, "Start Month": "#9C2AA0"},
        extra_objects={"y1AxisReferenceLine": [{"properties": {"show": b(True), "value": d(1), "lineColor": solid(GREY),
                                                               "style": s("dashed"), "displayName": s("No effect")},
                                                "selector": {"id": "0"}}]})
    bar(p, "nb_cells", *R2[:1], TOP, R2[1], ROW_H, "c:Model Results|Item", ["m:Result Value~Actual 2004", "m:Result Value 2~Naive Bayes"],
        "Actual vs Naive Bayes first-year stop rate by market and channel", filters=mr("Naive Bayes independence (actual)"),
        kind="clusteredColumnChart", sort=("c:Model Results|Item", "Ascending"), legend="Top", value_axis=True,
        extra_objects={"labels": [{"properties": {"show": b(False)}}]})
    heat(p, "residual", *R2[:1], ROW2_Y, R2[1], ROW2_H, ["c:Subscribers|Market"], ["c:Subscribers|Channel"],
         "m:NB Residual (Market x Channel)", "Naive Bayes residual (red = more stops than predicted)", diverging=True)
    P.append(p)

    # 8 Model Robustness -------------------------------------------------------------------------------------------
    p = Page("robust", "Model Robustness", "Are the models stable, well calibrated and supported by enough data?",
             "lookup cells = Market x Channel x MonthlyFee on 2004 starts, small = fewer than 500 starts; calibration error (ECE) "
             "on 2005 starts; machine-learning benchmarks fitted on the same split (Python, notebooks 06 and 08).")
    chrome(p, slicers=[("c:Subscribers|Market", "Market", {"single": False})], headline_static=sh["robust"],
           kpis=["Lookup Cells (Train)~Lookup cells", "Min Cell Size~Smallest cell", "Small Cells (Train)~Small cells", "Small Cells %~Small cells %",
                 "Starts in Small Cells %~Starts in small cells", "Largest Cell Share~Largest cell share"])
    bar(p, "ece", *L2[:1], TOP, L2[1], FULL_H, "c:Model Results|Item", ["m:Result Value~ECE (points)"],
        "Expected calibration error by model (points, lower is better)", filters=mr("Churn model leaderboard", "ECE (points)"),
        sort=("m:Result Value", "Ascending"), precision=2, color=AMBER)
    bar(p, "capture", *R2[:1], TOP, R2[1], FULL_H, "c:Model Results|Item", ["m:Result Value %~Captured"],
        "Share of 2005 stoppers captured in the riskiest 20%", filters=mr("Churn model leaderboard", "Capture at 20%"),
        sort=("m:Result Value %", "Descending"), precision=1, color=TEAL)
    P.append(p)

    # 9 Retention Targeting ----------------------------------------------------------------------------------------
    p = Page("target", "Retention Targeting", "How many new subscribers should we contact, and what is it worth?",
             "contacts ranked by the selected lookup key (default MonthlyFee, best single key); net value = saves x value - contacts x cost; "
             "segment plan from notebook 09. The save rate is an assumption: test it before scaling.")
    chrome(p, slicers=[("c:Churn Lookup Key|Lookup Key", "Scoring key", {"w": 130, "select": "'MonthlyFee'"}),
                       ("c:Contact %|Contact %", "Contact %", {"w": 110, "select": "0.2D"}),
                       ("c:Offer Cost|Offer Cost", "Offer cost £", {"w": 110, "select": "20L"}),
                       ("c:Save Rate|Save Rate", "Save rate", {"w": 110, "select": "0.2D"}),
                       ("c:Value Months|Value Months", "Months", {"w": 110, "select": "12L"})],
           headline="Headline - Targeting",
           kpis=["Contacted", "Programme Cost~Programme cost", "Stoppers Reached (Model)~Stoppers reached", "Targeting Lift~Lift vs random",
                 "Expected Saves (Model)~Expected saves", "Net Value (Model)~Net value", "Break-even Stop Risk~Break-even risk"])
    line(p, "net_curve", *L2[:1], TOP, L2[1], FULL_H, "c:Model Results|Item", ["m:Result Value £~Net value"],
         "Realised net value on 2005 starts by contact depth and targeting rule (£20 offer, 20% save)", series="c:Model Results|Series",
         filters=mr("Retention net value") + [cat_filter("Model Results", "Item", ["1%"] + PCT5[1:], "net5")],
         sort=("c:Model Results|Item", "Ascending"), legend="Top",
         series_colors={"by risk (NB + MonthlyFee)": TEAL, "by expected value": AMBER, "MonthlyFee lookup": GREY, "random": "#AFAFAF"})
    bar(p, "sensitivity", *R2[:1], TOP, R2[1], ROW_H, "c:Model Results|Item", ["m:Result Value £~Best net value"],
        "Best achievable net value by offer cost and save rate", kind="clusteredColumnChart", series="c:Model Results|Series",
        filters=mr("Retention sensitivity"), sort=("c:Model Results|Item", "Ascending"), legend="Top", value_axis=True,
        extra_objects={"labels": [{"properties": {"show": b(False)}}]},
        series_colors={"10% save": "#AFAFAF", "20% save": GREY, "30% save": TEAL})
    table(p, "plan", *R2[:1], ROW2_Y, R2[1], ROW2_H,
          ["c:Segment Scores|Priority", "c:Segment Scores|SegmentKey~Segment", "c:Segment Scores|Starts2005~2005 starts",
           "m:Segment Predicted Risk~Predicted risk", "m:Segment Actual Stop Rate~Actual rate", "m:Expected Net Value (Contact Plan)~Expected net"],
          "Contact plan: segments to contact (right-click to drill through)",
          filters=[cat_filter("Segment Scores", "ContactLabel", ["Contact"], "plan")], sort=("c:Segment Scores|Priority", "Ascending"))
    P.append(p)

    # 10 Zip Profile (drill-through) -------------------------------------------------------------------------------
    p = Page("zip", "Zip Profile", "Everything we know about one market (drill-through from any zip).",
             "census attributes from ZipCensus; orders and revenue from all years; look-alike, prospect and profiling results from Python.",
             hidden=True)
    p.drill = ("ZipCensus", "zcta5")
    p.doc_value = "10021"
    chrome(p, back=True, kpis=["Census Households~Census households", "Ordering Households~Ordering households",
                               "Household Penetration~Penetration", "Avg Median HH Income~Median income", "Avg College Share~College share",
                               "Orders", "Revenue", "AOV"])
    table(p, "zip_row", 164, 100, W - G - 164, 80,
          ["c:Zip Analytics|ZipCode~Zip", "c:Zip Analytics|ZIPName~Place", "c:Zip Analytics|Stab~State", "c:Zip Analytics|TertileLabel~Tertile",
           "c:Zip Analytics|ProspectLabel~Prospect", "c:Zip Analytics|SegmentLabel~Census segment", "c:Zip Analytics|PredictedGroup~Predicted group",
           "c:Zip Analytics|ActualGroup~Actual 2016 group", "m:Implied Penetration~Implied penetration", "m:Households At Stake~Households at stake"],
          None)
    bar(p, "zip_rev", *L2[:1], TOP, L2[1], ROW_H, "c:Calendar|Year", ["m:Revenue"], "Revenue by year", kind="clusteredColumnChart",
        units=1000, precision=1, color=TEAL)
    bar(p, "zip_groups", *R2[:1], TOP, R2[1], FULL_H, "c:Products|GroupName", ["m:Group Line Share~Share of lines"],
        "Product mix: share of order lines by group", sort=("m:Group Line Share", "Descending"), precision=1, color=TEAL)
    line(p, "zip_aov", *L2[:1], ROW2_Y, L2[1], ROW2_H, "c:Calendar|Year", ["m:AOV"], "Average order value by year", labels=True, precision=0)
    P.append(p)

    # 11 Segment Profile (drill-through) ---------------------------------------------------------------------------
    p = Page("segment", "Segment Profile", "Everything we know about one subscriber segment (drill-through from the contact plan).",
             "segment = Market x Channel x RatePlan x fee band; risk from the Naive Bayes + MonthlyFee model; net values at a £20 offer, "
             "20% save rate and 12 months' fee (Python, notebook 09).", hidden=True)
    p.drill = ("Segment Scores", "SegmentKey")
    p.doc_value = "Gotham|Chain|Top|£100+"
    chrome(p, back=True, kpis=["Subscriber Starts~Starts (all years)", "First-Year Stop Rate~Stop rate (all)",
                               "Segment Predicted Risk~Predicted 2005 risk", "Segment Actual Stop Rate~Actual 2005 rate",
                               "Expected Net Value (Contact Plan)~Expected net value", "Realised Net Value (Contact Plan)~Realised net value"])
    table(p, "seg_row", 164, 100, W - G - 164, 80,
          ["c:Segment Scores|Market", "c:Segment Scores|Channel", "c:Segment Scores|RatePlan~Rate plan", "c:Segment Scores|FeeBand~Fee band",
           "c:Segment Scores|ContactLabel~Decision", "c:Segment Scores|Priority", "c:Segment Scores|Starts2005~2005 starts",
           "c:Segment Scores|AvgMonthlyFee~Avg monthly fee"], None)
    bar(p, "seg_starts", *L2[:1], TOP, L2[1], ROW_H, "c:Subscribers|StartYear", ["m:Subscriber Starts~Starts"], "Starts by start year",
        kind="clusteredColumnChart", units=1000, precision=1, color=GREY,
        filters=[{"name": hid("sy", "segment")[:20], "field": C("Subscribers", "StartYear"), "type": "Advanced",
                  "filter": {"Version": 2, "From": [{"Name": "s", "Entity": "Subscribers", "Type": 0}],
                             "Where": [{"Condition": {"Comparison": {"ComparisonKind": 2,
                                                                     "Left": {"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": "StartYear"}},
                                                                     "Right": {"Literal": {"Value": "2000L"}}}}}]},
                  "howCreated": "User"}])
    bar(p, "seg_rate", *R2[:1], TOP, R2[1], ROW_H, "c:Subscribers|ModelSet", ["m:First-Year Stop Rate~First-year stop rate"],
        "First-year stop rate: training (2004) vs test (2005) starts", kind="clusteredColumnChart", precision=1, color=RED,
        sort=("c:Subscribers|ModelSet", "Ascending"), filters=[cat_filter("Subscribers", "ModelSet", ["Train 2004", "Test 2005"], "segrate")])
    bar(p, "seg_fee", G, ROW2_Y, W - 2 * G, ROW2_H, "c:Subscribers|FeeBand", ["m:First-Year Stop Rate~First-year stop rate"],
        "First-year stop rate by monthly fee band", kind="clusteredColumnChart", precision=1, color=TEAL,
        sort=("c:Subscribers|FeeBand", "Ascending"))
    P.append(p)

    # 12 Glossary & Method -----------------------------------------------------------------------------------------
    p = Page("glossary", "Glossary & Method", "How to read this report, and how sure can we be?",
             "hypotheses and decision rules were fixed before the analysis (plan Table 2); verdicts from _PythonNotebook\\outputs\\"
             "hypothesis_results.csv; every DAX measure re-computed in Python (_DaxValidation).")
    chrome(p, headline="Headline - Hypotheses",
           kpis=["Hypotheses Tested", "Hypotheses Supported", "Hypotheses Partly Supported", "Hypotheses Rejected"])
    verdict_ref = "Hypothesis Results.Verdict"
    table(p, "register", G, TOP, 836, FULL_H,
          ["c:Hypothesis Results|Hypothesis Id~ID", "c:Hypothesis Results|Pillar", "c:Hypothesis Results|Hypothesis",
           "c:Hypothesis Results|Evidence", "c:Hypothesis Results|Verdict"],
          "Hypothesis register", sort=("c:Hypothesis Results|Hypothesis Id", "Ascending"), widths=[36, 46, 290, 300, 92],
          value_objects=[{"properties": {"wordWrap": b(True)}},
                         {"properties": {"fontColor": {"solid": {"color": {"expr": M("Verdict Colour")}}}},
                          "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": verdict_ref}}])
    USED_FIELDS.add(("m", "_Measures", "Verdict Colour"))
    textbox(p, "glossary", 860, TOP, 404, FULL_H, [
        {"textRuns": [run("Glossary", "11pt", INK, "Segoe UI Semibold")]},
        *[{"textRuns": [run(t + ": ", "9pt", INK, "Segoe UI Semibold"), run(dsc, "9pt", GREY)]} for t, dsc in [
            ("Look-alike", "a census zip compared with others on z-scored median income and college share."),
            ("Penetration", "ordering households / census households in the zip."),
            ("Implied penetration", "mean penetration of the 5 nearest look-alikes."),
            ("Out of time", "trained on one period, tested on a later one (2004 -> 2005 starts; Jan-Sep 2015 -> 2016 orders)."),
            ("First-year stop", "a subscriber who stops within 365 days of starting."),
            ("AUC", "chance a random stopper is ranked above a random stayer; 0.5 = no skill."),
            ("Cumulative gains", "share of stoppers captured when contacting the riskiest x%."),
            ("Likelihood ratio", "how much an attribute value multiplies the odds of a stop."),
            ("ECE", "expected calibration error: average gap between predicted and actual rates."),
            ("Kappa", "agreement beyond chance; 0 = no better than guessing."),
            ("Net value", "value of saved subscribers minus the cost of the offers."),
        ]],
    ], vco={"background": [{"properties": {"show": b(True), "color": solid(WHITE), "transparency": d(0)}}],
            "border": [{"properties": {"show": b(True), "color": solid(LINE), "radius": d(4)}}], "padding": pad(10, 10, 12, 12)})
    P.append(p)
    return P


# ----------------------------------------------------------------------------------------------- theme + report.json
def theme_payload():
    base = THEME_SRC.read_text(encoding="utf-8")
    guid = hashlib.sha1(base.encode()).hexdigest()[:8]
    name = f"CorporateRed-{guid}.json"
    return name, base.replace("__NAME__", name)


def report_json(theme_name: str) -> dict:
    rj = json.loads((REPORT / "definition" / "report.json").read_text(encoding="utf-8"))
    tc = rj["themeCollection"]
    tc["customTheme"] = {"name": theme_name, "reportVersionAtImport": dict(tc["baseTheme"]["reportVersionAtImport"]),
                         "type": "RegisteredResources"}
    pk = [r for r in rj.get("resourcePackages", []) if r["name"] != "RegisteredResources"]
    pk.append({"name": "RegisteredResources", "type": "RegisteredResources",
               "items": [{"name": theme_name, "path": theme_name, "type": "CustomTheme"}]})
    rj["resourcePackages"] = pk
    return rj


# ----------------------------------------------------------------------------------------------- field check
def check_fields():
    cols = pd.read_csv(CATALOG / "columns_catalog.csv")
    meas = pd.read_csv(CATALOG / "measures_catalog.csv")
    cset = set(zip(cols["table"], cols["column"]))
    mset = set(meas["measure"])
    bad = [f for f in USED_FIELDS if (f[0] == "m" and f[2] not in mset) or (f[0] == "c" and (f[1], f[2]) not in cset)]
    return sorted(bad)


def write(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build():
    pages = build_pages()
    theme_name, theme_text = theme_payload()
    if STAGE.exists():
        shutil.rmtree(STAGE)
    shutil.copytree(REPORT, STAGE, ignore=shutil.ignore_patterns("pages", "RegisteredResources", ".pbi"))
    defn = STAGE / "definition"
    write(defn / "report.json", report_json(theme_name))
    rr = STAGE / "StaticResources" / "RegisteredResources"
    rr.mkdir(parents=True, exist_ok=True)
    (rr / theme_name).write_text(theme_text, encoding="utf-8")
    for pg in pages:
        write(defn / "pages" / pg.name / "page.json", pg.page_json())
        for v in pg.visuals:
            write(defn / "pages" / pg.name / "visuals" / v["name"] / "visual.json", v)
    write(defn / "pages" / "pages.json", {"$schema": PAGES_SCHEMA, "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})
    bad = check_fields()
    n = sum(len(p.visuals) for p in pages)
    print(f"staged {len(pages)} pages, {n} visuals, theme {theme_name} -> {STAGE}")
    for p in pages:
        print(f"  {p.name}  {p.title:22s} visuals={len(p.visuals)}{'  (drill-through, hidden)' if p.hidden else ''}")
    print("field check:", "OK" if not bad else f"MISSING {bad}")
    return pages, theme_name, bad


def desktop_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq PBIDesktop.exe"], capture_output=True, text=True).stdout
    return "PBIDesktop.exe" in out


def install(theme_name: str, live: bool = False):
    """live=True: Desktop has the report open; reload it afterwards with `powerbi-report-author preview <folder> --reload`."""
    if desktop_running() and not live:
        sys.exit("Power BI Desktop is running: close it before installing PBIR files.")
    dst = REPORT / "definition"
    shutil.rmtree(dst / "pages")
    shutil.copytree(STAGE / "definition" / "pages", dst / "pages")
    shutil.copy2(STAGE / "definition" / "report.json", dst / "report.json")
    rr = REPORT / "StaticResources" / "RegisteredResources"
    rr.mkdir(parents=True, exist_ok=True)
    for old in rr.glob("CorporateRed-*.json"):
        if old.name != theme_name:
            old.unlink()
    shutil.copy2(STAGE / "StaticResources" / "RegisteredResources" / theme_name, rr / theme_name)
    print("installed into", REPORT)


if __name__ == "__main__":
    _, theme, missing = build()
    if missing:
        sys.exit(1)
    if "--install" in sys.argv:
        install(theme, live="--live" in sys.argv)
