"""Visual standards: colour-blind-safe palette, one value axis, direct labels for up to 4 series, and an automatic
check for clipped or overlapping text before every figure is saved to images/NN_<name>.png."""
from __future__ import annotations

import itertools

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mtick  # noqa: E402
import numpy as np  # noqa: E402

from .config import ALERT, GRID, IMG, NEUTRAL, OKABE_ITO  # noqa: E402

FIG_LOG: list = []


def setup():
    plt.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 160, "font.family": "Arial", "font.size": 10,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.labelsize": 10,
        "axes.edgecolor": NEUTRAL, "axes.labelcolor": NEUTRAL, "xtick.color": NEUTRAL, "ytick.color": NEUTRAL,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID,
        "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False,
        "axes.prop_cycle": matplotlib.cycler(color=OKABE_ITO),
    })


def palette(n):
    return OKABE_ITO[:n] if n <= len(OKABE_ITO) else [plt.cm.viridis(i / (n - 1)) for i in range(n)]


def pct(ax, axis="y", decimals=0):
    f = mtick.PercentFormatter(1.0, decimals=decimals)
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(f)


def money(ax, axis="y", unit=""):
    scale = {"K": 1e3, "M": 1e6, "": 1}[unit]
    f = mtick.FuncFormatter(lambda v, _: f"£{v / scale:,.0f}{unit}" if unit else f"£{v:,.0f}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(f)


def direct_labels(ax, x, ys, labels, colors=None, fmt="{}", min_gap_frac=0.04, dx_frac=0.01):
    """Label line ends directly (<= 4 series); labels are nudged apart vertically to avoid overlap."""
    assert len(ys) <= 4, "use a legend for more than 4 series"
    colors = colors or palette(len(ys))
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * min_gap_frac
    ends = sorted([(float(y[-1]), i) for i, y in enumerate(ys)])
    pos = []
    for v, i in ends:
        p = v if not pos or v - pos[-1][0] >= gap else pos[-1][0] + gap
        pos.append((p, i))
    xr = ax.get_xlim()
    for p, i in pos:
        ax.annotate(fmt.format(labels[i]), xy=(x[-1], ys[i][-1]), xytext=(x[-1] + (xr[1] - xr[0]) * dx_frac, p),
                    color=colors[i], fontsize=9, va="center", ha="left", annotation_clip=False)


def _text_artists(fig):
    arts = []
    for ax in fig.axes:
        arts += [ax.title, ax._left_title, ax._right_title, ax.xaxis.label, ax.yaxis.label]
        for axis, (lo, hi) in ((ax.xaxis, sorted(ax.get_xlim())), (ax.yaxis, sorted(ax.get_ylim()))):
            # only tick labels inside the visible range are drawn
            arts += [t for t, loc in zip(axis.get_ticklabels(), axis.get_ticklocs()) if lo - 1e-9 <= loc <= hi + 1e-9]
        arts += [t for t in ax.texts]
        leg = ax.get_legend()
        if leg:
            arts += list(leg.get_texts())
    arts += list(fig.texts)
    if getattr(fig, "_suptitle", None):
        arts.append(fig._suptitle)
    seen, out = set(), []
    for a in arts:
        if a is not None and id(a) not in seen and a.get_visible() and a.get_text().strip():
            seen.add(id(a))
            out.append(a)
    return out


def check(fig):
    """Return a list of problems: missing title, text outside the figure, overlapping text."""
    issues = []
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    fb = fig.bbox
    if not any(ax.get_title(loc="left") or ax.get_title() for ax in fig.axes) and not getattr(fig, "_suptitle", None):
        issues.append("no title")
    arts = _text_artists(fig)
    boxes = []
    for a in arts:
        bb = a.get_window_extent(r)
        if bb.x0 < fb.x0 - 1 or bb.y0 < fb.y0 - 1 or bb.x1 > fb.x1 + 1 or bb.y1 > fb.y1 + 1:
            issues.append(f"clipped: '{a.get_text()[:30]}'")
        boxes.append((a, bb))
    for (a, b1), (c, b2) in itertools.combinations(boxes, 2):
        if b1.overlaps(b2):
            ov = (min(b1.x1, b2.x1) - max(b1.x0, b2.x0)) * (min(b1.y1, b2.y1) - max(b1.y0, b2.y0))
            if ov > 4:  # pixels^2
                issues.append(f"overlap: '{a.get_text()[:25]}' / '{c.get_text()[:25]}'")
    return issues


def save(fig, name, strict=True):
    """Check, then save images/<name>.png. name must start with the notebook number, e.g. '03_penetration_income'."""
    assert name[:2].isdigit() and name[2] == "_", "figure names use the notebook-number prefix"
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fig.tight_layout()  # keep labels inside the canvas before checking
    issues = check(fig)
    if issues and strict:
        raise AssertionError(f"figure {name} failed checks: {issues}")
    path = IMG / f"{name}.png"
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    FIG_LOG.append({"figure": path.name, "issues": "; ".join(issues) or "none"})
    plt.close(fig)
    try:  # show the checked, saved image inline when running in a notebook
        from IPython import get_ipython
        from IPython.display import Image, display
        if get_ipython() is not None:
            display(Image(filename=str(path)))
    except ImportError:
        pass
    return path


__all__ = ["setup", "palette", "pct", "money", "direct_labels", "check", "save", "ALERT", "NEUTRAL"]
