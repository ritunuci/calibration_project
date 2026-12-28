"""Do riders react to the wait at booking? Share of accepted riders who cancel early (within 1 minute of the request,
measured on the minute stamps) and later, by stand-in wait band. Real data and simulated runs.

Stand-in wait: the median actual wait of the other Completed riders who requested on the same date within +-15
minutes, as in cancel_vs_wait.py (the real data has no offered wait). Simulated riders get the stand-in from their own
seed-day. "Early" is k <= 1 whole minutes between the request and the cancellation stamps (real TIME_OUTCOME -
REQUEST_TIME, both cut to the minute). The simulated requests sit on whole minutes, so each simulated cancel time d is
seen as floor((U + d) / 60) with U drawn uniformly in [0, 60) s (fixed seed), like a real request at an unknown
second of its minute (see cancel_timing.py).

Real: the 63 study dates (48 calibration + 15 validation) and the other dates of the raw file. Simulated: all seeds in
riders_by_seed/ (runs from D19 on), else the seed-42 records. Used in findings.md §12 ("When the full model cancels
too late") and recalibration_plan.md §7.

Needs the raw request file (not in the repo).  Usage (from the repo root):
  python docs/analysis/det_vs_full/early_by_wait.py [label=<run folder> ...]
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "docs/analysis/det_vs_full"), str(ROOT / "docs/analysis/phase4")]
import cancel_timing as T  # noqa: E402
import cancel_vs_wait as C  # noqa: E402
import kpis as K  # noqa: E402

WINDOW = 15     # minutes, as in cancel_vs_wait.py


def table(s, name):
    s = s.copy()
    cancel = s.cancel.astype(bool)
    s["early"] = cancel & (s.t_cancel_s <= 60)
    s["later"] = cancel & (s.t_cancel_s > 60)
    g = s.groupby("band", observed=True)
    t = pd.DataFrame({"riders": g.size(), "early % (<= 1 min)": 100 * g.early.mean(), "later %": 100 * g.later.mean()})
    print(f"\n=== {name}: {len(s)} accepted riders, {int(cancel.sum())} cancelled")
    print(t.round(2).to_string())


def sim_for_stand_in(run, rng):
    """A run's riders in the columns cancel_vs_wait.stand_in expects; one group ("date") per seed-day."""
    seeds = "all" if list((Path(run) / "riders_by_seed").glob("*.csv")) else "42"
    s = T.sim_riders(run, seeds)
    outcome = np.where(s.cancelled, "Cancelled", np.where(s.no_show, "No-Showed", "Completed"))
    seen = 60 * np.floor((rng.uniform(0, 60, len(s)) + s.t.values) / 60)
    return pd.DataFrame({"date": s.file, "REQUEST_TIME": pd.to_datetime(s.date) + pd.to_timedelta(s.rq_time, unit="s"),
                         "TRIP_OUTCOME": outcome, "wait_s": np.where(outcome == "Completed", s.exit, np.nan),
                         "t_cancel_s": np.where(s.cancelled, seen, np.nan)}), seeds


def main(args):
    pd.set_option("display.width", 200)
    real = C.stand_in(C.real_riders(), WINDOW)
    study = set(K.real_table().date.astype(str))
    table(real[real.date.isin(study)], f"real, {real[real.date.isin(study)].date.nunique()} study dates")
    table(real[~real.date.isin(study)], f"real, {real[~real.date.isin(study)].date.nunique()} other dates")
    rng = np.random.default_rng(0)
    for a in args:
        label, run = a.split("=", 1)
        s, seeds = sim_for_stand_in(run, rng)
        table(C.stand_in(s, WINDOW), f"{label} ({'all seeds' if seeds == 'all' else 'seed 42'})")


if __name__ == "__main__":
    main(sys.argv[1:])
