"""Full vs deterministic model: when do riders cancel, counted from the request? Simulated (seed-42 rider records of
vali_script_sc_3.py runs) vs real (TIME_OUTCOME - REQUEST_TIME of Cancelled requests, minute resolution) on the dates
of the runs. Extends docs/analysis/phase6/cancel_timing.py to the deterministic cancellation model.

Diffusion model: cancel time = diffusion_decision_time - rq_time. Deterministic model: cancel time =
deterministic_cancel_timestamp - rq_time for riders with deterministic_cancelled True (the coin came up and the rider
was not yet picked up). Hazard model: cancel time = decision_time - rq_time for riders with hazard_cancelled True.

"Largest gap" is the largest difference, in percentage points, between the simulated and the real share cancelled
within 60, 200, 600 and 1200 s: a coarse Kolmogorov-Smirnov distance on the bands that Phase 6 findings §10 reports
for tests C1 and C2.

Needs the raw request file (not in the repo).  Usage (from the repo root):
  python docs/analysis/det_vs_full/cancel_timing.py label=<run folder> [label=<run folder> ...]
"""
import glob
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "docs/analysis/phase4"))
import kpis as K  # noqa: E402

BANDS = [60, 200, 300, 600, 900, 1200]
GAP_BANDS = [60, 200, 600, 1200]


def is_true(s):
    return s.astype(str).str.lower() == "true"


def sim_cancel_times(run):
    rows = []
    for f in sorted(glob.glob(str(Path(run) / "files_for_ODT_bins_std_cal" / "*_rs_42.csv"))):
        u = pd.read_csv(f)
        if "deterministic_cancelled" in u and is_true(u.deterministic_cancelled).any():
            c = u[is_true(u.deterministic_cancelled)]
            t, end = c.deterministic_cancel_timestamp - c.rq_time, pd.Series(np.nan, index=c.index)
        elif "hazard_cancelled" in u and is_true(u.hazard_cancelled).any():
            c = u[is_true(u.hazard_cancelled)]
            t, end = c.decision_time - c.rq_time, pd.Series(np.nan, index=c.index)
        else:
            c = u[is_true(u.diffusion_cancelled)]
            t, end = c.diffusion_decision_time - c.rq_time, is_true(c.max_diff_dec_time_reached).astype(float)
        rows.append(pd.DataFrame({"date": Path(f).name[:10], "t": t, "at_end": end}))
    return pd.concat(rows)


def summary(t, at_end=None):
    out = {"cancellations": len(t), "median s": t.median(), "mean s": t.mean()}
    out.update({f"% within {b} s": 100 * (t <= b).mean() for b in BANDS})
    out["% at window end"] = 100 * at_end.mean() if at_end is not None else np.nan
    out["rider-h waiting before cancelling"] = t.sum() / 3600
    return out


def main(args):
    cols, dates = {}, None
    for a in args:
        label, run = a.split("=", 1)
        s = sim_cancel_times(run)
        d = set(s.date)
        if dates is not None and d != dates:
            raise SystemExit(f"{label}: other dates than the first run")
        dates = d
        cols[label] = summary(s.t, s.at_end)
    raw = K.load_raw()
    raw = raw[raw.date.astype(str).isin(dates) & (raw.TRIP_OUTCOME == "Cancelled")]
    t = (pd.to_datetime(raw.TIME_OUTCOME, format="%m/%d/%Y %H:%M") - raw.REQUEST_TIME).dt.total_seconds()
    real = f"real ({len(dates)} dates)"
    cols[real] = summary(t)
    df = pd.DataFrame(cols)
    df.loc["largest gap to real, points"] = [
        max(abs(df.loc[f"% within {b} s", c] - df.loc[f"% within {b} s", real]) for b in GAP_BANDS) for c in df]
    df.loc["largest gap to real, points", real] = np.nan
    pd.set_option("display.width", 200)
    print(df.round(1).to_string())


if __name__ == "__main__":
    main(sys.argv[1:])
