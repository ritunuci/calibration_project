"""Bin test: does the full model reproduce the KPIs within origin-destination-period bins better than the deterministic
model? Design and decision rule: docs/analysis/det_vs_full/bin_test.md.

Bins: the 3x3 origin and destination zones of "New folder/3_by_3_ODT_bin_lookups.json" (looked up by stop id), times
the model's periods by request time: peak = [08:00, 10:00) and [15:00, 18:00), off-peak = all other times. 18 bins.
(--bins 6x6merge: the merged 6x6 alternative kept in bin_test.md, appendix.)

Six KPIs per bin, simulated against real, on the 15 validation dates:
  rejected_pct   no offer, % of requests                  real: Seat Unavailable / requests
  declined_pct   offer declined, % of offers              real: Not Accepted / (requests - Seat Unavailable)
  cancelled_pct  cancelled after accepting, % of offers   real: Cancelled / (requests - Seat Unavailable)
  wait_mean      mean wait of riders picked up [s]        real: ACTUAL_PICKUP_TIME - REQUEST_TIME (minute stamps,
                 0..18000 s, same day); sim: calibration_kpis.sim_recorded_pickup - rq_time (end of the rider's own
                 boarding stop, cut to the minute; D19)
  ride_mean      mean ride of completed trips [s]         real: diff_dropoff_pickup (seconds); sim: start of the
                 alighting stop - end of the boarding stop (both exclude the rider's own boarding, D19)
  ride_sd        SD of those rides [s]

Per run, bin and KPI: gap = sim - real, sim pooled over all seeds and dates, real pooled over the dates. Noise:
bootstrap over the dates (dates drawn with replacement, the same draws for the real data and every run). Error of a KPI =
sqrt( sum_b w_b (gap_b^2 - SE_b^2) / sum_b w_b ), w_b the real denominator in the bin (requests, offers or trips),
clipped at 0. Composite = mean over the KPIs of (error / tolerance)^2. Verdict on the group means (full against det):
better if lower by more than 2 SE (SE from the same date bootstrap).

Inputs: vali_script_sc_3.py output folders with riders_by_seed/ (every seed's rider records with the rider's own stop
times; written since D19), and the raw request file (not in the repo, see docs/analysis/phase4/kpis.py).

Usage (from the repo root):
  python docs/analysis/det_vs_full/bin_test.py full:full65=<run folder> det:det40=<run folder> [...] [--boot 1000]
      [--bins 3x3|6x6merge] [--out <folder>]
Pairs (rank pairs) are the k-th full run against the k-th det run, in the order given.
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs/analysis/phase4"))
import calibration_kpis as CK  # noqa: E402
import kpis as P4  # noqa: E402   load_raw(): raw request rows, outcomes Invalid etc. removed

LOOKUPS = {"3x3": ROOT / "New folder/3_by_3_ODT_bin_lookups.json", "6x6": ROOT / "New folder/6_by_6_ODT_bin_lookups.json"}
DEMAND = ROOT / "data/demand/example_demand/matched"
KPIS = ["rejected_pct", "declined_pct", "cancelled_pct", "wait_mean", "ride_mean", "ride_sd"]
TOL = {"rejected_pct": 2.0, "declined_pct": 3.0, "cancelled_pct": 2.0, "wait_mean": 90.0, "ride_mean": 60.0, "ride_sd": 60.0}
WEIGHT = {"rejected_pct": "n_req", "declined_pct": "n_off", "cancelled_pct": "n_off",
          "wait_mean": "n_wait", "ride_mean": "n_ride", "ride_sd": "n_ride"}
# per (date, bin): counts and sums from which every KPI follows, so a bootstrap draw is a weighted sum over dates
STATS = ["n_req", "n_rej", "n_off", "n_decl", "n_canc", "n_wait", "s_wait", "n_ride", "s_ride", "q_ride"]
MERGE_T = 500   # 6x6merge: completed real trips on the 48 calibration dates for a cell to keep its own bin


def period(t_sec):
    t = np.asarray(t_sec, dtype=float)
    pk = ((t >= CK.AM[0]) & (t < CK.AM[1])) | ((t >= CK.PM[0]) & (t < CK.PM[1]))
    return np.where(pk, "peak", "offpeak")


def demand_dates(name):
    return sorted(Path(f).stem for f in glob.glob(str(DEMAND / name / "*" / "*.csv")))


# ------------------------------------------------------------------------------------------------------- bins
def zone_lookup(kind):
    L = json.load(open(LOOKUPS[kind]))
    return {str(k): int(v) for k, v in L["origin_lookup"].items()}, {str(k): int(v) for k, v in L["dest_lookup"].items()}


def make_binner(kind, raw):
    """Function (origin stop ids, destination stop ids, request times in s) -> bin labels."""
    oz, dz = zone_lookup("3x3" if kind == "3x3" else "6x6")

    def cells(o_ids, d_ids, t):
        o = pd.Series([oz.get(str(x), -1) for x in o_ids]); d = pd.Series([dz.get(str(x), -1) for x in d_ids])
        if (o < 0).any() or (d < 0).any():
            raise ValueError(f"{int((o < 0).sum())} origins and {int((d < 0).sum())} destinations not in the lookup")
        return o.values, d.values, period(t)

    if kind == "3x3":
        return lambda o_ids, d_ids, t: [f"{o}->{d} {p}" for o, d, p in zip(*cells(o_ids, d_ids, t))]
    # 6x6merge (bin_test.md, appendix): a cell keeps its own bin with >= MERGE_T completed real trips on the calibration
    # dates; the origin's other cells of that period are pooled into "o->rest" if they reach MERGE_T, else into "other".
    cal = set(demand_dates("example_network_cali_set"))
    c = raw[raw.date.isin(cal) & (raw.TRIP_OUTCOME == "Completed")]
    co, cd, cp = cells(c.pickup_id.astype(int), c.dropoff_id.astype(int), c.t)
    n = pd.Series(1, index=pd.MultiIndex.from_arrays([co, cd, cp])).groupby(level=[0, 1, 2]).sum()
    label = {}
    for p in ("peak", "offpeak"):
        for o in range(6):
            cnt = {d: int(n.get((o, d, p), 0)) for d in range(6)}
            small = [d for d in range(6) if cnt[d] < MERGE_T]
            for d in range(6):
                if cnt[d] >= MERGE_T:
                    label[(o, d, p)] = f"{o}->{d} {p}"
            pooled = f"{o}->rest {p}" if sum(cnt[d] for d in small) >= MERGE_T else f"other {p}"
            for d in small:
                label[(o, d, p)] = pooled
    return lambda o_ids, d_ids, t: [label[k] for k in zip(*cells(o_ids, d_ids, t))]


# ------------------------------------------------------------------------------------------------------- data
def real_rows(raw, binner):
    r = raw
    out = pd.DataFrame({"date": r.date.values, "bin": binner(r.pickup_id.astype(int), r.dropoff_id.astype(int), r.t)})
    oc = r.TRIP_OUTCOME.values
    out["rej"] = oc == "Seat Unavailable"
    out["off"] = ~out.rej
    out["decl"] = oc == "Not Accepted"
    out["canc"] = oc == "Cancelled"
    w = (r.ACTUAL_PICKUP_TIME - r.REQUEST_TIME).dt.total_seconds()
    ok = r.ACTUAL_PICKUP_TIME.notna() & w.between(0, 18000) & (r.ACTUAL_PICKUP_TIME.dt.date == r.REQUEST_TIME.dt.date)
    out["wait"] = np.where(ok, w, np.nan)
    out["ride"] = np.where((oc == "Completed") & r.diff_dropoff_pickup.notna(), r.diff_dropoff_pickup, np.nan)
    return out


def _true(col):
    return col.astype(str).str.strip().str.lower() == "true"


def sim_rows(run, binner, dates):
    files = sorted(glob.glob(str(Path(run) / "riders_by_seed" / "*_rs_*.csv")))
    if not files:
        raise FileNotFoundError(f"{run}: no riders_by_seed/ (rerun with vali_script_sc_3.py from D19 on)")
    parts = []
    for f in files:
        date = Path(f).stem.split("_rs_")[0]
        if date not in dates:
            continue
        u = pd.read_csv(f)
        node = lambda s: s.astype(str).str.split(";").str[0].astype(float).astype(int)
        x = pd.DataFrame({"date": date, "bin": binner(node(u.start), node(u.end), u.rq_time)})
        x["rej"] = (u.offers.astype(str).str.strip() == "0:").values
        x["off"] = ~x.rej
        x["decl"] = _true(u.rider_declined).values & x.off
        canc = pd.Series(False, index=u.index)
        for c in ("diffusion_cancelled", "deterministic_cancelled", "hazard_cancelled"):   # as sim_cancelled_pct
            if c in u.columns:
                canc |= _true(u[c])
        x["canc"] = canc.values
        x["wait"] = (u.recorded_pickup - u.rq_time).values
        x["ride"] = np.where(u.dropoff_time.notna(), u.alighting_stop_start - u.boarding_stop_end, np.nan)
        parts.append(x)
    s = pd.concat(parts, ignore_index=True)
    missing = sorted(set(dates) - set(s.date))
    if missing:
        raise ValueError(f"{run}: no rider records for {missing}")
    return s


def cube(rows, dates, bins):
    """Array [date, bin, stat] of the STATS sums."""
    g = rows.assign(n_req=1, n_rej=rows.rej, n_off=rows.off, n_decl=rows.decl & rows.off, n_canc=rows.canc & rows.off,
                    n_wait=rows.wait.notna(), s_wait=rows.wait.fillna(0), n_ride=rows.ride.notna(),
                    s_ride=rows.ride.fillna(0), q_ride=rows.ride.fillna(0) ** 2)
    a = g.groupby(["date", "bin"])[STATS].sum().astype(float)
    a = a.reindex(pd.MultiIndex.from_product([dates, bins]), fill_value=0.0)
    return a.values.reshape(len(dates), len(bins), len(STATS))


def kpi_values(S):
    """S [..., bin, stat] -> [..., bin, kpi] (NaN where a denominator is 0)."""
    k = {s: S[..., i] for i, s in enumerate(STATS)}
    with np.errstate(divide="ignore", invalid="ignore"):
        rm = k["s_ride"] / k["n_ride"]
        out = [100 * k["n_rej"] / k["n_req"], 100 * k["n_decl"] / k["n_off"], 100 * k["n_canc"] / k["n_off"],
               k["s_wait"] / k["n_wait"], rm,
               np.sqrt(np.maximum(k["q_ride"] - k["n_ride"] * rm ** 2, 0) / (k["n_ride"] - 1))]
    out = np.stack(out, axis=-1)
    return np.where(np.isfinite(out), out, np.nan)


# ------------------------------------------------------------------------------------------------------- measure
def errors(G, SE2, W):
    """G, SE2, W: [bin, kpi] -> per-KPI error, noise-corrected and weighted by W."""
    t = np.where(np.isnan(G), 0.0, W * (G ** 2 - np.nan_to_num(SE2)))
    w = np.where(np.isnan(G), 0.0, W)
    return np.sqrt(np.maximum(t.sum(0) / w.sum(0), 0.0))


def composite(E, kp):
    tol = np.array([TOL[k] for k in KPIS])
    m = np.array([k in kp for k in KPIS])
    return float(np.mean((E[m] / tol[m]) ** 2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="group:label=folder, group full or det")
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--bins", choices=["3x3", "6x6merge"], default="3x3")
    ap.add_argument("--out", default=None, help="folder for the per-bin table (default: none)")
    a = ap.parse_args()
    runs = []
    for s in a.runs:
        g, rest = s.split(":", 1)
        lab, folder = rest.split("=", 1)
        assert g in ("full", "det"), s
        runs.append((g, lab, folder))

    dates = demand_dates("example_network")
    raw_all = P4.load_raw()
    raw_all["t"] = (raw_all.REQUEST_TIME - pd.to_datetime(raw_all.date)).dt.total_seconds()
    binner = make_binner(a.bins, raw_all)
    real = real_rows(raw_all[raw_all.date.isin(dates)], binner)
    sims = {lab: sim_rows(f, binner, set(dates)) for _, lab, f in runs}
    bins = sorted(set(real.bin) | set().union(*[set(s.bin) for s in sims.values()]),
                  key=lambda b: (b.split()[1] != "peak", -int((real.bin == b).sum())))
    print(f"{a.bins}: {len(bins)} bins, {len(dates)} validation dates, {len(real)} real requests; "
          f"runs: {', '.join(f'{lab} ({g}, {len(sims[lab])} simulated requests)' for g, lab, _ in runs)}")

    R = cube(real, dates, bins)
    C = {lab: cube(sims[lab], dates, bins) for lab in sims}
    W = np.stack([R.sum(0)[:, STATS.index(WEIGHT[k])] for k in KPIS], axis=-1)   # [bin, kpi]
    gap = {lab: kpi_values(C[lab].sum(0)) - kpi_values(R.sum(0)) for lab in C}

    rng = np.random.default_rng(0)
    cnt = rng.multinomial(len(dates), np.full(len(dates), 1 / len(dates)), size=a.boot).astype(float)   # [boot, date]
    Rb = kpi_values(np.einsum("rd,dbs->rbs", cnt, R))
    gap_b = {lab: kpi_values(np.einsum("rd,dbs->rbs", cnt, C[lab])) - Rb for lab in C}
    SE2 = {lab: np.nanvar(gap_b[lab], axis=0, ddof=1) for lab in C}

    sets = {"all 6": KPIS, "no cancelled (5)": [k for k in KPIS if k != "cancelled_pct"]}
    E = {lab: errors(gap[lab], SE2[lab], W) for lab in C}
    Eb = {lab: np.array([errors(np.where(np.isnan(gb), gap[lab], gb), SE2[lab], W) for gb in gap_b[lab]]) for lab in C}

    # ---- per KPI
    print("\nError per KPI (trip-weighted, noise-corrected; in the KPI's unit) and in tolerance units:")
    hdr = f"{'run':>10} " + " ".join(f"{k:>14}" for k in KPIS)
    print(hdr)
    for g, lab, _ in runs:
        print(f"{lab:>10} " + " ".join(f"{E[lab][i]:7.1f} ({E[lab][i] / TOL[k]:4.2f})" for i, k in enumerate(KPIS)))
    print(f"{'tolerance':>10} " + " ".join(f"{TOL[k]:>14.0f}" for k in KPIS))

    # ---- composite and verdict
    full = [lab for g, lab, _ in runs if g == "full"]
    det = [lab for g, lab, _ in runs if g == "det"]
    for name, kp in sets.items():
        comp = {lab: composite(E[lab], kp) for lab in C}
        comp_b = {lab: np.array([composite(e, kp) for e in Eb[lab]]) for lab in C}
        print(f"\nComposite, {name} KPIs: mean of (error / tolerance)^2")
        print("  " + "  ".join(f"{lab} {comp[lab]:.3f}" for lab in C))
        if full and det:
            d = np.mean([comp[l] for l in full]) - np.mean([comp[l] for l in det])
            db = np.mean([comp_b[l] for l in full], axis=0) - np.mean([comp_b[l] for l in det], axis=0)
            se = db.std(ddof=1)
            verdict = ("full better" if d < -2 * se else "det better" if d > 2 * se else "no difference beyond 2 SE")
            print(f"  full mean - det mean = {d:+.3f} +- {se:.3f} ({d / se:+.1f} SE): {verdict}")
            for lf, ld in zip(full, det):
                dd = comp[lf] - comp[ld]; s2 = (comp_b[lf] - comp_b[ld]).std(ddof=1)
                print(f"  pair {lf} - {ld}: {dd:+.3f} +- {s2:.3f} ({dd / s2:+.1f} SE)")

    # ---- per bin
    rv = kpi_values(R.sum(0))
    rows = []
    for j, b in enumerate(bins):
        for i, k in enumerate(KPIS):
            row = {"bin": b, "kpi": k, "real_n": W[j, i], "real": rv[j, i]}
            for lab in C:
                row[f"{lab}_gap"] = gap[lab][j, i]
                row[f"{lab}_se"] = np.sqrt(SE2[lab][j, i])
            rows.append(row)
    T = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    for k in KPIS:
        t = T[T.kpi == k].drop(columns="kpi").set_index("bin")
        print(f"\n{k} by bin: real value, and per run sim - real (SE)")
        show = pd.DataFrame({"n": t.real_n.astype(int), "real": t.real.round(1)})
        for lab in C:
            show[lab] = [f"{g:+.1f} ({s:.1f})" for g, s in zip(t[f"{lab}_gap"], t[f"{lab}_se"])]
        print(show.to_string())
    if a.out:
        Path(a.out).mkdir(parents=True, exist_ok=True)
        T.to_csv(Path(a.out) / f"bin_test_{a.bins}.csv", index=False)
        print(f"\nwritten: {Path(a.out) / f'bin_test_{a.bins}.csv'}")


if __name__ == "__main__":
    main()
