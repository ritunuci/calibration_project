# Recalibrating the full model, and a hazard model for cancellations

**Status, 2026-12-24: recalibrations and validation done; no difference** between the full model (with the hazard model) and the deterministic model, by the 10-KPI rule and by the bin test (§6; [findings.md](findings.md) §12). Both D19 studies ran all 65 trials. §7 keeps an option to improve the hazard model's timing for a later recalibration (2026-12-28, not decided). Background: on 2026-12-17 the full model was to be recalibrated with the hazard model (user decision), on the branch `hazard-recalibration`, which starts from `deterministic-model`; the model code was built and checked first (§5).

**2026-12-18: restart with D19** (user decision). The simulated wait KPIs now end at the end of the rider's own boarding stop, cut to the minute, as the real pickup stamps do (D19 in `docs/plan.md`). The study launched from `236c9e3` (`calibration_sc_3_full_hazard_Dec_17th_no_tt_obj_claude`) used the old rule and is replaced by `calibration_sc_3_full_hazard_D19_Dec_18th_no_tt_obj_claude`. The deterministic model is recalibrated with D19 as well, so that the two stay comparable: `calibration_HPC_sc_3_deterministic_D19_tmpdir.sub`, study `calibration_sc_3_deterministic_D19_Dec_18th_no_tt_obj_claude` (same free parameters and bounds as the Dec 8th deterministic study, but seed block 1 as in the full_hazard study). Both jobs run from the same clone.

§4 has the current plan: what was decided, the fitted values and the test results. §1-3 are the earlier notes of 2026-12-14 to 16, kept for the reasoning. Where they differ from §4, §4 applies.

Background: [findings.md](findings.md). The deterministic model scores better on validation (1.911 against 2.287 for full trial 65; 1.959 against 2.375 with new seeds). Two things explain it (findings §5): the full model's cancellation part, and two settings the full model could not use in the same way (the stop time per pickup, and the peak dispatch delay).

## 1. Starting point: quick tests on trial 65 (2026-12-13/14)

Every test ran on the 15 validation dates × 5 seeds, each in its own copy of the repo. The repo's input files were checked by md5 before and after each run. The scores in this table use the seeds 42–46 on every date.

| Run | What changed | Score (10 KPIs / 9 without cancelled %) | Paired against full 65 | Paired against det 40 |
|---|---|---|---|---|
| full 65 | — | 2.287 / 2.066 | | |
| T-a | cancellation → the deterministic coin (7.997 %, cancel at request time + 0.5 × offered wait) | 2.676 / 2.608 | −0.39 ± 0.39, no difference | det better (+0.77 ± 0.25) |
| T-b | +25 s extra stop time per pickup | 2.290 / 2.095 | equal | no difference (+0.38 ± 0.22) |
| T-c | T-a and T-b together | 3.029 / 2.951 | no difference (−0.74 ± 0.42, 1.8 SE) | det better (+1.12 ± 0.29) |
| **T-a2** | **T-a with the wait cap at 2060 s** (det 40's value) | **2.103 / 2.010** | no difference (+0.18 ± 0.18) | no difference (+0.19 ± 0.11, 1.8 SE); **new seeds: det better (+0.30 ± 0.11, 2.7 SE, 12/15)** |
| T-d | the full model at det 40's settings, with the coin and +25 s | 2.139 / 2.065 | no difference | det better (+0.23 ± 0.10, 2.4 SE, 11/15) |
| det 40 | — | 1.911 / 1.848 | | |

Rerun with new seeds, different on every date (findings §8):

| Run | Score (10 KPIs / 9 without cancelled %) | Paired against full 65 | Paired against det 40 |
|---|---|---|---|
| full 65 | 2.375 / 2.156 | | det better (+0.42 ± 0.19, 2.1 SE, 11/15) |
| T-a2 | 2.262 / 2.175 | no difference (+0.11 ± 0.19) | det better (+0.30 ± 0.11, 2.7 SE, 12/15) |
| T-a2, random travel times off | 2.105 / 2.023 | no difference (+0.27 ± 0.14, just under 2 SE) | no difference (+0.15 ± 0.11) |
| det 40 | 1.959 / 1.865 | | |

T-a, T-b, T-c and T-d were not rerun.

What the tests show:
- **The cancellation model and the wait cap (`op_max_wait_time`) have to be calibrated together.** Trial 65's diffusion model removes riders whose waits grow long (they cancel at the 1800 s window end). With the coin, the 2395 s cap lets those long waits through: served waits over 2100 s are 6.2 % in T-a, against 0.2 % for full 65, 0.6 % for det 40 and 2.3 % real (seed 42). With the cap at 2060 s (T-a2), this tail goes away.
- **T-a2 is not a proven improvement.** With the seeds 42–46 it looked level with det 40. With new seeds det 40 is better, and T-a2 is no different from full 65. Its main error is rejections: +1.5 points overall and +2.4 at the peaks (+2.1 and +3.1 with new seeds). The cap is now too tight for the full model, so the best cap probably lies between 2060 and 2395 s.
- **The extra stop time adds nothing clear** (T-b ≈ full 65, T-d ≈ T-a2).

**No-show bug** (found in T-a2, 2024-04-30): the coin cancelled a no-show rider while the vehicle was waiting for them in a locked boarding leg. FleetPy then stopped with `AssertionError: assign_vehicle_plan(): Trying to assign new VRLs instead of a locked VRL`. The fix makes `cancel_later_request_removal` skip no-show riders, as the diffusion model already does. It is needed only in the full model. **User decision: the fix goes with the full-model recalibration on `phase6-recalibration`, and is not merged into `deterministic-model`.**

## 2. Recalibration plan (full model), notes before the decision

### 2.1 Model changes (on `phase6-recalibration` only)
- **Cancellation model:** the coin or the hazard model (§3). Decision 1.
- **No-show fix** (§1). It is needed with the coin. The hazard model would have the guard built in.
- **Planned stop times (decided, user 2026-12-16):** the operator plans every pickup at `const_PUDO_duration` instead of the rider's drawn time ± 65.6 %. The same constant is used in the maximum ride time, (direct time + constant) × (1 + detour factor / 100), as in the deterministic model. Vehicles still stop for the demand file's time.
  - Drop-offs planned at 30 s, as in the deterministic model (suggested). The existing switch (`insertion_with_heterogenous_PUDO_duration` = FALSE) plans drop-offs at the constant too, so this needs a small code change (findings §10): keep the switch TRUE and, with a new config row, set the predicted boarding to the constant and the predicted drop-off to its real 30 s in `PlanRequest.py`.
  - `max_rel_error_black_box_PUDO_duration` is then no longer used.
- **Extra stop time per pickup** (`extra_boarding_time`): added to the boarding time in the demand file; 0 = no change. This is already written in the scratchpad copies (`TravelerModels.py` after the boarding-column read, plus a row in `calibration_params.py`).
- **A new model variant** (e.g. `full_v2`) in `MODEL_SETTINGS`. `full` stays as it is, so the Phase 6 runs can still be reproduced.

### 2.2 Free parameters (5 without `extra_boarding_time`, 6 with it; the deterministic calibration had 6)

| Parameter | Bounds | Why |
|---|---|---|
| `op_max_wait_time` | 1700–2700 s | The key one: it balances waits against rejections (T-a, T-a2) |
| `op_detour_time_factor` | 15–70 | as in Phase 6 |
| `rider_decline_base` | 0.05–0.20 | as in Phase 6 |
| `op_dispatch_delay` (peak) | 30–200 s | To-do item 1: the 60 s lower bound held the full model back (Decision 2) |
| `const_PUDO_duration` | 30–120 s (suggested) | **Free, decided by the user (2026-12-16).** Planned pickup stop and constant in the maximum ride time. The upper bound stays below the 160 s that suppressed pooling before Phase 3 |
| `extra_boarding_time` | 0–60 s | Only if kept (Decision 3); the quick tests showed no clear benefit |

**Reading the calibrated constant:**
- In the test at trial 65's settings, the score barely responded between 52 and 120 s (findings §10), so the calibrated value may be only loosely determined. Check with 52 s on the best trial.
- It mostly moves pooling, which the detour factor moves too, so the two can trade off against each other.
- It is not comparable with the deterministic model's 64–77 s. There the constant is also the actual stop time.
- With constant planning, rejections start about 2 points too low at trial 65's settings. The constant recovers only about 0.4 of that, so the wait cap has to do most of it.

Fixed: the off-peak delay at 0 s (both calibrations pushed it there); the decline slope, the CVs and the no-show wait as in Phase 6. With the hazard model, see §3.4 for its parameters.

### 2.3 Before the launch (local, in copies)
- Regression check: rerun T-a2 with the committed code and the old stop planning. It must reproduce 2.103 (seeds 42–46).
- Planned stop times: log one date. Pickups must be planned at the constant and drop-offs at 30 s, while vehicles stop for the demand file's time. With the old random draws kept and thrown away, as in the test, trial 65 at 52 s must reproduce 2.541 (new seeds).
- Default check: one date with `extra_boarding_time` = 0. It must give output identical to a run without the row.
- With the hazard model: the tests in §3.6 first.

### 2.4 HPC launch and validation
- Seeds: suggested, different seeds on each date in both calibration and validation (findings §8). Not decided. The scores would then not be directly comparable with the earlier calibrations.
- New study: the same 48 dates, 5 seeds, 10-KPI objective, 25 Sobol + 40 BO trials, Ax seed 42. A failed date is retried once, then the trial is marked failed (`FLEETPY_RETRIES`).
- About 6,800 s per trial, so about 5 days.
- Validate the top 3 trials on the 15 validation dates against det 40 / 32 / 37, using the agreed decision rule. Add the cancellation-timing and rider-level checks (findings §6) to the report.

### 2.5 Open decisions
1. **Cancellation model:** the coin (tested in T-a2, no new FleetPy code, the same as the deterministic model) or the hazard model (§3; responds to the wait as real riders do, but needs new code and tests first). The case for the coin is weaker since the new-seed rerun of T-a2 (§1). Suggested: test the hazard model (§3.6) before choosing.
2. **Lower bound for the peak delay:** 30 s (suggested), 0 s, or keep 60 s.
3. **Extra stop time:** leave it out (suggested since 2026-12-16: the quick tests showed no clear benefit, and `const_PUDO_duration` is now free), or keep it as a sixth free parameter. It is the only one of the two that changes how long vehicles actually stop.
4. **The deterministic model:** recalibrate it with the same updates, or keep trial 40 / 32 / 37. Suggested: keep them. It already has the coin and an off-peak delay of 0, its peak delay landed inside the range, and its stop time is already free. With the hazard model the question opens again: should the deterministic model get the hazard model too?

## 3. The hazard model, notes before it was built

### 3.1 Why
Findings §6 compares real riders with both cancellation models:

| | Real | Deterministic coin | Diffusion (trial 65; C1/C2 similar) |
|---|---|---|---|
| Cancels at short waits (5–10 min) | 5–6 % | yes (about 9 %) | hardly (2–3 %) |
| Response to the wait (odds ratio per +5 min) | **1.24–1.29** | none (about 0.97) | far too steep (about 2.0): close to a hard cut-off at about 35 min |
| Cancelled within 60 s of the request | **40 %** | 4 % | 0 % (C1: 23 %) |
| Median time to cancel | 180 s, rising to 360–420 s at 20–30 min waits | half the offered wait | 1800 s (C1/C2: 100–170 s, flat) |
| Rider-hours waiting before cancelling | 51 | 47 | 158–165 (C1: 37) |
| Responds when the expected wait changes after the offer | (not observed) | no | yes |

Neither model matches all of these. The diffusion model responds to changes in the expected wait, but it acts as a near hard cut-off and has no baseline. The coin has a baseline, but it is decided once at booking and does not respond to the wait. The hazard model aims to have the baseline, a gentle response to the wait, and a response to changes in the expected wait.

### 3.2 How it works
Every rider who accepted an offer, is not in a vehicle yet and is not a no-show:
1. **At booking** (the first time step with a valid offer, as for the coin): the rider cancels at once with probability `p0`. This part produces the early cancellations (real: 40 % within 60 s).
2. **While waiting:** at each expected-wait update (every `ETA_update_interval` = 60 s, the same updates the diffusion model uses), the operator's expected pickup time is refreshed. The rider then cancels in that interval with probability

   h(W) = logistic(a + b × (W − W_ref))  (per 60 s)

   W is the current expected wait (expected pickup − request time), the same quantity the diffusion model uses and comparable with the real-data stand-in. W_ref is a fixed reference, e.g. 15 min, so `a` reads as the per-minute rate at a typical wait.
3. If the expected wait grows, h rises from that minute on; if it shrinks, h falls. So the model responds to both increases and decreases, as the diffusion model does. It also stops at pickup: a rider in the vehicle is no longer at risk. It needs no 1800 s window.

Optional, left out at first: a term c × max(0, W − W_offered) for a broken promise (the expected wait has grown since the offer). The real data has no promised pickup time and no record of the expected wait over time, so c cannot be fitted. The diffusion model's response to changes was never fitted either.

### 3.3 Rough estimate: most of the wait response may come from exposure alone
A rider facing a longer wait is at risk for longer, so even with b = 0 (a constant per-minute rate) the overall chance of cancelling rises with the wait. Hand calculation, assuming each rider is exposed for the stand-in wait:
- **Constant rate only** (p0 = 0, about 0.0056 per minute for about 8 % overall): 4.1 % at 7.5 min, 14.3 % at 27.5 min. That gives an odds ratio of about 1.40 per +5 min, steeper than the real 1.27, and almost no cancellations in the first minute.
- **p0 = 3 % plus 0.0035 per minute:** 5.5 % at 7.5 min, 11.9 % at 27.5 min. That gives an odds ratio of about 1.24 per +5 min (real, all dates: 5.0 %, 11.4 %, 1.26–1.27), and the booking part is about 35–40 % of all cancellations (real: 40 % within 60 s).

So **an at-booking chance plus a constant per-minute rate may already reproduce both the real wait response and the timing, with b ≈ 0.** This is only a hand estimate: real exposure is the rider's own wait, not the neighbours' median, and the operator's expected wait differs from the actual one. The fit in §3.4 and the simulation checks in §3.6 test it. If b ≈ 0 holds, the model has 2 parameters, both fitted from data.

### 3.4 Parameters and how to set them
- `p0` (probability of cancelling at booking), `a` (rate at W_ref), `b` (slope; fixed at 0 at first), W_ref fixed.
- **Fit from the real data, offline** (a new script next to `cancel_vs_wait.py`), as a discrete-time survival model. Each accepted rider is at risk from the request until they cancel or are picked up. Both times are in the data at minute resolution: `TIME_OUTCOME` for cancellers, and the pickup time for served riders. A cancellation in the first minute counts towards p0; later minutes towards h. b can be estimated with the stand-in wait as the covariate (findings §6), with the same caveats as there.
- Then, by the user's earlier preference for the coin (`deterministic_user_cancel_prob` taken from data, not calibrated): **fix p0, a and b from this fit, and calibrate none of them.** The fallback is to calibrate only the overall level (one parameter scaling a, bounds around the fitted value), if the fixed values miss the cancelled % badly in simulation. One cancelled-% KPI cannot identify p0 and a separately, so they should not both be free.
- These would replace the diffusion model's 4 parameters (wait bound, time constant, threshold, noise) and the 1800 s window.

### 3.5 Implementation (FleetPy; on `phase6-recalibration`)
- `src/misc/globals.py`: new config rows, e.g. `hazard_p_booking`, `hazard_rate_ref` (per 60 s), `hazard_slope_per_min`, `hazard_wait_ref`; output column `hazard_cancelled` (G_RQ_HAZARD_CANCELLED). Extend the `cancellation_model` comment with the value `hazard`.
- `src/ImmediateDecisionsSimulation.py`: allow `hazard` in `add_init` (`ImmediateDecisionsSimulation.py:67`). In `step`, add a third branch that calls the new method (around `ImmediateDecisionsSimulation.py:115-124`).
- `src/FleetSimulationBase.py`: new `_check_request_cancellations_hazard_model(sim_time)`, built from `_check_request_cancellations_diffusion_model` (`FleetSimulationBase.py:849-885`):
  - the same guards: skip no-shows (`rq_obj.no_show`), riders in a vehicle (`get_service_vehicle()` not None) and riders without a chosen operator. These are the guards that kept the diffusion model free of the no-show crash, so the coin's no-show fix is not needed here;
  - the booking draw once per rider (a flag, like the coin's `cancel_decision_made`);
  - the waiting draw **once per ETA update, not once per time step**. A draw every time step would make the rate depend on the time step, as the comment on the coin explains;
  - expected pickup from `_return_expected_pickup_time(rid)` (`PoolingIRSOnly.py:428`);
  - immediate removal through the same block the diffusion model uses: `waiting_user_cancels_request`, `leave_system_time`, `record_user`, delete from `rq_db` and `waiting_rq`. Set `rq_obj.hazard_cancelled = True`;
  - draws from `np.random`, as the coin does, so the runs are reproducible per seed.
- `src/demand/TravelerModels.py`: initialise `hazard_cancelled = False` and record it (next to `deterministic_cancelled`, around `TravelerModels.py:87` and `:236`).
- `calibration_kpis.py:71`: add `hazard_cancelled` to the columns counted as cancelled. Same in `docs/analysis/det_vs_full/cancel_timing.py` (cancel time = `leave_system_time` − `rq_time`) and `cancel_vs_wait.py`, which read the two flags today.
- `calibration_params.py`: the new rows in `CONFIG_ROWS` and a variant, e.g. `full_hazard` (`full` plus `cancellation_model` = `hazard` and the fitted values).

### 3.6 Tests before any launch (local, in copies, about a day)
1. **Smoke test:** one date, one seed. It must run without errors. Check the number of cancellations, the booking/waiting split, and that no rider in a vehicle or no-show rider is ever cancelled.
2. **T-h1:** trial 65's settings with `full_hazard`, 15 validation dates × 5 seeds. Compare against full 65, T-a, T-a2 and det 40 with `compare.py`.
3. **T-h2:** T-h1 with the cap at 2060 s (the hazard counterpart of T-a2). T-h1 against T-h2 shows whether the hazard model trims the long-wait tail well enough to let the cap sit higher, and so ease the rejection overshoot T-a2 has.
4. **Checks on both:**
   - cancellation timing (`cancel_timing.py`; target: about 40 % within 60 s, median about 180 s);
   - rider-level wait response (`cancel_vs_wait.py`; target odds ratio about 1.27 and 5–6 % at 5–10 min);
   - day-level SD and correlations (findings §6);
   - the served-wait tail (`wait_tail.py`, scratchpad; target about 2.3 % over 2100 s).
5. If the odds ratio misses with b = 0, refit with b free (or set b to match the simulated odds ratio), and repeat test 4.

Decision point after these tests: the coin or the hazard model for the recalibration (Decision 1). Then go on with §2.3–2.4.

### 3.7 What it cannot do
- It cannot show that riders respond to changes in their expected wait, as opposed to the wait itself. The data has no record of the expected wait over time. With b = 0, the response to a change comes only through exposure: a rider whose expected wait grows stays at risk for longer.
- Its waiting part depends on the operator's expected pickup time. The operator plans each pickup with a constant (§2.1), not the actual stop time, so this estimate is noisy. The diffusion model has the same limitation.

## 4. Current plan (2026-12-17)

### 4.1 The model: variant `full_hazard`
Two changes to `full`; everything else (random travel times, riders' own stop times, no-shows, the decline model) stays the same.
1. **Cancellation:** the hazard model replaces the diffusion model. The full model has to stay stochastic, and riders have to react to changes in their expected wait (user, 2026-12-16), so the wait effect is on.
2. **Planned stops:** the operator plans every pickup with the constant `const_PUDO_duration` and every drop-off at 30 s (its time in the demand file). The same constant sets the maximum ride time. Vehicles still stop for the demand file's time.

How the hazard model works in the code:
- When a rider accepts an offer, they become an early canceller with probability `hazard_p_early`. Early cancellers cancel after an exponential delay.
- Everyone else cancels at the rate `hazard_rate_per_min` × exp(`hazard_slope_per_min` × (W − 15 min)). W is the rider's current expected wait, updated every `ETA_update_interval` (20 s). The chance is drawn in every time step for the time since the last check, so it does not depend on the step length.
- Riders in a vehicle and no-shows cannot cancel, so the coin's no-show fix (§1) is not needed.

### 4.2 Hazard values: estimated from data, not calibrated

| Config row | Value | Source | Confidence |
|---|---|---|---|
| `hazard_p_early` | 3.33 % | `hazard_fit.py`, 48 calibration dates | good (±0.19 points; other dates 2.6 %) |
| `hazard_early_mean_s` | 54.6 s | same fit | good |
| `hazard_rate_per_min` | 0.289 % per minute at a 15 min wait | 0.383 % in the fit with a constant rate, lowered so that the cancelled share stays the same with the wait effect on | good (other dates are about 15 % lower) |
| `hazard_slope_per_min` | 0.04 | indirect estimate (about 2-4 %), then simulation tests | **weakest** |

Why the slope is not taken from the fit directly: the fit gives 0.011 ± 0.006 per minute, but its wait is a stand-in (the median wait of riders who requested at about the same time), which pulls the slope towards 0. The indirect estimate draws cancellations with a given slope on the riders' own waits and compares the odds ratio with the real one. At the top of the range (4 %) the simulations come closest to the real wait response without the clear loss in score seen at 8 % (§4.3). The data cannot show that riders react to a *change* in their expected wait, only that longer waits go with more cancellations.

Why they are not calibrated: one KPI out of 10 measures the cancelled percentage, and none measures the timing or the wait response, so many value combinations would score the same. More cancellations also reduce the load on the fleet, so free values could hide a wrong wait cap. If one value were to be calibrated, it should be the overall rate (0.20-0.40 % per minute), as a sixth free parameter.

### 4.3 Tests before the decision (trial 65's settings, 15 validation dates × 5 new seeds)

| Run | Wait cap | Planned pickup | Wait effect | Seed block 1 | Seed block 2 | All 10 seeds together | Odds ratio per +5 min |
|---|---|---|---|---|---|---|---|
| real | | | | | | | 1.29 (1.18-1.40) |
| full 65 (diffusion) | 2395 s | own time ± 65.6 % | - | 2.375 | not run | | 2.27 |
| det 40 (coin) | 2050 s | 77 s, also the real stop time | - | 1.959 | not run | | 0.90 |
| T-h1 | 2395 s | own time ± 65.6 % | none | 1.979 | 2.161 | 2.066 | 1.14 |
| T-h1 | 2395 s | own time ± 65.6 % | 4 % | 2.106 | 2.068 | 2.109 | 1.20-1.23 |
| T-h3 | 2060 s | 85 s | none | 2.009 | 2.126 | 2.065 | 1.12 |
| T-h3 | 2060 s | 85 s | 4 % | 2.317 | 2.087 | 2.183 | 1.11-1.16 |
| T-h3 | 2060 s | 85 s | 8 % | 2.476 | not run | | 1.27 |

Scores: lower is better.
- **The hazard model repairs the cancelled percentage.** Without the wait effect it is 0.3-0.4 points too low (full 65: 2.0), and almost exactly right in T-h1 with the 4 % effect. The timing is close to the real one.
- **The 4 % wait effect costs little or nothing:** +0.04 ± 0.06 on T-h1, +0.12 ± 0.05 on T-h3, where all of the loss comes from seed block 1.
- **The wait cap has to be found again.** Waits over 2100 s are about 5 % in T-h1 and 0.6 % in T-h3, against 2.3 % in the real data.
- **Large changes of the expected wait are rare.** About 4 % of riders see theirs rise by 2 minutes or more after booking, so the reaction to changes seldom decides an outcome.

### 4.4 Free parameters

| Parameter | Bounds |
|---|---|
| `op_max_wait_time` | 1700-2700 s |
| `op_detour_time_factor` | 15-70 |
| `const_PUDO_duration` | 30-120 s |
| `rider_decline_base` | 0.05-0.20 |
| `op_dispatch_delay` (peak) | 30-200 s |

Fixed: the off-peak delay at 0 s, and the decline slope, the CVs and the no-show wait as in Phase 6. `extra_boarding_time` is left out. The notes on reading the calibrated constant in §2.2 still apply.

### 4.5 Seeds
Each date gets its own five seeds (`--seed-block`, `fleetpy_seeds.py`), because with the seeds 42-46 on every date one lucky seed moves all dates together (findings §8). The calibration uses block 1 on the 48 calibration dates. The scores are therefore not directly comparable with the earlier calibrations. The default is still block 0 (42-46 on every date), so old runs can be repeated.

### 4.6 Launch, validation and checks
1. **Calibration (HPC):** (*replaced 2026-12-18 by the D19 study `calibration_sc_3_full_hazard_D19_Dec_18th_no_tt_obj_claude`, see the top; done, §6*) `--model full_hazard --seed-block 1`, a new study folder, the same 48 dates × 5 seeds, 10 KPIs, 25 Sobol + 40 BO trials. At Phase 6's speed (about 6,800 s per trial) that is about 5 days. Job file `calibration_HPC_sc_3_full_hazard_tmpdir.sub`: study `calibration_sc_3_full_hazard_Dec_17th_no_tt_obj_claude` in a separate clone (`/dfs6b/pub/rituns/claude/FleetPy_hazard_sc_3`, demand folders swapped so `example_network` holds the 48 calibration dates; the job checks this), job name `sc_3_haz`, logs `slurm-sc3-haz-<job id>.out/.err`, 12-day limit.
2. **Validation:** the top 3 trials on the 15 validation dates with the same new seeds and the agreed decision rule. *Changed 2026-12-18:* the deterministic model was recalibrated with D19 too (see the top), so the benchmark is its top 3 (det 54 / 60 / 65), not det 40 / 32 / 37. **Done 2026-12-24** (§6).
3. **Realism:** cancel timing (`cancel_timing.py`), wait response (`cancel_vs_wait.py`) and the share of waits over 2100 s. **Done** (§6).
4. **Best trial again with** the wait effect at 2 % (`--set hazard_slope_per_min=0.02`, with the rate raised to 0.341 % per minute to keep the cancelled share), and with the planned pickup at 52 s. Not run.
5. If the cancelled percentage is clearly off, rescale only `hazard_rate_per_min` and repeat the validation. Not needed: the cancelled % is 0.5–0.6 points low (tolerance 2), and the full model's cancelled error in the bin test is 0.6–1.0 points (§6).

Not in the model: the jump in cancellations in the last half hour before closing ([real_cancellations.md](../../real_cancellations.md)). It is worth about 0.3 points of the cancellation KPI, whose tolerance is 2 points.

## 5. Checks of the new code
Run 2026-12-17 in copies of the repo; the repo's input files are unchanged (md5).

| Check | Result |
|---|---|
| Full trial 65, 2024-01-30 and 2024-04-30 × 5 seeds, seeds 42-46 and seed block 1 | same KPIs and seed-42 rider records as the earlier runs |
| Deterministic trial 40, same dates, seeds 42-46 | same |
| `full_hazard` with T-h3's settings (cap 2060 s, constant 85 s, 4 %), same dates, seed block 1 | same as the T-h3 test run, rider records included |
| Planned stops, `full_hazard`, 2024-01-30, constant 63.27 s | all 2,250 plans (5 seeds): pickup 63.27 s, drop-off 30 s |
| Real stops in that run (seed 42) | 294 of 295 single pickups last the demand file's time; the other is a no-show, removed after the waiting time |
| Small calibration (3 dates, 2 Sobol + 1 BO trial), stopped during trial 2 and restarted | restarts trial 2 with the same parameters, then switches to BO and finishes |
| Restarting it with another `--model` or `--seed-block` | refused |
| `fleetpy_seeds.py` | all seeds of the 63 dates in blocks 1-3 differ; block 0 restores the scenario file exactly |
| `calibration_params.py`, `full` and `deterministic` | same config rows as before, plus the new switch at 0 |
| `hazard_fit.py` | reproduces 3.33 %, 54.6 s and 0.383 % per minute |

The regression runs cover two dates, not all 15.

## 6. Results (2026-12-24)

Details in [findings.md](findings.md) §12 and [bin_test.md](bin_test.md) §6.2.

**Calibration.** Both D19 studies ran all 65 trials (25 Sobol + 40 BO) without failed dates. The full model took 6,344 s per trial, the deterministic model 5,357 s.

| | Top 3 by calibration score | Scores |
|---|---|---|
| Full hazard | 54, 63, 42 | 2.284, 2.285, 2.302 |
| Deterministic | 54, 60, 65 | 2.301, 2.349, 2.363 |

- **Full hazard:** `const_PUDO_duration` and the peak delay are both at their 30 s lower bound in all of the 8 best trials. `op_max_wait_time` is 2015–2092 s, the detour factor 44–46 and the decline base 0.106–0.125.
- **Deterministic:** the peak delay is at its 60 s lower bound in the 7 best trials, the off-peak delay is at 0 in 6 of them, and the stop time is 57–71 s.

**Validation** (15 validation dates × 5 seeds, seed block 1):
- 10-KPI scores: full hazard 1.950 / 2.116 / 1.913; deterministic 2.124 / 1.983 / 2.111.
- Mean of the 3 against the mean of the 3: full − deterministic −0.08 ± 0.12 (0.7 SE), the full model better on 9 of 15 dates → **no difference**. Without the cancellation KPI: −0.05 ± 0.12 → no difference.
- All three rank pairs: no difference (1.0, 1.8 and 1.1 SE).
- Bin test: −0.11 ± 0.09 (1.2 SE) → **no difference**. Without cancelled %: −0.03 ± 0.14.

**Hazard model checks** (seed 42, against the targets of §3.1 and §3.6):

| Check | Target (real) | Full hazard 54 / 63 / 42 |
|---|---|---|
| Odds ratio per +5 min | 1.29 (1.18–1.40) | 1.22 / 1.29 / 1.22 |
| Cancelled at a 5–10 min stand-in wait | 6.2 % | 7.1 / 6.2 / 6.3 % |
| Within 60 s, measured like the real data (all 5 seeds; corrected 2026-12-28, see below) | 40 % | 35 / 35 / 34 % |
| Median time to cancel | 180 s | 230 / 290 / 260 s |
| Cancelled %, bias over the 15 dates | 0 | −0.60 / −0.59 / −0.50 points |
| Served waits over 2100 s (all seeds) | 2.1 % | 1.1 / 1.1 / 1.5 % |

The wait response is now inside the real interval in all three trials. In the T-h tests of §4.3 it was 1.20–1.23.

The early share is slightly below the real one. This table first gave 31 / 28 / 32 % (seed 42, exact simulated times). Those exact times are not comparable with the real stamps, which are cut to the minute; findings §12 explains how they are compared. The model's values were fitted on the calibration dates, where the real share is 36 %.

**For the comparison:** the full model's lead in both tests comes from cancellations; without that KPI the models are level. The two models' peak-delay bounds differ (30 against 60 s), and both sit at their floor.

## 7. Option for a later recalibration: the hazard model's time profile (2026-12-28, not decided)

Kept here for when the full model is recalibrated again. The user will decide then whether to do it.

**What is wrong** (details: [findings.md](findings.md) §12, "When the full model cancels too late"):
- **The rate's shape over time.** The real cancellation rate falls with time waited: about 0.6 % per minute at 2–4 minutes, about 0.3 % at 10–29 minutes, then higher again after 30 minutes. The model's rate rises over the same span, from 0.3 % to 0.45–0.51 %, because the 4 % wait effect raises the rate of the long waiters who are still waiting late. The model therefore has 4–5 cancellations a day too few in the first 10 minutes and 1.6–2.4 too many after 10 minutes. The net is −2.2 to −2.7 a day, the −0.5 to −0.6 points of cancelled % in §6.
- **No reaction to the wait at booking.** Real riders cancel within 1 minute more often when the wait is long: 2.5 % at a 5–10 min stand-in wait against 3.7–4.0 % at 15–30 minutes. The model's early share is a fixed 3.33 %.
- **Not to blame:** how long riders wait. Up to 30 minutes, the number of riders still waiting is between 5 % below and 13 % above the real one, and the wait response of the later cancellations matches as well.

**Possible model** (it keeps the requirement that riders react to their expected wait):
1. **Early part:** the early share depends on the expected wait offered at booking, W0: p_early(W0) = p0 · exp(c · (W0 − 15)). This is close to the at-booking idea of §3.2.
2. **Waiting part:** a base rate that is piecewise constant in time since the request (for example 2–9, 10–29 and 30+ minutes), times a wait effect. Two choices for the wait effect, to be compared in the fit and the tests:
   - **(a)** on the expected wait W, as now: exp(b · (W − 15)) with a smaller b;
   - **(b)** on the change of the expected wait since booking: exp(b · (W − W0)). Riders then react to a worse ETA, but a long wait they already accepted does not keep raising their rate.

**Steps (each needs the user's go-ahead):**
1. **Fit.** Extend `hazard_fit.py`: the early share depends on the stand-in wait, and the base rate is piecewise in time waited. It keeps the minute weights already in the likelihood. Fit on the 48 calibration dates; check on the 219 other dates. The stand-in is the neighbours' median wait, not the rider's own offered wait, so the wait effects come out too weak (the same caveat as for b in §4.2).
2. **Code.** `_check_request_cancellations_hazard_model` in `src/FleetSimulationBase.py`: p_early from the expected wait at the first check, and the piecewise base rate. This needs new scenario parameters next to the `G_HAZARD_*` ones. The new code is a new model variant; `full_hazard` stays as it is, so the D19 runs can be reproduced.
3. **Tests**, local, in scratchpad copies: full hazard 54's settings, the 15 validation dates × 5 seeds (seed block 1), against the D19 full hazard 54 run. Checks: the life table and the within-60 s share, measured like the real data (`cancel_timing.py --seeds all --life`); the reaction at booking (`early_by_wait.py`); the odds ratio; the cancelled-% bias; the 10-KPI score; the bin test.
4. **Recalibration** on the HPC, if the tests show a gain.

**Expected gain on the score: small.** The cancelled-% bias is 0.5 points against a tolerance of 2. The case for it is realism when waits change (fleet size, demand or dispatch scenarios), where the timing and the reaction at booking decide how many riders cancel.

**Scripts for the analysis and the tests:** `cancel_timing.py --seeds all --life <runs>` (timing measured like the real data, life table, cancellations per day) and `early_by_wait.py <runs>` (the reaction at booking). Simulated times have to be spread over their minute before they are compared with the real stamps: a real request falls at an unknown second within its minute, while the simulated requests sit on whole minutes. `cancel_timing.py` does this in its rows marked "like real" and in the life table.
