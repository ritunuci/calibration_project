"""Full vs deterministic model: when do riders cancel, counted from the request? Simulated (rider records of
vali_script_sc_3.py runs) vs real (TIME_OUTCOME - REQUEST_TIME of Cancelled requests, minute resolution) on the dates
of the runs. Extends docs/analysis/phase6/cancel_timing.py to the deterministic and the hazard cancellation models.

Diffusion model: cancel time = diffusion_decision_time - rq_time. Deterministic model: cancel time =
deterministic_cancel_timestamp - rq_time for riders with deterministic_cancelled True (the coin came up and the rider
was not yet picked up). Hazard model: cancel time = decision_time - rq_time for riders with hazard_cancelled True.

Measured like the real data. The real request and outcome stamps are cut to the minute, and a real request falls at an
unknown second U within its minute, so a true time d is seen as k = floor((U + d) / 60) whole minutes. The simulated
requests sit on whole minutes and the simulated times are exact. Each simulated time is therefore split over the two
minutes it can be seen in: weight 1 - f at floor(d / 60) and f at floor(d / 60) + 1, f = frac(d / 60) (the same
triangular weighting as in hazard_fit.py). The rows "... like real" use this; the other rows use the exact times, as
before 2026-12-28 (comparing those with the real minute stamps understates the early share).

"Largest gap" is the largest difference, in percentage points, between the simulated (exact) and the real share
cancelled within 60, 200, 600 and 1200 s: a coarse Kolmogorov-Smirnov distance on the bands that Phase 6 findings §10
reports for tests C1 and C2.

--life adds a life table (findings.md §12, "When the full model cancels too late"): riders who accepted an offer and
are still waiting, by minute since the request, and the share of them who cancel in that minute. Waiting ends at the
cancellation, the pickup (simulated: pickup_time, the vehicle's arrival, where the models stop the risk; real:
ACTUAL_PICKUP_TIME) or the no-show (simulated: decision_time). Simulated times are measured like the real data.
It prints, per band: the real rate on the dates of the runs and on the 48 calibration dates, each run's rate, and the
ratio of simulated to real riders still waiting; then cancellations per day, and what each run's waiting riders would
give at the real rates.

--seeds all reads every seed in riders_by_seed/ (written by vali_script_sc_3.py since D19) instead of the seed-42
records in files_for_ODT_bins_std_cal/.

Needs the raw request file (not in the repo).  Usage (from the repo root):
  python docs/analysis/det_vs_full/cancel_timing.py [--seeds 42|all] [--life] label=<run folder> [label=<run folder> ...]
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

BANDS = [60, 200, 300, 600, 900, 1200]
GAP_BANDS = [60, 200, 600, 1200]
LIKE_REAL_BANDS = [60, 120, 600, 1200]
LIFE_EDGES = [0, 1, 2, 5, 10, 15, 20, 30, 45]          # minutes; last band open
LIFE_LABELS = ["0", "1", "2-4", "5-9", "10-14", "15-19", "20-29", "30-44", ">=45"]
K_MAX = 400


def is_true(s):
    return s.astype(str).str.lower() == "true"


def rider_files(run, seeds):
    if seeds == "all":
        files = sorted(glob.glob(str(Path(run) / "riders_by_seed" / "*.csv")))
        if not files:
            raise SystemExit(f"{run}: no riders_by_seed/ (run older than D19); use --seeds 42")
        return files
    return sorted(glob.glob(str(Path(run) / "files_for_ODT_bins_std_cal" / "*_rs_42.csv")))


def sim_riders(run, seeds="42"):
    """Accepted riders of a run: date, seed file, rq_time, cancelled, cancel time t (s, from the request), at_end
    (diffusion only) and exit (s from the request to cancellation, pickup or no-show)."""
    rows = []
    for f in rider_files(run, seeds):
        u = pd.read_csv(f)
        u = u[u.chosen_operator_id.notna()]
        none = pd.Series(False, index=u.index)
        ns = is_true(u.no_show_stat) if "no_show_stat" in u else none
        if "deterministic_cancelled" in u and is_true(u.deterministic_cancelled).any():
            c = is_true(u.deterministic_cancelled)
            t_c, end = u.deterministic_cancel_timestamp, pd.Series(np.nan, index=u.index)
        elif "hazard_cancelled" in u and is_true(u.hazard_cancelled).any():
            c = is_true(u.hazard_cancelled)
            t_c, end = u.decision_time, pd.Series(np.nan, index=u.index)
        else:
            c = is_true(u.diffusion_cancelled)
            t_c, end = u.diffusion_decision_time, is_true(u.max_diff_dec_time_reached).astype(float)
        t_exit = np.where(c, t_c, np.where(ns, u.decision_time, u.pickup_time))
        rows.append(pd.DataFrame({"date": Path(f).name[:10], "file": Path(f).stem, "rq_time": u.rq_time.values,
                                  "cancelled": c.values, "no_show": ns.values,
                                  "t": np.where(c, t_c - u.rq_time, np.nan), "at_end": np.where(c, end, np.nan),
                                  "exit": t_exit - u.rq_time.values}))
    return pd.concat(rows, ignore_index=True)


def like_real(d_s):
    """Split exact times d (s) over the minutes they are seen in: returns minutes k and weights."""
    m = np.asarray(d_s, float) / 60
    k0 = np.floor(m).astype(int)
    f = m - k0
    return np.concatenate([k0, k0 + 1]), np.concatenate([1 - f, f])


def summary(t, at_end=None):
    out = {"cancellations": len(t), "median s": t.median(), "mean s": t.mean()}
    out.update({f"% within {b} s": 100 * (t <= b).mean() for b in BANDS})
    out["% at window end"] = 100 * at_end.mean() if at_end is not None else np.nan
    out["rider-h waiting before cancelling"] = t.sum() / 3600
    return out


def summary_like_real(k, w):
    """k: minute-cut times (real: weights 1). Shares cancelled with k * 60 <= b, and the median."""
    out = {f"% within {b} s like real": 100 * w[k * 60 <= b].sum() / w.sum() for b in LIKE_REAL_BANDS}
    o = np.argsort(k, kind="stable")
    out["median s like real"] = 60 * k[o][np.searchsorted(np.cumsum(w[o]) / w.sum(), 0.5)]
    return out


def real_riders(dates):
    """Real accepted riders on the dates: exit minute k (minute stamps) and cancelled."""
    raw = K.load_raw()
    raw = raw[raw.date.astype(str).isin(dates) & raw.TRIP_OUTCOME.isin(["Completed", "Cancelled", "No-Showed"])]
    t_out = pd.to_datetime(raw.TIME_OUTCOME, format="%m/%d/%Y %H:%M", errors="coerce")
    ex = pd.Series(np.where(raw.TRIP_OUTCOME == "Completed", raw.ACTUAL_PICKUP_TIME.dt.floor("min"), t_out),
                   index=raw.index)
    k = ((pd.to_datetime(ex) - raw.REQUEST_TIME).dt.total_seconds() / 60).round()
    ok = k.notna() & (k >= 0)
    return k[ok].astype(int).values, (raw.TRIP_OUTCOME[ok] == "Cancelled").values


def life(k, c, w=None):
    """Riders still waiting at the start of each minute band, summed over its minutes, and cancellations per band."""
    w = np.ones(len(k)) if w is None else w
    k = np.minimum(k, K_MAX - 1)
    exits = np.bincount(k, weights=w, minlength=K_MAX)
    canc = np.bincount(k[c], weights=w[c], minlength=K_MAX)
    at_risk = exits[::-1].cumsum()[::-1]
    band = np.digitize(np.arange(K_MAX), LIFE_EDGES[1:])
    n = len(LIFE_LABELS)
    return (np.bincount(band, weights=at_risk, minlength=n)[:n], np.bincount(band, weights=canc, minlength=n)[:n])


def life_table(sims, dates):
    k, c = real_riders(dates)
    risk_r, canc_r = life(k, c)
    nd = len(dates)
    rate_r = canc_r / np.maximum(risk_r, 1)
    rt = K.real_table()
    cali = set(rt.date[rt.set == "cali"].astype(str))
    kc, cc = real_riders(cali)
    risk_c, canc_c = life(kc, cc)
    t = pd.DataFrame({"minutes waited": LIFE_LABELS,
                      f"real {len(cali)} cali dates %/min": 100 * canc_c / np.maximum(risk_c, 1),
                      "+- SE": 100 * np.sqrt(canc_c) / np.maximum(risk_c, 1),
                      f"real {nd} run dates %/min": 100 * rate_r,
                      "+- SE ": 100 * np.sqrt(canc_r) / np.maximum(risk_r, 1)})
    per_day = pd.DataFrame({"minutes waited": LIFE_LABELS, "real": canc_r / nd})
    at_real = pd.DataFrame({"minutes waited": LIFE_LABELS})
    for label, s in sims.items():
        ks, ws = like_real(s.exit.values)
        cs = np.concatenate([s.cancelled.values, s.cancelled.values])
        ok = ks >= 0
        risk, canc = life(ks[ok], cs[ok], ws[ok])
        n_days = s.file.nunique()
        t[f"{label} %/min"] = 100 * canc / np.maximum(risk, 1)
        t[f"{label} waiting / real"] = (risk / n_days) / np.maximum(risk_r / nd, 1e-9)
        per_day[label] = canc / n_days
        at_real[label] = risk / n_days * rate_r
    print(f"\nLife table: cancellation rate among riders still waiting (real {nd} run dates: {len(k)} accepted, "
          f"{int(c.sum())} cancelled; simulated: measured like real)")
    print(t.round(2).to_string(index=False))
    groups = {"0-1": LIFE_LABELS[:2], "2-9": LIFE_LABELS[2:4], ">=10": LIFE_LABELS[4:], ">=15": LIFE_LABELS[5:],
              "total": LIFE_LABELS}
    agg = lambda d: pd.DataFrame({g: d[d["minutes waited"].isin(b)].drop(columns="minutes waited").sum()
                                  for g, b in groups.items()}).T
    print("\nCancellations per day (simulated: per seed-day), by minutes waited")
    print(agg(per_day).round(1).to_string())
    print("\nCancellations per day if each run's waiting riders cancelled at the real rates (real run dates)")
    print(agg(at_real).round(1).to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", choices=["42", "all"], default="42")
    ap.add_argument("--life", action="store_true", help="also print the life table")
    ap.add_argument("runs", nargs="+", metavar="label=<run folder>")
    a = ap.parse_args()
    cols, sims, dates = {}, {}, None
    for arg in a.runs:
        label, run = arg.split("=", 1)
        s = sim_riders(run, a.seeds)
        d = set(s.date)
        if dates is not None and d != dates:
            raise SystemExit(f"{label}: other dates than the first run")
        dates = d
        sims[label] = s
        cc = s[s.cancelled]
        cols[label] = summary(cc.t, cc.at_end)
        if a.seeds == "all":   # per seed, summed over the dates
            per_seed = len(d) / cc.file.nunique()
            cols[label]["cancellations"] = len(cc) * per_seed
            cols[label]["rider-h waiting before cancelling"] *= per_seed
        cols[label].update(summary_like_real(*like_real(cc.t.values)))
    raw = K.load_raw()
    raw = raw[raw.date.astype(str).isin(dates) & (raw.TRIP_OUTCOME == "Cancelled")]
    t = (pd.to_datetime(raw.TIME_OUTCOME, format="%m/%d/%Y %H:%M") - raw.REQUEST_TIME).dt.total_seconds()
    real = f"real ({len(dates)} dates)"
    cols[real] = summary(t)
    kr = (t.dropna().values / 60).round().astype(int)
    cols[real].update(summary_like_real(kr, np.ones(len(kr))))
    df = pd.DataFrame(cols)
    df.loc["largest gap to real, points"] = [
        max(abs(df.loc[f"% within {b} s", c] - df.loc[f"% within {b} s", real]) for b in GAP_BANDS) for c in df]
    df.loc["largest gap to real, points", real] = np.nan
    pd.set_option("display.width", 250)
    if a.seeds == "all":
        print("Simulated: all seeds; cancellations and rider-hours per seed, summed over the dates")
    print(df.round(1).to_string())
    if a.life:
        life_table(sims, dates)


if __name__ == "__main__":
    main()
