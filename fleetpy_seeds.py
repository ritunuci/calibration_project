"""FleetPy random seeds per date. Shared by the calibration and validation scripts.

With the same five seeds (42-46) on every date, one lucky seed moves all dates together, so a score looks more certain
than it is (docs/analysis/det_vs_full/findings.md, section 8). A seed block gives every date its own five seeds.

  block 0       the original seeds 42-46 on every date
  block b >= 1  100000 b + 10 (days since 2024-01-01) + 0..4: not used by any other date or block

Used so far: blocks 1 and 2 on the 15 validation dates (findings section 8 and the hazard-model tests).
The result folders keep their names (..._rs_42 to ..._rs_46) in every block; only random_seed changes.
"""
import re
from pathlib import Path

import pandas as pd

SEED_LABELS = (42, 43, 44, 45, 46)


def fleetpy_seed(date, label, block=0):
    """random_seed of one date and seed label (42-46)"""
    if label not in SEED_LABELS or block < 0:
        raise ValueError(f"label {label}, block {block}")
    if block == 0:
        return label
    return 100000 * block + 10 * (pd.Timestamp(date) - pd.Timestamp("2024-01-01")).days + label - SEED_LABELS[0]


def write_scenario_seeds(scenario_csv, date, block=0):
    """Set random_seed in FleetPy's scenario file for one date. Edits the file in place: only the last column of the
    active rows ..._rs_42 to ..._rs_46 changes (block 0 restores 42-46). Returns the five seeds."""
    path = Path(scenario_csv)
    text = path.read_bytes().decode("utf-8")
    seeds = [fleetpy_seed(date, label, block) for label in SEED_LABELS]
    for label, seed in zip(SEED_LABELS, seeds):
        text, n = re.subn(rf"(?m)^([^#\r\n]*_rs_{label}),\d+", rf"\g<1>,{seed}", text)
        if n != 1:
            raise ValueError(f"{path}: {n} active rows for rs_{label}, expected 1")
    path.write_bytes(text.encode("utf-8"))
    return seeds
