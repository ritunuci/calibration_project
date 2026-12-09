"""Write a calibration parameter set into the FleetPy inputs. Shared by the calibration and validation scripts, so that
both run the model with the same structure (Phase 5, docs/plan.md; Phase 6 adds D15 to FIXED_SETTINGS and keeps the D7
switch off, so a Phase 5 parameter set re-run on this branch gives its Phase 5 result: one dispatch delay all day).

Parameters are passed by name (the names of param_names in the calibration script). FIXED_SETTINGS is the Phase 3
model structure (docs/analysis/phase3/findings.md) and is written before every run.
"""
import pandas as pd

# Peak windows of the dispatch delay = the AM and PM KPI windows (calibration_kpis.AM / PM), seconds of the day
PEAK_WINDOWS = "28800-36000 54000-64800"   # space-separated: FleetPy reads "a;b" as per-operator values

# Model structure: Phase 3 (docs/analysis/phase3/findings.md) plus Phase 6 (docs/plan.md D15; D7 switch kept off)
FIXED_SETTINGS = {
    "rider_decline_model": "base_slope",                    # decline = base + slope x offered wait (TravelerModels.py)
    "insertion_with_heterogenous_PUDO_duration": "TRUE",    # plan each stop with the rider's own stop time
    "op_fifo_pickups": 1,                                   # queued riders are picked up in assignment order
    "op_max_trip_time_with_predicted_boarding": 0,          # D7 (revised 2026-11-22): off, the max ride time uses
                                                            # the constant op_const_boarding_time as before
    "op_dispatch_delay_peak_windows": PEAK_WINDOWS,         # Phase 6 (D15): where op_dispatch_delay applies
}

# Model variant (full vs deterministic model study, branch deterministic-model): the rows that switch the four
# stochastic components. Written before every run for the chosen model, the full model's rows included, because the
# scripts edit the constant config in place and a run must never inherit the other model's settings.
# The full model's values are those of the constant config of the Phase 6 calibration.
MODEL_SETTINGS = {
    "full": {
        "stochastic_tt": "TRUE",                                        # stochastic travel times
        "column_PUDO_duration_boarding": "actual_pudo_boarding_duration",   # each rider's own stop time
        "column_PUDO_duration_alighting": "pudo_alighting_duration",
        "max_rel_error_black_box_PUDO_duration": 65.60244936,           # operator's stop-time prediction error [%]
        "no_show_feature": "TRUE",                                      # real no-shows do not show up
        "cancellation_model": "diffusion",                              # post-match cancellation
    },
    "deterministic": {
        "stochastic_tt": "FALSE",
        "column_PUDO_duration_boarding": "",            # empty: boarding stop = op_const_boarding_time
        "column_PUDO_duration_alighting": "",           # empty: alighting stop = 30 s (TravelerModels.py)
        "max_rel_error_black_box_PUDO_duration": 0,     # the operator predicts the stop times exactly
        "no_show_feature": "FALSE",                     # no-shows ride (they stay in the demand)
        "cancellation_model": "deterministic",          # coin with deterministic_user_cancel_prob
        "deterministic_user_cancel_prob": 0.07997,      # from the data, never calibrated (user, 2026-12-08)
    },
}
MODELS = tuple(MODEL_SETTINGS)

# constant-config row <- calibration parameter
CONFIG_ROWS = {
    "op_max_wait_time": "op_max_wait_time",
    "op_max_detour_time_factor": "op_detour_time_factor",
    "op_const_boarding_time": "const_PUDO_duration",
    "waiting_time_upper_bound": "op_max_wait_time",          # cancellation model: upper wait bound = the operator's cap
    "waiting_time_lower_bound": "diffusion_wait_time_bound_lower",
    "max_decision_time": "max_cancel_decision_time",
    "random_term_variance": "random_term_variance",
    "decision_threshold_upper": "decision_threshold",
    "no_show_wait_time": "no_show_wait_time",
    "rider_decline_base": "rider_decline_base",
    "rider_decline_slope_per_min": "rider_decline_slope_per_min",
    "rider_decline_max": "rider_decline_max",
    "op_dispatch_delay": "op_dispatch_delay",                  # Phase 6: the peak-window delay
    "op_dispatch_delay_offpeak": "op_dispatch_delay_offpeak",  # Phase 6 (D15)
    "decision_time_constant": "decision_time_constant",        # Phase 6 (D18), seconds
}


def write_parameters(params, const_config_path, edge_path, model="full"):
    """params: dict name -> value (all calibration parameters, free and fixed). Edits the constant config and the edge
    file in place. A parameter set from Phase 5 or earlier runs as before: without op_dispatch_delay_offpeak it gets
    the peak delay off-peak too (one delay all day), and without decision_time_constant the row stays empty, so the
    cancellation model uses decision_feedback_rate (TravelerModels.decision_model).
    model: "full" or "deterministic" (MODEL_SETTINGS). In the deterministic model FleetPy ignores the travel-time CVs
    and the diffusion parameters, so they may be any values."""
    if model not in MODEL_SETTINGS:
        raise ValueError(f"model {model!r}; use one of {', '.join(MODELS)}")
    v = {k: float(x) for k, x in params.items()}
    v.setdefault("op_dispatch_delay_offpeak", v["op_dispatch_delay"])
    v.setdefault("decision_time_constant", float("nan"))
    cfg = pd.read_csv(const_config_path, index_col=0)
    for row, name in CONFIG_ROWS.items():
        cfg.loc[row, "Parameter_Value"] = v[name]
    cfg.loc["decision_threshold_lower", "Parameter_Value"] = -v["decision_threshold"]
    for key, val in {**FIXED_SETTINGS, **MODEL_SETTINGS[model]}.items():
        cfg.loc[key, "Parameter_Value"] = val

    # travel-time CV per highway group (groups other than 1 and 2 use the group-3 values)
    edges = pd.read_csv(edge_path)
    group = edges["highway_group"].map({"group_1": 1, "group_2": 2}).fillna(3).astype(int)
    edges["peak_cv"] = group.map({g: v[f"CV_group_{g}_peak"] for g in (1, 2, 3)})
    edges["offpeak_cv"] = group.map({g: v[f"CV_group_{g}_offpeak"] for g in (1, 2, 3)})

    edges.to_csv(edge_path, index=False)
    cfg.to_csv(const_config_path)
