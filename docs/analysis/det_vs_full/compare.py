"""Full vs deterministic model on the 15 validation dates: paired per-date scores and the decision rule agreed on
2026-12-12 (docs/plan.md, "Full vs deterministic model study").

Usage (from the repo root):
  python docs/analysis/det_vs_full/compare.py det40=<run folder> det32=<run folder> ... full43=<run folder> ...

Labels starting with "det" are deterministic runs, labels starting with "full" full-model runs; give them in rank order
(best calibration score first). Prints, for the 10-KPI score and for the score without the cancellation KPI
("no-cancel-9", the sensitivity check):
  - each run's validation score (as vali_compare_sc_3.py);
  - every full x deterministic pair, the rank pairs, and the mean of the full runs against the mean of the
    deterministic runs: per-date difference full - det (positive = deterministic better) +- SE, wins, and the verdict.
Rule: full better if its per-date score is lower by more than 2 SE and it wins on at least 8 of 15 dates;
deterministic better by the same test in reverse; else no difference.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "docs/analysis/phase4"))
import objective_test as O  # noqa: E402
import kpis as K  # noqa: E402
from calibration_kpis import KPI_SCALES  # noqa: E402

O.OBJECTIVES["no-cancel-9"] = [c for c in O.OBJECTIVES["fixed-10"] if c != "cancellation_rate_percent"]
OBJS = ("fixed-10", "no-cancel-9")


def load(folder):
    S = pd.read_csv(ROOT / folder / "kpis_by_seed.csv")
    S["date"] = pd.to_datetime(S.date).dt.strftime("%Y-%m-%d")
    return S


def per_date(runs):
    R = K.real_table()
    res = {}
    for lbl, folder in runs:
        S = load(folder)
        res[lbl] = {}
        for obj in OBJS:
            D, sc = O.score(S, R[R.date.isin(S.date.unique())], obj, scales=KPI_SCALES)
            res[lbl][obj] = (D.set_index("date").es, sc)
    return res


def rule(full, det):
    """full, det: per-date score Series. Returns (mean diff full - det, SE, full wins, det wins, n, verdict)."""
    d = (full - det).dropna()
    n = len(d); m = d.mean(); se = d.std(ddof=1) / np.sqrt(n)
    fw = int((d < 0).sum()); dw = int((d > 0).sum())
    if m < -2 * se and fw > n / 2:
        v = "full better"
    elif m > 2 * se and dw > n / 2:
        v = "deterministic better"
    else:
        v = "no difference"
    return m, se, fw, dw, n, v


def fmt(r):
    m, se, fw, dw, n, v = r
    return f"{m:+.3f} +- {se:.3f} ({abs(m) / se:.1f} SE); full wins {fw}/{n}, det wins {dw}/{n} -> {v}"


def main(args):
    runs = [a.split("=", 1) for a in args]
    dets = [l for l, _ in runs if l.startswith("det")]
    fulls = [l for l, _ in runs if l.startswith("full")]
    res = per_date(runs)
    for obj in OBJS:
        print(f"\n===== {obj}")
        for l in dets + fulls:
            print(f"  {l:10s} score {res[l][obj][1]:.3f}")
        print("  all pairs (diff = full - det):")
        for f in fulls:
            for d in dets:
                print(f"    {f} vs {d}: {fmt(rule(res[f][obj][0], res[d][obj][0]))}")
        if len(fulls) == len(dets) > 1:
            print("  rank pairs:")
            for f, d in zip(fulls, dets):
                print(f"    {f} vs {d}: {fmt(rule(res[f][obj][0], res[d][obj][0]))}")
        fm = pd.concat([res[f][obj][0] for f in fulls], axis=1).mean(axis=1)
        dm = pd.concat([res[d][obj][0] for d in dets], axis=1).mean(axis=1)
        print(f"  mean of {fulls} vs mean of {dets}: {fmt(rule(fm, dm))}")
    print("\nPer-date scores (fixed-10):")
    print(pd.DataFrame({l: res[l]["fixed-10"][0] for l in dets + fulls}).round(2).to_string())


if __name__ == "__main__":
    main(sys.argv[1:])
