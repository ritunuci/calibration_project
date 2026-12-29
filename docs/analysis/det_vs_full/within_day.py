"""Within-day distributions, simulated against real, on the 15 validation dates (findings.md section 11).

The test definition is in findings.md section 11; in short:
- Rider records of one seed per date and run (files_for_ODT_bins_std_cal/<date>_rs_42.csv); a trial can have two runs
  (old seeds: seed 42 on every date; new seeds: seed block 1).
- Real riders: the raw request file (kpis.load_raw), the same requests as the simulated demand.
- Time grid: the raw file truncates request, pickup, drop-off and outcome times to the minute; simulated pickup,
  drop-off and cancel times are truncated the same way (simulated request times already are) before differences.
- Distance: Wasserstein-1 (W1, seconds) per date and seed, averaged over the seeds; "shape" = both sides centred on
  their own mean. Noise floor: W1 between the two seeds of the same trial and date.
- Verdict measure: shape-only W1 of served waits, mean of the full trials against the mean of the deterministic
  trials and the rank pairs, with the rule of compare.py (findings section 2).

D19 runs (findings section 13): give a run as d19:<run>. All seeds in riders_by_seed/ are read (5 per date), and
the D19 definitions are used: the pickup is the end of the rider's own boarding stop and the ride runs from there to
the start of the alighting stop (as calibration_kpis.sim_recorded_pickup and bin_test.py). Times are measured like
the real ones: a real request falls at an unknown second U of its minute and all its stamps are cut to the minute;
the simulated request sits on the whole minute. So each simulated rider gets one U, uniform in [0, 60) s (fixed
seed per date and seed file), added to all its event times before they are cut to the minute. With --no-offset the
times are cut without U, as the D19 wait KPIs do (about 30 s shorter on average; which of the two matches the
real recording is discussed in findings section 13, not decided). The noise floor is the mean W1 over all pairs of seeds of a trial and date.

Usage (from the repo root):
  python docs/analysis/det_vs_full/within_day.py [--out DIR] [--fig PNG] [--chain l1,l2,...] label=old:<run>,new:<run> ...
  python docs/analysis/det_vs_full/within_day.py [--no-offset] [--out DIR] [--fig PNG] label=d19:<run> ...

Labels starting with "det" / "full" take part in the verdict, in rank order (best calibration score first). Other
labels (attribution runs) are reported without a verdict. A run is old: or new: (its seeds), or d19: (all seeds).
"""
import argparse
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, wasserstein_distance

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "docs/analysis/phase4")); sys.path.insert(0, str(HERE))
import kpis as K  # noqa: E402
import objective_test as O  # noqa: E402
from compare import rule  # noqa: E402

DEMAND = ROOT / "data/demand/example_demand/matched/example_network"
OFFSET = True       # D19 runs: shift each simulated rider by a random second of the minute (see the docstring)
CUT = 1800          # waits cut at 30 min, to see how much of a difference sits in the tail the cancellations remove
TAIL = (20, 30, 35)  # minutes
UNITS = {"hour_served_mad": "pp", "hour_rejected_mad": "pp", "hour_declined_mad": "pp", "hour_cancelled_mad": "pp",
         "share_wait_gt20": "%", "share_wait_gt30": "%", "share_wait_gt35": "%", "gap_wait_gt30": "pp", "gap_wait_gt35": "pp",
         "wait_ks": "",
         "wait_sd_logratio": "|log|", "within_sd_logratio": "|log|"}


def floor_min(t):
    return np.floor(np.asarray(t, dtype=float) / 60.0) * 60.0


def is_true(s):
    return s.astype(str).str.strip().str.lower().isin(["true", "1", "1.0"])


# ---------------------------------------------------------------- real riders
def real_riders(dates):
    raw = K.load_raw()
    raw = raw[raw.date.isin(dates)].copy()
    raw["TIME_OUTCOME"] = pd.to_datetime(raw.TIME_OUTCOME, format="%m/%d/%Y %H:%M", errors="coerce")
    day0 = pd.to_datetime(raw.date)
    rq = (raw.REQUEST_TIME - day0).dt.total_seconds()
    w = (raw.ACTUAL_PICKUP_TIME - raw.REQUEST_TIME).dt.total_seconds()
    served = raw.ACTUAL_PICKUP_TIME.notna() & w.between(0, 18000) & (raw.ACTUAL_PICKUP_TIME.dt.date == raw.REQUEST_TIME.dt.date)
    ride = (raw.ACTUAL_DROPOFF_TIME - raw.ACTUAL_PICKUP_TIME).dt.total_seconds()
    canc = raw.TRIP_OUTCOME.eq("Cancelled")
    return pd.DataFrame({
        "date": raw.date.values, "rq": rq.values, "served": served.values,
        "wait": np.where(served, w, np.nan),
        "ride": np.where(served & ride.ge(0), ride, np.nan),
        "ride_adj": np.where(served & ride.ge(0), ride, np.nan),      # real rides have no stop time in them
        "rejected": raw.TRIP_OUTCOME.eq("Seat Unavailable").values,
        "declined": raw.TRIP_OUTCOME.eq("Not Accepted").values,
        "cancelled": canc.values,
        "t_cancel": np.where(canc, (raw.TIME_OUTCOME - raw.REQUEST_TIME).dt.total_seconds(), np.nan),
    })


# ---------------------------------------------------------------- simulated riders
def weekday_of(date):
    return pd.Timestamp(date).day_name().lower()


def sim_riders_d19(run, date, tag):
    """D19 run, one seed file (tag s<n>: riders_by_seed/<date>_rs_<n>.csv), measured like the real data."""
    u = pd.read_csv(Path(run) / "riders_by_seed" / f"{date}_rs_{tag[1:]}.csv")
    rq = u.rq_time.astype(float)
    assert (rq % 60 == 0).all(), "simulated request times should be whole minutes"
    pu, do = u.pickup_time.astype(float), u.dropoff_time.astype(float)
    served = pu.notna()
    b_end = u.boarding_stop_end.astype(float).where(u.boarding_stop_end.notna(), pu).where(served)
    a_start = u.alighting_stop_start.astype(float).where(u.alighting_stop_start.notna(), do)
    rng = np.random.default_rng(int(date.replace("-", "")) * 100 + int(tag[1:]))
    off = rng.uniform(0, 60, len(u)) if OFFSET else np.zeros(len(u))
    cut = lambda t: floor_min(np.asarray(t, float) + off)
    cancelled = pd.Series(False, index=u.index)
    t_cancel = pd.Series(np.nan, index=u.index)
    for col, tcol in (("deterministic_cancelled", "deterministic_cancel_timestamp"),
                      ("hazard_cancelled", "decision_time"), ("diffusion_cancelled", "diffusion_decision_time")):
        if col in u:
            c = is_true(u[col])
            cancelled |= c
            t_cancel = t_cancel.where(~c, pd.Series(cut(u[tcol]), index=u.index) - rq)
    pick, drop = cut(b_end), cut(a_start)
    ride = np.where(served & do.notna(), drop - pick, np.nan)
    return pd.DataFrame({
        "date": date, "rq": rq.values, "served": served.values,
        "wait": np.where(served, pick - rq, np.nan),
        "ride": ride, "ride_adj": ride,     # the own boarding stop is already outside the D19 ride
        "rejected": (u.offers.astype(str).str.strip() == "0:").values,
        "declined": is_true(u.rider_declined).values,
        "cancelled": cancelled.values,
        "t_cancel": t_cancel.values,
    })


def sim_riders(run, date, tag="old", demand_cache={}):
    if tag.startswith("s"):
        return sim_riders_d19(run, date, tag)
    u = pd.read_csv(Path(run) / "files_for_ODT_bins_std_cal" / f"{date}_rs_42.csv")
    info = json.loads((Path(run) / "params.json").read_text())
    rq = u.rq_time.astype(float)
    assert (rq % 60 == 0).all(), "simulated request times should be whole minutes"
    pu, do = u.pickup_time.astype(float), u.dropoff_time.astype(float)
    served = pu.notna()
    # own boarding stop, to take out of the simulated ride (approximate, findings section 11)
    if info.get("model") == "deterministic":
        board = pd.Series(float(info["params"]["const_PUDO_duration"]), index=u.index)
    else:
        if date not in demand_cache:
            d = pd.read_csv(DEMAND / weekday_of(date) / f"{date}.csv")
            demand_cache[date] = d.set_index("request_id").actual_pudo_boarding_duration
        board = u.request_id.map(demand_cache[date]).astype(float)
    cancelled = pd.Series(False, index=u.index)
    t_cancel = pd.Series(np.nan, index=u.index)
    for col, tcol in (("deterministic_cancelled", "deterministic_cancel_timestamp"),
                      ("hazard_cancelled", "decision_time"), ("diffusion_cancelled", "diffusion_decision_time")):
        if col in u:
            c = is_true(u[col])
            cancelled |= c
            t_cancel = t_cancel.where(~c, floor_min(u[tcol].astype(float)) - rq)
    ride = floor_min(do) - floor_min(pu)
    ride_adj = floor_min(do) - floor_min(pu + board)
    return pd.DataFrame({
        "date": date, "rq": rq.values, "served": served.values,
        "wait": np.where(served, floor_min(pu) - rq, np.nan),
        "ride": np.where(served & do.notna(), ride, np.nan),
        "ride_adj": np.where(served & do.notna(), ride_adj, np.nan),
        "rejected": (u.offers.astype(str).str.strip() == "0:").values,
        "declined": is_true(u.rider_declined).values,
        "cancelled": cancelled.values,
        "t_cancel": t_cancel.values,
    })


# ---------------------------------------------------------------- measures of one rider set against another
def w1(a, b, shape=False):
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) < 2 or len(b) < 2:
        return np.nan
    if shape:
        a, b = a - a.mean(), b - b.mean()
    return wasserstein_distance(a, b)


def hourly(df):
    h = (df.rq // 3600).astype(int)
    g = df.assign(h=h).groupby("h")
    out = pd.DataFrame({"n": g.size(), "served": g.served.mean(), "rejected": g.rejected.mean(),
                        "declined": g.declined.mean(), "cancelled": g.cancelled.mean(),
                        "wait": g.wait.mean(), "n_served": g.served.sum()})
    return out


def lag1(df):
    s = df[df.served].sort_values("rq").wait.values
    return np.corrcoef(s[:-1], s[1:])[0, 1] if len(s) > 3 else np.nan


def within_sd(df):
    hh = hourly(df)
    return hh.wait[hh.n_served >= 3].std(ddof=1)


def compare(sim, real):
    """All measures of one simulated rider set (one seed, one date) against the real riders of that date."""
    ws, wr = sim.wait.dropna().values, real.wait.dropna().values
    hs, hr = hourly(sim), hourly(real)
    hrs = hr.index[hr.n >= 5]
    both = [h for h in hrs if h in hs.index and hs.n_served.get(h, 0) >= 3 and hr.n_served[h] >= 3]
    out = {
        "wait_shape": w1(ws, wr, True), "wait_total": w1(ws, wr),
        "wait_ks": ks_2samp(ws, wr).statistic,
        "wait_shape_cut30": w1(ws[ws <= CUT], wr[wr <= CUT], True),
        "wait_sd_ratio": ws.std(ddof=1) / wr.std(ddof=1),
        "wait_iqr_ratio": np.subtract(*np.percentile(ws, [75, 25])) / np.subtract(*np.percentile(wr, [75, 25])),
        "wait_mean_diff": ws.mean() - wr.mean(),
        "ride_shape": w1(sim.ride, real.ride, True), "ride_total": w1(sim.ride, real.ride),
        "ride_adj_shape": w1(sim.ride_adj, real.ride, True), "ride_adj_total": w1(sim.ride_adj, real.ride),
        "ride_sd_ratio": np.nanstd(sim.ride, ddof=1) / np.nanstd(real.ride, ddof=1),
        "ride_adj_sd_ratio": np.nanstd(sim.ride_adj, ddof=1) / np.nanstd(real.ride, ddof=1),
        "ride_adj_mean_diff": np.nanmean(sim.ride_adj) - np.nanmean(real.ride),
        "cancel_time_w1": w1(sim.t_cancel, real.t_cancel),
        "lag1_diff": lag1(sim) - lag1(real),
        "within_sd_ratio": within_sd(sim) / within_sd(real),
    }
    out["wait_sd_logratio"] = abs(np.log(out["wait_sd_ratio"]))        # distance from real's spread, either side
    out["within_sd_logratio"] = abs(np.log(out["within_sd_ratio"]))
    for k in ("served", "rejected", "declined", "cancelled"):
        out[f"hour_{k}_mad"] = 100 * float(np.mean([abs(hs[k].get(h, 0.0) - hr[k][h]) for h in hrs]))
    out["hour_wait_mad"] = float(np.mean([abs(hs.wait[h] - hr.wait[h]) for h in both])) if both else np.nan
    for m in TAIL:
        out[f"share_wait_gt{m}"] = 100 * float((ws > 60 * m).mean())
        out[f"gap_wait_gt{m}"] = abs(out[f"share_wait_gt{m}"] - 100 * float((wr > 60 * m).mean()))   # distance to real
    return out


def real_only(real):
    wr = real.wait.dropna().values
    o = {f"share_wait_gt{m}": 100 * float((wr > 60 * m).mean()) for m in TAIL}
    o.update(lag1=lag1(real), within_sd=within_sd(real), wait_sd=wr.std(ddof=1), ride_sd=np.nanstd(real.ride, ddof=1))
    return o


def figure(real, sims, path):
    """Served waits pooled over the dates, seeds and the three trials of each model, and the long-wait tail."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, SEC, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
    sim_w = lambda pre: pd.concat([s.wait for (l, _, _), s in sims.items() if l.startswith(pre)]).dropna() / 60
    trials = lambda pre: " / ".join(dict.fromkeys(l[len(pre):] for (l, _, _) in sims if l.startswith(pre)))
    full_lbl, det_lbl = f"Full {trials('full')}", f"Deterministic {trials('det')}"
    w = {"Real": real.wait.dropna() / 60, full_lbl: sim_w("full"), det_lbl: sim_w("det")}
    d19 = any(t.startswith("s") for (_, t, _) in sims)
    col = dict(zip(w, (INK, "#257de0", "#f47230")))
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": SEC, "xtick.color": SEC,
                         "ytick.color": SEC})
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    bins = np.arange(0, 62, 2)
    for k, v in w.items():
        h, _ = np.histogram(v, bins=bins)
        ax[0].step(bins[:-1], 100 * h / len(v), where="post", color=col[k], lw=2.4 if k == "Real" else 2, label=k)
    ax[0].set_xlabel("Wait of served riders (min, request to pickup, minute stamps)" if not d19 else
                     "Wait of served riders (min, request to boarding, minute stamps)")
    ax[0].set_ylabel("Share of served riders per 2-min bin (%)")
    ax[0].set_title("Served waits, 15 validation dates (pooled)", loc="left", color=INK, fontsize=11)
    xs = np.arange(15, 61, 1)
    for k, v in w.items():
        ax[1].plot(xs, [100 * (v > x).mean() for x in xs], color=col[k], lw=2, marker="o" if k == "Real" else None, ms=3)
    ax[1].set_yscale("log"); ax[1].set_ylim(0.005, 60)
    ax[1].set_xlabel("Wait (min)"); ax[1].set_ylabel("Share of served riders waiting longer (%, log scale)")
    ax[1].set_title("The long-wait tail", loc="left", color=INK, fontsize=11)
    for k, v in w.items():
        last = max(x for x in xs if (v > x).mean() * 100 > (0.02 if d19 else 0.005))
        ax[1].annotate(k.split(" ")[0], (last, 100 * (v > last).mean()), xytext=(4, 0), textcoords="offset points",
                       color=INK, fontsize=9, va="center")
    for a in ax:
        a.grid(True, color=GRID, lw=0.6); a.set_axisbelow(True)
        for side in ("top", "right"):
            a.spines[side].set_visible(False)
    ax[0].legend(frameon=False, labelcolor=INK)
    n = {k: len(v) for k, v in w.items()}
    seeds_txt = "five seeds per date (seed block 1)" if d19 else "two seeds per date (old and new)"
    grid_txt = ("Simulated times measured like the real ones (random second of the minute, then cut)" if d19 and OFFSET
                else "Simulated times cut to the minute")
    fig.text(0.01, 0.01, f"Simulated: {seeds_txt}, three trials per model. Served riders: real "
             f"{n['Real']:,}, full {n[full_lbl]:,}, deterministic {n[det_lbl]:,}.\n{grid_txt}.", color=SEC, fontsize=8)
    fig.tight_layout(rect=(0, 0.07, 1, 1)); fig.savefig(path, dpi=150); plt.close(fig)
    print(f"\nFigure written to {path}")


# ---------------------------------------------------------------- main
def parse_runs(args):
    runs = {}
    for a in args:
        lbl, spec = a.split("=", 1)
        runs[lbl] = {}
        for part in spec.split(","):
            tag, folder = part.split(":", 1)
            folder = Path(folder) if Path(folder).is_absolute() else ROOT / folder
            if tag == "d19":   # every seed file of the run
                for f in sorted((folder / "riders_by_seed").glob("*_rs_*.csv")):
                    runs[lbl].setdefault("s" + f.stem.rsplit("_", 1)[1], folder)
            else:
                runs[lbl][tag] = folder
    return runs


def verdict_block(per, labels, measure, seeds, title):
    dets = [l for l in labels if l.startswith("det")]
    fulls = [l for l in labels if l.startswith("full")]
    m = {l: per[(per.label == l) & per.seed.isin(seeds)].groupby("date")[measure].mean() for l in dets + fulls}
    print(f"\n--- {title}: {measure}, seeds {seeds}")
    for l in dets + fulls:
        print(f"  {l:8s} mean over dates {m[l].mean():8.1f}")
    lines = []
    if len(fulls) == len(dets) > 1:
        for f, d in zip(fulls, dets):
            lines.append((f"{f} vs {d}", rule(m[f], m[d])))
    fm = pd.concat([m[f] for f in fulls], axis=1).mean(axis=1)
    dm = pd.concat([m[d] for d in dets], axis=1).mean(axis=1)
    lines.append((f"mean of {fulls} vs mean of {dets}", rule(fm, dm)))
    unit = UNITS.get(measure, "s")
    for name, (mm, se, fw, dw, n, v) in lines:
        print(f"  {name}: full - det {mm:+.2f} +- {se:.2f} {unit} ({abs(mm) / se:.1f} SE); full lower {fw}/{n}, det lower {dw}/{n} -> {v}")
    return lines


def chain(per, steps, measures):
    """Paired per-date differences along the attribution steps (new seeds, one seed per date), no verdict."""
    print("\n========== WHICH COMPONENT MOVES THE WAIT SHAPE (new seeds; step = later run - earlier run, per date)")
    m = {l: per[(per.label == l) & (per.seed == "new")].set_index("date") for l in steps}
    for meas in measures:
        print(f"  {meas} [{UNITS.get(meas, '')}]: " + " | ".join(f"{l} {m[l][meas].mean():.2f}" for l in steps))
        for a, b in zip(steps[:-1], steps[1:]):
            d = (m[b][meas] - m[a][meas]).dropna()
            se = d.std(ddof=1) / np.sqrt(len(d))
            print(f"     {a} -> {b}: {d.mean():+.2f} +- {se:.2f} ({abs(d.mean()) / se:.1f} SE), lower on {(d < 0).sum()}/{len(d)} dates")


def day_to_day(runs, labels):
    """SD between the 15 dates of each daily KPI, per seed then averaged over the 5 seeds, against the real SD."""
    real = K.real_table().query("set == 'vali'")
    cols = O.OBJECTIVES["fixed-10"]
    out, out_m = {"real": real[cols].std(ddof=1)}, {"real": real[cols].std(ddof=1)}
    for l in labels:
        folder = runs[l].get("new") or next((f for t, f in runs[l].items() if t.startswith("s")), None)
        if folder is not None:
            s = pd.read_csv(Path(folder) / "kpis_by_seed.csv")
            out[l] = s.groupby("seed")[cols].std(ddof=1).mean()
            out_m[l] = s.groupby("date")[cols].mean().std(ddof=1)
    for t, title in ((pd.DataFrame(out), "SD between dates for each seed, mean over the 5 seeds (like one real day: "
                                         "includes the seed's own noise)"),
                     (pd.DataFrame(out_m), "SD between dates of the 5-seed mean per date (seed noise mostly averaged out)")):
        print(f"\n========== DAY-TO-DAY SPREAD (new seeds): {title}")
        print(t.round(2).to_string())
        print("  ratio to real:")
        print(t.drop(columns="real").div(t.real, axis=0).round(2).to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="folder for the per-date tables (default: none written)")
    ap.add_argument("--fig", default=None, help="path of the served-wait figure (default: none)")
    ap.add_argument("--chain", default=None, help="labels of the attribution steps, comma-separated, in order")
    ap.add_argument("--no-offset", action="store_true", help="D19 runs: cut simulated times without the random second")
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args()
    global OFFSET
    OFFSET = not a.no_offset
    runs = parse_runs(a.runs)
    dates = sorted(K.real_table().query("set == 'vali'").date.astype(str).str[:10])
    real = real_riders(dates)
    rows, sims = [], {}
    for lbl, tags in runs.items():
        for tag, folder in tags.items():
            for date in dates:
                s = sim_riders(folder, date, tag)
                sims[(lbl, tag, date)] = s
                rows.append({"label": lbl, "seed": tag, "date": date, **compare(s, real[real.date == date])})
    per = pd.DataFrame(rows)
    # noise floor: two seeds of one trial on one date (old/new, or the mean over all pairs of the D19 seeds)
    floor = []
    for lbl, tags in runs.items():
        if len(tags) < 2:
            continue
        for date in dates:
            pairs = []
            for t1, t2 in itertools.combinations(sorted(tags), 2):
                x, y = sims[(lbl, t1, date)].wait.dropna(), sims[(lbl, t2, date)].wait.dropna()
                pairs.append({"wait_shape": w1(x, y, True), "wait_total": w1(x, y),
                              "wait_shape_cut30": w1(x[x <= CUT], y[y <= CUT], True)})
            floor.append({"label": lbl, "date": date, **pd.DataFrame(pairs).mean().to_dict()})
    floor = pd.DataFrame(floor)
    rr = pd.DataFrame([{"date": d, **real_only(real[real.date == d])} for d in dates])

    # sanity: mean served waits on the grid against the real KPI-style mean (all day)
    print("Real riders: served per date", int(real.served.sum() / len(dates)), " mean wait (min grid)",
          round(real.wait.mean(), 1), "s")
    labels = list(runs)
    verdict_labels = [l for l in labels if l.startswith(("det", "full"))]
    s_tags = sorted({t for tags in runs.values() for t in tags if t.startswith("s")})
    if s_tags:
        groups = [(s_tags, f"all {len(s_tags)} seeds (D19 runs)")]
    else:
        groups = [(["old", "new"], "both seeds"), (["new"], "new seeds alone"), (["old"], "old seeds alone")]
    if verdict_labels:
        print("\n========== VERDICT MEASURE")
        for seeds, title in groups:
            verdict_block(per, verdict_labels, "wait_shape", seeds, title)
        print("\n========== SUPPORTING (same rule, no verdict)")
        for meas in ("wait_total", "wait_shape_cut30", "wait_sd_logratio", "gap_wait_gt30", "gap_wait_gt35", "within_sd_logratio",
                     "ride_shape", "ride_adj_shape", "cancel_time_w1",
                     "hour_wait_mad", "hour_cancelled_mad", "hour_rejected_mad", "hour_declined_mad"):
            verdict_block(per, verdict_labels, meas, *groups[0])
    if a.chain:
        chain(per, a.chain.split(","), ["wait_shape", "wait_shape_cut30", "wait_total", "wait_sd_ratio",
                                        "share_wait_gt30", "within_sd_ratio", "cancel_time_w1"])
    day_to_day(runs, labels)
    if len(floor):
        print("\n========== NOISE FLOOR (seed against seed, same trial and date), mean over dates")
        print(floor.groupby("label")[["wait_shape", "wait_total", "wait_shape_cut30"]].mean().round(1).to_string())
    print("\n========== MEANS OVER DATES AND SEEDS (all runs)")
    cols = ["wait_shape", "wait_total", "wait_shape_cut30", "wait_ks", "wait_sd_ratio", "wait_iqr_ratio", "wait_mean_diff",
            "share_wait_gt20", "share_wait_gt30", "share_wait_gt35", "ride_shape", "ride_adj_shape", "ride_sd_ratio",
            "ride_adj_sd_ratio", "ride_adj_mean_diff", "cancel_time_w1", "lag1_diff", "within_sd_ratio",
            "hour_served_mad", "hour_rejected_mad", "hour_declined_mad", "hour_cancelled_mad", "hour_wait_mad"]
    for seeds in ([s_tags] if s_tags else (["old", "new"], ["new"])):
        t = per[per.seed.isin(seeds)].groupby("label")[cols].mean().reindex(labels).dropna(how="all")
        print(f"\nseeds {seeds}:")
        print(t.T.round(3).to_string())
    print("\nReal, mean over dates:")
    print(rr.drop(columns="date").mean().round(3).to_string())
    if a.fig:
        figure(real, {k: v for k, v in sims.items() if k[0].startswith(("full", "det"))}, a.fig)
    if a.out:
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        per.to_csv(out / "within_day_per_date.csv", index=False)
        floor.to_csv(out / "within_day_noise_floor.csv", index=False)
        rr.to_csv(out / "within_day_real.csv", index=False)
        pd.concat([s.assign(label=k[0], seed=k[1]) for k, s in sims.items()]).to_csv(out / "within_day_sim_riders.csv", index=False)
        real.to_csv(out / "within_day_real_riders.csv", index=False)
        print(f"\nTables written to {out}")


if __name__ == "__main__":
    main()
