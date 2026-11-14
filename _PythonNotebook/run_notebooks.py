"""Build every notebook from its source in src/ and execute it top to bottom in a fresh kernel.

Sources use '# %%' (code) and '# %% [markdown]' (markdown, lines prefixed with '# ') cell markers.

    py -3.12 _PythonNotebook/run_notebooks.py            all notebooks in order
    py -3.12 _PythonNotebook/run_notebooks.py 03 04      selected notebooks
    py -3.12 _PythonNotebook/run_notebooks.py --clean    delete layers, outputs and images first, then run all

A notebook fails the run if any cell raises or writes to stderr (warnings count as failures).
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
KERNEL = "dm312"


def parse_source(text: str):
    cells, kind, buf = [], None, []

    def flush():
        if kind is None:
            return
        body = "\n".join(buf).strip("\n")
        if kind == "md":
            body = "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in body.splitlines())
            cells.append(nbf.v4.new_markdown_cell(body.strip()))
        elif body.strip():
            cells.append(nbf.v4.new_code_cell(body))

    for line in text.splitlines():
        if line.startswith("# %%"):
            flush()
            kind, buf = ("md" if "[markdown]" in line else "code"), []
        else:
            buf.append(line)
    flush()
    return cells


def kernel_path():
    d = HERE / ".kernel" / "kernels" / KERNEL
    d.mkdir(parents=True, exist_ok=True)
    (d / "kernel.json").write_text(json.dumps({"argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                                               "display_name": "Python 3.12 (data mining)", "language": "python"}), encoding="utf-8")
    return HERE / ".kernel"


def run_one(src: Path):
    from nbclient import NotebookClient

    nb = nbf.v4.new_notebook()
    nb["cells"] = parse_source(src.read_text(encoding="utf-8"))
    nb["metadata"] = {"kernelspec": {"name": KERNEL, "display_name": "Python 3.12 (data mining)", "language": "python"},
                      "language_info": {"name": "python"}}
    out = HERE / f"{src.stem}.ipynb"
    t0 = time.time()
    client = NotebookClient(nb, timeout=5400, kernel_name=KERNEL, resources={"metadata": {"path": str(HERE)}})
    try:
        client.execute()
    finally:
        nbf.write(nb, out)
    stderr = [o.get("text", "")[:300] for c in nb.cells if c.cell_type == "code" for o in c.get("outputs", []) if o.get("name") == "stderr"]
    if stderr:
        raise RuntimeError(f"{src.stem}: stderr output (warnings are not allowed):\n" + "\n".join(stderr))
    return time.time() - t0


def main(args):
    if sys.platform == "win32":
        import asyncio
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # zmq needs a selector loop
    os.environ["JUPYTER_PATH"] = str(kernel_path()) + os.pathsep + os.environ.get("JUPYTER_PATH", "")
    os.environ["PYTHONWARNINGS"] = "error::FutureWarning"
    if "--clean" in args:
        for d in ("_Data", "outputs", "images"):
            shutil.rmtree(HERE / d, ignore_errors=True)
        args = [a for a in args if a != "--clean"]
    sources = sorted(SRC.glob("[0-9][0-9]_*.py"))
    if args:
        sources = [s for s in sources if s.name[:2] in args]
    for s in sources:
        secs = run_one(s)
        print(f"{s.stem:36s} OK  {secs:7.1f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
