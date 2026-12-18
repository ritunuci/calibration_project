"""Calibration objective, Phase 4 (WI-3, docs/plan.md): the three KPIs added to the energy score and the fixed tolerances
that scale every KPI. Used by the calibration and validation scripts and by docs/analysis/phase4.

Why (docs/analysis/phase4/findings.md):
- The energy score used to z-score each KPI by the real across-date SD per weekday. Peak waits vary most across dates,
  so a 300 s peak-wait error counted about one unit, and the heavy dates, where the model was worst, barely stood out.
  Each KPI is now divided by a fixed tolerance in its own unit (KPI_SCALES): the error that counts as one unit.
- Three KPIs see what the per-period means miss:
    wait_p90_peak       90 % quantile of the wait of riders requesting in the AM or PM peak [s]  (long tail)
    peak_rejected_pct   requests rejected in the AM + PM peak windows, % of requests in the windows
    pooled_pct          completed trips whose in-vehicle interval overlaps another trip's on the same vehicle [%]

Definitions follow Performance_Metrics_77_269_ODT_bins.py (the script that wrote the real KPI files): periods by request
time, AM 8:00-9:59 and PM 15:00-17:59; real waits are pickup - request within 0..18000 s on the same day.

Simulated waits are measured the way the real ones are recorded (D19, docs/plan.md): the real pickup stamp is the moment
the rider boards, after the van has waited at the stop, cut to the minute. So a simulated rider's pickup is the end of the
rider's own boarding stop, cut to the minute (sim_recorded_pickup), not FleetPy's pickup_time (the start of the stop).
Real side: docs/analysis/phase4/add_real_kpis.py writes these columns into the real KPI files.
"""
import ast
from functools import lru_cache

import numpy as np
import pandas as pd

EXTRA_KPI_COLS = ["wait_p90_peak", "peak_rejected_pct", "pooled_pct"]

KPI_SCALES = {
    "percentage_rejected": 2.0,                     # % points
    "percentage_of_offer_declined_by_rider": 3.0,   # % points
    "rides_per_veh_rev_hr": 0.2,
    "wait_time_morning_peak": 90.0,                 # s
    "wait_time_evening_peak": 90.0,                 # s
    "wait_time_off_peak": 90.0,                     # s
    "cancellation_rate_percent": 2.0,               # % points
    "wait_p90_peak": 150.0,                         # s
    "peak_rejected_pct": 4.0,                       # % points
    "pooled_pct": 5.0,                              # % points
}

AM = (8 * 3600, 10 * 3600)
PM = (15 * 3600, 18 * 3600)


@lru_cache(maxsize=None)
def odt_bin_key(label):
    """One text per origin-destination-time bin: "(o, d, 'period')" with whole-number zones.
    The demand files write the same bin in several ways, e.g. "(0, 1, 'peak')", "(0, 1.0, 'peak')" and
    "(0.0, 1, 'peak')", which split the 72 bins (6 origin zones x 6 destination zones x peak / off-peak) into 275
    labels. Group by odt_bin_key(label), never by the raw label."""
    o, d, period = ast.literal_eval(str(label))
    return f"({int(float(o))}, {int(float(d))}, '{period}')"


def in_peak(t_sec):
    """True for times (s after midnight) in the AM or PM peak window."""
    t = np.asarray(t_sec, dtype=float)
    return ((t >= AM[0]) & (t < AM[1])) | ((t >= PM[0]) & (t < PM[1]))


def pooled_share_pct(vehicle, start, end):
    """% of trips whose [start, end] interval overlaps another trip's interval on the same vehicle."""
    D = pd.DataFrame({"v": np.asarray(vehicle), "a": np.asarray(start, dtype=float), "b": np.asarray(end, dtype=float)}).dropna()
    flags = []
    for _, g in D.groupby("v"):
        a, b = g.a.values, g.b.values
        for i in range(len(g)):
            ov = np.minimum(b, b[i]) - np.maximum(a, a[i])
            ov[i] = 0
            flags.append(ov.max() > 0)
    return 100.0 * float(np.mean(flags)) if flags else np.nan


def _true(col):
    return col.astype(str).str.strip().str.lower() == "true"


def sim_cancelled_pct(df_user_stats, num_offers_created):
    """Riders who cancelled after accepting an offer, % of offers created, under either post-match cancellation model
    (config row cancellation_model): diffusion_cancelled or deterministic_cancelled. Only one model runs, so at most one
    of the columns is True; a missing column (runs from before the column existed) counts as no cancellation.
    """
    if num_offers_created <= 0:
        return 0.0
    u = df_user_stats
    cancelled = pd.Series(False, index=u.index)
    for col in ("diffusion_cancelled", "deterministic_cancelled", "hazard_cancelled"):
        if col in u.columns:
            cancelled |= _true(u[col])
    return 100.0 * float(cancelled.sum()) / num_offers_created


def _rids(x):
    return [] if pd.isna(x) or x == "" else [int(float(r)) for r in str(x).split(";") if r != ""]


def stop_times(df_op_stats):
    """Per request id, from the vehicle records (2-0_op-stats.csv): the end of the stop where the rider boarded, the
    start of the stop where the rider alighted, and the vehicle. Returns three dicts: b_end, a_start, veh."""
    b_end, a_start, veh = {}, {}, {}
    st = df_op_stats[df_op_stats["rq_boarding"].notna() | df_op_stats["rq_alighting"].notna()]
    for r in st.itertuples():
        for rid in _rids(r.rq_boarding):
            b_end[rid], veh[rid] = r.end_time, r.vehicle_id
        for rid in _rids(r.rq_alighting):
            a_start[rid] = r.start_time
    return b_end, a_start, veh


def sim_recorded_pickup(df_user_stats, b_end):
    """Each rider's pickup as the real data would record it, NaN for a rider not picked up (D19, docs/plan.md).

    The real pickup stamp is the moment the rider boards, after the van has waited at the stop (the van wait never
    exceeds the recorded wait: 0 of 69,436 completed trips), cut to the minute. FleetPy's pickup_time is the start of the
    boarding stop. So: the end of the rider's own boarding stop (b_end from stop_times), cut to the whole minute. A rider
    with a pickup_time but no boarding stop in the vehicle records keeps pickup_time, cut to the minute.
    """
    u = df_user_stats
    t = u["request_id"].astype(int).map(b_end).astype(float)
    t = t.where(t.notna(), u["pickup_time"]).where(u["pickup_time"].notna())
    return np.floor(t / 60.0) * 60.0


def _recorded_waits(df_user_stats, b_end):
    """(request time, wait) of the riders picked up, the wait measured like the real one (sim_recorded_pickup)."""
    u = df_user_stats
    pick = sim_recorded_pickup(u, b_end)
    ok = pick.notna()
    return u.loc[ok, "rq_time"].astype(float), (pick - u["rq_time"])[ok]


def sim_wait_kpis(df_user_stats, df_op_stats, fallback=900.0):
    """[wait_time_morning_peak, wait_time_evening_peak, wait_time_off_peak] of one FleetPy run: mean waits of the
    riders picked up, measured like the real waits (sim_recorded_pickup). Periods by request time as the real KPIs:
    AM [8:00, 10:00), PM [15:00, 18:00), off-peak every other rider. A period without riders gets `fallback`.
    Replaces FleetPy's "waiting time for morning / evening / off-peak" (standard_eval.csv), which ends the wait at the
    start of the boarding stop and closes the windows at both ends."""
    b_end, _, _ = stop_times(df_op_stats)
    t, w = _recorded_waits(df_user_stats, b_end)
    am = (t >= AM[0]) & (t < AM[1])
    pm = (t >= PM[0]) & (t < PM[1])
    return [float(w[m].mean()) if m.any() else fallback for m in (am, pm, ~(am | pm))]


def sim_extra_kpis(df_user_stats, df_op_stats):
    """[wait_p90_peak, peak_rejected_pct, pooled_pct] of one FleetPy run (1_user-stats.csv, 2-0_op-stats.csv).

    wait_p90_peak: waits measured like the real ones (sim_recorded_pickup).
    In-vehicle interval for pooling: end of the rider's boarding stop to start of the alighting stop (the same
    measurement as docs/analysis/phase1/evaluate_runs.py).
    """
    u = df_user_stats
    b_end, a_start, veh = stop_times(df_op_stats)
    t, w = _recorded_waits(u, b_end)
    wait_p90_peak = float(w[in_peak(t)].quantile(0.9))

    pk = in_peak(u["rq_time"])
    no_offer = u["offers"].astype(str).str.strip() == "0:"
    peak_rejected_pct = 100.0 * float(no_offer[pk].mean()) if pk.any() else 0.0

    rids = [int(r) for r in u.loc[u["pickup_time"].notna() & u["dropoff_time"].notna(), "request_id"]
            if int(r) in b_end and int(r) in a_start]
    pooled_pct = pooled_share_pct([veh[r] for r in rids], [b_end[r] for r in rids], [a_start[r] for r in rids])

    return [wait_p90_peak, peak_rejected_pct, pooled_pct]


def real_extra_kpis(day_rows, date):
    """Same three KPIs from the raw request rows of one date.

    day_rows: raw request file rows of that date, outcomes 'Invalid', 'Out of Service Hours', 'Other Error',
    'Other Error / Skip Billing', 'Booked' already removed, with REQUEST_TIME, ACTUAL_PICKUP_TIME, ACTUAL_DROPOFF_TIME
    parsed to datetimes.
    """
    r = day_rows
    day0 = pd.Timestamp(date)
    t = (r["REQUEST_TIME"] - day0).dt.total_seconds()
    w = (r["ACTUAL_PICKUP_TIME"] - r["REQUEST_TIME"]).dt.total_seconds()
    ok = r["ACTUAL_PICKUP_TIME"].notna() & w.between(0, 18000) & (r["ACTUAL_PICKUP_TIME"].dt.date == r["REQUEST_TIME"].dt.date)
    pk = pd.Series(in_peak(t), index=r.index)
    c = r[(r["TRIP_OUTCOME"] == "Completed") & r["VEHICLE_ID"].notna() & r["ACTUAL_PICKUP_TIME"].notna()]
    return {
        "wait_p90_peak": float(w[ok & pk].quantile(0.9)),
        "peak_rejected_pct": 100.0 * float((r["TRIP_OUTCOME"][pk] == "Seat Unavailable").mean()),
        "pooled_pct": pooled_share_pct(c["VEHICLE_ID"], c["ACTUAL_PICKUP_TIME"].astype("int64") / 1e9,
                                       c["ACTUAL_DROPOFF_TIME"].fillna(c["ACTUAL_PICKUP_TIME"]).astype("int64") / 1e9),
    }
