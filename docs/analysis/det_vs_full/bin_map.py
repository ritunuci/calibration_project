"""Figure of the bin test's bins (bin_test.md): the 3x3 origin and destination zones on a map, and the completed real
trips of the 15 validation dates per origin-destination cell, peak and off-peak (the model's windows).

Needs the raw 3x3 request file ("New folder/2024_rq_file_with_3_by_3_ODT_bins.csv", not in the repo) and contextily for the
basemap (not in the FleetPy environment; any Python with pandas, matplotlib and contextily, e.g. Anaconda base).
Usage (from the repo root): python docs/analysis/det_vs_full/bin_map.py
Writes docs/figures/det_vs_full/bins_3x3.png.
"""
import glob
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "New folder/2024_rq_file_with_3_by_3_ODT_bins.csv"
OUT = ROOT / "docs/figures/det_vs_full/bins_3x3.png"
AREA_O = {0: "M", 1: "W", 2: "E"}   # the same three areas under different numbers: middle, west, east
AREA_D = {0: "M", 1: "E", 2: "W"}
ZC = ["#257de0", "#f47230", "#00b894"]
INK, INK2 = "#191919", "#666666"

r = pd.read_csv(SRC, usecols=["REQUEST_TIME", "TRIP_OUTCOME", "pu_node_lon", "pu_node_lat", "do_node_lon", "do_node_lat",
                              "origin_bin", "destination_bin"])
r["REQUEST_TIME"] = pd.to_datetime(r.REQUEST_TIME)
r["date"] = r.REQUEST_TIME.dt.strftime("%Y-%m-%d")
h = r.REQUEST_TIME.dt.hour + r.REQUEST_TIME.dt.minute / 60
r["p"] = np.where(((h >= 8) & (h < 10)) | ((h >= 15) & (h < 18)), "peak", "offpeak")
r["o"], r["d"] = r.origin_bin.astype(int), r.destination_bin.astype(int)
dem = ROOT / "data/demand/example_demand/matched"
cal = {Path(f).stem for f in glob.glob(str(dem / "example_network_cali_set/*/*.csv"))}
val = {Path(f).stem for f in glob.glob(str(dem / "example_network/*/*.csv"))}
done = r[r.TRIP_OUTCOME == "Completed"]
pts, rv = done[done.date.isin(cal | val)], done[done.date.isin(val)]
tot = len(rv)

fig = plt.figure(figsize=(16, 13.5))
gs = fig.add_gridspec(2, 2, height_ratios=[1.15, 0.8], hspace=0.15, wspace=0.12)
for k, (lo, la, z, area, title) in enumerate([("pu_node_lon", "pu_node_lat", "o", AREA_O, "Origin zones"),
                                              ("do_node_lon", "do_node_lat", "d", AREA_D, "Destination zones")]):
    ax = fig.add_subplot(gs[0, k])
    for c in range(3):
        s = pts[pts[z] == c]
        ax.scatter(s[lo], s[la], s=5, alpha=.8, color=ZC[c], linewidths=0,
                   label=f"Zone {c} = {dict(M='middle', W='west', E='east')[area[c]]} ({100 * len(s) / len(pts):.0f} % of trips)")
    for c in range(3):
        s = pts[pts[z] == c]
        ax.text(s[lo].median(), s[la].median(), str(c), fontsize=20, fontweight="bold", color="white", ha="center",
                va="center", bbox=dict(boxstyle="circle,pad=0.25", fc=ZC[c], ec="white", lw=2))
    ax.set_title(title, fontsize=16, color=INK); ax.set_xticks([]); ax.set_yticks([])
    ax.legend(fontsize=12, markerscale=4, loc="upper right")
    try:
        import contextily as cx
        cx.add_basemap(ax, crs="EPSG:4326", source=cx.providers.Esri.WorldGrayCanvas, alpha=.9)
    except Exception as e:  # no contextily or no tiles: the figure is still usable without the basemap
        print("no basemap:", e)
for k, p in enumerate(["peak", "offpeak"]):
    ax = fig.add_subplot(gs[1, k])
    m = rv[rv.p == p].groupby(["o", "d"]).size().unstack(fill_value=0).reindex(index=range(3), columns=range(3), fill_value=0)
    for o in range(3):
        for d in range(3):
            v = m.loc[o, d]
            fc = "#1757ac" if v >= 400 else ("#84b9f3" if v >= 100 else "#e7e7e7")
            col = "white" if v >= 400 else INK
            ax.add_patch(plt.Rectangle((d, o), 1, 1, fc=fc, ec="white", lw=3))
            ax.text(d + .5, o + .4, f"{o}→{d}  ({AREA_O[o]}→{AREA_D[d]})", ha="center", va="center", fontsize=13,
                    fontweight="bold", color=col)
            ax.text(d + .5, o + .7, f"{v:,} trips\n{100 * v / tot:.0f} %", ha="center", va="center", fontsize=11, color=col)
    ax.set_xlim(0, 3); ax.set_ylim(3, 0); ax.set_aspect("equal")
    ax.set_xticks(np.arange(3) + .5, ["0", "1", "2"]); ax.set_yticks(np.arange(3) + .5, ["0", "1", "2"])
    ax.tick_params(length=0, labelsize=13, colors=INK2)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("Destination zone", fontsize=13, color=INK2); ax.set_ylabel("Origin zone", fontsize=13, color=INK2)
    ax.set_title("Peak (8:00–9:59, 15:00–17:59)" if p == "peak" else "Off-peak (all other hours)", fontsize=15, color=INK)
fig.text(.5, .02, f"Grids: completed real trips on the {len(val)} validation dates (share of all {tot:,}). Dark: ≥ 400 trips; "
         f"light: 100–399; grey: < 100. Maps: all {len(cal | val)} calibration and validation dates.",
         ha="center", fontsize=11, color=INK2)
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=110, bbox_inches="tight")
print(OUT)
