"""Delay propagation, simulated against real, on the 15 validation dates (findings.md section 14).

The test definition is in findings.md section 14; in short:
- Stops: a vehicle's served pickups on a date, grouped by pickup minute (real ACTUAL_PICKUP_TIME; simulated boarding-stop
  end plus the like-real random second of within_day.py, cut to the minute). Stop wait = mean wait of its riders (real
  diff_pickup_request; simulated boarding-stop end - request, seconds). Stop dwell = largest real van_wait_time /
  simulated boarding-stop length of its riders, capped at 600 s. Pairs: a stop and the vehicle's next stop <= 30 min later.
- Verdict measure (3): slope b of the next stop's wait on this stop's dwell, both demeaned within date (x seed) x hour,
  pooled over the dates. The deterministic model's dwell is constant, so b_det = 0 by construction. Gap to real:
  mean over the full trials of |b_full - b_real| against |b_real|; SE by bootstrap over the dates; rule: 2 SE.
- Supporting (2): correlation of a stop's wait and the next stop's wait (date x hour demeaned), per date.
- Supporting (1): autocorrelation of the 10-minute mean wait (windows with >= 3 served riders) at lags 1-12, per date;
  distance = mean over the lags of |ACF_sim - ACF_real|.
  Both with the rule of compare.py (per-date |sim - real|, seeds averaged first).

Usage (from the repo root):
  python docs/analysis/det_vs_full/delay_propagation.py full54=<run> full63=<run> full42=<run> det54=<run> ... [--out DIR]

Labels starting with "full" / "det" form the two groups, in rank order. Runs are D19 validation runs (riders_by_seed/).
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "docs/analysis/phase4")); sys.path.insert(0, str(HERE))
import kpis as K  # noqa: E402
from compare import rule  # noqa: E402

DWELL_CAP = 600.0    # s
MAX_GAP = 1800.0     # s between a stop and the vehicle's next stop
WIN = 600.0          # s, window of measure 1
MIN_WIN = 3          # served riders a window needs
LAGS = range(1, 13)
BOOT = 1000


def floor_min(t):
    return np.floor(np.asarray(t, dtype=float) / 60.0) * 60.0


# ---------------------------------------------------------------- riders
def real_riders(dates=None):
    raw = K.load_raw()
    if dates is not None:
        raw = raw[raw.date.isin(dates)]
    c = raw[raw.TRIP_OUTCOME.eq("Completed") & raw.VEHICLE_ID.notna() & raw.ACTUAL_PICKUP_TIME.notna()
            & raw.diff_pickup_request.notna()].copy()
    c = c[c.ACTUAL_PICKUP_TIME.dt.date == c.REQUEST_TIME.dt.date]
    day0 = pd.to_datetime(c.date)
    return pd.DataFrame({
        "date": c.date.values, "seed": "real", "veh": c.VEHICLE_ID.values,
        "rq": (c.REQUEST_TIME - day0).dt.total_seconds().values,
        "pick_min": (c.ACTUAL_PICKUP_TIME - day0).dt.total_seconds().values,
        "wait": c.diff_pickup_request.astype(float).values,
        "dwell": pd.to_numeric(c.van_wait_time, errors="coerce").values,
    })


def sim_riders(run, date, n):
    u = pd.read_csv(Path(run) / "riders_by_seed" / f"{date}_rs_{n}.csv")
    rng = np.random.default_rng(int(date.replace("-", "")) * 100 + n)    # the same second as within_day.py
    off = rng.uniform(0, 60, len(u))
    pu = u.pickup_time.astype(float)
    b_end = u.boarding_stop_end.astype(float).where(u.boarding_stop_end.notna(), pu)
    ok = pu.notna() & u.vehicle_id.notna()
    d = pd.DataFrame({
        "date": date, "seed": f"s{n}", "veh": u.vehicle_id.astype(str).values,
        "rq": u.rq_time.astype(float).values,
        "pick_min": floor_min(b_end + off),
        "wait": (b_end - u.rq_time.astype(float)).values,
        "dwell": (b_end - pu).values,
    })
    return d[ok.values]


def run_riders(run, dates):
    files = sorted((Path(run) / "riders_by_seed").glob("*.csv"))
    seeds = sorted({int(f.stem.split("_rs_")[1]) for f in files})
    return pd.concat([sim_riders(run, d, n) for d in dates for n in seeds], ignore_index=True)


# ---------------------------------------------------------------- stops and pairs
def stop_pairs(r):
    s = (r.groupby(["date", "seed", "veh", "pick_min"])
           .agg(wait=("wait", "mean"), dwell=("dwell", "max"), n=("wait", "size")).reset_index())
    s["dwell"] = s.dwell.clip(upper=DWELL_CAP)
    s = s.sort_values(["date", "seed", "veh", "pick_min"])
    g = s.groupby(["date", "seed", "veh"])
    s["next_wait"] = g.wait.shift(-1)
    s["gap"] = g.pick_min.shift(-1) - s.pick_min
    p = s[s.gap.notna() & (s.gap > 0) & (s.gap <= MAX_GAP)].copy()
    p["hour"] = (p.pick_min // 3600).astype(int)
    cell = p.groupby(["date", "seed", "hour"])
    for c in ("dwell", "wait", "next_wait"):
        p[c + "_d"] = p[c] - cell[c].transform("mean")
    return p


def slope_sums(p):
    """Per date: sum of x*y and x*x for the slope of the next wait on the dwell (demeaned within date x seed x hour)."""
    q = p[p.dwell.notna()].copy()
    cell = q.groupby(["date", "seed", "hour"])                       # demean again on the pairs with a dwell
    x = q.dwell - cell.dwell.transform("mean")
    y = q.next_wait - cell.next_wait.transform("mean")
    x = x.where(x.abs() > 1e-6, 0.0)                                 # a constant dwell (deterministic model) gives no slope
    return pd.DataFrame({"sxy": (x * y).groupby(q.date).sum(), "sxx": (x * x).groupby(q.date).sum(),
                         "n": x.groupby(q.date).size()})


def slope(S, dates=None):
    S = S if dates is None else S.loc[dates]
    return S.sxy.sum() / S.sxx.sum() if S.sxx.sum() > 0 else np.nan


def chain_corr(p):
    """Measure 2 per date (mean over seeds): correlation of a stop's wait with the next stop's wait, demeaned and raw."""
    out = []
    for (d, s), q in p.groupby(["date", "seed"]):
        out.append({"date": d, "seed": s, "corr_d": np.corrcoef(q.wait_d, q.next_wait_d)[0, 1],
                    "corr_raw": np.corrcoef(q.wait, q.next_wait)[0, 1], "pairs": len(q)})
    return pd.DataFrame(out).groupby("date")[["corr_d", "corr_raw", "pairs"]].mean()


def acf(r):
    """Measure 1: per date and seed, the autocorrelation of the 10-minute mean wait at lags 1-12."""
    out = []
    for (d, s), q in r.groupby(["date", "seed"]):
        w = q.groupby((q.rq // WIN).astype(int)).wait.agg(["mean", "size"])
        w = w["mean"].where(w["size"] >= MIN_WIN)
        w = w.reindex(range(w.index.min(), w.index.max() + 1))
        row = {"date": d, "seed": s}
        for k in LAGS:
            a, b = w.values[:-k], w.values[k:]
            m = ~np.isnan(a) & ~np.isnan(b)
            row[k] = np.corrcoef(a[m], b[m])[0, 1] if m.sum() >= 5 else np.nan
        out.append(row)
    return pd.DataFrame(out)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="label=run folder; labels full* and det*")
    ap.add_argument("--out", default=None)
    ap.add_argument("--boot", type=int, default=BOOT)
    a = ap.parse_args()
    runs = [x.split("=", 1) for x in a.runs]
    fulls = [l for l, _ in runs if l.startswith("full")]
    dets = [l for l, _ in runs if l.startswith("det")]

    first = runs[0][1]
    dates = sorted({f.stem[:10] for f in (Path(first) / "riders_by_seed").glob("*.csv")})
    R = {"real": real_riders(dates)}
    for l, f in runs:
        R[l] = run_riders(f, dates)
    P = {l: stop_pairs(r) for l, r in R.items()}
    labels = ["real"] + [l for l, _ in runs]

    print(f"{len(dates)} dates. Riders, stops paired, pairs with a dwell:")
    for l in labels:
        print(f"  {l:7s} riders {len(R[l]):6d}  pairs {len(P[l]):6d}  with dwell {P[l].dwell.notna().sum():6d}")

    # dwell distributions (stop level, capped)
    print("\nStop dwell (largest of the stop's riders, capped at 600 s), s:")
    D = {l: P[l].dwell.dropna().describe(percentiles=[.25, .5, .75, .9])[["mean", "std", "25%", "50%", "75%", "90%"]]
         for l in labels}
    print(pd.DataFrame(D).round(1).to_string())

    # ---- measure 3 (verdict)
    S = {l: slope_sums(P[l]) for l in labels}
    b = {l: slope(S[l]) for l in labels}
    rng = np.random.default_rng(0)
    boot = []
    for _ in range(a.boot):
        dd = list(rng.choice(dates, len(dates), replace=True))
        bb = {l: slope(S[l], dd) for l in labels}
        bb["det_const"] = 0.0
        boot.append(bb)
    B = pd.DataFrame(boot)
    print("\n========== VERDICT MEASURE: slope of the next stop's wait on this stop's dwell (s per s)")
    for l in labels:
        sd = B[l].std() if l in B else np.nan
        note = "  (dwell constant: slope not defined, delay from stop length = 0 by design)" if np.isnan(b[l]) else ""
        print(f"  {l:7s} b = {b[l]:+.3f} +- {sd:.3f}{note}")
    full_gap = lambda bb: np.mean([abs(bb[f] - bb["real"]) for f in fulls])
    det_gap = lambda bb: np.mean([abs((0.0 if np.isnan(bb[d]) else bb[d]) - bb["real"]) for d in dets])
    g_f, g_d = full_gap(b), det_gap(b)
    diffs = B.apply(lambda r: full_gap(r) - det_gap(r), axis=1)
    se = diffs.std()
    m = g_f - g_d
    v = "full better" if m < -2 * se else ("deterministic better" if m > 2 * se else "no difference")
    print(f"  gap to real: full (mean of {fulls}) {g_f:.3f}, deterministic {g_d:.3f}")
    print(f"  full - det = {m:+.3f} +- {se:.3f} ({abs(m) / se:.1f} SE) -> {v}")
    print(f"  b_real {'is' if abs(b['real']) > 2 * B['real'].std() else 'is NOT'} more than 2 SE from 0 "
          f"({abs(b['real']) / B['real'].std():.1f} SE)")
    for f in fulls:
        d = (B[f] - B["real"]); print(f"  {f} - real: {b[f] - b['real']:+.3f} +- {d.std():.3f}")

    # real effect on all dates
    Rall = real_riders(None)
    Sall = slope_sums(stop_pairs(Rall))
    ball = slope(Sall)
    ad = list(Sall.index)
    bs = [slope(Sall, list(rng.choice(ad, len(ad), replace=True))) for _ in range(a.boot)]
    print(f"\n  real, all {len(ad)} dates of the raw file: b = {ball:+.3f} +- {np.std(bs):.3f} ({Sall.n.sum()} pairs)")

    # without the date x hour means
    print("\n  without removing the date x hour means:")
    for l in labels:
        q = P[l][P[l].dwell.notna()]
        x, y = q.dwell - q.dwell.mean(), q.next_wait - q.next_wait.mean()
        x = x.where(x.abs() > 1e-6, 0.0)
        braw = (x * y).sum() / (x * x).sum() if (x * x).sum() > 0 else np.nan
        print(f"    {l:7s} b = {braw:+.3f}")

    # ---- measure 2
    C = {l: chain_corr(P[l]) for l in labels}
    print("\n========== SUPPORTING: correlation of a stop's wait with the vehicle's next stop's wait")
    for col, name in (("corr_d", "date x hour demeaned (the measure)"), ("corr_raw", "raw")):
        print(f"--- {name}")
        for l in labels:
            print(f"  {l:7s} mean over dates {C[l][col].mean():+.3f}")
        gap = {l: (C[l][col] - C["real"][col]).abs() for l in labels[1:]}
        fm = pd.concat([gap[f] for f in fulls], axis=1).mean(axis=1)
        dm = pd.concat([gap[d] for d in dets], axis=1).mean(axis=1)
        mm, s2, fw, dw, n, vv = rule(fm, dm)
        print(f"  |sim - real|: full {fm.mean():.3f}, det {dm.mean():.3f}; full - det {mm:+.3f} +- {s2:.3f} "
              f"({abs(mm) / s2:.1f} SE); full closer {fw}/{n} -> {vv}")

    # ---- measure 1
    A = {l: acf(R[l]) for l in labels}
    mean_acf = pd.DataFrame({l: A[l][list(LAGS)].mean() for l in labels})
    mean_acf.index = [f"{int(k * WIN / 60)} min" for k in LAGS]
    print("\n========== SUPPORTING: autocorrelation of the 10-minute mean wait (mean over dates and seeds)")
    print(mean_acf.round(3).to_string())
    real_acf = A["real"].set_index("date")[list(LAGS)]
    dist = {}
    for l in labels[1:]:
        x = A[l].set_index("date")[list(LAGS)]
        dd = (x - real_acf.loc[x.index]).abs().mean(axis=1)           # per date and seed
        dist[l] = dd.groupby(level=0).mean()
    fm = pd.concat([dist[f] for f in fulls], axis=1).mean(axis=1)
    dm = pd.concat([dist[d] for d in dets], axis=1).mean(axis=1)
    for l in labels[1:]:
        print(f"  {l:7s} distance (mean |ACF_sim - ACF_real| over the lags) {dist[l].mean():.3f}")
    mm, s2, fw, dw, n, vv = rule(fm, dm)
    print(f"  full - det {mm:+.3f} +- {s2:.3f} ({abs(mm) / s2:.1f} SE); full closer {fw}/{n} -> {vv}")

    if a.out:
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        rows = []
        for l in labels:
            t = C[l].copy(); t["label"] = l
            t["slope_sxy"], t["slope_sxx"], t["slope_pairs"] = S[l].sxy, S[l].sxx, S[l].n
            if l != "real":
                t["acf_distance"] = dist[l]
            rows.append(t.reset_index())
        pd.concat(rows).to_csv(out / "delay_propagation_per_date.csv", index=False)
        mean_acf.to_csv(out / "delay_propagation_acf.csv")
        print(f"\nTables written to {out}")


if __name__ == "__main__":
    main()
