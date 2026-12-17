"""Where the score gap between two runs comes from, and what the vehicles and riders do in each run.

Usage (from the repo root):
  python docs/analysis/det_vs_full/mechanisms.py label=<run folder> label=<run folder> ...

Prints
  1. the mean per-date squared error per KPI (seed-mean error / tolerance, squared; the bias part of the energy score),
     per run, and for two runs their difference by KPI;
  2. from the seed-42 rider files (files_for_ODT_bins_std_cal/<date>_rs_42.csv), means over the dates: requests,
     served, cancellations (count, median time after the request, share at or after 1700 s), no-shows, mean wait,
     ride time / direct time of served riders, passengers per vehicle-hour (the rides_per_veh_rev_hr definition of
     vali_script_sc_3.py), vehicle-hours with a pickup.
"""
import sys
from pathlib import Path
import glob
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "docs/analysis/phase4"))
import objective_test as O  # noqa: E402
import kpis as K  # noqa: E402
from calibration_kpis import KPI_SCALES  # noqa: E402

COLS = O.OBJECTIVES["fixed-10"]


def true(col):
    return col.astype(str).str.strip().str.lower().isin(["true", "1", "1.0"])


def sq_error(folder):
    S = pd.read_csv(ROOT / folder / "kpis_by_seed.csv")
    S["date"] = pd.to_datetime(S.date).dt.strftime("%Y-%m-%d")
    R = K.real_table()
    D, _ = O.score(S, R[R.date.isin(S.date.unique())], "fixed-10", scales=KPI_SCALES)
    return D[COLS].mean()


def rider_stats(folder):
    rows = []
    for fn in sorted(glob.glob(str(ROOT / folder / "files_for_ODT_bins_std_cal" / "*_rs_42.csv"))):
        u = pd.read_csv(fn)
        a = {"requests": len(u)}
        srv = u.pickup_time.notna(); a["served"] = int(srv.sum())
        dc = true(u.diffusion_cancelled) if "diffusion_cancelled" in u else pd.Series(False, index=u.index)
        detc = true(u.deterministic_cancelled) if "deterministic_cancelled" in u else pd.Series(False, index=u.index)
        haz = true(u.hazard_cancelled) if "hazard_cancelled" in u else pd.Series(False, index=u.index)
        a["cancelled"] = int((dc | detc | haz).sum())
        ct = pd.concat([(u.diffusion_decision_time - u.rq_time)[dc],
                        (u.deterministic_cancel_timestamp - u.rq_time)[detc],
                        (u.decision_time - u.rq_time)[haz]])
        a["cancel time median s"] = ct.median()
        a["cancel at >= 1700 s %"] = 100 * (ct >= 1700).mean() if len(ct) else np.nan
        a["no-shows"] = int(true(u.no_show_stat).sum()) if "no_show_stat" in u else 0
        s = u[srv]
        a["wait mean s"] = (s.pickup_time - s.rq_time).mean()
        a["ride / direct"] = ((s.dropoff_time - s.pickup_time) / s.direct_route_travel_time).mean()
        s = s.assign(h=(s.pickup_time // 3600 % 24).astype(int))
        hh = s.groupby("h").agg(p=("number_passenger", "sum"), v=("vehicle_id", "nunique"))
        a["pax per veh-h"] = (hh.p / hh.v).mean()
        a["veh-hours with a pickup"] = hh.v.sum()
        rows.append(a)
    return pd.DataFrame(rows).mean()


def main(args):
    runs = [a.split("=", 1) for a in args]
    pd.set_option("display.width", 250)
    E = pd.DataFrame({l: sq_error(f) for l, f in runs})
    if len(runs) == 2:
        a, b = E.columns
        E[f"{b} - {a}"] = E[b] - E[a]
    print("Mean per-date squared error / tolerance^2 (fixed-10):")
    print(E.round(3).to_string()); print("sum:", E.sum().round(3).to_dict())
    print("\nSeed 42, mean over the dates:")
    print(pd.DataFrame({l: rider_stats(f) for l, f in runs}).round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1:])
