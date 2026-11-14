"""Hypothesis register: verdicts are recorded only against the decision rules written in the plan (Table 1)."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
from IPython.display import Markdown, display

from .config import DATA

REGISTER = DATA / "hypothesis_register.parquet"
VERDICTS = ("Supported", "Partly supported", "Rejected")


def record(hid, pillar, hypothesis, rule, evidence, verdict, notebook, effect=None, ci_low=None, ci_high=None, caveat=""):
    assert verdict in VERDICTS, verdict
    row = {"id": hid, "pillar": pillar, "hypothesis": hypothesis, "decision_rule": rule, "evidence": evidence,
           "effect": effect, "ci_low": ci_low, "ci_high": ci_high, "verdict": verdict, "caveat": caveat,
           "notebook": notebook, "recorded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")}
    records = pd.read_parquet(REGISTER).to_dict("records") if REGISTER.exists() else []
    records = [r for r in records if r["id"] != hid] + [row]
    reg = pd.DataFrame.from_records(records)
    for c in ("effect", "ci_low", "ci_high"):
        reg[c] = pd.to_numeric(reg[c], errors="coerce").astype("float64")
    reg["_k"] = reg["id"].str[1:].astype(int)
    reg = reg.sort_values("_k").drop(columns="_k")
    reg.to_parquet(REGISTER, index=False)
    return row


def show_register(ids=None):
    reg = pd.read_parquet(REGISTER)
    if ids:
        reg = reg[reg["id"].isin(ids)]
    return reg[["id", "hypothesis", "decision_rule", "evidence", "verdict"]].reset_index(drop=True)


def hypotheses_table(rows):
    """Markdown table for the Introduction section: rows = [(id, hypothesis, test, decision rule)]."""
    lines = ["| ID | Hypothesis | Test | Decision rule (fixed before analysis) |", "|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows]
    display(Markdown("\n".join(lines)))


def md(text):
    display(Markdown(text))
