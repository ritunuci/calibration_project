"""Rider level: do riders cancel more when the wait they face is long? Real data, and the same test on simulated riders.

The real data has no offered or promised wait (SCHEDULED_PICKUP_TIME is empty), and a rider who cancels is never
picked up. Stand-in for the wait a rider faced: the median actual wait (pickup - request, s) of the other Completed
riders who requested on the same date within +-WINDOW minutes (at least MIN_NB of them). Simulated riders get the
same stand-in from their own run, so real and simulated are measured the same way.

Riders: those who accepted an offer (Completed, Cancelled, No-Showed). Outcome: Cancelled.
For each data set prints:
  - cancelled share by stand-in band, overall and by period (AM peak 8-10 h, PM peak 15-18 h, off-peak);
  - median time to cancel by stand-in band (real: TIME_OUTCOME - REQUEST_TIME, minute resolution);
  - logistic regression of cancelling on the stand-in (per 5 min), with period dummies, without and with date
    fixed effects (the second uses only the variation within a day): odds ratio per 5 min and 95 % CI.
Real data sets: all dates in the raw file, the 63 study dates (48 calibration + 15 validation), and, when run folders
are given, the dates of the runs. Simulated: the seed-42 rider records of each run (files_for_ODT_bins_std_cal).

Caveats: the stand-in is the wait other riders got, not the wait this rider was offered; a cancellation frees vehicle
time and shortens neighbours' waits (biases towards no effect); busy times may also bring different riders.

Needs the raw request file (not in the repo).  Usage (from the repo root):
  python docs/analysis/det_vs_full/cancel_vs_wait.py [--window 15] [label=<run folder> ...]
"""
import argparse
import glob
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "docs/analysis/phase4"))
import kpis as K  # noqa: E402

MIN_NB = 3
BINS = [0, 5, 10, 15, 20, 25, 30, np.inf]   # minutes
LABELS = ["<5", "5-10", "10-15", "15-20", "20-25", "25-30", ">=30"]


def period(h):
    return np.where((h >= 8) & (h < 10), "AM peak", np.where((h >= 15) & (h < 18), "PM peak", "off-peak"))


def stand_in(d_all, window):
    """d_all: date, REQUEST_TIME (datetime), TRIP_OUTCOME, wait_s (Completed riders), t_cancel_s (Cancelled riders)."""
    rows = []
    for _, d in d_all.groupby("date"):
        t = d.REQUEST_TIME.values.astype("datetime64[s]").astype(np.int64)
        comp = (d.TRIP_OUTCOME == "Completed").values
        tc, wc = t[comp], d.wait_s.values[comp]
        order = np.argsort(tc); tc, wc = tc[order], wc[order]
        acc = d.TRIP_OUTCOME.isin(["Completed", "Cancelled", "No-Showed"]).values
        for i in np.flatnonzero(acc):
            lo, hi = np.searchsorted(tc, t[i] - window * 60), np.searchsorted(tc, t[i] + window * 60, side="right")
            w = wc[lo:hi]
            if comp[i]:   # leave the rider's own wait out
                w = np.delete(w, np.flatnonzero(w == d.wait_s.values[i])[:1])
            rows.append((d.index[i], np.median(w) if len(w) >= MIN_NB else np.nan))
    s = pd.DataFrame(rows, columns=["idx", "proxy_s"]).set_index("idx")
    out = d_all.loc[s.index].join(s)
    out["cancel"] = (out.TRIP_OUTCOME == "Cancelled").astype(float)
    out["period"] = period(out.REQUEST_TIME.dt.hour)
    out["band"] = pd.cut(out.proxy_s / 60, BINS, labels=LABELS, right=False)
    return out.dropna(subset=["proxy_s"])


def real_riders():
    raw = K.load_raw()
    t_out = pd.to_datetime(raw.TIME_OUTCOME, format="%m/%d/%Y %H:%M", errors="coerce")
    return pd.DataFrame({"date": raw.date.astype(str), "REQUEST_TIME": raw.REQUEST_TIME, "TRIP_OUTCOME": raw.TRIP_OUTCOME,
                         "wait_s": raw.diff_pickup_request,
                         "t_cancel_s": np.where(raw.TRIP_OUTCOME == "Cancelled",
                                                (t_out - raw.REQUEST_TIME).dt.total_seconds(), np.nan)})


def is_true(s):
    return s.astype(str).str.lower() == "true"


def sim_riders(run):
    rows = []
    for f in sorted(glob.glob(str(Path(run) / "files_for_ODT_bins_std_cal" / "*_rs_42.csv"))):
        u = pd.read_csv(f)
        date = Path(f).name[:10]
        none = pd.Series(False, index=u.index)
        dc = is_true(u.diffusion_cancelled) if "diffusion_cancelled" in u else none
        detc = is_true(u.deterministic_cancelled) if "deterministic_cancelled" in u else none
        haz = is_true(u.hazard_cancelled) if "hazard_cancelled" in u else none
        ns = is_true(u.no_show_stat) if "no_show_stat" in u else none
        canc = dc | detc | haz
        comp = u.pickup_time.notna() & ~canc & ~ns
        t_c = np.where(detc, u.get("deterministic_cancel_timestamp", np.nan), u.get("diffusion_decision_time", np.nan))
        t_c = np.where(haz, u.decision_time, t_c)   # hazard model: cancelled at decision_time
        rows.append(pd.DataFrame({
            "date": date, "REQUEST_TIME": pd.Timestamp(date) + pd.to_timedelta(u.rq_time, unit="s"),
            "TRIP_OUTCOME": np.where(comp, "Completed", np.where(canc, "Cancelled", np.where(ns, "No-Showed", "other"))),
            "wait_s": u.pickup_time - u.rq_time, "t_cancel_s": np.where(canc, t_c - u.rq_time, np.nan)}))
    return pd.concat(rows, ignore_index=True)


def logit(y, X):
    """Logistic regression by Newton-Raphson; returns coefficients and standard errors."""
    b = np.zeros(X.shape[1])
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ b))
        H = X.T @ (X * (p * (1 - p))[:, None]) + 1e-9 * np.eye(X.shape[1])
        step = np.linalg.solve(H, X.T @ (y - p))
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b, np.sqrt(np.diag(np.linalg.inv(H)))


def odds_per_5min(d, date_fe):
    X = pd.DataFrame({"proxy5": d.proxy_s / 300, "const": 1.0})
    X = X.join(pd.get_dummies(d.period, drop_first=True, dtype=float))
    if date_fe:
        X = X.join(pd.get_dummies(d.date, drop_first=True, prefix="d", dtype=float))
    b, se = logit(d.cancel.values, X.values)
    return np.exp(b[0]), np.exp(b[0] - 1.96 * se[0]), np.exp(b[0] + 1.96 * se[0])


def report(d, name, window):
    print(f"\n=== {name}: {d.date.nunique()} dates, {len(d)} accepted riders, {int(d.cancel.sum())} cancelled "
          f"({100 * d.cancel.mean():.1f} %); stand-in = median wait of completed riders within +-{window:g} min")
    g = d.groupby("band", observed=True)
    t = pd.DataFrame({"riders": g.size(), "cancelled %": 100 * g.cancel.mean(),
                      "median time to cancel s": g.t_cancel_s.median()})
    for p in ["AM peak", "PM peak", "off-peak"]:
        gp = d[d.period == p].groupby("band", observed=True)
        t[f"{p} %"] = 100 * gp.cancel.mean()
        t[f"{p} n"] = gp.size()
    print(t.round(1).to_string())
    for fe in (False, True):
        o, lo, hi = odds_per_5min(d, fe)
        print(f"  odds ratio of cancelling per +5 min of stand-in wait ({'with' if fe else 'without'} date fixed effects, "
              f"period dummies): {o:.3f} (95 % CI {lo:.3f}-{hi:.3f})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=float, default=15.0, help="neighbour window, +- minutes")
    ap.add_argument("runs", nargs="*", metavar="label=<run folder>")
    a = ap.parse_args()
    pd.set_option("display.width", 220)
    real = stand_in(real_riders(), a.window)
    report(real, "real, all dates in the raw file", a.window)
    report(real[real.date.isin(set(K.real_table().date.astype(str)))], "real, 63 study dates", a.window)
    run_dates = None
    for arg in a.runs:
        label, run = arg.split("=", 1)
        s = stand_in(sim_riders(run), a.window)
        run_dates = set(s.date)
        report(s, f"{label} (seed 42)", a.window)
    if run_dates:
        report(real[real.date.isin(run_dates)], f"real, the {len(run_dates)} dates of the runs", a.window)


if __name__ == "__main__":
    main()
