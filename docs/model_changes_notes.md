# Model changes from the initial commit to the Phase 6 recalibration

This note lists every change to the simulation model since the initial commit `e3bce59`, in two parts:

- **Part 1 (§1–7): up to the end of branch `phase3-dispatch`** (`d15f676`). The history is linear: Phases 0–2 were committed on `main` (up to `32c6a80`), and `phase3-dispatch` continues from there with Phase 3 (the first FleetPy code changes), Phase 4 (the objective) and Phase 5 (the recalibration, closed with trial 54).
- **Part 2 (§8–12): branch `phase6-recalibration`**, from `d15f676` to `3611b32`. It covers the Phase 6 code changes, the decisions behind the Phase 6 calibration (including which parameters were fixed and why, and the new bounds), and the result.

What is covered:
- **Counted as a model change:** FleetPy code, model inputs (network, fleet), and the settings the calibration writes before every run. The objective and the calibration search space are listed separately (§6–7, §10–11), since they change what is fitted, not the model.
- **Not covered:** analysis and plotting scripts, run folders, and docs.
- **More detail:** [plan.md](plan.md) (phases, decisions D1–D18), `docs/analysis/phase{1,2,3,4,5,6}/findings.md`, [dispatch_delay_changes.md](dispatch_delay_changes.md) and [cancellation_model_changes.md](cancellation_model_changes.md).

## Summary

| # | Change | Phase, commit | Where | Default in FleetPy | In every calibration run from Phase 5 |
|---|---|---|---|---|---|
| 1 | Operator plans with hourly link times (was 5 periods) | 0, `fed83bf` | `data/networks/example_network` | – (input data) | yes |
| 2 | Vehicles drive on the same hour's link times as the operator plans with | 1, `2c3e598` | `src/routing/NetworkBasic.py` | always on | yes |
| 3 | Link times scaled down per period (0.78–0.93) to match real speeds | 1, `6c08717` | `example_network/base/edges.csv` + hourly operator files | – (input data) | yes |
| 4 | Active fleet from the real vehicle traces, 30-min bins | 2, `7d3cf89` | `fleet_availability.py`, `data/fleetctrl/trace_availability` | – (input data) | yes |
| 5 | Rider decline: base + slope × offered wait (`base_slope`) | 3, `7093f91` | `src/demand/TravelerModels.py` | off (`cap_linear`) | yes |
| 6 | Dispatch delay: no vehicle sets off before request + delay | 3, `7093f91` | `src/fleetctrl/pooling/immediate/insertion.py` and 3 more files | off (0 s) | yes, calibrated |
| 7 | First-come pick-ups (no overtaking of queued riders) | 3, `7093f91` | `insertion.py` | off (0) | yes |
| 8 | Operator plans each stop with the rider's own stop time | 3 (switched on), `29fe3a9` | existing FleetPy option, now set by `calibration_params.py` | off | yes |
| 9 | Separate peak and off-peak dispatch delay | 6, `886a85f` | `FleetControlBase.py`, `PoolingIRSOnly.py` | off (one delay all day) | Phase 6: yes, both calibrated |
| 10 | Optional max ride time with the predicted boarding time | 6, `f6d7824` | `PlanRequest.py` | off | Phase 6: no, kept off (D7) |
| 11 | Cancellation decision with a time constant | 6, `587a55b` | `src/demand/TravelerModels.py` | off (empty = 5 s model) | Phase 6: yes, calibrated |

Changes 5–8 are written into the constant config before every run by `calibration_params.write_parameters` (`FIXED_SETTINGS`), shared by the calibration and validation scripts. Changes 9–11 go through the same writer (§9.4).

# Part 1: initial commit to the end of `phase3-dispatch`

## 1. Network travel times (Phases 0–1)

### 1.1 Hourly operator travel times (`fed83bf`)

- **Before:** the operator planned with link times from 5 periods (files loaded at 6, 8, 10, 15 and 18 h). The vehicles drove on hourly mean link times (`hr_<h>` columns of `base/edges.csv`) with a stochastic draw around them.
- **After:** `example_network` is the former `example_network_hourly`. The operator loads `operator_exp_tt.csv` every hour (`time_21600` … `time_72000`, 6:00–20:00). Each file equals the `hr_<h>` column, so planning uses the same hourly means the vehicles drive on.
- The old 5-period network is kept as `example_network_periodic` for comparison.

### 1.2 Vehicle hour aligned with the operator hour (`2c3e598`, code)

`NetworkBasic.update_network()` picked the hourly mean for the vehicles' link-time draw with `int(round(t / 3600))`. From about h:30 the vehicles drove on `hr_(h+1)` while the operator still planned with `hr_h`: 84 of the 181 update stamps (6:00–21:00) were one hour off.

- Now `floor(t / 3600)`, and `hr_6` … `hr_20` are loaded and clamped (was `hr_7` … `hr_20`), so 6:00–7:00 also matches the operator's `time_21600` file.
- Checked: vehicle hour = operator hour at all 181 stamps.

### 1.3 Link times scaled per period (`6c08717`, Phase 1, WI-4)

Real unpooled trips took 0.83 × the network's direct-route time. Real routes are only 3.7 % longer than shortest paths, so the gap is speed, not routing.

- `hr_7` … `hr_18` in `example_network/base/edges.csv` are multiplied by per-period factors, estimated on unpooled trips of the 48 calibration dates. The 12 matching hourly operator files are regenerated, so planning still equals driving.

| Hours | 7 | 8 | 9–11 | 12–13 | 14 | 15–16 | 17–18 |
|---|---|---|---|---|---|---|---|
| Factor | 0.9275 | 0.8318 | 0.8175 | 0.7798 | 0.8606 | 0.8065 | 0.8617 |

Hours 0–6 and 19–23 are unchanged. The applied factors are recorded in `example_network/tt_scaling_factors.csv`, and the unscaled means remain in `example_network_periodic`. Scripts: `docs/analysis/phase1/` (`apply_tt_factors.py` always starts from the unscaled reference).

- **Effect** (trial 32): the ride-time error on trips the real operator served unpooled went from +22 % / +21 % to +2.4 % / −1.1 %.
- **Per-hour factors were tested and not adopted** (`1b982ef`, `docs/analysis/phase1/factor_options.md`): equivalent on the 15 validation dates, so the 7 per-period factors stay.

## 2. Supply: active fleet from the vehicle traces (`7d3cf89`, Phase 2, WI-1)

- **Before:** the active fleet per hour 7–18 was the number of vehicles with at least one pickup in that hour (`data/fleetctrl/77_unique_vehid`).
- **After:** availability from the real vehicle traces in 30-min bins (`data/fleetctrl/trace_availability/{day}/{date}.csv`, 63 dates, built by `docs/analysis/phase2/build_availability.py`):
  - busy time runs from the pickup minus the approach drive (empty miles at 27 km/h, capped at 20 min) to the dropoff;
  - the shift runs from the earliest to the latest busy time or service evidence (declined or cancelled offers assigned to the vehicle);
  - a break (not available) is an idle stretch of more than 20 min with at least one `Seat Unavailable` refusal in it.
- `fleet_availability.py` writes FleetPy's active-fleet file from these, shared by the calibration and validation scripts. `source="counted"` reproduces the old input.
- **Effect:** effective vehicle-hours are 0.947 of the counted ones, with most of the reduction at the shift edges (hour 7: 6.7 → 5.5 vehicles; hour 18: 8.8 → 6.8). It did not produce the real peak rejections or waits (`docs/analysis/phase2/findings.md`).

## 3. FleetPy code added in Phase 3 (`7093f91`)

All three are switches, off by default, so FleetPy with the default config behaves as before. Constants are in `src/misc/globals.py`; config rows were added to `studies/example_study/scenarios/constant_config_depot_cali_sc_1.csv`.

### 3.1 Rider decline model `base_slope` (`TravelerModels.py`, WI-2)

- **Original rule (`cap_linear`, still the default):** P(decline) = 0 below `rider_service_decline_wait_upper`, rising linearly to 1 at `op_max_wait_time`. So the decline depended on the operator's wait cap.
- **New rule (`rider_decline_model = base_slope`):** P(decline) = min(`rider_decline_max`, `rider_decline_base` + `rider_decline_slope_per_min` × offered wait in minutes), independent of the operator's cap. It applies to riders with one offer who are not no-shows, when `stochastic_rider_service_decline` is on.
- **Why:** real declines rise only slowly with the offered wait (about 20 % at 9 min, about 27 % at 20–25 min). The config defaults are the real fit, 0.136 + 0.0068 per minute, maximum 1.

### 3.2 Dispatch delay `op_dispatch_delay` (WI-2)

- **Rule:** no vehicle may set off towards a new rider's pickup before request time + delay. In the insertion, this becomes an earliest pickup time of max(earliest pickup, request + delay + travel time from the stop before the pickup). The vehicle waits at the pickup instead of setting off late, which gives the same pickup time.
- **Code:** `FleetControlBase.py` (reads the row), `PoolingIRSOnly.py` (sets `PlanRequest.t_depart_earliest`), `PlanRequest.py`, and `insertion.py` (`earliest_pickup_with_dispatch_delay`, used in `simple_insert` and `single_insertion`).
- **Why:** in the real data a free vehicle takes a fixed 7.1 min plus 1.7 min per mile to reach the rider; in the simulation the fixed part was 1.8 min.
- **Detail:** [dispatch_delay_changes.md](dispatch_delay_changes.md). The peak / off-peak split came later, on `phase6-recalibration`.

### 3.3 First-come pick-ups `op_fifo_pickups` (`insertion.py`)

- **Rule:** with `op_fifo_pickups = 1`, a new rider's pickup may join the stop of the last planned pickup or come after it, never before. Drop-offs can still be interleaved.
- **Why:** the real operator overtakes only about 9 % of queued riders; FleetPy's free insertion overtook about 36 %.
- **Caveat:** strict first-come gives 0 % overtaken. The real operator reorders occasionally, which is not modelled.

## 4. Settings switched on in every run (`calibration_params.FIXED_SETTINGS`, `29fe3a9`)

From Phase 5 on, `calibration_params.write_parameters` writes the Phase 3 structure into the constant config before every calibration and validation run:

| Row | Value | Effect |
|---|---|---|
| `rider_decline_model` | `base_slope` | §3.1 |
| `op_fifo_pickups` | 1 | §3.3 |
| `insertion_with_heterogenous_PUDO_duration` | TRUE | the operator plans each stop with the rider's predicted stop time instead of the constant `op_const_boarding_time` |

The third row is an option FleetPy already had in `e3bce59`; only switching it on is new. Some details:

- **Predicted stop time:** a noisy copy of the rider's boarding time in the demand file (a random draw with the right distribution, not the rider's recorded time; [det_vs_full/findings.md](analysis/det_vs_full/findings.md) §10), with a relative error of up to `max_rel_error_black_box_PUDO_duration` = 65.6 %. A Phase 5 test of 0–100 % found no effect, so it is kept and not calibrated. Alighting is a constant 30 s in the data.
- **Why it matters for pooling:** before Phase 3 the operator planned every stop at the calibrated `op_const_boarding_time` of 160 s, about three times the real mean boarding time (52 s). Every extra stop looked about three times too expensive, so the simulation pooled 5 % of trips against 35 % real. With per-rider stop times and a larger detour factor, pooling matched the real share (Phase 3 findings §1, §12).
- **Changed role of `op_const_boarding_time`** (calibrated as `const_PUDO_duration`): it no longer sets the planned stop time, only the constant part of the ride-time allowance: max ride time = (1 + `op_max_detour_time_factor` / 100) × (direct time + `op_const_boarding_time`).

`op_dispatch_delay` (§3.2) is not a fixed setting: it is calibrated (§7).

**The Phase 3 setting on the 15 validation dates** (`base_slope`, per-rider stop times, first-come pick-ups, 60 s delay, cancellation lower bound 1400 s; Phase 3 findings §12), compared with the Phase 2 model:

| | Real | Phase 2 | Phase 3 |
|---|---|---|---|
| Rejected % | 5.3 | 1.8 | 2.9 |
| Declined % | 23.4 | 20.5 | 25.1 |
| AM / PM / off-peak wait, s | 1057 / 1125 / 794 | 836 / 867 / 692 | 1001 / 1038 / 795 |
| Pooled share % | 35.5 | 6.9 | 34.1 |
| Ride-time error, all trips % | | −12.4 | −2.9 |

Rejections stayed at about half the real rate. That gap was carried into Phases 5 and 6.

## 5. What did not change on `phase3-dispatch`

- **The cancellation ("diffusion") model code** is unchanged from `e3bce59`; only its parameter bounds changed (§7). Its code change, the time constant, came on `phase6-recalibration` ([cancellation_model_changes.md](cancellation_model_changes.md)).
- **The stochastic link-time draw** (the 6 `CV_group_*` coefficients of variation, peak / off-peak by road group) is unchanged. A Phase 5 test found the objective barely responds to them.
- **Demand input files** are unchanged.

## 6. Objective (Phase 4, `c54d777`; not a model change)

The energy score changed in two ways (`calibration_kpis.py`, `OBJECTIVE_SCALING = "fixed"`):

1. **Scaling.** Each KPI error was divided by the real across-date SD per weekday; it is now divided by a fixed tolerance in the KPI's own unit (`KPI_SCALES`). The weekday SD let a 300 s peak-wait error count as about one unit, so the heavy dates barely stood out.
2. **Three KPIs added:**
   - `wait_p90_peak`: 90 % quantile of the peak wait;
   - `peak_rejected_pct`: rejections in the AM and PM peak windows;
   - `pooled_pct`: share of trips overlapping another trip on the same vehicle.

The 10 KPIs and their tolerances: rejected % 2.0, declined % 3.0, rides per veh-rev-h 0.2, AM / PM / off-peak wait 90 s each, cancelled % 2.0, p90 peak wait 150 s, peak rejected % 4.0, pooled % 5.0. The real KPI files in `output_for_calibration/real_data` gained the three new columns. Phase 0 (`60c52e2`) had earlier added `actual_travel_time` and removed the per-ODT-bin columns.

## 7. Calibration search space and the final Phase 5 setting

**Search space changes (`29fe3a9`, Phase 5; 18 parameters):**

| Parameter | Before | Phase 5 |
|---|---|---|
| `decline_wait_time_bound_upper` (the `cap_linear` threshold) | 400–1200 s | removed (inert under `base_slope`) |
| `rider_decline_base` | – | 0.05–0.25 |
| `rider_decline_slope_per_min` | – | 0–0.015 |
| `rider_decline_max` | – | 0.3–1.0 |
| `op_dispatch_delay` | – | 0–300 s |
| `diffusion_wait_time_bound_lower` | 400–1200 s | 400–2000 s, with the Ax constraint ≤ `op_max_wait_time` |

The other parameters kept their earlier bounds:
- `op_max_wait_time`, `op_detour_time_factor` and `const_PUDO_duration` (30–300 s);
- the cancellation window, threshold, variance and no-show wait;
- the 6 CVs.

The Sobol step was also seeded (`60c52e2`), so the warm-start points are reproducible.

**Final Phase 5 setting: trial 54** (user, 2026-11-21, plan.md D16):

| Group | Values |
|---|---|
| Operator | `op_max_wait_time` 2102 s, `op_detour_time_factor` 51.2, `const_PUDO_duration` 30 s, `op_dispatch_delay` 124 s |
| Decline | base 0.25, slope 0, max 0.87 (the calibration flattened the slope; the real data support about 0.0075 per minute) |
| Cancellation | lower bound 1513 s, upper bound = `op_max_wait_time`, window 200 s, variance 0.5, threshold 30, no-show wait 200 s |
| CVs, peak / off-peak | group 1: 0.05 / 0.05; group 2: 0.05 / 0.10; group 3: 0.30 / 0.20 |

Trial 54 scores 3.138 on the 48 calibration dates and 2.674 on the 15 validation dates. Its open issues, passed to Phase 6 (Phase 5 findings §7–10):
- rejections still low (−0.8 points, −2.1 at the peaks);
- off-peak waits too long (+77 s on the validation dates, from the single all-day dispatch delay);
- cancellations decided within seconds (median 4.5 s against 180 s real);
- the across-date SD check failed for 6 of 10 KPIs.

# Part 2: branch `phase6-recalibration`

## 8. Why Phase 6, and what it started from

The branch starts from `d15f676`, the Phase 5 model with trial 54 as the final setting (§7). The decisions for the next calibration were taken on 2026-11-21 and revised on 2026-11-22, before the launch (plan.md D5–D18). Phase 6 aimed at four problems of trial 54:

| Problem in trial 54 (15 validation dates) | Phase 6 answer | Decision |
|---|---|---|
| Off-peak waits +77 s too long, caused by the single all-day dispatch delay | separate peak and off-peak delays | D15 |
| Cancellations decided within seconds (median 4.5 s against 180 s real) | slower cancellation decision, with a calibrated time constant | D18, D9 |
| Decline slope flattened to 0 by the calibration, though the real data show one | slope fixed at the refitted real value; only the base calibrated | D8 |
| 18 free parameters, several not identified by the objective | 9 free parameters; the rest fixed | D5, D7, D13 |

All Phase 6 code changes are switches, off by default. With the new config rows empty, the model is the Phase 5 model. A Phase 5 parameter set rerun on this branch reproduces its Phase 5 KPIs exactly, on all 5 seeds (Phase 6 findings §1, T1).

## 9. FleetPy code added in Phase 6

### 9.1 Peak and off-peak dispatch delay (`886a85f`, D15)

- **Rule.** If `op_dispatch_delay_offpeak` is set, `op_dispatch_delay` applies to requests made inside the peak windows and `op_dispatch_delay_offpeak` to all others. If it is unset, one delay applies all day, as in Phase 3–5.
- **Peak windows:** `op_dispatch_delay_peak_windows`, "start-end start-end" in seconds of the day. Phase 6 uses `28800-36000 54000-64800`, the AM 8–10 h and PM 15–18 h KPI windows, so the delay windows match the windows the objective scores. Space-separated, because FleetPy's config reader turns "a;b" into per-operator values. Setting the off-peak delay without windows raises an error.
- **Code:** `FleetControlBase.dispatch_delay_for(rq_time)` picks the delay by request time; `PoolingIRSOnly` uses it to set `PlanRequest.t_depart_earliest`. The insertion rule of §3.2 is unchanged.
- **Why** (D15): Phase 5 tested trial 54 with a 60 s delay instead of 124 s. The off-peak wait bias fell from +77 to +15 s, but the peak waits fell too (AM −12 → −43 s, PM −33 → −58 s), and the score stayed the same (2.652 against 2.674). A single delay only trades off-peak against peak waits, so the calibration settled in between.
- **Real-data check** (Phase 6 findings §4, 2026-11-25): riders served by a free vehicle wait a fixed 8.2 / 8.4 min at the AM / PM peaks against 6.5 min off-peak. So the real fixed delay is longer at the peaks, which supports the split.
- **Detail:** [dispatch_delay_changes.md](dispatch_delay_changes.md).

### 9.2 Optional max ride time with the predicted boarding time (`f6d7824`, D7; kept off)

- **Switch:** `op_max_trip_time_with_predicted_boarding`. With 1, and per-rider stop times on, the maximum ride time uses the rider's predicted boarding time instead of the constant `op_const_boarding_time`. Default 0, the original behaviour.
- **Code:** `PlanRequest.py`. The predicted boarding and alighting times are now drawn before the maximum ride time is computed (they were drawn after it), so both can use the same draw. With the switch off this changes nothing: the regression test reproduces the Phase 5 KPIs exactly.
- **Why it was built:** with per-rider stop times on (§4), the constant only set the ride-time allowance, and Phase 5 pushed it to its 30 s lower bound. Using the predicted boarding in the allowance would have been consistent with the stop planning.
- **Why it is off** (D7, revised 2026-11-22): see §10.

### 9.3 Cancellation decision with a time constant (`587a55b`, D18)

- **Switch:** `decision_time_constant` in seconds. Empty = the Phase 5 model (`decision_feedback_rate` 0.99 at the 0.05 s step), unchanged.
- **Problem:** the decision state settled within about 5 s. Riders therefore cancelled either within seconds (threshold below about 100; trial 54: median 4.5 s, 84 % within 60 s) or all at the window end (threshold above about 100). Real cancellations are spread out: median 180 s, 40 % within 60 s, 22 % after 600 s.
- **New model** (`TravelerModels._decision_model_time_constant`):
  - rate = 1 − step / time constant, so the state moves over minutes instead of seconds;
  - the state still settles at 100 × offer quality, so the thresholds (± `decision_threshold`) and the end-of-window cut (−7) keep their meaning for every time constant;
  - the noise is scaled so that `random_term_variance` keeps its Phase 5 meaning (stationary SD 7.09 × √variance);
  - each 10 s simulation step is computed as one vectorised block (`scipy.signal.lfilter`), so slow decisions add no run time.
- **Check:** at a 5 s time constant it equals the Phase 5 model in distribution. On 2 validation dates with trial 54's values, a 120–250 s time constant moved the median cancellation from 4.5 s to about 105 s (real 180 s on those dates), with no run-time cost.
- **Detail:** [cancellation_model_changes.md](cancellation_model_changes.md).

### 9.4 Config rows and the structure writer (`52a8ac9`, `2d4f42d`)

- **New constant-config rows**, all empty or 0 by default: `op_dispatch_delay_offpeak`, `op_dispatch_delay_peak_windows`, `op_max_trip_time_with_predicted_boarding`, `decision_time_constant`.
- **`calibration_params.FIXED_SETTINGS`** now also writes the peak windows and sets the D7 switch to 0.
- **`calibration_params.CONFIG_ROWS`** adds the off-peak delay and the time constant.
- **Backward compatibility:** a parameter set without these values (Phase 5 and earlier) gets the peak delay off-peak too, and an empty time constant. So `vali_script_sc_3.py --study <Phase 5 study> --params 54` still runs the Phase 5 model.
- **`fixed_params.json`:** the calibration script writes the fixed parameters to the study folder, and `vali_script_sc_3.py` reads them, so a validation run rebuilds the full parameter set from the calibration log (`76050e3`).

## 10. Decisions and their reasons

Taken by the user on 2026-11-21, revised on 2026-11-22 before the launch. Full text in plan.md.

| # | Decision | Reason |
|---|---|---|
| **D5** | **Fix the 6 travel-time CVs** at trial 54's values (peak / off-peak: group 1 0.05 / 0.05, group 2 0.05 / 0.10, group 3 0.30 / 0.20). | They barely move the objective, yet took 6 of 18 search dimensions; among near-equal trials they flipped between their bounds (groups 1–2 peak at 0.05 in trial 54, 0.70 in trial 55), so the objective cannot place them. To do after Phase 6: test the calibrated model with all CVs at their upper bounds. |
| **D6** | **No change** to the 5-min travel-time redraw. | With the CVs fixed low, the redraw effect (vehicles on slow draws finishing at the next, faster draw) was not measurable in Phase 5. |
| **D7** | **Max ride time with the constant, fixed at 30 s**; the D7 switch stays in the code, off. Max ride time = (direct time + 30 s) × (1 + `op_detour_time_factor` / 100). | The first choice (2026-11-21) was the predicted boarding in the allowance, but it halved the rejections at trial 54's other values (3.9 → 1.9 %; Phase 6 findings §1), and rejections were already too low. Reverted: Phase 5 put the constant at its 30 s lower bound in 9 of the 10 best trials, so fixing it at 30 s loses little, and the detour factor (lower bound widened to 15) can tighten the allowance further. This is also how the original FleetPy branch builds the maximum ride time. **Revised for the recalibration (user, 2026-12-16):** one calibrated constant for the planned pickup and the maximum ride time ([det_vs_full/findings.md](analysis/det_vs_full/findings.md) §10). |
| **D8** | **Decline slope fixed at 0.0075 per minute, `rider_decline_max` fixed at 1.0; only the base calibrated, in 0.05–0.20.** | Phase 5 always flattened the slope to about 0 (all 10 best trials at the base's 0.25 bound, slope ≤ 0.0006), because the objective sees only the total decline %. Refitted on the sim's own offered waits, the real declines give a slope of 0.0076–0.0085 and a base of 0.09–0.11. With this slope and a base ≤ 0.20 the maximum never acts. Peak vs off-peak decline is checked in the validation only: per date it is too noisy for the objective (about 140 AM-peak offers). |
| **D9** | **Cancellation window fixed at 1800 s.** | With the slowed model (D18) the window is a cut-off only; the time constant and threshold set the timing. 1800 s covers 97 % of real cancellations. Earlier versions: fixed at 1200 s (2026-11-21), then calibrated in 30–600 s (2026-11-22); Phase 5 used 30–200 s and pressed against 200 s. A 1200 s window cost no run time in the local tests. |
| **D10** | **No warm start**: a fresh calibration, 25 Sobol + 40 BO trials. | User's choice; plan.md records no further reason. The alternative was to attach trials 54, 59 and the hand setting as starting trials, which would have guaranteed a result no worse than them. Several of their values lay outside the new bounds and fixed values anyway (D8, D13). |
| **D11** | **Keep the 10 KPIs**, `pooled_pct` included. | The pooling overshoot that motivated removing it had mostly gone in trials 54 / 55 / 59 (+1.6 / −1.1 / +2.0 points). A 9-KPI score would also have been on a different scale, so older runs would have needed rescoring to compare. |
| **D12** | **Across-date SD check with one seed per date** (`vali_compare_sc_3.py --sd seed`, the default; the old 5-seed check stays as `--sd mean`). | Each real date is one draw with its own noise; a 5-seed mean removes most of the sim's draw noise, so the old check read the sim as too flat. |
| **D13** | **New bounds:** `op_max_wait_time` 1700–2700 s, `op_detour_time_factor` 15–70, `diffusion_wait_time_bound_lower` 1000–1900 s (with the Ax constraint ≤ `op_max_wait_time`), `decision_threshold` 10–100 (via D18), `random_term_variance` 0.5–5. **`no_show_wait_time` fixed at 200 s.** | The ranges were narrowed around where Phase 5's best trials settled (max wait 2031–2217 s, detour 49–55, lower bound 1486–1713 s), but left wide enough to move. The detour factor's lower bound went from 30 to 15 because, with the constant fixed at 30 s, it is the only knob on the ride-time allowance. The no-show wait flipped between 20 and 200 s among near-equal trials, so the objective cannot place it. The variance stays calibrated: with the longer window, Phase 5's preference for 0.5 need not carry over, and cancellations that vary too much across dates argue for more noise. |
| **D14** | **Open:** hard days are too mild (peak p90 wait 70–150 s low and too flat across dates). | No model element makes a whole day slower or shorter of vehicles. Handled separately from Phase 6; meanwhile the peak dispatch delay is kept in a narrow range (D15), so it cannot stand in for the missing load. |
| **D15** | **Separate peak and off-peak delays**, peak 60–200 s, off-peak 0–120 s. | §9.1. The peak range is narrow (60–200 s instead of 0–300 s) because a long peak delay would only lengthen peak waits and could hide the D14 gap. |
| **D17** | **Open:** rides per veh-rev-h about 0.2 high in every setting. | No parameter moves it much; probably how real revenue hours are counted, or vehicles in the fleet file that are not in service. |
| **D18** | **Slow the cancellation decision (option 2)**: `decision_time_constant` calibrated in 30–600 s, `decision_threshold` narrowed to 10–100, window fixed at 1800 s. | §9.3. Option 1 (launch unchanged) would only choose between "immediate" and "all at the window end", neither real. Option 3 (a timing KPI in the objective) was declined: it would change the objective's scale. The threshold's upper bound came down from 300 to 100 because the state settles at 100 × offer quality: above 100 only noise reaches the threshold. Timing is checked in the validation instead. |

D16 (choose Phase 5's final setting by validation) is the Phase 5 decision that picked trial 54 (§7). The same practice was applied in Phase 6.

## 11. The Phase 6 calibration setup

Study `calibration_sc_3_phase6-recalibration_Nov_22nd_no_tt_obj_claude`, launched on the HPC on 2026-11-22 (job 59933213, from commit `9c6fa7f`). It uses the objective of §6, unchanged (10 KPIs, fixed tolerances), and the 48 calibration dates.

**Free parameters (9; Phase 5: 18):**

| Parameter | Bounds | Phase 5 bounds | Decision |
|---|---|---|---|
| `op_max_wait_time` | 1700–2700 s | 1300–3000 s | D13 |
| `op_detour_time_factor` | 15–70 | 10–100 | D13, D7 |
| `diffusion_wait_time_bound_lower` | 1000–1900 s, ≤ `op_max_wait_time` | 400–2000 s | D13 |
| `decision_time_constant` | 30–600 s | – (new) | D18 |
| `decision_threshold` | 10–100 | 30–170 | D18 |
| `random_term_variance` | 0.5–5 | 0.5–5 | D13 |
| `rider_decline_base` | 0.05–0.20 | 0.05–0.25 | D8 |
| `op_dispatch_delay` (peak windows) | 60–200 s | 0–300 s (all day) | D15 |
| `op_dispatch_delay_offpeak` | 0–120 s | – (new) | D15 |

**Fixed parameters** (`FIXED_PARAMS`, also in `fixed_params.json`):

| Parameter | Value | Phase 5 | Decision |
|---|---|---|---|
| `max_cancel_decision_time` | 1800 s | calibrated 30–200 s | D9 |
| `no_show_wait_time` | 200 s | calibrated 20–200 s | D13 |
| `rider_decline_slope_per_min` | 0.0075 | calibrated 0–0.015 | D8 |
| `rider_decline_max` | 1.0 | calibrated 0.3–1.0 | D8 |
| `const_PUDO_duration` | 30 s | calibrated 30–300 s | D7 |
| 6 `CV_group_*` | trial 54's values | calibrated | D5 |

**Fixed structure** (`FIXED_SETTINGS`): `base_slope` decline, per-rider stop times, first-come pickups (all from Phase 3), the D7 switch off, and the peak windows `28800-36000 54000-64800`.

**Acceptance checks** (plan.md, Phase 6 row):
- peak-wait bias below 80 s;
- across-date SD within 30 % of real for more KPIs than trial 54 (6 of 10 failing);
- score no worse than trial 54 on the 15 validation dates (2.674);
- cancellation times reported against real;
- declines by period reported against real, with the peaks declining more than the off-peak.

## 12. What the Phase 6 calibration did with the new structure

The calibration finished all 65 trials on 2026-11-27. Full results in [phase6/findings.md](analysis/phase6/findings.md) §5–7.

- **Scores.** The best calibration score is trial 43 (2.709); the best validation score is trial 65 (2.287), tied with trials 49 (2.319) and 38 (2.326). Trial 65 beats trial 54 by 0.39 ± 0.16 on the validation dates (11 of 15 dates). **Recommended Phase 6 setting: trial 65** (decision open). It meets the acceptance checks: peak-wait bias −33 / −42 s, 4 of 10 KPIs failing the SD check (trial 54: 6), and peaks declining more than the off-peak. Its cancellation timing, which the checks only ask to report, is far from real (below).
- **Off-peak delay (D15): works as intended.** Across the eight validated trials, the off-peak wait bias rises with the off-peak delay: −10 to +9 s at 0–1 s, +20 s at 15 s, +41 s at 45 s, +68 to +88 s at 120 s. The three trials at 120 s are the three worst on validation. The calibration score barely responds to it (Spearman −0.02), so the validation, not the calibration, picks it.
- **Peak delay: at its 60 s lower bound** in 31 of the 40 BO trials and in all 10 best trials (Spearman +0.69 with the score). The calibration wants the peak delay shorter than the off-peak one, the opposite of the real data (§9.1). This is model compensation, not slower off-peak drivers.
- **Cancellation timing (D18): not solved.** The optimizer pushed the threshold to its 100 upper bound, the noise to its 0.5 lower bound and the time constant to its 600 s upper bound. Together they make the model "cancel if still waiting at 30 min": in trials 43, 49, 57 and 65, 88–99 % of cancellations fall at the window end and none before 900 s (real median 180 s), and the cancellation share is 1.8–2.9 points low. The objective has no timing KPI, and late-deciding riders keep vehicles busy, which helps the other KPIs.
- **Decline slope (D8):** with the slope fixed, all validated trials decline more at the peaks than off-peak, as the real data do. Trial 65: 25.8 / 25.3 % at the AM / PM peaks against 21.6 % off-peak (real 23.7 / 25.6 / 22.2 %).

**Open for a later setup:**
- **Cancellation timing:** a timing KPI in the objective, or bounds on both `decision_threshold` and `decision_time_constant`. A threshold cap alone is not enough: at a 600 s time constant, a threshold of 40 still allows no cancellation before about 300 s.
- **Delay order:** require peak ≥ off-peak, for example peak = off-peak + an extra delay ≥ 0.
- **Off-peak wait on the calibration dates:** why the calibration score does not see the off-peak delay.
- **D14 and D17** (above), and the CV upper-bound test from D5.
