"""Run DAX queries against the open Power BI Desktop model through ADOMD.NET (pythonnet).

Values are returned without loss of precision:
  * System.Decimal (Fixed Decimal / currency) -> exact decimal string
  * Double -> Python float (repr keeps 17 significant digits)
  * DateTime -> ISO date/time string
  * BLANK -> None
"""
from __future__ import annotations

import glob
import os
from pathlib import Path

import pandas as pd

ADOMD_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft.NET\ADOMD.NET\160\Microsoft.AnalysisServices.AdomdClient.dll",
    r"C:\Program Files\DAX Studio\bin\Microsoft.AnalysisServices.AdomdClient.dll",
]

_loaded = False


def _load():
    global _loaded
    if _loaded:
        return
    import clr  # pythonnet

    for dll in ADOMD_CANDIDATES:
        if os.path.exists(dll):
            clr.AddReference(dll)
            _loaded = True
            return
    raise FileNotFoundError("Microsoft.AnalysisServices.AdomdClient.dll not found; install ADOMD.NET or DAX Studio.")


def find_port() -> int:
    """Port of the running Power BI Desktop model (env PBI_PORT overrides)."""
    if os.environ.get("PBI_PORT"):
        return int(os.environ["PBI_PORT"])
    home = Path.home()
    patterns = [
        str(home / "Microsoft" / "Power BI Desktop Store App" / "AnalysisServicesWorkspaces" / "*" / "Data" / "msmdsrv.port.txt"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Power BI Desktop", "AnalysisServicesWorkspaces", "*", "Data", "msmdsrv.port.txt"),
    ]
    files = [f for p in patterns for f in glob.glob(p)]
    if not files:
        raise RuntimeError("No running Power BI Desktop model found (open PBIReport.pbip first) or set PBI_PORT.")
    newest = max(files, key=os.path.getmtime)
    raw = open(newest, "rb").read()
    text = raw.decode("utf-16-le") if b"\x00" in raw else raw.decode("utf-8")
    return int(text.strip().strip("\x00"))


def _convert(v):
    if v is None:
        return None
    tn = type(v).__name__
    if tn == "DBNull":
        return None
    if tn == "Decimal":  # System.Decimal
        return str(v.ToString(System_Globalization_Invariant()))
    if tn == "DateTime":
        return v.ToString("yyyy-MM-ddTHH:mm:ss")
    return v


_inv = None


def System_Globalization_Invariant():
    global _inv
    if _inv is None:
        from System.Globalization import CultureInfo
        _inv = CultureInfo.InvariantCulture
    return _inv


class Connection:
    def __init__(self, port: int | None = None, timeout_s: int = 900):
        _load()
        from Microsoft.AnalysisServices.AdomdClient import AdomdConnection

        self.port = port or find_port()
        self.conn = AdomdConnection(f"Data Source=localhost:{self.port};Timeout={timeout_s}")
        self.conn.Open()
        self.timeout_s = timeout_s

    def query(self, dax: str) -> pd.DataFrame:
        from Microsoft.AnalysisServices.AdomdClient import AdomdCommand

        cmd = AdomdCommand(dax, self.conn)
        cmd.CommandTimeout = self.timeout_s
        reader = cmd.ExecuteReader()
        try:
            names = [reader.GetName(i) for i in range(reader.FieldCount)]
            types = [reader.GetFieldType(i).Name for i in range(reader.FieldCount)]
            rows = []
            while reader.Read():
                rows.append([None if reader.IsDBNull(i) else _convert(reader.GetValue(i)) for i in range(reader.FieldCount)])
        finally:
            reader.Close()
        df = pd.DataFrame(rows, columns=names, dtype=object)  # object dtype keeps BLANK as None (no NaN coercion)
        df.attrs["types"] = dict(zip(names, types))
        return df

    def close(self):
        self.conn.Close()
