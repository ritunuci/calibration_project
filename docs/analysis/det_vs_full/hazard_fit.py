"""Fit the hazard cancellation model to the real cancel times (values in calibration_params.MODEL_SETTINGS["full_hazard"]).

Survival model from the request to the cancellation; riders who are picked up or do not show up are censored then.
  early part     a share p0 of the riders cancels after an exponential delay with mean m
  waiting part   everyone else cancels at the rate exp(a + b (w - 15)) per minute, w = stand-in wait in minutes
                 (cancel_vs_wait.py: the median wait of riders who requested at about the same time)
Request and outcome times are both cut to the minute in the data, so a true time T (minutes) is seen as k with the
triangular weight max(0, 1 - |T - k|); the likelihood includes this.

Prints the fit with a constant rate (b = 0) and with b free, for the 48 calibration dates (used in the model) and for
all other dates except the 15 validation dates, which are never used here.

The slope used in the model (4 % per minute) does not come from b. The stand-in wait is an inexact copy of the rider's
own expected wait, which pulls b towards 0. See recalibration_plan.md section 4.

Needs the raw request file (not in the repo).  Usage (from the repo root):
  python docs/analysis/det_vs_full/hazard_fit.py
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "docs/analysis/det_vs_full"), str(ROOT / "docs/analysis/phase4")]
import cancel_vs_wait as C  # noqa: E402
import kpis as K  # noqa: E402

DT = 1 / 12                             # 5 s grid, in minutes
T_GRID = np.arange(DT / 2, 62, DT)
K_MAX = 60                              # riders still waiting after 60 min are censored there
MODELS = {"constant rate": ["logit_p0", "log_m", "a"], "rate rises with the wait": ["logit_p0", "log_m", "a", "b"]}
START = {"logit_p0": -3.5, "log_m": 0.3, "a": np.log(0.003), "b": 0.0}


def load_riders():
    """Accepted riders with k = minutes from the request to the cancellation, pickup or no-show."""
    raw, d = K.load_raw(), C.real_riders()
    t_out = pd.to_datetime(raw.TIME_OUTCOME, format="%m/%d/%Y %H:%M", errors="coerce")
    d["k_out"] = (t_out - raw.REQUEST_TIME).dt.total_seconds() / 60
    d["k_pick"] = (raw.ACTUAL_PICKUP_TIME - raw.REQUEST_TIME).dt.total_seconds() / 60
    s = C.stand_in(d.dropna(subset=["date"]), 15)
    real = K.real_table()
    s["set"] = s.date.map(dict(zip(real.date.astype(str), real.set))).fillna("other")
    s["k"] = np.where(s.TRIP_OUTCOME == "Completed", s.k_pick, s.k_out)
    return s[s.k.between(0, 180)]


def counts(s):
    """Riders by whole minute of stand-in wait and by k: cancelled (nc) and censored (ns)."""
    k = np.minimum(s.k.values, K_MAX).astype(int)
    y = s.cancel.values.astype(int).copy()
    y[s.k.values > K_MAX] = 0
    w = np.round(s.proxy_s.values / 60)
    levels = np.unique(w)
    i = np.searchsorted(levels, w)
    nc, ns = np.zeros((len(levels), K_MAX + 1)), np.zeros((len(levels), K_MAX + 1))
    np.add.at(nc, (i[y == 1], k[y == 1]), 1)
    np.add.at(ns, (i[y == 0], k[y == 0]), 1)
    return levels, nc, ns


WEIGHT = np.maximum(0, 1 - np.abs(T_GRID[:, None] - np.arange(K_MAX + 1)[None, :]))


def neg_log_lik(theta, names, levels, nc, ns):
    z = {"b": 0.0, **dict(zip(names, theta))}
    p0, m = 1 / (1 + np.exp(-z["logit_p0"])), np.exp(z["log_m"])
    rate = np.exp(z["a"] + z["b"] * (levels[:, None] - 15)) * np.ones_like(T_GRID)[None, :]
    surv = np.exp(-(np.cumsum(rate, 1) * DT - rate * DT / 2))
    density = p0 * np.exp(-T_GRID / m) / m + (1 - p0) * rate * surv
    survival = p0 * np.exp(-T_GRID / m) + (1 - p0) * surv
    p_cancel = density @ WEIGHT * DT
    p_at_risk = survival @ WEIGHT / WEIGHT.sum(0)
    return -np.sum(nc * np.log(p_cancel + 1e-300)) - np.sum(ns * np.log(p_at_risk))


def std_errors(fun, x, h=1e-3):
    n, e = len(x), np.eye(len(x)) * h
    hess = np.array([[(fun(x + e[i] + e[j]) - fun(x + e[i] - e[j]) - fun(x - e[i] + e[j]) + fun(x - e[i] - e[j]))
                      / (4 * h * h) for j in range(n)] for i in range(n)])
    return np.sqrt(np.diag(np.linalg.inv(hess)))


def main():
    riders = load_riders()
    for name, s in [("48 calibration dates", riders[riders.set == "cali"]),
                    ("other dates (without the validation dates)", riders[riders.set == "other"])]:
        print(f"\n{name}: {s.date.nunique()} dates, {len(s)} accepted riders, {int(s.cancel.sum())} cancelled")
        data = counts(s)
        for model, names in MODELS.items():
            def fun(th):
                return neg_log_lik(th, names, *data)
            r = minimize(fun, [START[n] for n in names], method="Nelder-Mead",
                         options=dict(maxiter=4000, xatol=1e-5, fatol=1e-4))
            z, se = dict(zip(names, r.x)), dict(zip(names, std_errors(fun, r.x)))
            p0 = 1 / (1 + np.exp(-z["logit_p0"]))
            rate = 100 * np.exp(z["a"])
            line = (f"  {model:25s} early share {100 * p0:.2f} +- {100 * p0 * (1 - p0) * se['logit_p0']:.2f} %, "
                    f"mean delay {60 * np.exp(z['log_m']):.1f} s, rate {rate:.3f} +- {rate * se['a']:.3f} %/min")
            if "b" in z:
                line += f" at 15 min, slope {z['b']:.3f} +- {se['b']:.3f} per min"
            print(line + f", AIC {2 * r.fun + 2 * len(names):.1f}")


if __name__ == "__main__":
    main()
