"""Crop every content visual out of the 2x page screenshots, using each visual's position in the PBIR definition.

    py -3.12 _doc/build/crop_visuals.py   ->  _doc/images/visuals/<page#>_<visual key>.png  + visuals_index.json

Page images (_doc/images/pages/NN_*.png) are the 1280 x 720 canvas captured at 2452 x 1380 px.
Decorative visuals (shapes, textboxes, navigator, buttons, slicers) are skipped; the header strip
(title and headline) and the KPI row are cropped as page-level "context" images.
"""
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PAGES = ROOT / "PBIReport.Report" / "definition" / "pages"
SHOTS = ROOT / "_doc" / "images" / "pages"
OUT = ROOT / "_doc" / "images" / "visuals"
OUT.mkdir(parents=True, exist_ok=True)
SKIP = {"shape", "textbox", "pageNavigator", "actionButton", "slicer"}
PAD = 3  # canvas px around each visual


def title_of(v):
    try:
        return v["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'").replace("''", "'")
    except (KeyError, IndexError):
        return ""


def main():
    order = json.loads((PAGES / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    shots = sorted(SHOTS.glob("*.png"))
    index = []
    for n, (pid, shot) in enumerate(zip(order, shots), 1):
        img = Image.open(shot).convert("RGB")
        sx, sy = img.width / 1280, img.height / 720
        page = json.loads((PAGES / pid / "page.json").read_text(encoding="utf-8"))["displayName"]

        def crop(x, y, w, h, name):
            box = (max(0, round((x - PAD) * sx)), max(0, round((y - PAD) * sy)),
                   min(img.width, round((x + w + PAD) * sx)), min(img.height, round((y + h + PAD) * sy)))
            f = OUT / f"{n:02d}_{name}.png"
            img.crop(box).save(f, optimize=True)
            return f.name

        index.append({"page": n, "page_name": page, "key": "headline", "type": "context", "title": "Header, slicers and headline",
                      "file": crop(0, 0, 1280, 182, "headline")})
        index.append({"page": n, "page_name": page, "key": "kpis", "type": "context", "title": "KPI row", "file": crop(16, 186, 1248, 86, "kpis")})
        vis = []
        for vf in (PAGES / pid / "visuals").glob("*/visual.json"):
            v = json.loads(vf.read_text(encoding="utf-8"))
            t = v["visual"]["visualType"]
            pos = v["position"]
            if t in SKIP or (t == "cardVisual" and pos["y"] < 186) or (t == "cardVisual" and pos["y"] == 188):
                continue
            if t == "tableEx" and pos["y"] < 186:   # drill-through identity strip
                vis.append((pos["y"], pos["x"], v, t, pos, "identity"))
                continue
            vis.append((pos["y"], pos["x"], v, t, pos, None))
        for i, (_, _, v, t, pos, kind) in enumerate(sorted(vis, key=lambda r: (r[0], r[1])), 1):
            name = f"v{i:02d}"
            index.append({"page": n, "page_name": page, "key": name, "type": t, "title": title_of(v) or ("Identity strip" if kind else t),
                          "file": crop(pos["x"], pos["y"], pos["width"], pos["height"], name), "w": pos["width"], "h": pos["height"]})
    (OUT / "visuals_index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(index), "images ->", OUT)
    for r in index:
        print(r["page"], r["key"], r["type"], "|", r["title"][:80])


if __name__ == "__main__":
    main()
