import argparse
import ast
from colorama import Fore, Style
import time
import csv
import os
import subprocess
import glob
import logging
from pathlib import Path
import json

import numpy as np
import pandas as pd
from collections import defaultdict
import torch
import matplotlib.pyplot as plt

from ax.service.ax_client import AxClient, ObjectiveProperties
from ax.service.utils.report_utils import exp_to_df
from ax.generation_strategy.generation_strategy import GenerationStrategy, GenerationStep
from ax.adapter.registry import Generators

from fleet_availability import write_active_fleet_file
from calibration_kpis import EXTRA_KPI_COLS, KPI_SCALES, sim_extra_kpis, sim_wait_kpis, sim_cancelled_pct, odt_bin_key   # Phase 4 (WI-3) objective; D19 waits
from calibration_params import write_parameters, MODELS, MODEL_SETTINGS   # Phase 5: parameter set -> FleetPy inputs
from fleetpy_seeds import write_scenario_seeds   # seeds per date (--seed-block)
# from ax.storage.json_store.save import save_experiment

# ----------------------------------------------------------------------------------------------------------------------
# Paths and setup
# ----------------------------------------------------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
# Phase 6 (docs/plan.md): new model structure and parameter set -> new study folder (Phase 5 study:
# calibration_sc_3_journal_Nov_16th_no_tt_obj_claude). Launched on the HPC 2026-11-22.
calibration_study_folder_name = "calibration_sc_3_phase6-recalibration_Nov_22nd_no_tt_obj_claude"
# calibration_study_folder_name = "testing_TBD"

# Model variant (calibration_params.MODEL_SETTINGS): full (default, the Phase 6 model), deterministic or full_hazard.
# Without --study, a study of another model than full gets "_<model>" appended to the folder name above. --study sets the
# folder name as given (the HPC job scripts pass it, so the job and the script always use the same folder). Pass the same
# --model and --seed-block when resuming: the script stops if the study folder was started with other ones.
_ap = argparse.ArgumentParser(description="Calibrate FleetPy (scenario 3) with Ax.")
_ap.add_argument("--model", choices=MODELS, default="full", help="model variant, see calibration_params.MODEL_SETTINGS")
_ap.add_argument("--study", default=None, help="study folder name in calibration_outputs/ (default: set in the script)")
_ap.add_argument("--seed-block", type=int, default=0,
                 help="0 = seeds 42-46 on every date (default), 1 or more = each date its own seeds (fleetpy_seeds.py)")
_args = _ap.parse_args()
MODEL = _args.model
SEED_BLOCK = _args.seed_block
if _args.study:
    calibration_study_folder_name = _args.study
elif MODEL != "full":
    calibration_study_folder_name += f"_{MODEL}"

fleetpy_input_file_path = PROJECT_ROOT / "studies/example_study/scenarios/example_depot.csv"
fleetpy_const_config_input_file_path = PROJECT_ROOT / "studies/example_study/scenarios/constant_config_depot_cali_sc_1.csv"
fleetpy_scenario_file_path = PROJECT_ROOT / "studies/example_study/scenarios/example_depot_cali_sc_1.csv"   # random seeds
fleetpy_demand_folder_path_main = PROJECT_ROOT / "data/demand/example_demand/matched/example_network"
fleetpy_edge_input_file_path = PROJECT_ROOT / "data/networks/example_network/base/edges.csv"
# fleetpy_output_folder_path = PROJECT_ROOT / "studies/example_study/results/example_depot_time_pool_irsonly_sc_1"
fleetpy_replication_output_path = PROJECT_ROOT / "studies/example_study/results/"
raw_requests_folder_path = PROJECT_ROOT / "raw_rq_files_3_3_ODT_bins"           # Change this

cali_output_folder_path = PROJECT_ROOT / "calibration_outputs" / calibration_study_folder_name
# A study that already has trials keeps its model and seed block; checked before anything is written into the folder.
# Studies from before model.json (Phase 6 and earlier) used the full model; without a seed_block entry, seeds 42-46.
_model_path = cali_output_folder_path / "model.json"
if _model_path.exists():
    _study_info = json.loads(_model_path.read_text())
elif (cali_output_folder_path / "convergence_log.csv").exists():
    _study_info = {"model": "full"}
else:
    _study_info = {"model": MODEL, "seed_block": SEED_BLOCK}
if (_study_info["model"], _study_info.get("seed_block", 0)) != (MODEL, SEED_BLOCK):
    _started = f"--model {_study_info['model']} --seed-block {_study_info.get('seed_block', 0)}"
    raise SystemExit(f"Study {calibration_study_folder_name} was started with {_started}, "
                     f"not --model {MODEL} --seed-block {SEED_BLOCK}; pass {_started} or use another --study")
os.makedirs(cali_output_folder_path, exist_ok=True)

ODT_bins_std_folder_path = cali_output_folder_path / "files_for_ODT_bins_std_cal"
os.makedirs(ODT_bins_std_folder_path, exist_ok=True)

# ax_checkpoint_path = cali_output_folder_path / "ax_experiment_checkpoint.json"
ax_client_checkpoint_path = cali_output_folder_path / "ax_client_checkpoint.json"
optimization_intermediate_path = cali_output_folder_path / "optimization_result_intermediate.csv"
result_intermediate_path = cali_output_folder_path / "result_intermediate.csv"

veh_folder = PROJECT_ROOT / "data/fleetctrl"
active_fleetsize_path = PROJECT_ROOT / "data/fleetctrl/elastic_fleet_size/example_active_fleetsize.csv"
real_data_dir = PROJECT_ROOT / "output_for_calibration/real_data"

days = ["tuesday", "wednesday", "thursday"]
# days = ["tuesday"]
city_id = 77            # 77 for Cupertino
num_replications = 10   # Variable not used

# # Get unique bin lists
# rq_df = pd.read_csv("D:/Ritun/Cupertino_travel_time_calibration_files/2024_rq_file_with_3_by_3_ODT_bins.csv")
# unique_bins = rq_df["odt_bin"].unique()
# unique_bins_1 = list(unique_bins)
# # Sort the list using the evaluated tuple as the key
# unique_bins_1.sort(key=ast.literal_eval)

# unique_bins_2 = []
# for bin in unique_bins_1:
#     unique_bins_2.append(bin + '_mean')
#     unique_bins_2.append(bin + '_std')

KPI_COLS = [
    # "percentage_offer_created",
    "percentage_rejected",
    "percentage_of_offer_declined_by_rider",
    "rides_per_veh_rev_hr",
    "wait_time_morning_peak",
    "wait_time_evening_peak",
    # "wait_time_peak",
    "wait_time_off_peak",
    "cancellation_rate_percent",
]                               # Here put the KPI column names same as in the real data files
# KPI_COLS = KPI_COLS + unique_bins_2
KPI_COLS = KPI_COLS + EXTRA_KPI_COLS    # Phase 4: wait_p90_peak, peak_rejected_pct, pooled_pct (calibration_kpis.py)

# Phase 4 (WI-3): how each KPI is scaled in the energy score.
#   "fixed"       divide sim - real by a fixed tolerance per KPI (calibration_kpis.KPI_SCALES)
#   "weekday_sd"  the earlier z-score by the real across-date mean and SD per weekday
OBJECTIVE_SCALING = "fixed"

# ----------------------------------------------------------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------------------------------------------------------
log_file_path = cali_output_folder_path / "run_log.txt"
log_file_path.parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file_path, mode="a"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

# ===== ADDED FOR HPC3 $TMPDIR: BEGIN =====
# The revised .sub script sets FLEETPY_CALIBRATION_PERSIST_DIR to your /pub calibration folder.
_persistent_calibration_dir_str = os.environ.get("FLEETPY_CALIBRATION_PERSIST_DIR")  # ADDED: read the optional backup destination from SLURM.
persistent_calibration_dir = (  # ADDED: convert the supplied destination into a pathlib Path.
    Path(_persistent_calibration_dir_str)  # ADDED: use the /pub folder when the variable is set.
    if _persistent_calibration_dir_str else None  # ADDED: disable backup when running normally without this variable.
)


def sync_completed_trial_to_persistent_storage():  # ADDED: back up completed optimization progress to /pub.
    """Back up Ax checkpoint/log files; skip the temporary per-request CSV folder."""  # ADDED: describe what this function copies.
    if persistent_calibration_dir is None:  # ADDED: check whether a backup destination was configured.
        return  # ADDED: do nothing when executing outside the revised HPC3 job.
    persistent_calibration_dir.mkdir(parents=True, exist_ok=True)  # ADDED: create the /pub output folder if needed.
    subprocess.run(  # ADDED: execute a copy command and wait for it to finish.
        [  # ADDED: provide rsync options as separate command arguments.
            "rsync",  # ADDED: use rsync to copy updated calibration files.
            "-a",  # ADDED: retain file attributes and recursively copy subdirectories.
            "--exclude=files_for_ODT_bins_std_cal/",  # ADDED: skip bulky temporary ODT CSVs during each-trial backups.
            f"{cali_output_folder_path}/",  # ADDED: source is the live calibration folder inside $TMPDIR.
            f"{persistent_calibration_dir}/",  # ADDED: destination is the permanent calibration folder on /pub.
        ],
        check=True,  # ADDED: raise an error if rsync fails instead of claiming the checkpoint is safe.
    )
    logger.info("Synced completed calibration trial to %s", persistent_calibration_dir)  # ADDED: confirm a successful backup in the log.
# ===== ADDED FOR HPC3 $TMPDIR: END =====

# ----------------------------------------------------------------------------------------------------------------------
# Optimization settings
# ----------------------------------------------------------------------------------------------------------------------
N_TRAIN_SOBOL = 25           # Number of Sobol sample trials (Phase 6: 25; Phase 5: 30)
N_BATCH = 40                 # number of BO trials after the Sobol warm start (Phase 6: 40; Phase 5: 50)
TOTAL_TRIALS = N_TRAIN_SOBOL + N_BATCH
BATCH_SIZE = 1               # keep sequential generation/evaluation

# FleetPy failures (docs/plan.md, to-do item 6). A date on which FleetPy fails is rerun with the same inputs up to
# FLEETPY_RETRIES times; if it still fails, the whole trial is marked failed in Ax (not scored) and logged in
# failed_trials.csv. Failed trials do not use up the trial budget: Ax proposes a replacement. The study stops once
# more than MAX_FAILED_TRIALS trials have failed, since that points to a systematic problem.
# (Phase 6 instead reran a failed date with the fleet at 0.5 of the active fleet and scored the trial as usual.)
FLEETPY_RETRIES = 1
MAX_FAILED_TRIALS = 5

# ----------------------------------------------------------------------------------------------------------------------
# Convergence monitoring settings
# ----------------------------------------------------------------------------------------------------------------------
# Because the Ax objective is total_negative_ES and minimize=False, larger values are better.
# Equivalently, the original Energy Score is improving when total_negative_ES increases.

CONVERGENCE_TOL = 3e-2       # minimum meaningful improvement in total_negative_ES # 1e-2
CONVERGENCE_PATIENCE = 10    # number of BO trials allowed without meaningful improvement # 5
ENABLE_EARLY_STOPPING = False # set False if you only want to monitor convergence without stopping

# RANDOM_SEEDS_FOR_FLEETPY = [42]   # Just 1 replication
RANDOM_SEEDS_FOR_FLEETPY = []
for i in range(42, 47):
    RANDOM_SEEDS_FOR_FLEETPY.append(i)

RANDOM_SEED = 42
np.random.seed(RANDOM_SEED)
torch.manual_seed(RANDOM_SEED)

# Phase 6 (docs/plan.md D5, D7-D9, D13, D15, D18; 2026-11-21, revised 2026-11-22): 9 free parameters (Phase 5: 18). Fixed
# parameters are in FIXED_PARAMS below; both are written by calibration_params.write_parameters before every evaluation.
param_names = [
    "op_max_wait_time",
    "op_detour_time_factor",
    "diffusion_wait_time_bound_lower",
    "decision_time_constant",       # D18: how fast the cancellation decision builds up (seconds)
    "decision_threshold",
    "random_term_variance",
    "rider_decline_base",
    "op_dispatch_delay",            # peak-window delay (AM 8-10 h, PM 15-18 h; calibration_params.PEAK_WINDOWS)
    "op_dispatch_delay_offpeak",    # delay outside the peak windows (D15)
]

param_bounds = {
    "op_max_wait_time": (1700.0, 2700.0),                 # D13 (Phase 5 best: 2031-2217)
    "op_detour_time_factor": (15.0, 70.0),                # D13, lower bound 15 (2026-11-22): with the ride-time
                                                          # constant fixed at 30 s it is the only allowance knob
    "diffusion_wait_time_bound_lower": (1000.0, 1900.0),  # D13 (Phase 5 best: 1486-1713)
    "decision_time_constant": (30.0, 600.0),              # D18 (2026-11-22): Phase 5 model fixed at about 5 s;
                                                          # real cancellations: median 180 s
    "decision_threshold": (10.0, 100.0),                  # D18: on the state's +/-100 scale; above 100 the slowed
                                                          # state reaches it only through noise
    "random_term_variance": (0.5, 5.0),                   # D13: kept calibrated
    "rider_decline_base": (0.05, 0.20),                   # D8: with the slope fixed at 0.0075 per min (refit: 0.09-0.11)
    "op_dispatch_delay": (60.0, 200.0),                   # D15: peak delay, kept narrow (D14 not yet addressed)
    "op_dispatch_delay_offpeak": (0.0, 120.0),            # D15: off-peak delay
}

# Fixed in Phase 6 (not calibrated). Reasons in docs/plan.md.
FIXED_PARAMS = {
    "max_cancel_decision_time": 1800.0,      # D9 / D18 (2026-11-22): a cut-off only; real cancellations 97 % within
                                             #     1800 s of the request
    "no_show_wait_time": 200.0,              # D13: not identified by the objective; trial 54's value
    "rider_decline_slope_per_min": 0.0075,   # D8: refit on the sim's offered waits (phase5/findings.md §8)
    "rider_decline_max": 1.0,                # D8: never acts with a base <= 0.20 and this slope
    "const_PUDO_duration": 30.0,             # D7 (revised 2026-11-22): only sets the max ride time,
                                             #     (direct + 30 s) x (1 + detour factor / 100); Phase 5: at the 30 s
                                             #     lower bound in 9 of the 10 best trials, trial 54 included
    "CV_group_1_peak": 0.05,                 # D5: the six CVs fixed at trial 54's values; the stochastic travel
    "CV_group_1_offpeak": 0.05,              #     times themselves are unchanged
    "CV_group_2_peak": 0.05,
    "CV_group_2_offpeak": 0.10,
    "CV_group_3_peak": 0.30,
    "CV_group_3_offpeak": 0.20,
}

# The cancellation model's lower wait bound must stay below its upper bound (= op_max_wait_time, see
# update_csv_with_train_x); above it the offer-quality curve degenerates into a step.
PARAMETER_CONSTRAINTS = ["diffusion_wait_time_bound_lower <= op_max_wait_time"]

# Deterministic model (--model deterministic; full vs deterministic model study, agreed with the user 2026-12-08):
# 6 free parameters. The full model's operator, decline and dispatch parameters keep their Phase 6 bounds;
# const_PUDO_duration is free because it is every pickup's stop time here (in the full model it only sets the max ride
# time). The decline slope and max stay fixed as in the full model (plan.md D8). The cancel probability
# deterministic_user_cancel_prob stays fixed at its data value (calibration_params.MODEL_SETTINGS), so the cancellation
# KPI has no lever. The diffusion parameters are unused by this model; they keep trial 65's values only because
# calibration_params.write_parameters writes their rows.
if MODEL == "deterministic":
    param_names = [
        "op_max_wait_time",
        "op_detour_time_factor",
        "const_PUDO_duration",          # stop time of every pickup (s)
        "rider_decline_base",
        "op_dispatch_delay",
        "op_dispatch_delay_offpeak",
    ]
    param_bounds = {
        "op_max_wait_time": param_bounds["op_max_wait_time"],
        "op_detour_time_factor": param_bounds["op_detour_time_factor"],
        "const_PUDO_duration": (30.0, 300.0),       # real boarding times: mean ~52 s, median ~33 s
        "rider_decline_base": param_bounds["rider_decline_base"],
        "op_dispatch_delay": param_bounds["op_dispatch_delay"],
        "op_dispatch_delay_offpeak": param_bounds["op_dispatch_delay_offpeak"],
    }
    FIXED_PARAMS = {k: v for k, v in FIXED_PARAMS.items() if k != "const_PUDO_duration"}
    FIXED_PARAMS.update({                   # unused by the deterministic model (trial 65's values)
        "diffusion_wait_time_bound_lower": 1602.07,
        "decision_time_constant": 600.0,
        "decision_threshold": 100.0,
        "random_term_variance": 0.5,
    })
    PARAMETER_CONSTRAINTS = []

# Full model with the hazard cancellation model (--model full_hazard; docs/analysis/det_vs_full/recalibration_plan.md,
# agreed with the user 2026-12-17): 5 free parameters. const_PUDO_duration is free because the operator now plans every
# pickup with it; it also sets the max ride time, but not how long vehicles really stop. The hazard values are fitted to
# the data and stay fixed (calibration_params.MODEL_SETTINGS). The off-peak delay is fixed at 0 s, where both earlier
# calibrations pushed it. The diffusion parameters are unused; they keep trial 65's values only because
# calibration_params.write_parameters writes their rows.
elif MODEL == "full_hazard":
    param_names = [
        "op_max_wait_time",
        "op_detour_time_factor",
        "const_PUDO_duration",          # planned pickup stop and constant in the max ride time (s)
        "rider_decline_base",
        "op_dispatch_delay",
    ]
    param_bounds = {
        "op_max_wait_time": param_bounds["op_max_wait_time"],
        "op_detour_time_factor": param_bounds["op_detour_time_factor"],
        "const_PUDO_duration": (30.0, 120.0),       # real boarding times: mean ~52 s
        "rider_decline_base": param_bounds["rider_decline_base"],
        "op_dispatch_delay": (30.0, 200.0),         # the 60 s lower bound held the full model back (findings.md §7)
    }
    FIXED_PARAMS = {k: v for k, v in FIXED_PARAMS.items() if k != "const_PUDO_duration"}
    FIXED_PARAMS.update({
        "op_dispatch_delay_offpeak": 0.0,
        "diffusion_wait_time_bound_lower": 1602.07,     # this one and the next three: unused by the hazard model
        "decision_time_constant": 600.0,
        "decision_threshold": 100.0,
        "random_term_variance": 0.5,
    })
    PARAMETER_CONSTRAINTS = []

assert not set(FIXED_PARAMS) & set(param_names), "a parameter cannot be both free and fixed"
assert list(param_bounds) == param_names, "param_bounds must list the parameters in param_names order"

# Model structure: calibration_params.FIXED_SETTINGS and MODEL_SETTINGS[MODEL], written before every evaluation

# Record the fixed parameters with the study, so vali_script_sc_3.py can rebuild full parameter sets from the logs
with open(cali_output_folder_path / "fixed_params.json", "w") as _fp:
    json.dump(FIXED_PARAMS, _fp, indent=2)
# ... and the model variant, so vali_script_sc_3.py validates the study with the same model (checked at the top)
with open(_model_path, "w") as _fp:
    json.dump({"model": MODEL, "seed_block": SEED_BLOCK, "settings": MODEL_SETTINGS[MODEL]}, _fp, indent=2)

ax_parameters = [
    {"name": name, "type": "range", "bounds": [lb, ub], "value_type": "float"}
    for name, (lb, ub) in param_bounds.items()
]

# ----------------------------------------------------------------------------------------------------------------------
# Bookkeeping
# ----------------------------------------------------------------------------------------------------------------------
all_inputs = []
all_objectives = []
objective_cache = {}

# Per-component raw tracking (all negative, for Ax maximisation)
raw_metrics_cache = {}    # input_tuple → (weekly_ES_neg, pooled_tt_ES_neg, ODT_err_neg)

# Sobol-phase normalisation
sobol_raw_metrics = []    # list of (weekly_ES_neg, pooled_tt_ES_neg, ODT_err_neg) per Sobol trial
sobol_stds = None         # {"weekly_ES": std, "pooled_tt_ES": std, "ODT_std_err": std}
sobol_stds_path = cali_output_folder_path / "sobol_stds.json"
ax_client_rebuilt_flag_path = cali_output_folder_path / "ax_client_rebuilt.flag"

# Convergence trace objects. These are updated once per completed Ax trial.
convergence_log = []
best_so_far = -np.inf
no_improve_count = 0

timing_log_path = cali_output_folder_path / "indiv_call_timings_eval.csv"
convergence_log_path = cali_output_folder_path / "convergence_log.csv"
failed_trials_path = cali_output_folder_path / "failed_trials.csv"   # to-do item 6: trials marked failed in Ax


def log_failed_trial(trial_index, stage_name, iteration_type, parameters, error):
    """Append one row for a trial marked failed in Ax to failed_trials.csv (parameters, date and error)."""
    row = {"trial_index": trial_index, "stage": stage_name, "iteration_type": iteration_type,
           "date_file": getattr(error, "file_name", ""), "day": getattr(error, "day", ""),
           "error": str(getattr(error, "error", error))[:500], **parameters}
    pd.DataFrame([row]).to_csv(failed_trials_path, mode="a", header=not failed_trials_path.exists(), index=False)


def count_failed_trials():
    return len(pd.read_csv(failed_trials_path)) if failed_trials_path.exists() else 0

# ----------------------------------------------------------------------------------------------------------------------
# Extra utility functions for Scenario 2 calibration
# ----------------------------------------------------------------------------------------------------------------------
def safe_mean(series, default=600):
    val = series.mean()
    return default if pd.isna(val) else val

def safe_std(series, default=120):
    val = series.std()
    return default if pd.isna(val) else val

# ----------------------------------------------------------------------------------------------------------------------
# Simulation / KPI functions
# ----------------------------------------------------------------------------------------------------------------------
class FleetPyRunFailed(RuntimeError):
    """FleetPy failed on one date even after FLEETPY_RETRIES reruns; the trial is marked failed, not scored."""
    def __init__(self, file_name, day, error):
        super().__init__(f"FleetPy failed for {file_name} of {day}: {error}")
        self.file_name, self.day, self.error = str(file_name), str(day), str(error)


def run_fleetpy_replications(file_name, day, active_fleetsize_path):
    # runs FleetPy (all seeds) for one date; raises FleetPyRunFailed if it keeps failing (to-do item 6)
    for attempt in range(FLEETPY_RETRIES + 1):
        try:
            subprocess.run(["/data/homezvol2/rituns/.conda/envs/fleetpy_hpc/bin/python", "run_examples.py"], check=True)
            # subprocess.run(["C:/Users/ritun_uci/.conda/envs/fleetpy_Ax_client/python", "run_examples.py"], check=True)
            break
        except Exception as e:
            logger.warning(f"{Fore.YELLOW}FleetPy failed for {str(file_name)} of {day} "
                           f"(attempt {attempt + 1} of {FLEETPY_RETRIES + 1}): {e}{Style.RESET_ALL}")
            if attempt == FLEETPY_RETRIES:
                raise FleetPyRunFailed(file_name, day, e) from e
            time.sleep(5)
    time.sleep(1)



def read_FleetPy_replications_outputs_and_build_kpi_vec(pooled_tt_mean_dict, file_name):
    # reads the outputs of all replications for a date and builds a array of KPI vectors
    file_Z_samples_raw = []
    for rs in RANDOM_SEEDS_FOR_FLEETPY:
        df = pd.read_csv(fleetpy_replication_output_path / f"example_depot_time_pool_irsonly_rs_{rs}" / "standard_eval.csv", index_col=0, header=0)
        df_user_stats = pd.read_csv(fleetpy_replication_output_path / f"example_depot_time_pool_irsonly_rs_{rs}" / "1_user-stats.csv")
        df_op_stats = pd.read_csv(fleetpy_replication_output_path / f"example_depot_time_pool_irsonly_rs_{rs}" / "2-0_op-stats.csv")
        # Save one seed with a unique suffix so calculate_ODT_std_error pools all trips.
        if rs == 42:
            df_user_stats.to_csv(
                ODT_bins_std_folder_path / f"{Path(file_name).stem}_rs_{rs}.csv",
                index=False,
            )
        df_user_stats["travel_time"] = df_user_stats["dropoff_time"] - df_user_stats["pickup_time"]
        pooled_tt_mean_dict[rs]["sim"].append((len(df_user_stats["travel_time"]), df_user_stats["travel_time"].sum()))

        total_demand = len(df_user_stats["request_id"])
        num_riders_declined = df_user_stats["rider_declined"].sum()
        num_offers_created = total_demand * float(df.loc["% created offers"]["MoD_0"])/100.0
        per_of_offers_declined_by_rider = (num_riders_declined / num_offers_created)*100 if num_offers_created > 0 else 0.0

        # rides_per_veh_rev_hr new calculation
        served = df_user_stats.dropna(subset=["pickup_time", "rq_time"]).copy()
        served["hour"] = (served["pickup_time"] // 3600 % 24).astype(int)
        hourly = served.groupby("hour").agg(total_passengers=("number_passenger", "sum"),
                                            total_vehicles=("vehicle_id", pd.Series.nunique),)
        hourly["pax_per_vehicle"] = hourly["total_passengers"] / hourly["total_vehicles"]
        pax_per_veh_rev_hr = hourly["pax_per_vehicle"].mean()

        # D19: mean waits measured like the real ones (end of the rider's own boarding stop, cut to the minute;
        # half-open windows), not FleetPy's standard_eval values; 900 for a period without riders
        morning_peak_wait_time, evening_peak_wait_time, off_peak_wait_time = sim_wait_kpis(df_user_stats, df_op_stats)

        kpi_vec = np.array([
            100 - float(df.loc["% created offers"]["MoD_0"]),       # op_rejection_rate
            per_of_offers_declined_by_rider,                            # % of offers declined by rider
            pax_per_veh_rev_hr,                                         # rides per veh revenue hr
            morning_peak_wait_time,
            evening_peak_wait_time,
            # float((morning_peak_wait_time + evening_peak_wait_time)/2),        # wait time peak
            off_peak_wait_time,                                         # wait time off-peak
            sim_cancelled_pct(df_user_stats, num_offers_created),        # % of offers cancelled (any cancellation model)
            *sim_extra_kpis(df_user_stats, df_op_stats),   # Phase 4: wait_p90_peak, peak_rejected_pct, pooled_pct
        ], dtype=float)
        file_Z_samples_raw.append(kpi_vec)

    return file_Z_samples_raw, pooled_tt_mean_dict



def calculate_pooled_tt_energy_score(pooled_tt_mean_dict, real_tt_mean_dict):
    tt_Z_samples_sim = []
    for rs in RANDOM_SEEDS_FOR_FLEETPY:
        total_travel_time = 0
        num_travelers = 0
        for item in pooled_tt_mean_dict[rs]["sim"]:
            num_travelers += item[0]  # number of travelers from simulation
            total_travel_time += item[1]  # total travel time from simulation

        tt_kpi_vec = np.array([float(total_travel_time/num_travelers)], dtype=float)   # average travel time per traveler
        tt_Z_samples_sim.append(tt_kpi_vec)
    tt_Z_samples_sim = np.vstack(tt_Z_samples_sim)       # From the simulated replications
    
    total_real_travel_time = 0
    num_real_travelers = 0
    for key, value in real_tt_mean_dict.items():
        num_real_travelers += value[0]  # number of travelers from real data
        total_real_travel_time += value[1]
    tt_real_vec = np.array([float(total_real_travel_time/num_real_travelers)], dtype=float)   # average travel time per traveler

    tt_energy_score = compute_energy_score_file(tt_Z_samples_sim, tt_real_vec)

    return tt_energy_score



def calculate_ODT_std_error(ODT_bins_std_folder_path):
    pooled_tt_ODT_bin_dict = defaultdict(lambda: {"sim": [], "real": []})
    csv_files = glob.glob(str(ODT_bins_std_folder_path / "*.csv"))
    for file in csv_files:
        df = pd.read_csv(file)
        df["travel_time"] = df["dropoff_time"] - df["pickup_time"]
        df = df.dropna(subset=["travel_time", "odt_bin"])
        for _, row in df.iterrows():
            odt_bin = odt_bin_key(row["odt_bin"])   # 72 bins (calibration_kpis.odt_bin_key)
            tt = row["travel_time"]
            pooled_tt_ODT_bin_dict[odt_bin]["sim"].append(tt)

    for day in days:
        fleetpy_demand_folder_path = fleetpy_demand_folder_path_main / day
        demand_csv_files = glob.glob(str(fleetpy_demand_folder_path / "*.csv"))
        for file in demand_csv_files:
            p = Path(file)
            file_name = p.name
            df = pd.read_csv(file)
            df = df.dropna(subset=["actual_travel_time", "odt_bin"])
            for _, row in df.iterrows():
                odt_bin = odt_bin_key(row["odt_bin"])   # 72 bins (calibration_kpis.odt_bin_key)
                tt = row["actual_travel_time"]
                pooled_tt_ODT_bin_dict[odt_bin]["real"].append(tt)

    abs_diff_sum = 0.0
    num_bins = 0
    for odt_bin, data in pooled_tt_ODT_bin_dict.items():
        if data["sim"] and data["real"]:
            sim_std  = np.std(data["sim"],  ddof=1) if len(data["sim"])  > 1 else 0.0
            real_std = np.std(data["real"], ddof=1) if len(data["real"]) > 1 else 0.0
            abs_diff_sum += abs(sim_std - real_std)
            num_bins += 1

    if num_bins == 0:
        return None

    return abs_diff_sum / num_bins



def compute_day_wise_standardized_mu_sigma_from_real(day):
    """
    mu_k, sigma_k computed over all observed (real) dates for a particualr day of the week (for exmaple: for all the dates having Monday), KPI-wise.
    Returns (mu, sigma) arrays of shape (len(KPI_COLS),).
    With OBJECTIVE_SCALING = "fixed": mu = 0 and sigma = the fixed tolerance per KPI (Phase 4, WI-3).
    """
    if OBJECTIVE_SCALING == "fixed":
        return np.zeros(len(KPI_COLS)), np.array([KPI_SCALES[k] for k in KPI_COLS], dtype=float)
    rows = []
    df_real = pd.read_csv(real_data_dir / f"{day}_real.csv")
    mat = df_real[KPI_COLS].to_numpy(dtype=float)
    # rows.append(mat)
    # Y = numpy.vstack(rows)  # (num_dates_total, 4)
    Y = mat
    mu = np.nanmean(Y, axis=0)
    sigma = np.nanstd(Y, axis=0, ddof=1)  # sample std with ddof=1
    sigma[sigma < 1e-12] = 1.0  # avoid divide-by-zero
    
    return mu, sigma



def zscore_standardize(vec, mu, sigma):
    vec = np.asarray(vec, dtype=float)
    mu = np.asarray(mu, dtype=float).reshape(-1)
    sigma = np.asarray(sigma, dtype=float).reshape(-1)
    
    return (vec - mu) / sigma



def compute_energy_score_file(Z_samples, z_obs):
    """
    Z_samples: array (S, d) standardized simulated KPI vectors for day/date i
    z_obs:     array (d,) standardized observed KPI vector for day/date i
    Implements Eq (7) in the doc
    """
    Z = np.asarray(Z_samples, dtype=float)  # (S,d)
    z = np.asarray(z_obs, dtype=float)      # (d,)

    # drop any rows with NaNs
    mask = np.isfinite(Z).all(axis=1) & np.isfinite(z).all()
    if not mask.any():
        raise ValueError("No valid Z_samples for Energy Score")
    Z = Z[mask]
    S = Z.shape[0]
    if S < 2:
        raise ValueError("Energy Score needs at least S>=2 replications")

    # Term1 = (1/S) * sum ||Z_s - z||
    term1 = np.mean(np.linalg.norm(Z - z[None, :], axis=1))

    # Term2 = (1/(2*S*(S-1))) * sum_{s!=t} ||Z_s - Z_t||
    # vectorized pairwise distances
    diff = Z[:, None, :] - Z[None, :, :]           # (S,S,d)
    D = np.linalg.norm(diff, axis=2)               # (S,S)
    term2 = D.sum() / (2.0 * S * (S - 1))          # includes diagonal zeros, ok

    return float(term1 - term2)


# def compute_error_for_file(Z_samples, z_obs):           # This function is specifically used only in Scenario 2 calibration
#     """
#     Z_samples: array (S, d) standardized simulated KPI vectors for day/date i
#     z_obs:     array (d,) standardized observed KPI vector for day/date i
#     Implements Eq (7) in the doc
#     """
#     Z = np.asarray(Z_samples, dtype=float)  # (S,d)
#     z = np.asarray(z_obs, dtype=float)      # (d,)

#     # Term1 = (1/S) * sum ||Z_s - z||
#     term1 = np.mean(np.linalg.norm(Z - z[None, :], axis=1))

#     return float(term1)


KPI_ROWS = []   # D19: each date's and seed's raw KPI vector of the trial being evaluated (see evaluate_objectives)
kpis_by_trial_path = cali_output_folder_path / "kpis_by_trial.csv"


def run_program_day(day, pooled_tt_mean_dict, real_tt_mean_dict):
    logger.info(f"Running program for {day}")
    day_Energy_Score_list = []
    mu, sigma = compute_day_wise_standardized_mu_sigma_from_real(day)
    df_real = pd.read_csv(real_data_dir / f"{day}_real.csv")
    day_real_dict = {}
    for _, row in df_real.iterrows():
        date_key = pd.to_datetime(row["date"]).date()
        day_real_dict[date_key] = row[KPI_COLS].to_numpy(dtype=float)

    fleetpy_demand_folder_path = fleetpy_demand_folder_path_main / day
    fleetpy_input_df = pd.read_csv(fleetpy_const_config_input_file_path, index_col=0)
    fleetpy_input_df.loc["day_dir_name", "Parameter_Value"] = str(day)
    fleetpy_input_df.to_csv(fleetpy_const_config_input_file_path)
    time.sleep(1)

    demand_csv_files = glob.glob(str(fleetpy_demand_folder_path / "*.csv"))
    for file in demand_csv_files:
        # file_Z_samples_raw = []
        p = Path(file)
        file_name = p.name
        file_name_without_ext = p.stem
        date = pd.to_datetime(file_name_without_ext).date()
        # active fleet per 30-min bin from the real vehicle traces (Phase 2, WI-1; see fleet_availability.py)
        fleet_size = write_active_fleet_file(day, file_name_without_ext, active_fleetsize_path)
        fleetpy_input_file_df = pd.read_csv(fleetpy_const_config_input_file_path, index_col=0)
        fleetpy_input_file_df.loc["rq_file", "Parameter_Value", ] = str(file_name)
        fleetpy_input_file_df.loc["op_fleet_composition", "Parameter_Value", ] = f"default_vehtype:{fleet_size}"
        fleetpy_input_file_df.to_csv(fleetpy_const_config_input_file_path)
        print(f"{Fore.GREEN}Running Fleetpy for: {str(file_name)} file of {day} {Style.RESET_ALL}")
        # logger.info(f"Running Fleetpy for: {str(file_name)} file of {day}")			# Comment this later
        time.sleep(1)
        logger.info(f"FleetPy seeds for {file_name_without_ext}: "
                    f"{write_scenario_seeds(fleetpy_scenario_file_path, file_name_without_ext, SEED_BLOCK)}")
        run_fleetpy_replications(file_name, day, active_fleetsize_path)
        file_Z_samples_raw, pooled_tt_mean_dict = read_FleetPy_replications_outputs_and_build_kpi_vec(pooled_tt_mean_dict, file_name)
        file_Z_samples_raw = np.vstack(file_Z_samples_raw)       # From the simulated replications
        for rs, kpis in zip(RANDOM_SEEDS_FOR_FLEETPY, file_Z_samples_raw):   # D19: kept per trial (kpis_by_trial.csv)
            KPI_ROWS.append({"date": file_name_without_ext, "seed": rs, **dict(zip(KPI_COLS, kpis))})
        file_z_real_raw = day_real_dict[date]
        # Standardize both simulated and observed KPI vectors
        file_Z_samples_standardized = zscore_standardize(file_Z_samples_raw, mu, sigma)
        file_z_real_standardized = zscore_standardize(file_z_real_raw, mu, sigma)
        Energy_Score_file = compute_energy_score_file(file_Z_samples_standardized, file_z_real_standardized)
        day_Energy_Score_list.append(Energy_Score_file)
        # weekly_energy_score_list.append(day_Energy_Score_list)
        # df_raw_rq = pd.read_csv(raw_requests_folder_path / day / file_name)
        df_demand = pd.read_csv(fleetpy_demand_folder_path / file_name)
        real_tt_mean_dict[file_name_without_ext] = (len(df_demand["actual_travel_time"]), df_demand["actual_travel_time"].sum())
    return day_Energy_Score_list, pooled_tt_mean_dict, real_tt_mean_dict


def update_csv_with_train_x(values):
    # parameters by name; Phase 3 structure (FIXED_SETTINGS) included -- see calibration_params.py
    write_parameters({**FIXED_PARAMS, **dict(zip(param_names, values))}, fleetpy_const_config_input_file_path,
                     fleetpy_edge_input_file_path, model=MODEL)
    time.sleep(1)


def collect_output():
    # Remove all files in ODT_bins_std_folder_path
    for f in glob.glob(str(ODT_bins_std_folder_path / "*")):
        try:
            os.remove(f)
        except Exception as e:
            logger.warning(f"Could not remove file {f}: {e}")

    weekly_energy_score_list = []
    pooled_tt_mean_dict = defaultdict(lambda: {"sim": []})
    real_tt_mean_dict = {}
    for day in days:
        day_Energy_Score_list, pooled_tt_mean_dict, real_tt_mean_dict = run_program_day(day, pooled_tt_mean_dict, real_tt_mean_dict)
        day_average_Energy_Score = np.mean(day_Energy_Score_list)
        weekly_energy_score_list.append(day_average_Energy_Score)
    pooled_tt_energy_score = calculate_pooled_tt_energy_score(pooled_tt_mean_dict, real_tt_mean_dict)
    ODT_std_error = calculate_ODT_std_error(ODT_bins_std_folder_path)
    ODT_std_error_safe = ODT_std_error if ODT_std_error is not None else 0.0
    return (-float(np.mean(weekly_energy_score_list)), -pooled_tt_energy_score, -ODT_std_error_safe)


def send_instruction(train_x):
    train_x_array = train_x.numpy()
    all_outputs_list = []
    # other_metrics = []
    for values in train_x_array:
        update_csv_with_train_x(values)
        # output = collect_output()
        # all_outputs_list.append(output)
        weekly_energy_score, pooled_tt_energy_score, ODT_std_error = collect_output()

    return (weekly_energy_score, pooled_tt_energy_score, ODT_std_error)


def compute_and_save_sobol_stds():
    """
    Compute per-component std from all completed Sobol trials and persist to disk.
    Called once, at the transition from Sobol to BO.
    Guards against constant components by replacing zero stds with 1.0.
    """
    global sobol_stds
    if len(sobol_raw_metrics) < 2:
        logger.warning("Fewer than 2 Sobol trials available; using unit stds for normalisation.")
        sobol_stds = {"weekly_ES": 1.0, "pooled_tt_ES": 1.0, "ODT_std_err": 1.0}
    else:
        arr = np.array(sobol_raw_metrics, dtype=float)   # (N_sobol, 3)
        stds = np.std(arr, axis=0, ddof=1)
        stds = np.where(stds < 1e-12, 1.0, stds)
        sobol_stds = {
            "weekly_ES":    1,
            "pooled_tt_ES": 1,
            "ODT_std_err":  1,
        }
    with open(sobol_stds_path, "w") as fp:
        json.dump(sobol_stds, fp, indent=2)
    logger.info(f"Sobol-phase normalisation stds computed and saved: {sobol_stds}")


def rebuild_ax_client_for_bo():
    """
    Build a fresh BO-only AxClient and re-attach every Sobol point with its
    rescaled total_negative_error so the GP surrogate fits on a single
    consistent scale.

    Also rewrites in-memory state and disk artifacts atomically so that a
    crash between the rebuild and the first BO trial does not leave stale
    raw-sum values on disk:
      - objective_cache and all_objectives (in place)
      - result_intermediate.csv
      - convergence_log.csv  (best_so_far columns recomputed on new scale)
      - best_so_far global
    Creates a flag file so resume after this point skips the rebuild.
    """
    assert sobol_stds is not None, "sobol_stds must be computed before rebuild"

    gs_bo_only = GenerationStrategy(
        steps=[
            GenerationStep(
                generator=Generators.BOTORCH_MODULAR,
                num_trials=-1,
                max_parallelism=1,
            ),
        ]
    )
    new_ax_client = AxClient(generation_strategy=gs_bo_only, verbose_logging=True)
    new_ax_client.create_experiment(
        name="single_obj_exp",
        parameters=ax_parameters,
        objectives={"total_negative_error": ObjectiveProperties(minimize=False)},
        parameter_constraints=PARAMETER_CONSTRAINTS,
    )

    # Rescale every Sobol observation and re-attach to the new client.
    # Deduplicate to avoid attaching the same parameter point twice (cache-hit duplicates).
    seen_keys = set()
    for x_sorted in all_inputs:
        key = tuple(x_sorted)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        if key not in raw_metrics_cache:
            logger.warning(f"rebuild: key {key} missing from raw_metrics_cache — skipping.")
            continue
        weekly_ES, pooled_tt_ES, ODT_err = raw_metrics_cache[key]
        # scaled = (
        #     weekly_ES                                                       # This was initially devided by sobol_stds["weekly_ES"]
        #     + pooled_tt_ES / sobol_stds["pooled_tt_ES"]
        #     + ODT_err / sobol_stds["ODT_std_err"]
        # )
        scaled = weekly_ES
        objective_cache[key] = scaled
        params_dict = {name: val for name, val in zip(param_names, x_sorted)}
        _, trial_idx = new_ax_client.attach_trial(parameters=params_dict)
        new_ax_client.complete_trial(
            trial_index=trial_idx,
            raw_data={"total_negative_error": (scaled, None)},
        )

    # Rewrite all_objectives in place so result_intermediate.csv reflects scaled values
    for k, x_sorted in enumerate(all_inputs):
        all_objectives[k] = objective_cache[tuple(x_sorted)]

    # Persist the rescaled all_objectives to result_intermediate.csv so that a
    # resume between rebuild and the first BO trial sees a consistent scale.
    _save_result_intermediate()

    # Rewrite convergence_log entries on the rescaled scale, recompute
    # best_so_far columns, and persist. This keeps best_so_far / plots
    # continuous across the Sobol→BO transition and prevents a stale
    # best_so_far from being loaded on a between-rebuild-and-BO resume.
    global best_so_far
    running_best = -np.inf
    for entry in convergence_log:
        x_sorted = [entry[p] for p in param_names]
        key = tuple(x_sorted)
        if key in raw_metrics_cache:
            weekly_ES, pooled_tt_ES, ODT_err = raw_metrics_cache[key]
            # scaled = (
            #     weekly_ES                                                   # This was initially devided by sobol_stds["weekly_ES"]
            #     + pooled_tt_ES / sobol_stds["pooled_tt_ES"]
            #     + ODT_err / sobol_stds["ODT_std_err"]
            # )
            scaled = weekly_ES
            entry["objective_total_negative_error"] = scaled
            entry["energy_score"] = -scaled
            if scaled > running_best:
                running_best = scaled
            entry["best_so_far_total_negative_error"] = running_best
            entry["best_so_far_energy_score"] = -running_best
            entry["improvement_over_previous_best"] = np.nan  # ambiguous post-rescale; clear it
    best_so_far = running_best if np.isfinite(running_best) else -np.inf
    pd.DataFrame(convergence_log).to_csv(convergence_log_path, index=False)
    logger.info(
        f"Rewrote {len(convergence_log)} convergence_log entries on rescaled scale. "
        f"best_so_far reset to {best_so_far:.6f}."
    )

    new_ax_client.save_to_json_file(filepath=str(ax_client_checkpoint_path))
    ax_client_rebuilt_flag_path.touch()
    logger.info(
        f"AxClient rebuilt with {len(seen_keys)} rescaled Sobol observations. "
        f"Flag written to {ax_client_rebuilt_flag_path}."
    )
    return new_ax_client


# ----------------------------------------------------------------------------------------------------------------------
# Ax-facing evaluation wrapper
# ----------------------------------------------------------------------------------------------------------------------
def evaluate_objectives(x_sorted, iteration_type):
    start_time = time.time()
    input_data = torch.tensor(x_sorted, dtype=torch.double).unsqueeze(0)

    logger.info(f"{Fore.RED}send_instruction is being called for input {input_data}{Style.RESET_ALL}")
    logger.info(f"{iteration_type}: evaluating input {x_sorted}")

    KPI_ROWS.clear()
    weekly_ES, pooled_tt_ES, ODT_err = send_instruction(input_data)
    # D19: keep the per-date, per-seed KPI vectors, so a later change of objective can be re-scored without reruns
    pd.DataFrame([{"iteration_type": iteration_type, **r} for r in KPI_ROWS]).to_csv(
        kpis_by_trial_path, mode="a", header=not kpis_by_trial_path.exists(), index=False)

    duration = time.time() - start_time
    file_exists = os.path.isfile(timing_log_path)

    with open(timing_log_path, "a", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["iteration_type", "evaluation_time_(sec)"])
        writer.writerow([iteration_type, duration])

    logger.info(
        f"{iteration_type}: weekly_ES={weekly_ES:.6f}, pooled_tt_ES={pooled_tt_ES:.6f}, "
        f"ODT_err={ODT_err:.6f}, eval_time_sec={duration:.2f}"
    )
    return float(weekly_ES), float(pooled_tt_ES), float(ODT_err)


def _save_result_intermediate():
    df_inputs_live = pd.DataFrame(all_inputs, columns=param_names)
    raw = [raw_metrics_cache.get(tuple(inp), (np.nan, np.nan, np.nan)) for inp in all_inputs]
    raw_arr = np.array(raw, dtype=float)
    df_obj_live = pd.DataFrame({
        "total_negative_error": all_objectives,
        "total_error_score":    [-v for v in all_objectives],
        "weekly_ES_neg":        raw_arr[:, 0],
        "pooled_tt_ES_neg":     raw_arr[:, 1],
        "ODT_std_err_neg":      raw_arr[:, 2],
    })
    pd.concat([df_inputs_live, df_obj_live], axis=1).to_csv(
        cali_output_folder_path / "result_intermediate.csv", index=False
    )


def f_total(parameters, iteration_type):
    global sobol_raw_metrics

    x_sorted = [parameters[p_name] for p_name in param_names]
    input_tuple = tuple(x_sorted)

    is_sobol = iteration_type.startswith("training_itr_")

    if input_tuple not in objective_cache:
        logger.info(f"f_total evaluating: {input_tuple}")

        weekly_ES, pooled_tt_ES, ODT_err = evaluate_objectives(x_sorted, iteration_type)
        raw_metrics_cache[input_tuple] = (weekly_ES, pooled_tt_ES, ODT_err)

        if is_sobol:
            sobol_raw_metrics.append((weekly_ES, pooled_tt_ES, ODT_err))

        # if sobol_stds is None:
        #     # Sobol phase: equal (unit) weights — Ax normalises internally anyway
        #     output = weekly_ES + pooled_tt_ES + ODT_err
        # else:
        #     output = (
        #         weekly_ES                                               # This was initially devided by sobol_stds["weekly_ES"]
        #         + pooled_tt_ES / sobol_stds["pooled_tt_ES"]
        #         + ODT_err / sobol_stds["ODT_std_err"]
        #     )

        output = weekly_ES

        objective_cache[input_tuple] = output
        all_inputs.append(x_sorted)
        all_objectives.append(output)
        _save_result_intermediate()
        logger.info(
            f"f_total result: {output:.6f} "
            f"(weekly_ES={weekly_ES:.6f}, pooled_tt_ES={pooled_tt_ES:.6f}, ODT_err={ODT_err:.6f})"
        )
    else:
        logger.info(f"f_total retrieving from cache: {input_tuple}")
        weekly_ES, pooled_tt_ES, ODT_err = raw_metrics_cache[input_tuple]

        # if sobol_stds is None:
        #     output = weekly_ES + pooled_tt_ES + ODT_err
        # else:
        #     output = (
        #         weekly_ES                                               # This was initially devided by sobol_stds["weekly_ES"]
        #         + pooled_tt_ES / sobol_stds["pooled_tt_ES"]
        #         + ODT_err / sobol_stds["ODT_std_err"]
        #     )

        output = weekly_ES

        objective_cache[input_tuple] = output  # refresh in case scale changed after rebuild
        all_inputs.append(x_sorted)
        all_objectives.append(output)
        _save_result_intermediate()
        logger.info(f"f_total cached result (recomputed): {output:.6f}")

    return float(objective_cache[input_tuple])

# ----------------------------------------------------------------------------------------------------------------------
# Convergence monitoring utilities
# ----------------------------------------------------------------------------------------------------------------------
def update_convergence_log(
    trial_number,
    trial_index,
    stage_name,
    iteration_type,
    parameters,
    value,
):
    """
    Updates and saves the convergence trace for one completed trial.

    Since Ax is maximizing total_negative_ES, convergence is monitored using the
    best-so-far value of total_negative_ES. The corresponding Energy Score is
    simply -total_negative_ES, so lower Energy Score is better.
    """
    global best_so_far, no_improve_count

    previous_best = best_so_far
    improvement = value - previous_best

    # if value > best_so_far:          # always update the true incumbent
    #     best_so_far = value

    if value > previous_best + CONVERGENCE_TOL:
        best_so_far = value
        no_improve_count = 0
        improved = True
    else:
        no_improve_count += 1
        improved = False

    row = {
        "trial_number": trial_number,
        "trial_index": trial_index,
        "stage": stage_name,
        "iteration_type": iteration_type,
        "objective_total_negative_error": value,
        "energy_score": -value,
        "best_so_far_total_negative_error": best_so_far,
        "best_so_far_energy_score": -best_so_far,
        "improvement_over_previous_best": improvement,
        "improved": improved,
        "no_improve_count": no_improve_count,
    }
    row.update(parameters)
    convergence_log.append(row)

    df_conv = pd.DataFrame(convergence_log)
    df_conv.to_csv(convergence_log_path, index=False)

    print(
        f"{Fore.CYAN}"
        f"Convergence | trial={trial_number}, "
        f"stage={stage_name}, "
        f"objective={value:.6f}, "
        f"energy_score={-value:.6f}, "
        f"best_objective={best_so_far:.6f}, "
        f"best_energy_score={-best_so_far:.6f}, "
        f"improvement={improvement:.6f}, "
        f"no_improve_count={no_improve_count}"
        f"{Style.RESET_ALL}"
    )
    logger.info(
        f"Convergence | trial={trial_number}, stage={stage_name}, "
        f"objective={value:.6f}, energy_score={-value:.6f}, "
        f"best_objective={best_so_far:.6f}, best_energy_score={-best_so_far:.6f}, "
        f"improvement={improvement:.6f}, no_improve_count={no_improve_count}"
    )

    return no_improve_count


def plot_convergence_curves():
    """
    Saves convergence plots for both the Ax objective and the original Energy Score.
    The vertical line marks the transition from Sobol warm-start to BO.
    """
    if len(convergence_log) == 0:
        logger.warning("No convergence data available to plot.")
        return

    df_conv = pd.DataFrame(convergence_log)

    # Plot 1: Ax objective. Higher is better.
    plt.figure(figsize=(10, 8))
    plt.plot(
        df_conv["trial_number"],
        df_conv["objective_total_negative_error"],
        marker="o",
        linestyle="-",
        label="Observed objective",
    )
    plt.plot(
        df_conv["trial_number"],
        df_conv["best_so_far_total_negative_error"],
        linewidth=2,
        label="Best objective so far",
    )
    plt.axvline(x=N_TRAIN_SOBOL, linestyle="--", label="Start of BO")
    plt.xlabel("Trial number", fontsize=20)
    plt.ylabel("Objective: total_negative_error", fontsize=20)
    plt.tick_params(labelsize=20)
    # plt.title("Bayesian Optimization Convergence: Objective")
    plt.legend(fontsize=18)
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(cali_output_folder_path / "bo_convergence_total_negative_error.png", dpi=300)
    plt.close()

    # Plot 2: original Energy Score. Lower is better.
    plt.figure(figsize=(10, 8))
    plt.plot(
        df_conv["trial_number"],
        df_conv["energy_score"],
        marker="o",
        linestyle="-",
        label="Observed Energy Score",
    )
    plt.plot(
        df_conv["trial_number"],
        df_conv["best_so_far_energy_score"],
        linewidth=2,
        label="Best Energy Score so far",
    )
    plt.axvline(x=N_TRAIN_SOBOL, linestyle="--", label="Start of BO")
    plt.xlabel("Trial number", fontsize=20)
    plt.ylabel("Energy Score", fontsize=20)
    plt.tick_params(labelsize=20)
    # plt.title("Bayesian Optimization Convergence: Energy Score")
    plt.legend(fontsize=18)
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(cali_output_folder_path / "bo_convergence_energy_score.png", dpi=600)
    plt.close()

    logger.info("Saved BO convergence plots.")


def summarize_recent_bo_improvement(window=20):
    """
    Prints the improvement in the incumbent objective over the last `window` BO trials.
    A small value suggests that BO is becoming flat / converged.
    """
    if len(convergence_log) == 0:
        return

    df_conv = pd.DataFrame(convergence_log)
    bo_df = df_conv[df_conv["trial_number"] > N_TRAIN_SOBOL].copy()

    if len(bo_df) >= window:
        recent_best_change = (
            bo_df["best_so_far_total_negative_error"].iloc[-1]
            - bo_df["best_so_far_total_negative_error"].iloc[-window]
        )
        print(
            f"{Fore.YELLOW}"
            f"Best objective improvement over last {window} BO trials: "
            f"{recent_best_change:.6f}"
            f"{Style.RESET_ALL}"
        )
        logger.info(
            f"Best objective improvement over last {window} BO trials: "
            f"{recent_best_change:.6f}"
        )
# ----------------------------------------------------------------------------------------------------------------------
def save_live_progress(ax_client):
    """
    Saves everything needed to inspect and resume the BO run.

    Important:
    This should be called only after ax_client.complete_trial(...),
    not immediately after get_next_trial().
    """

    # 1. Save full AxClient state for true BO resume
    ax_client.save_to_json_file(filepath=str(ax_client_checkpoint_path))

    # 2. Save Ax trial dataframe for easy inspection
    df_intermediate = exp_to_df(ax_client.experiment).sort_values(by=["trial_index"])
    df_intermediate.to_csv(optimization_intermediate_path, index=False)

    # 3. Save manually tracked objective history (with raw component columns)
    if len(all_inputs) > 0:
        _save_result_intermediate()

    if sobol_stds is not None and not sobol_stds_path.exists():
        with open(sobol_stds_path, "w") as fp:
            json.dump(sobol_stds, fp, indent=2)

    logger.info(f"Saved live AxClient checkpoint to {ax_client_checkpoint_path}")
    # ADDED: this is called after complete_trial() and after Ax/log CSV files have been saved.
    # ADDED: a finished trial will therefore survive even if SLURM later removes $TMPDIR.
    sync_completed_trial_to_persistent_storage()  # ADDED: immediately copy this trial's checkpoint and convergence log to /pub.

# ----------------------------------------------------------------------------------------------------------------------
# AxClient experiment with Sobol warm-start, then BO
# ----------------------------------------------------------------------------------------------------------------------
if ax_client_checkpoint_path.exists():
    print(
        f"{Fore.YELLOW}"
        f"Found existing AxClient checkpoint. Resuming from: {ax_client_checkpoint_path}"
        f"{Style.RESET_ALL}"
    )
    logger.info(f"Resuming AxClient from checkpoint: {ax_client_checkpoint_path}")

    ax_client = AxClient.load_from_json_file(
        filepath=str(ax_client_checkpoint_path)
    )

else:
    print(
        f"{Fore.GREEN}"
        f"No AxClient checkpoint found. Creating a new Ax experiment."
        f"{Style.RESET_ALL}"
    )
    logger.info("No AxClient checkpoint found. Creating a new Ax experiment.")

    gs = GenerationStrategy(
        steps=[
            GenerationStep(
                generator=Generators.SOBOL,
                model_kwargs={"seed": RANDOM_SEED},  # fixed Sobol sequence -> reproducible warm-start points
                num_trials=N_TRAIN_SOBOL,
                min_trials_observed=N_TRAIN_SOBOL,
                enforce_num_trials=True,
                max_parallelism=1,
            ),
            GenerationStep(
                generator=Generators.BOTORCH_MODULAR,
                num_trials=-1,
                max_parallelism=1,
            ),
        ]
    )

    ax_client = AxClient(generation_strategy=gs, verbose_logging=True)

    ax_client.create_experiment(
        name="single_obj_exp",
        parameters=ax_parameters,
        objectives={
            "total_negative_error": ObjectiveProperties(minimize=False),
        },
        parameter_constraints=PARAMETER_CONSTRAINTS,
    )

# Clean up stale RUNNING trials after resume.
# This is useful if the HPC job was killed after get_next_trial()
# but before complete_trial()
for trial_index, trial in ax_client.experiment.trials.items():
    if trial.status.is_running:
        logger.warning(
            f"Found RUNNING trial {trial_index} on resume. "
            f"Marking it failed so optimization can continue."
        )
        ax_client.log_trial_failure(trial_index=trial_index)

ax_client.save_to_json_file(filepath=str(ax_client_checkpoint_path))

logger.info(f"Generation Strategy: {ax_client.generation_strategy}")

# ----------------------------------------------------------------------------------------------------------------------
# Reload manual bookkeeping if resuming
# ----------------------------------------------------------------------------------------------------------------------
if result_intermediate_path.exists():
    df_prev = pd.read_csv(result_intermediate_path)

    all_inputs = df_prev[param_names].values.tolist()
    all_objectives = df_prev["total_negative_error"].values.tolist()

    objective_cache = {
        tuple(row[param_names].astype(float).tolist()): float(row["total_negative_error"])
        for _, row in df_prev.iterrows()
    }

    # Reload per-component raw metrics cache
    raw_cols = ["weekly_ES_neg", "pooled_tt_ES_neg", "ODT_std_err_neg"]
    if all(c in df_prev.columns for c in raw_cols):
        for _, row in df_prev.iterrows():
            key = tuple(row[param_names].astype(float).tolist())
            raw_metrics_cache[key] = (
                float(row["weekly_ES_neg"]),
                float(row["pooled_tt_ES_neg"]),
                float(row["ODT_std_err_neg"]),
            )

    print(
        f"{Fore.YELLOW}"
        f"Reloaded {len(all_objectives)} previous objective evaluations "
        f"from {result_intermediate_path.name}."
        f"{Style.RESET_ALL}"
    )
    logger.info(
        f"Reloaded {len(all_objectives)} previous objective evaluations "
        f"from {result_intermediate_path}."
    )

if convergence_log_path.exists():
    df_conv_prev = pd.read_csv(convergence_log_path)

    convergence_log = df_conv_prev.to_dict("records")

    if len(df_conv_prev) > 0:
        best_so_far = float(df_conv_prev["best_so_far_total_negative_error"].iloc[-1])
        no_improve_count = int(df_conv_prev["no_improve_count"].iloc[-1])

    print(
        f"{Fore.YELLOW}"
        f"Reloaded convergence log with {len(convergence_log)} rows."
        f"{Style.RESET_ALL}"
    )
    logger.info(f"Reloaded convergence log with {len(convergence_log)} rows.")

# Reload Sobol-phase normalisation stds (present only after Sobol phase is complete)
if sobol_stds_path.exists():
    with open(sobol_stds_path) as fp:
        sobol_stds = json.load(fp)
    print(
        f"{Fore.YELLOW}"
        f"Reloaded Sobol normalisation stds: {sobol_stds}"
        f"{Style.RESET_ALL}"
    )
    logger.info(f"Reloaded Sobol normalisation stds: {sobol_stds}")
elif len(convergence_log) > 0:
    # Mid-Sobol resume: identify Sobol trials by their iteration_type label and look
    # up raw components from raw_metrics_cache (already loaded from result_intermediate.csv).
    # This is more robust than slicing result_intermediate.csv by position, which would
    # break if duplicate cache-hit rows shifted the row order.
    for entry in convergence_log:
        if not str(entry.get("iteration_type", "")).startswith("training_itr_"):
            continue
        key = tuple(float(entry[p]) for p in param_names)
        if key in raw_metrics_cache:
            sobol_raw_metrics.append(raw_metrics_cache[key])
    logger.info(
        f"Reconstructed {len(sobol_raw_metrics)} Sobol raw-metric rows for mid-Sobol resume."
    )

# ----------------------------------------------------------------------------------------------------------------------
# Unified Ax-managed optimization loop with resume support
# ----------------------------------------------------------------------------------------------------------------------
overall_start_time = time.time()

num_completed_trials = sum(
    1 for trial in ax_client.experiment.trials.values()
    if trial.status.is_completed
)

start_trial_number = num_completed_trials + 1

print(
    f"{Fore.YELLOW}"
    f"Completed trials already in Ax: {num_completed_trials}. "
    f"Starting from trial number {start_trial_number}."
    f"{Style.RESET_ALL}"
)
logger.info(
    f"Completed trials already in Ax: {num_completed_trials}. "
    f"Starting from trial number {start_trial_number}."
)

# --------------------------------------------------------------------------------------------------
# Important:
# no_improve_count is updated during Sobol too, but early stopping should only judge BO/SAASBO.
# Therefore, reset no_improve_count once when the BO/SAASBO phase begins.
# --------------------------------------------------------------------------------------------------
bo_patience_reset_done = start_trial_number > N_TRAIN_SOBOL + 1

# i = number of the next completed trial. A failed trial (FleetPyRunFailed) does not advance i, so it does not use up
# the trial budget, and i stays equal to (completed trials + 1) as on resume. Ax does not count failed trials towards
# the Sobol step's num_trials either, so it proposes a replacement Sobol point.
i = start_trial_number
while i <= TOTAL_TRIALS:
    # --- Sobol → BO transition: compute stds and rebuild AxClient on consistent scale ---
    # The flag-file check ensures this runs exactly once; a post-rebuild resume skips it.
    if i > N_TRAIN_SOBOL and not ax_client_rebuilt_flag_path.exists():
        if sobol_stds is None:
            compute_and_save_sobol_stds()
        ax_client = rebuild_ax_client_for_bo()

    parameters, trial_index = ax_client.get_next_trial()

    if i <= N_TRAIN_SOBOL:
        iteration_type = f"training_itr_{i}"
        stage_name = "Sobol warm-start"
    else:
        if not bo_patience_reset_done:
            no_improve_count = 0
            bo_patience_reset_done = True
            logger.info(f"Reset no_improve_count to 0 at the start of BO/SAASBO phase.")
        iteration_type = f"optimization_itr_{i - N_TRAIN_SOBOL}"
        stage_name = "Bayesian optimization"

    logger.info(f"{stage_name} trial {i}/{TOTAL_TRIALS}: {parameters}")

    try:
        value = f_total(parameters, iteration_type=iteration_type)
    except FleetPyRunFailed as e:
        # to-do item 6: do not score a trial with a missing date; mark it failed so the optimizer does not learn from it
        ax_client.log_trial_failure(trial_index=trial_index)
        log_failed_trial(trial_index, stage_name, iteration_type, parameters, e)
        n_failed = count_failed_trials()
        logger.warning(f"{Fore.YELLOW}Trial {i} (Ax index {trial_index}) marked FAILED: {e}. "
                       f"Failed trials so far: {n_failed} (limit {MAX_FAILED_TRIALS}).{Style.RESET_ALL}")
        save_live_progress(ax_client)
        if n_failed > MAX_FAILED_TRIALS:
            raise RuntimeError(f"More than {MAX_FAILED_TRIALS} failed trials (see {failed_trials_path}); "
                               f"stopping the study to check the FleetPy errors.") from e
        continue

    ax_client.complete_trial(
        trial_index=trial_index,
        raw_data={"total_negative_error": (value, None)},
    )

    update_convergence_log(
        trial_number=i,
        trial_index=trial_index,
        stage_name=stage_name,
        iteration_type=iteration_type,
        parameters=parameters,
        value=value,
    )

    save_live_progress(ax_client)

    if (
        ENABLE_EARLY_STOPPING
        and i > N_TRAIN_SOBOL
        and no_improve_count >= CONVERGENCE_PATIENCE
    ):
        print(
            f"{Fore.YELLOW}"
            f"Early stopping at trial {i}: no meaningful improvement "
            f"for {CONVERGENCE_PATIENCE} BO trials."
            f"{Style.RESET_ALL}"
        )
        logger.info(
            f"Early stopping at trial {i}: no meaningful improvement "
            f"for {CONVERGENCE_PATIENCE} BO trials."
        )
        break

    i += 1

overall_end_time = time.time()
overall_duration = overall_end_time - overall_start_time

# print(f"\n{Fore.GREEN}Total duration is {overall_duration:.2f} seconds{Style.RESET_ALL}")
logger.info(f"Total duration is {overall_duration:.2f} seconds")

# Save final convergence plots and print a compact late-stage BO improvement summary.
plot_convergence_curves()
summarize_recent_bo_improvement(window=20)

# ----------------------------------------------------------------------------------------------------------------------
# Save optimization summary
# ----------------------------------------------------------------------------------------------------------------------
df = exp_to_df(ax_client.experiment).sort_values(by=["trial_index"])
df.to_csv(cali_output_folder_path / "optimization_result.csv", index=False)

best_parameters, best_values = ax_client.get_best_parameters()

# print(f"\n{Fore.RED}Best parameters: {best_parameters}{Style.RESET_ALL}")
# print(f"\n{Fore.RED}Best objective: {best_values}{Style.RESET_ALL}")

logger.info(f"Best parameters: {best_parameters}")
logger.info(f"Best objective: {best_values}")

# ----------------------------------------------------------------------------------------------------------------------
# Save all evaluated points
# ----------------------------------------------------------------------------------------------------------------------
df_inputs = pd.DataFrame(all_inputs, columns=param_names)

df_objectives = pd.DataFrame(
    all_objectives,
    columns=["total_negative_error"]
)
df_objectives["total_error_score"] = -df_objectives["total_negative_error"]

df_total = pd.concat([df_inputs, df_objectives], axis=1)
df_total.to_csv(cali_output_folder_path / "result_old.csv", index=False)
sync_completed_trial_to_persistent_storage()  # ADDED: also back up the final result_old.csv written after the optimization loop.
# ----------------------------------------------------------------------------------------------------------------------