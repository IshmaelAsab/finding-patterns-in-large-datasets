"""Shared configuration: paths, seed, decision constants and the colour palette."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # project root
NB = ROOT / "_PythonNotebook"
DATA = NB / "_Data"                                  # parquet layers
OUT = NB / "outputs"                                 # exports for Power BI
IMG = NB / "images"                                  # figures
RAW = ROOT / "_Data" / "raw"                         # offline extracts (single source)
DAXREF = ROOT / "_DaxValidation" / "reference"       # DAX reference values (Phase 2)

SEED = 20261114
N_BOOT = 1000                    # bootstrap replicates for confidence intervals
MIN_CELL = 500                   # minimum training rows per lookup cell (decision OQ-08)
TRAIN_YEAR, TEST_YEAR = 2004, 2005
AOV_TRAIN, AOV_TEST = 2015, 2016  # Jan-Sep like-for-like (decision OQ-09)
OFFER_COST, SAVE_RATE, VALUE_MONTHS = 20.0, 0.20, 12   # targeting defaults (decision OQ-10)
CONTACT_DEFAULT = 0.20

# Okabe-Ito colour-blind-safe palette; corporate red is reserved for alerts / the highlighted series
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#000000"]
ALERT = "#E60000"
POSITIVE = "#007C92"
NEUTRAL = "#4A4D4E"
GRID = "#D9D9D9"

for p in (DATA, OUT, IMG):
    p.mkdir(parents=True, exist_ok=True)
