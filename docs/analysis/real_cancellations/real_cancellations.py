"""Cancellation pattern in the real data: figures and tables for docs/real_cancellations.md.

Riders counted: those who accepted an offer (Completed, Cancelled, No-Showed). Cancelled share = Cancelled / these.
Time to cancel = TIME_OUTCOME - REQUEST_TIME. Both are cut to the minute, so a recorded k min is a true time between
k-1 and k+1 min. Closing time: 19:00 Monday-Friday, 17:00 Saturday (last requests in the data). Requests in the last
30 min before closing are left out of every figure except 4 and 5, because most of them are a closing-time effect.
Wait a rider faced: the stand-in of docs/analysis/det_vs_full/cancel_vs_wait.py (median wait of completed riders who
requested within +-15 min on the same day). Error bars: 95 % intervals, clustered by date (by rider in figure 8).

Needs the raw request file (not in the repo).  Usage (from the repo root):
  python docs/analysis/real_cancellations/real_cancellations.py
"""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "docs/analysis/det_vs_full"), str(ROOT / "docs/analysis/phase4")]
import cancel_vs_wait as C  # noqa: E402
import kpis as K  # noqa: E402

OUT = ROOT / "docs/figures/real_cancellations"
BLUE, ORANGE, INK, INK2, GRID, MUTED = "#257de0", "#f47230", "#191919", "#666666", "#e4e4e4", "#b9b9b9"
plt.rcParams.update({"font.family": ["Segoe UI", "Arial", "DejaVu Sans"], "font.size": 10, "text.color": INK,
                     "axes.labelcolor": INK2, "axes.edgecolor": MUTED, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                     "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": .8,
                     "axes.axisbelow": True, "ytick.major.size": 0, "xtick.major.size": 3, "axes.titlesize": 10.5,
                     "axes.titleweight": "bold", "axes.titlelocation": "left", "figure.dpi": 160,
                     "legend.frameon": False})


def share(g, by, cluster="date", col="c"):
    """Share of col (%) per group with a 95 % half-width, clustered (ratio estimator)."""
    rows = {}
    for k, x in g.groupby(by, observed=True):
        a = x.groupby(cluster)[col].agg(["sum", "size"])
        p, n, m = a["sum"].sum() / a["size"].sum(), a["size"].sum(), len(a)
        e = a["sum"] - p * a["size"]
        rows[k] = dict(riders=n, cancelled=int(a["sum"].sum()), pct=100 * p,
                       ci=196 * np.sqrt((e ** 2).sum() * m / max(m - 1, 1)) / n)
    return pd.DataFrame(rows).T


def columns(ax, t, labels=None, color=BLUE, value=True, width=.62):
    x = np.arange(len(t))
    ax.bar(x, t.pct, width, color=color)
    ax.errorbar(x, t.pct, t.ci, fmt="none", ecolor=INK2, elinewidth=1, capsize=0)
    if value:
        for i, (p, c) in enumerate(zip(t.pct, t.ci)):
            ax.annotate(f"{p:.1f}", (i, p + c), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=9)
    ax.set_xticks(x, labels if labels is not None else [str(i) for i in t.index])
    ax.set_ylim(0, None)


def save(fig, name, title):
    fig.suptitle(title, x=.01, y=.985, ha="left", fontsize=12.5, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 1.03 if fig.get_figheight() < 5 else 1))
    for ax in fig.axes:
        if ax.get_ylim()[1] > 10 and len(ax.get_yticks()) > 7:
            ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(6, integer=True, steps=[1, 2, 5, 10]))
    fig.savefig(OUT / f"{name}.png", facecolor="white")
    plt.close(fig)


def show(title, t):
    print(f"\n--- {title}\n{t.round(2).to_string()}")


def load():
    r = K.load_raw().reset_index(drop=True)
    r["k"] = (pd.to_datetime(r.TIME_OUTCOME, format="%m/%d/%Y %H:%M", errors="coerce") - r.REQUEST_TIME).dt.total_seconds() / 60
    show("outcome of all requests", r.TRIP_OUTCOME.value_counts().to_frame("n").assign(pct=lambda d: 100 * d.n / d.n.sum()))
    a = r[r.TRIP_OUTCOME.isin(["Completed", "Cancelled", "No-Showed"])].copy()
    a["c"] = a.TRIP_OUTCOME.eq("Cancelled").astype(float)
    a["wait"] = a.diff_pickup_request / 60
    a["wd"] = a.REQUEST_TIME.dt.dayofweek
    a["minute"] = a.REQUEST_TIME.dt.hour * 60 + a.REQUEST_TIME.dt.minute
    a["to_close"] = np.where(a.wd == 5, 17 * 60, 19 * 60) - a.minute
    a["late"] = a.to_close <= 30
    # end of the time at risk, min: cancel, pickup or no-show time
    a["risk"] = np.where(a.TRIP_OUTCOME == "Completed", a.wait, a.k)
    d = C.stand_in(C.real_riders().reset_index(drop=True), 15)
    a["proxy"] = d.proxy_s.reindex(a.index) / 60
    la, lo = np.radians(a.ORIGIN_LAT), np.radians(a.DESTINATION_LAT)
    h = np.sin((lo - la) / 2) ** 2 + np.cos(la) * np.cos(lo) * np.sin(np.radians(a.DESTINATION_LNG - a.ORIGIN_LNG) / 2) ** 2
    a["miles"] = 3958.8 * 2 * np.arcsin(np.sqrt(h))
    return r, a


def fig_timing(a):
    k = a.k[(a.c == 1) & a.k.notna()]
    h = 100 * k.value_counts().reindex(range(0, 41), fill_value=0) / len(k)
    f, (x, y) = plt.subplots(1, 2, figsize=(10, 4))
    x.bar(h.index, h, .78, color=BLUE)
    x.set(title="Cancellations per recorded minute", xlabel="Minutes from request to cancellation", ylabel="% of cancellations")
    cum = h.cumsum()
    y.plot(cum.index, cum, color=BLUE, lw=2, drawstyle="steps-post")
    for m in (1, 5, 10, 20):
        y.plot(m, cum[m], "o", ms=8, color=BLUE, mec="white", mew=1.5)
        y.annotate(f"{cum[m]:.0f} % by {m} min", (m, cum[m]), xytext=(9, -12), textcoords="offset points", fontsize=9)
    y.set(title="Share of cancellations already made", xlabel="Minutes from request to cancellation", ylabel="% of cancellations", ylim=(0, 102))
    save(f, "fig1_time_to_cancel", "Most cancellations come early, with a long tail")
    show("time to cancel", k.describe(percentiles=[.25, .5, .75, .9, .95]).to_frame().T)
    show("cumulative %", cum.loc[[0, 1, 2, 3, 5, 10, 15, 20, 30, 40]].to_frame("pct").T)


def fig_rate(a):
    q = a[a.risk.between(0, 180)]
    b = [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 7), (8, 9), (10, 12), (13, 15), (16, 19), (20, 24), (25, 30)]
    rows = []
    for lo, hi in b:
        at = sum((q.risk >= j).sum() for j in range(lo, hi + 1))
        n = int(((q.c == 1) & q.risk.between(lo, hi)).sum())
        rows.append(dict(minutes=f"{lo}" if lo == hi else f"{lo}–{hi}", cancels=n, still_waiting=at / (hi - lo + 1),
                         pct=100 * n / at, ci=196 * np.sqrt(n) / at))
    t = pd.DataFrame(rows).set_index("minutes")
    f, x = plt.subplots(figsize=(8.6, 4))
    columns(x, t)
    for i, p in enumerate(x.patches):
        p.set_color(ORANGE if i < 2 else BLUE)
    x.legend([x.patches[0], x.patches[3]], ["About the first minute", "Later"], loc="upper right")
    x.set(xlabel="Minutes since the request", ylabel="% of riders still waiting\nwho cancel, per minute")
    save(f, "fig2_rate_while_waiting", "The rate of cancelling is highest at the start, then levels off at about 0.3 % per minute")
    show("rate while waiting", t)


def fig_wait(a):
    q = a.dropna(subset=["proxy"]).copy()
    q = q[(q.c == 0) | q.k.notna()]
    q["band"] = pd.cut(q.proxy, [5, 10, 15, 20, 25, 30, 200], labels=["5–10", "10–15", "15–20", "20–25", "25–30", "30+"], right=False)
    q["first"] = ((q.c == 1) & (q.k <= 1)).astype(float)
    q["later"] = ((q.c == 1) & (q.k > 1)).astype(float)
    t, e, l = share(q, "band"), share(q, "band", col="first"), share(q, "band", col="later")
    f, (x, y) = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    columns(x, t)
    x.set(title="All cancellations", xlabel="Typical wait at that time, minutes", ylabel="% of riders who cancel")
    i = np.arange(len(t))
    for s, col, n in ((l, BLUE, "Later"), (e, ORANGE, "About the first minute")):
        y.errorbar(i, s.pct, s.ci, color=col, lw=2, marker="o", ms=8, mec="white", mew=1.5, elinewidth=1, label=n)
        y.annotate(f"{s.pct.iloc[-1]:.1f}", (i[-1], s.pct.iloc[-1]), xytext=(9, -3), textcoords="offset points", fontsize=9)
    y.set_xticks(i, t.index)
    y.legend(loc="upper left")
    y.set(title="Split by when they cancel", xlabel="Typical wait at that time, minutes")
    save(f, "fig3_share_by_wait", "Riders cancel more when waits are long, and it is the later cancellations that grow")
    t["first"], t["later"] = e.pct, l.pct
    t["median min to cancel"] = q[q.c == 1].groupby("band", observed=True).k.median()
    show("by stand-in wait", t)
    z = q.assign(proxy_s=q.proxy * 60, cancel=q.c, period=C.period(q.REQUEST_TIME.dt.hour))
    for fe in (False, True):
        print(f"odds ratio per +5 min, date effects {fe}: %.2f (%.2f-%.2f)" % C.odds_per_5min(z, fe))
    for n, v in (("first", z["first"]), ("later", z["later"])):
        print(f"odds ratio per +5 min, {n} only: %.2f (%.2f-%.2f)" % C.odds_per_5min(z.assign(cancel=v), False))


def fig_hours(a):
    q = a[(a.wd < 5) & (a.minute >= 420) & (a.minute < 1140)].copy()
    q["slot"] = q.minute // 30 * 30
    t = share(q, "slot")
    w = q.groupby("slot").wait.median()
    lab = [f"{int(s) // 60}:00" if s % 60 == 0 else "" for s in t.index]
    f, (x, y) = plt.subplots(2, 1, figsize=(9.5, 6), sharex=True, height_ratios=[1.35, 1])
    columns(x, t, lab, value=False, width=.75)
    x.patches[-1].set_color(ORANGE)
    x.annotate(f"{t.pct.iloc[-1]:.0f} % in the last half hour\nbefore closing (19:00)", (len(t) - 1, t.pct.iloc[-1]), xytext=(-24, -12),
               textcoords="offset points", ha="right", fontsize=9)
    x.set(title="Cancelled share of accepted riders, %")
    y.bar(np.arange(len(w)), w, .75, color=MUTED)
    y.set_xticks(np.arange(len(w)) - .5, lab)
    y.set(title="Median wait of completed riders, minutes", xlabel="Time of request (weekdays, half-hour slots)")
    save(f, "fig4_time_of_day", "The share rises with the wait during the day, then jumps at closing time")
    show("weekday slots", t.assign(median_wait=w).rename(lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"))


def fig_closing(a):
    q = a[(a.to_close > 0) & (a.to_close <= 120)].copy()
    q["b"] = -((q.to_close - 1) // 10 * 10 + 10)
    f, x = plt.subplots(figsize=(8.6, 4.2))
    for n, g, col in (("Weekdays (closing 19:00)", q[q.wd < 5], BLUE), ("Saturdays (closing 17:00)", q[q.wd == 5], ORANGE)):
        t = share(g, "b")
        x.errorbar(t.index + 5, t.pct, t.ci, color=col, lw=2, marker="o", ms=8, mec="white", mew=1.5, elinewidth=1, label=n)
        show(n + ", minutes to closing", t)
    x.set_xticks(range(-120, 1, 20), [str(-v) for v in range(-120, 1, 20)])
    x.legend(loc="upper left")
    x.set(xlabel="Minutes from the request to closing time", ylabel="% of riders who cancel", ylim=(0, None))
    save(f, "fig5_before_closing", "In the last half hour before closing, up to half of the rides are cancelled")
    L = a[a.late]
    print(f"\nlast 30 min: {100 * a.late.mean():.1f} % of accepted riders, {100 * a[a.c == 1].late.mean():.1f} % of cancellations, "
          f"cancelled {100 * L.c.mean():.1f} %, others {100 * a[~a.late].c.mean():.1f} %, all {100 * a.c.mean():.1f} %; "
          f"median min to cancel {L.k[L.c == 1].median()} against {a.k[(a.c == 1) & ~a.late].median()}; "
          f"mean daily share with {100 * a.groupby('date').c.mean().mean():.2f} without {100 * a[~a.late].groupby('date').c.mean().mean():.2f}")


def fig_calendar(a):
    f, (x, y) = plt.subplots(1, 2, figsize=(10.5, 4), width_ratios=[1.75, 1], sharey=True)
    m, w = share(a, a.REQUEST_TIME.dt.month), share(a, "wd")
    columns(x, m, ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov"])
    columns(y, w, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"])
    x.set(title="By month (2024)", ylabel="% of riders who cancel")
    y.set(title="By day of the week")
    save(f, "fig6_month_weekday", "Cancellations were more common from January to May; weekdays differ little")
    g = a.REQUEST_TIME.dt.month
    show("month", m.assign(median_wait=a.groupby(g).wait.median()))
    show("weekday", w.assign(median_wait=a.groupby("wd").wait.median()))


def fig_days(a):
    d = a.groupby("date").agg(n=("c", "size"), p=("c", "mean"), w=("wait", "mean"))
    d["p"] *= 100
    b = np.arange(0, 19)
    p0 = a.c.mean()
    sim = np.random.default_rng(1).binomial(np.tile(d.n.values, 400), p0) / np.tile(d.n.values, 400) * 100
    f, (x, y) = plt.subplots(1, 2, figsize=(10, 4.1))
    x.set_xticks(range(0, 19, 3)); x.hist(d.p, b, color=BLUE, rwidth=.9, label="Real days")
    x.step(np.r_[b[:-1], b[-1]], np.r_[np.histogram(sim, b)[0] / 400, 0], where="post", color=ORANGE, lw=2,
           label=f"Simulated: every rider\ncancels with a {100 * p0:.1f} % chance")
    x.legend(loc="upper right", fontsize=9)
    x.set(title="Spread between days", xlabel="Cancelled share of the day, %", ylabel="Days")
    y.scatter(d.w, d.p, s=26, color=BLUE, alpha=.55, lw=0)
    r = d.w.corr(d.p)
    y.grid(True, axis="both")
    y.annotate(f"correlation {r:.2f}", (.97, .95), xycoords="axes fraction", ha="right", va="top")
    y.set(title="Against the day's waits (one dot per day)", xlabel="Mean wait of the day, minutes", ylabel="Cancelled share of the day, %", ylim=(0, None))
    save(f, "fig7_day_to_day", "Days differ more than chance alone would give, and only partly because of waits")
    print(f"\ndays {len(d)}, SD {d.p.std():.2f}, chance SD {np.std(sim):.2f}, correlation {r:.2f}, 10-90 % {d.p.quantile([.1, .9]).round(1).tolist()}")


def fig_riders(a):
    q = a.sort_values(["RIDER_ID", "REQUEST_TIME"]).copy()
    q["i"] = q.groupby("RIDER_ID").cumcount()
    q["nr"] = q.groupby("RIDER_ID").c.transform("size")
    e = q[q.nr >= 20]
    past = e[e.i < 10].groupby("RIDER_ID").c.sum()
    l = e[e.i >= 10].copy()
    l["past"] = pd.cut(l.RIDER_ID.map(past), [-1, 0, 1, 2, 10], labels=["0", "1", "2", "3 or more"])
    t = share(l, "past", "RIDER_ID")
    t["riders"] = l.groupby("past", observed=True).RIDER_ID.nunique()
    q["use"] = pd.cut(q.nr, [0, 1, 5, 20, 50, 100, 1e5], labels=["1", "2–5", "6–20", "21–50", "51–100", "over 100"])
    u = share(q, "use", "RIDER_ID")
    f, (x, y) = plt.subplots(1, 2, figsize=(10, 4.1))
    columns(x, t)
    x.set(title="Riders with 20 or more accepted requests", xlabel="Cancellations in their first 10 accepted requests", ylabel="% cancelled of all later requests")
    columns(y, u)
    y.set(title="All riders", xlabel="Accepted requests of the rider in the data", ylabel="% cancelled")
    save(f, "fig8_riders", "Some riders cancel much more often than others, and occasional users cancel most")
    show("by past cancellations (riders = number of people)", t)
    show("by use", u)
    s = q.groupby("RIDER_ID").c.agg(["size", "sum"])
    top = lambda v, p: 100 * v.sort_values(ascending=False).head(int(len(v) * p)).sum() / v.sum()  # noqa: E731
    print(f"people {len(s)}, ever cancelled {100 * (s['sum'] > 0).mean():.0f} %; top 10 % of cancellers hold {top(s['sum'], .1):.0f} % "
          f"of cancellations, top 10 % of users {top(s['size'], .1):.0f} % of rides")


def fig_trips(a):
    g = [("Passengers: 1", a.NUM_PASSENGERS == 1), ("2", a.NUM_PASSENGERS == 2), ("3 or more", a.NUM_PASSENGERS >= 3),
         ("Wheelchair: no", ~a.IS_WAV_RIDER), ("yes", a.IS_WAV_RIDER),
         ("Trip length: under 1 mile", a.miles < 1), ("1–2 miles", a.miles.between(1, 2, inclusive="left")),
         ("2–3 miles", a.miles.between(2, 3, inclusive="left")), ("3 miles or more", a.miles >= 3)]
    t = pd.concat([share(a[m], lambda _: n).assign(median_wait=a.wait[m].median()) for n, m in g])
    pos = np.array([0, 1, 2, 3.6, 4.6, 6.2, 7.2, 8.2, 9.2])
    f, x = plt.subplots(figsize=(8, 4.4))
    x.grid(True, axis="x"); x.grid(False, axis="y")
    x.errorbar(t.pct, pos, xerr=t.ci, fmt="o", color=BLUE, ms=8, elinewidth=1.5)
    for p, v, c in zip(pos, t.pct, t.ci):
        x.annotate(f"{v:.1f}", (v + c, p), xytext=(6, -3.5), textcoords="offset points", fontsize=9)
    x.set_yticks(pos, t.index); x.invert_yaxis()
    x.set(xlabel="% of riders who cancel (bars: 95 % interval)", xlim=(0, None))
    save(f, "fig9_trip_and_party", "Riders on short trips cancel more; wheelchair riders cancel less although they wait longer")
    show("trip and party", t)


def repeat_gap(r):
    q = r[r.RIDER_ID.notna()].sort_values(["RIDER_ID", "REQUEST_TIME"])
    gap = (q.groupby("RIDER_ID").REQUEST_TIME.shift(-1) - q.REQUEST_TIME).dt.total_seconds() / 60
    show("minutes to the same rider's next request, by outcome of this one",
         pd.DataFrame({o: pd.cut(gap[g.index], [.5, 10, 20, 29, 40, 50, 60]).value_counts().sort_index() for o, g in q.groupby("TRIP_OUTCOME")}))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 220)
    r, a = load()
    m = a[~a.late]
    print(f"\naccepted riders {len(a)}, cancelled {int(a.c.sum())}, days {a.date.nunique()}, cancel time missing {int(a.k[a.c == 1].isna().sum())}")
    fig_timing(m); fig_rate(m); fig_wait(m); fig_hours(a); fig_closing(a); fig_calendar(m); fig_days(m); fig_riders(m); fig_trips(m)
    repeat_gap(r)


if __name__ == "__main__":
    main()
