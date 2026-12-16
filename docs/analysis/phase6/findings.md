# Phase 6: recalibration set-up

Work runs on the git branch `phase6-recalibration` (from `phase3-dispatch` at `d15f676`). Decisions are in `docs/plan.md` D5–D17 (2026-11-21); this file holds the checks behind the set-up.

## 1. Local tests of the Phase 6 code (2026-11-21)

**Revision 2026-11-22 (plan.md D7, D9, D13):** the launch setting keeps the D7 switch off (maximum ride time with the constant, fixed at 30 s), calibrates the cancellation window in 30–600 s and widens the detour factor to 15–70. T1 is therefore the launch structure at trial 54's values. T2 and T3 record the effect of the D7 switch and of a 1200 s window.

**Runs.**
- `vali_script_sc_3.py`, 2 validation dates (2024-01-30, a Tuesday, and 2024-03-28, a Thursday), 5 seeds each.
- Harness: scratchpad `p6_run.py`, which can force the D7 switch off.
- KPIs and parameters in `setup_tests/`.

| Test | Parameters | Purpose |
|---|---|---|
| T1 | Trial 54, D7 switch off | Regression: must equal the Phase 5 trial 54 run on the same dates |
| T2 | Trial 54, D7 switch on | Effect of D7 alone |
| T3a | Trial 54 plus the Phase 6 fixed values: decline 0.10 + 0.0075 per min, off-peak delay 60 s, planned stop 52 s, cancellation window **1200 s** | Phase 6-style set |
| T3b | As T3a with the cancellation window at **200 s** | Run time and effect of the window |

**Results** (mean over 2 dates × 5 seeds):

| KPI | T1 | T2 | T3a (1200 s) | T3b (200 s) | Real (2 dates) |
|---|---|---|---|---|---|
| Rejected % | 3.87 | 1.89 | 2.04 | 1.58 | 3.22 |
| Peak rejected % | 3.92 | 1.96 | 2.01 | 2.01 | 2.87 |
| Declined % | 24.2 | 24.2 | 21.3 | 20.8 | 22.8 |
| Cancelled % | 5.64 | 6.07 | 5.49 | 4.99 | 7.24 |
| Rides per veh-rev-h | 3.08 | 3.17 | 3.26 | 3.22 | 2.97 |
| AM / PM peak wait, s | 942 / 1081 | 943 / 1078 | 978 / 1018 | 984 / 1026 | 843 / 1070 |
| Off-peak wait, s | 824 | 789 | 745 | 741 | 730 |
| `wait_p90_peak`, s | 1575 | 1570 | 1543 | 1560 | 1620 |
| `pooled_pct` | 38.7 | 38.3 | 39.6 | 39.8 | 34.2 |
| Run time, s | 483 | 483 | 482 | 488 | |

**Findings.**
- **Regression passes exactly.** T1 reproduces the Phase 5 trial 54 KPIs on both dates and all 5 seeds to the last digit. So with the D7 switch off, the new code changes nothing:
  - the predicted boarding draw, moved ahead of the max ride time;
  - the peak / off-peak delay code, with one delay all day;
  - the new config rows.
- **D7 halves the rejections at trial 54's other values** (3.9 → 1.9 %, peak 3.9 → 2.0 %).
  - The predicted boarding (real ± 65.6 %, mean about 52 s, up to 400 s) gives most riders a larger ride-time allowance than the constant 30 s did, so more insertions are feasible.
  - The calibration can tighten the allowance through `op_detour_time_factor`. If Sobol / BO press against its 30 lower bound, widen it (for example to 15–70).
- **The off-peak delay works as intended (D15):** with 60 s off-peak, off-peak wait 745 s vs real 730 s.
- **The 1200 s window costs no run time** (482 vs 488 s). It changes the KPIs little at trial 54's cancellation parameters: cancellations +0.5 points, rejections +0.5 points.

## 2. When riders cancel: the cancellation model decides in seconds or at the window end (open decision D18)

**Check** (`cancel_timing.py`; output in `cancel_timing_setup_tests.txt` and `cancel_timing_phase5_vali.txt`):
- Simulated: time from request to cancellation, from the seed-42 rider records (`diffusion_decision_time` − `rq_time`).
- Real: `TIME_OUTCOME` − `REQUEST_TIME` of cancelled requests (minute resolution).

| 15 validation dates | Trial 54 (threshold 30, window 200 s) | Trial 59 (threshold 170, window 200 s) | Trial 55 (threshold 163, window 156 s) | Real |
|---|---|---|---|---|
| Cancellations (seed 42) | 432 | 322 | 385 | 466 |
| Median time, s | **4.5** | **200** | **156** | 180 |
| % within 60 s | 84 | 0 | 0 | 40 |
| % within 200 s | 100 | 100 | 100 | 53 |
| % within 600 s | 100 | 100 | 100 | 78 |
| % within 1200 s | 100 | 100 | 100 | 92 |
| % decided at the window end | 13 | 100 | 100 | – |

On the 2 test dates with the 1200 s window (T3a, threshold 30): median 4 s, 86 % within 60 s, 98 % within 600 s.

**Why** (`TravelerModels.decision_model`; fixed config `decision_feedback_rate` 0.99, `diffusion_model_time_step` 0.05 s):
- The state follows x ← 0.99 x + q + noise every 0.05 s, where q is the offer quality in −1…+1.
- It settles at about 100 q within **about 5 s** (time constant 0.05 s / (1 − 0.99)). Its noise SD is about 7 × √`random_term_variance`.
- So the decision is either immediate or never early:
  - **Low threshold (trial 54: 30):** every rider with a clearly bad expected wait crosses −30 within seconds. Later cancellations come only from ETA updates (every 60 s) that worsen the expected wait.
  - **Threshold above about 100:** the state can never reach it, since |100 q| ≤ 100. Every decision falls at the window end (cancel if the state is below −7, `max_dec_time_def_state_lower_bound`). With a 1200 s window, every cancellation would happen at exactly 1200 s.
- Real cancellations are spread out: 40 % within a minute, 47 % after 200 s, 22 % after 600 s. The model cannot produce that spread with any threshold or variance, because its time scale is fixed at about 5 s by two constants nobody calibrates.

**Why it may matter for the KPIs, not only for timing.**
- A rider who cancels within seconds never ties up a vehicle.
- A real rider who cancels after 5–15 min has often had a vehicle on the way. That wastes vehicle time and delays other riders, more so on busy days.
- The simulation has almost none of these late cancellations. This is one candidate for the missing hard-day load (plan.md D14). It is a hypothesis, not tested.

**Options (plan.md D18):**
1. **Launch as set up** and only report the timing in the validation. With the threshold range 30–300 the optimizer chooses between "immediate" and "all at the window end" (the window now calibrated in 30–600 s), and neither is real.
2. **Slow the decision process (recommended).** Set the time constant to minutes instead of seconds, for example `decision_feedback_rate` 0.9998 (time constant 250 s at the 0.05 s step).
   - A rider with the worst offer (q = −1) then reaches a threshold at half the full scale after about 170 s; milder offers take longer or decide at the window end. That gives the real kind of spread.
   - It needs the threshold, the noise and the end-of-window cut (−7) expressed relative to the full scale 1 / (1 − rate). Otherwise their ranges change with the rate: at 0.9998 the full scale is 5000, not 100.
   - Implementation: a small code change in `decision_model` (relative threshold, noise and cut), plus calibrating the time constant (for example 30–600 s) or fixing it.
   - Test: rerun T3a and check `cancel_timing.py` against the real spread.
3. **Add a cancellation-timing KPI** (for example the share within 200 s) to the objective. This changes the objective scale, so a new score.

**Recommendation:** option 2, with the time constant calibrated, before launching. It is a contained change in one function, and the local check above takes about 10 minutes per variant. Option 3 can follow if the timing still drifts.

**Decision (user, 2026-11-22): option 2**, with the window fixed at 1800 s (plan.md D9, D18). Implementation and tests in §3.

## 3. The slowed cancellation model (D18, 2026-11-22)

**Code** (`TravelerModels._decision_model_time_constant`, used when the config row `decision_time_constant` is set; empty = the Phase 5 model, unchanged):
- Rate = 1 − step / time constant (step 0.05 s). The state settles at 100 × offer quality for every time constant, so the thresholds (±`decision_threshold`) and the end-of-window cut (−7) keep their scale.
- `random_term_variance` keeps its Phase 5 meaning: the noise per step is scaled so that the state's stationary SD is 7.09 × √variance for every time constant.
- Each 10 s simulation step is computed as one vectorised block (`scipy.signal.lfilter`), so slow decisions add no run time. A rider reaching the window end is marked in the same step (the Phase 5 model marks it one step later).
- A Phase 5 parameter set (no `decision_time_constant`) leaves the row empty and runs the Phase 5 model.

**Synthetic check** (`d18_synth.py`): the decision model alone, driven like `FleetSimulationBase` for the 665 accepted riders of T1 (offered wait as the expected wait, no ETA updates, no vehicles).
- Old model vs the new code at a 5 s time constant (= rate 0.99), trial 54's cancellation values, 6 × the riders: cancelled 6.9 / 7.1 % vs 6.8 / 7.0 %, within 60 s 86 / 83 % vs 85 / 85 %. Same model in distribution.
- With the 1800 s window the cancellation share hardly changes over time constants 60–400 s and thresholds 10–70 (6.5–8.8 %), but the timing does: median 10 s to 1790 s. Thresholds of 50 and above put a third or more of the cancellations at the window end. No single setting gives both the real early mass (40 % within 60 s) and the real tail (22 % after 600 s).

**FleetPy runs** (2 validation dates × 5 seeds; trial 54's values; "launch" = Phase 6 fixed values: decline 0.10 + 0.0075 per min, off-peak delay 60 s, `const_PUDO_duration` 30 s, D7 off, window 1800 s):

| KPI (mean) | A: trial 54 | C0: launch, Phase 5 model | C1: launch, τ 120 s, threshold 30 | C2: launch, τ 250 s, threshold 20 | Real (2 dates) |
|---|---|---|---|---|---|
| Rejected % | 3.87 | 3.54 | 4.00 | 4.27 | 3.22 |
| Peak rejected % | 3.92 | 3.82 | 4.35 | 4.44 | 2.87 |
| Declined % | 24.2 | 21.6 | 22.0 | 22.1 | 22.8 |
| Cancelled % | 5.64 | 5.58 | 5.35 | 5.37 | 7.24 |
| Rides per veh-rev-h | 3.08 | 3.26 | 3.16 | 3.16 | 2.97 |
| AM / PM peak wait, s | 942 / 1081 | 934 / 1061 | 923 / 1074 | 939 / 1023 | 843 / 1070 |
| Off-peak wait, s | 824 | 738 | 744 | 729 | 730 |
| `wait_p90_peak`, s | 1575 | 1562 | 1546 | 1549 | 1620 |
| `pooled_pct` | 38.7 | 38.3 | 36.5 | 38.6 | 34.2 |
| Run time, s | 491 | 476 | 489 | 483 | |

Seed SE of these means: rejected 0.3–0.6 points, rides per veh-rev-h 0.02–0.04, waits 6–32 s.

Cancellation times (seed 42, `cancel_timing_d18_tests.txt`):

| | A | C0 | C1 | C2 | Real (2 dates) |
|---|---|---|---|---|---|
| Cancellations | 43 | 51 | 46 | 40 | 63 |
| Median, s | 4.5 | 7.9 | 106 | 106 | 180 |
| % within 60 s | 91 | 73 | 22 | 5 | 37 |
| % within 200 s | 100 | 75 | 70 | 68 | 54 |
| % within 600 s | 100 | 78 | 85 | 80 | 86 |
| % within 1200 s | 100 | 88 | 87 | 90 | 98 |
| % at the window end (1800 s) | 7 | 12 | 9 | 3 | – |

**Findings.**
- **Regression passes exactly:** A equals T1 on both dates and all 5 seeds (max abs difference 0.0).
- **The slowed model spreads the cancellations as intended:** median about 105 s instead of seconds; 68–70 % within 200 s (real 54 %), 80–85 % within 600 s (real 86 %).
- **Late cancellations cost vehicle time:** rides per veh-rev-h 3.26 → 3.16 (real 2.97, SE 0.04) and rejections +0.5 to +0.7 points (SE 0.3–0.6), at the same cancellation share. This is the mechanism behind the D14 hypothesis, here at trial 54's values.
- **No run-time cost:** 483–489 s vs 476 s.
- **The objective has no timing KPI**, so the calibration places the time constant and threshold only through their effect on the other KPIs (above: rides and rejections). The validation reports the timing against real (Phase 6 acceptance).

## 4. Is the real driver response slower off-peak than at the peaks? (2026-11-25)

**Question.** The Phase 6 calibration (34 trials) puts the peak delay `op_dispatch_delay` at its 60 s lower bound and `op_dispatch_delay_offpeak` at its 120 s upper bound, the reverse of what D15 intended. A possible real-world reading (user): at the peaks drivers are busy and primed and respond quickly to bookings; off-peak they are idle, less attentive, and take longer to respond. If that were true, the real data should show a longer fixed delay off-peak.

**Measure.** Script `driver_response_by_period.py`, output `driver_response_by_period.txt`; real data only, 63 dates. It is the Phase 3 measure ([phase3/findings.md](../phase3/findings.md) §4, `pickup_delay.py`) split by the request time:
- Riders served by a vehicle that was **free** when they requested: empty, no other pickup queued, inside its shift and not in a break (state rules of `phase2/operator_dispatch.py`).
- For these riders nobody is ahead in the queue, so the wait (`diff_pickup_request`) is a fixed part (the operator's system assigning, the driver accepting and setting off) plus the drive to the pickup.
- The drive is set by the empty distance `EMPTY_MILES_BEFORE`. The fit wait = a + b × miles separates the two: **a, the fixed part, is the closest the data come to a driver-response time**; b is the driving time per mile.
- Periods are those of the dispatch delay (`calibration_params.PEAK_WINDOWS`): AM peak 8–10 h, PM peak 15–18 h, off-peak the rest.

**Result** (wait in minutes; medians by empty distance):

| | Riders | Fixed part (fit) | Min per mile | 0–0.5 mi (riders) | 0.5–1 mi | 1–2 mi | 2–3 mi |
|---|---|---|---|---|---|---|---|
| AM peak | 703 | **8.2** | 1.79 | 4.7 (32) | 7.8 | 9.9 | 13.2 |
| PM peak | 909 | **8.4** | 2.25 | 6.6 (69) | 8.8 | 10.7 | 12.9 |
| Off-peak | 3 703 | **6.5** | 1.61 | 5.0 (294) | 6.6 | 8.3 | 10.0 |
| All day | 5 315 | 7.1 | 1.70 | 5.2 (395) | 7.1 | 8.8 | 11.0 |

Peak minus off-peak, with 95 % intervals from a bootstrap over whole dates (2 000 draws):

| | AM − off-peak | PM − off-peak |
|---|---|---|
| Fixed part (fit), min | **+1.8** (+0.8 to +2.7) | **+1.9** (+1.0 to +2.9) |
| Same, riders with nobody else picked up first | +1.6 (+0.8 to +2.6) | +1.5 (+0.6 to +2.4) |
| Median wait under 0.5 mi, min | −0.3 (−1.8 to +1.7) | +1.6 (−0.1 to +4.2) |

Checks:
- **Break rule off** (a vehicle idle in a gap counted as a break also counts as free): fixed part 8.5 / 8.4 / 6.5 min, unchanged.
- **Nobody else picked up first** (only riders with an empty vehicle at their pickup; 2–4 % of the free-vehicle riders are dropped): 7.8 / 7.7 / 6.2 min; the gap stays at 1.5–1.6 min.
- **Slower peak traffic does not explain it.** Slower driving shows in the slope (PM 2.25 vs 1.61 min per mile), not in the fixed part. At 0.5–1 mi the PM wait is 2.1 min longer than off-peak; the slower driving accounts for about 0.5 min of that (0.75 mi × 0.64 min per mile).
- By hour (`.txt` §3): the fixed part is 4.9–6.4 min from 10 to 13 h and at 7 and 18 h, and 7.4–10.4 min in the peak hours. Exception: 14 h at 8.7 min. The largest is 15 h (10.4 min; median 10.5 min under 0.5 mi). Not examined further.
- Context (all completed trips): at the peaks 18–25 % of riders are served by a free vehicle (off-peak 36 %), the median number of other free vehicles is 0 (off-peak 1), and the median wait is 15.9 / 17.8 min (off-peak 11.8).

**Findings.**
- **The real data contradict "slower off-peak".** The fixed part of the wait is about **1.5–1.9 min (90–115 s) longer at the peaks**, at both peaks, with intervals that exclude zero, and it survives both checks.
- **The median under 0.5 mi alone is not conclusive.** Only 32 (AM) and 69 (PM) peak riders were that close, so its intervals are wide and include zero. The fit uses all 5 315 riders and is the reliable figure.
- **So the Phase 6 inversion is not a real-world feature.** Peak delay at 60 s and off-peak delay at 120 s is the optimizer compensating for something else in the model, at the cost of the off-peak wait (+83 s in trial 32 on the 15 validation dates). Candidates, all untested: rides per vehicle revenue hour, rejections, and the total decline share (a longer offered wait raises declines and lets `rider_decline_base` stay low).
- **The direction D15 intended is right.** The peak delay should be the longer one, by roughly 90–115 s. The D15 test pointed the same way: about 60 s suited the off-peak, while the peaks wanted 124 s or more.
- **Only the order and the rough size of the gap carry over to the model, not the absolute values.** The real fixed part is 6–8 min; the model's delays are 1–2 min. The model gets most of its wait from the first-come queue instead, because its wait for a free vehicle is still short (Phase 3: 2.8 vs 7.1 min).

**What the measure is and is not.** This group is the cleanest available measure of the fixed delay, because no queue sits ahead and the distance can be held fixed. It is still not driver response alone:
- It includes everything between the request and the pickup apart from the drive: the operator's system assigning, the driver accepting, finishing up after the last drop-off, and setting off. The data have no accept time to separate these.
- The free state is reconstructed (shifts and breaks are inferred), and `EMPTY_MILES_BEFORE` is the operator's figure.
- The fixed part is the fit's value at zero distance, an extrapolation.

Why the peaks are slower is not known. Possible reasons, all untested:
- At the peaks a free vehicle has usually only just dropped someone off, so the driver is still finishing the last trip.
- The operator's system or dispatcher is busier.
- Delays at the pickup point are not captured by distance.

**Options for the next setup** (not decided; the running Phase 6 study is not changed):
- (a) Enforce peak ≥ off-peak: calibrate `op_dispatch_delay_offpeak` and a peak extra ≥ 0 (for example 0–180 s), with peak = off-peak + extra. This needs a small change in `calibration_params.py`.
- (b) Fix the extra at about 90–110 s from this measure and calibrate only the off-peak delay.
- (c) Keep both free but use a peak lower bound above the off-peak upper bound.

Reproduce (from the repo root; needs the raw request file):
```
python docs/analysis/phase6/driver_response_by_period.py > docs/analysis/phase6/driver_response_by_period.txt
```

## 5. Interim validation: trials 32, 37 and 38 (38 of 65 trials, 2026-11-25)

**State of the run.** The HPC job (59933213) had finished 38 trials: 25 Sobol and 13 BO. A trial takes about 1.7–2.1 h. Trial numbers are `trial_number` in `convergence_log.csv`, the numbering `vali_script_sc_3.py --params` uses; the run log's `trial=` uses the same numbers. The best calibration scores (48 dates) were:

| Trial | Calibration score |
|---|---|
| 37 | **2.828** |
| 32 | 2.868 |
| 38 | 2.879 |
| 36 | 2.917 |
| 29 | 2.946 |
| Phase 5 trial 54 | 3.138 |

The three best trials, validated:

| | Trial 32 | Trial 37 | Trial 38 |
|---|---|---|---|
| `op_max_wait_time`, s | 2274 | 2318 | 2398 |
| `op_detour_time_factor` | 46.0 | 52.1 | 48.8 |
| `diffusion_wait_time_bound_lower`, s | 1567 | 1542 | 1488 |
| `decision_time_constant`, s | 210 | 361 | 359 |
| `decision_threshold` (bounds 10–100) | 86.9 | **100** | **100** |
| `random_term_variance` (bounds 0.5–5) | 0.98 | **0.5** | **0.5** |
| `rider_decline_base` | 0.098 | 0.110 | 0.116 |
| `op_dispatch_delay` (peak; bounds 60–200), s | **60** | **60** | **60** |
| `op_dispatch_delay_offpeak` (bounds 0–120), s | **120** | **120** | **0.8** |

Bold values sit at a bound.

**Parameter trends over the 13 BO trials.** Spearman correlation with the score (positive = a higher value gives a worse score):

| Parameter | Spearman |
|---|---|
| `diffusion_wait_time_bound_lower` | +0.75 |
| `random_term_variance` | +0.61 |
| `op_max_wait_time` | +0.59 |
| `op_dispatch_delay` (peak) | +0.58 |
| `decision_threshold` | −0.45 |
| `rider_decline_base` | −0.34 |
| `op_dispatch_delay_offpeak` | −0.19 |
| `op_detour_time_factor`, `decision_time_constant` | −0.02 |

So the objective rewards a high threshold with little noise, which means cancelling at the window end (below). It also rewards a peak delay at its lower bound.

**Run log.** In Sobol trial 13, FleetPy failed on 2024-04-17 (2026-11-23 14:00). The calibration script reran that date with the fleet at half size, its built-in fallback. That trial's score of 3.84 is therefore not a clean evaluation. It is far from the best, so it only misleads the optimizer by one point. The cause would be in the slurm `.err` file; not checked.

### Validation on the 15 validation dates

Run folders: `calibration_outputs/vali_fit_of_calibration_sc_3_phase6-recalibration_Nov_22nd_no_tt_obj_claude_trial{32,37,38}_vali`, with the parity plots there (not in git). 5 seeds.

| Run | Validation score | Calibration score | Trial 38 − this run (paired, ± SE) | Trial 38 better on |
|---|---|---|---|---|
| **Trial 38** | **2.326** | 2.879 | | |
| Trial 37 | 2.620 | 2.828 | −0.29 ± 0.13 | 12 / 15 dates |
| Trial 32 | 2.631 | 2.868 | −0.30 ± 0.12 | 11 / 15 |
| Phase 5 trial 54, 60 s delay | 2.652 | – | −0.33 ± 0.12 | 11 / 15 |
| Phase 5 trial 54 | 2.674 | 3.138 | −0.35 ± 0.12 | 12 / 15 |

Trials 37 and 32 tie: paired −0.01 ± 0.11. Trial 37 against trial 54: −0.06 ± 0.10.

Bias (sim − real, mean over the 15 dates):

| KPI | Trial 32 | Trial 37 | Trial 38 | Trial 54 | Trial 54, 60 s |
|---|---|---|---|---|---|
| Rejected % | +0.51 | −0.17 | −0.13 | −0.84 | −1.02 |
| Peak rejected % | −0.11 | −0.76 | −0.90 | −2.07 | −2.25 |
| Declined % | +0.30 | +1.24 | +1.29 | +1.57 | +1.01 |
| Rides per veh-rev-h | +0.16 | +0.18 | **+0.12** | +0.20 | +0.23 |
| AM wait, s | −33 | −31 | −43 | −12 | −43 |
| PM wait, s | −66 | −76 | −58 | −33 | −58 |
| **Off-peak wait, s** | +83 | +68 | **−10** | +77 | +15 |
| p90 peak wait, s | −112 | −120 | −99 | −152 | −163 |
| Cancelled % | −1.35 | −1.73 | −1.23 | −0.66 | −0.77 |
| Pooled % | −2.46 | +0.93 | −0.90 | +1.63 | +1.76 |

Acceptance checks (plan.md, Phase 6):

| Check | Trial 32 | Trial 37 | Trial 38 | Trial 54 |
|---|---|---|---|---|
| Peak-wait bias < 80 s | met | met | met | met |
| KPIs failing the across-date SD check (one seed, D12) | 4 of 10 | 4 of 10 | 4 of 10 | 6 of 10 |

For trials 32 and 38 the four are rides per veh-rev-h, cancelled %, p90 peak wait and pooled %.

**Declines by period** (D8; `phase5/decline_by_period.py`, seed 42):

| Period | Trial 32 | Trial 37 | Trial 38 | Real |
|---|---|---|---|---|
| AM peak | 24.4 % | 25.7 % | 27.8 % | 23.7 % |
| PM peak | 26.1 % | 26.8 % | 28.1 % | 25.6 % |
| Off-peak | 22.3 % | 23.0 % | 21.8 % | 22.2 % |

All three trials decline more at the peaks than off-peak, as the real data do, so the D8 check passes. Trial 38 overshoots at the peaks by +4.1 and +2.5 points.

**Cancellation timing** (D9, D18; `cancel_timing.py`, seed 42, output `cancel_timing_phase6_vali.txt`):

| | Trial 32 | Trial 37 | Trial 38 | Trial 54 (Phase 5) | Real (15 dates) |
|---|---|---|---|---|---|
| Cancellations | 366 | 340 | 354 | 432 | 466 |
| Median, s | 1800 | 1800 | 1800 | 4.5 | 180 |
| % within 200 s | 0 | 0 | 0 | 100 | 53 |
| % within 600 s | 15 | 0 | 0 | 100 | 78 |
| % within 1200 s | 27 | 2.6 | 3.4 | 100 | 92 |
| % at the window end (1800 s) | 66 | **92** | **90** | – | – |

**Findings.**
- **Trial 38 is the best setting so far on the validation dates.** It scores 2.326, about 0.3 better than every other setting, with intervals of 2.5–3 SE that hold on 11–12 of 15 dates. Most of the gain is the off-peak wait: the bias is −10 s instead of +68 to +83 s. Rejections and rides per veh-rev-h are as good as or better than the other trials.
- **The off-peak delay is the cause of the long off-peak waits, again.** Trial 38's off-peak delay is about 0 s instead of 120 s, and its off-peak wait is 78 s shorter than trial 37's. That is the D15 result once more. It is not a clean one-parameter test: trial 38 also differs in max wait, detour factor and cancellation lower bound. It agrees with §4: real off-peak drivers are not slower, and the off-peak delay should be the shorter one.
- **The calibration score does not rank the trials as the validation does (D16 again).** Trial 38 is third on calibration and first on validation by a clear margin, while trial 37, best on calibration, ties trial 32 and trial 54 on validation. Not examined further. One candidate: the off-peak wait weighs differently on the two date sets (Phase 5 trial 54: off-peak bias +46 s on the 48 calibration dates, +77 s on the 15 validation dates).
- **The cancellation model has become "cancel if still waiting at 30 min".** In trials 37 and 38, 90–92 % of cancellations fall at the window end, with a median of 1800 s against 180 s in the real data. The objective has no timing KPI, so it pushes the threshold to its upper bound (100) and the noise to its lower bound (0.5). This is the risk §2–3 and D18 recorded for option 1, now at its extreme. The good scores rest partly on this wrong timing: riders who stay in the plans until the window end add vehicle load, which plausibly helps the rejections (§3; not tested here).
- **The peak delay stays at its 60 s lower bound** in all three trials, against §4's finding that the real fixed delay is longer at the peaks. One trial that tried 169 s (trial 35) scored 2.960.

**Next steps (not decided; the HPC job keeps running).**
- Trial 38 is the Phase 6 fallback setting.
- The open structural issues for a later setup are:
  - cancellation timing (a timing KPI in the objective, or a cap on `decision_threshold` of about 40);
  - the delay order (peak ≥ off-peak, for example peak = off-peak + an extra ≥ 0).

Reproduce (from the repo root; the validation runs overwrite the three input files, so back them up first):
```
python vali_script_sc_3.py --dates vali --params 38      # also 32, 37
python vali_compare_sc_3.py t38=<run folder> t37=<run folder> t32=<run folder> t54=<run folder> --out <prefix>
python docs/analysis/phase5/decline_by_period.py <run folder>
python docs/analysis/phase6/cancel_timing.py <run folder> [...]
python parity_plot_sc_3.py <run folder>
```

## 6. Interim validation: trials 43 and 47 (47 of 65 trials, 2026-11-26)

**State of the run.** The HPC job (59933213) has finished 47 trials: 25 Sobol and 22 BO, with no new FleetPy failures since Sobol trial 13 (§5). A trial still takes about 1.9 h, so the remaining 18 end around the evening of 2026-11-27 if the job's wall time allows. Best calibration scores (48 dates):

| Trial | Calibration score | `op_max_wait_time`, s | `op_detour_time_factor` | `diffusion_wait_time_bound_lower`, s | `decision_time_constant` (30–600), s | `decision_threshold` (10–100) | `random_term_variance` (0.5–5) | `rider_decline_base` | `op_dispatch_delay` (peak; 60–200), s | `op_dispatch_delay_offpeak` (0–120), s |
|---|---|---|---|---|---|---|---|---|---|---|
| **43** | **2.709** | 2358 | 52.9 | 1588 | **600** | 90.2 | **0.5** | 0.106 | **60** | 15 |
| 47 | 2.779 | 2348 | 52.6 | 1615 | **600** | 80.1 | **0.5** | 0.103 | **60** | **120** |
| 45 | 2.801 | 2298 | 56.6 | 1590 | **600** | **100** | **0.5** | 0.103 | **60** | **120** |
| 41 | 2.821 | 2411 | 51.7 | 1640 | 583 | **100** | **0.5** | 0.117 | **60** | **120** |
| 39 | 2.825 | 2376 | 48.0 | 1542 | 368 | 85.2 | **0.5** | 0.113 | **60** | **120** |
| 37 | 2.828 | 2318 | 52.1 | 1542 | 361 | **100** | **0.5** | 0.110 | **60** | **120** |
| 46 | 2.838 | 2382 | 56.1 | 1631 | **600** | **100** | **0.5** | 0.108 | **60** | **0** |
| 44 | 2.849 | 2370 | 50.0 | 1550 | **600** | 78.6 | **5.0** | 0.104 | **60** | **0** |
| 38 | 2.879 | 2398 | 48.8 | 1488 | 359 | **100** | **0.5** | 0.116 | **60** | 0.8 |

Bold values sit at a bound. The other new trials are 40 (2.895) and 42 (2.908).

**Parameter trends over the 22 BO trials.** Spearman correlation with the score (positive = a higher value gives a worse score):

| Parameter | Spearman (22 BO trials) | §5 (13 BO trials) |
|---|---|---|
| `op_dispatch_delay` (peak) | +0.73 | +0.58 |
| `random_term_variance` | +0.63 | +0.61 |
| `diffusion_wait_time_bound_lower` | +0.38 | +0.75 |
| `op_max_wait_time` | +0.15 | +0.59 |
| `op_dispatch_delay_offpeak` | −0.06 | −0.19 |
| `rider_decline_base` | −0.07 | −0.34 |
| `decision_threshold` | −0.44 | −0.45 |
| `op_detour_time_factor` | −0.51 | −0.02 |
| **`decision_time_constant`** | **−0.64** | −0.02 |

Bound hits in the 22 BO trials:
- peak delay at 60 s: 15;
- variance at 0.5: 13;
- threshold at 100: 9;
- time constant at 600 s: 6 (5 of the last 6 trials are at or near 600);
- off-peak delay: 14 at 120 s, 4 below 20 s.

**Trials 43 and 47 as an off-peak delay test.** The two trials differ almost only in the off-peak delay (15 vs 120 s) and the threshold (90 vs 80). Every other value is within 2 %. So they repeat the D15 test of §5 with nearly one parameter changed.

### Validation on the 15 validation dates

Run folders: `calibration_outputs/vali_fit_of_calibration_sc_3_phase6-recalibration_Nov_22nd_no_tt_obj_claude_trial{43,47}_vali`, with the parity plots there (not in git). 5 seeds; about 65 min per run.

| Run | Validation score | Calibration score |
|---|---|---|
| Trial 38 | **2.326** | 2.879 |
| **Trial 43** | 2.396 | **2.709** |
| Trial 47 | 2.472 | 2.779 |
| Trial 37 | 2.620 | 2.828 |
| Trial 32 | 2.631 | 2.868 |
| Phase 5 trial 54 | 2.674 | 3.138 |

Paired differences (per date, ± SE, 15 dates):

| | Difference | First run better on |
|---|---|---|
| Trial 43 − trial 38 | +0.07 ± 0.14 | 7 / 15 |
| Trial 43 − trial 47 | −0.08 ± 0.09 | 9 / 15 |
| Trial 43 − trial 37 | −0.22 ± 0.14 | 9 / 15 |
| Trial 43 − trial 54 | −0.28 ± 0.17 | 9 / 15 |
| Trial 47 − trial 38 | +0.15 ± 0.11 | 7 / 15 |
| Trial 47 − trial 37 | −0.15 ± 0.11 | 9 / 15 |
| Trial 47 − trial 54 | −0.20 ± 0.11 | 10 / 15 |

Bias (sim − real, mean over the 15 dates):

| KPI | Trial 43 | Trial 47 | Trial 38 | Trial 37 | Trial 54 |
|---|---|---|---|---|---|
| Rejected % | −0.37 | −0.23 | −0.13 | −0.17 | −0.84 |
| Peak rejected % | −1.11 | −1.01 | −0.90 | −0.76 | −2.07 |
| Declined % | **+0.29** | +0.65 | +1.29 | +1.24 | +1.57 |
| Rides per veh-rev-h | +0.20 | +0.18 | +0.12 | +0.18 | +0.20 |
| AM wait, s | −39 | −23 | −43 | −31 | −12 |
| PM wait, s | −61 | −56 | −58 | −76 | −33 |
| **Off-peak wait, s** | **+20** | +88 | −10 | +68 | +77 |
| p90 peak wait, s | −90 | −78 | −99 | −120 | −152 |
| Cancelled % | −1.95 | −1.83 | −1.23 | −1.73 | −0.66 |
| Pooled % | +2.42 | +0.83 | −0.90 | +0.93 | +1.63 |

Acceptance checks (plan.md, Phase 6):

| Check | Trial 43 | Trial 47 | Trial 38 | Trial 54 |
|---|---|---|---|---|
| Peak-wait bias < 80 s | met | met | met | met |
| Score no worse than trial 54 (2.674) | met | met | met | – |
| KPIs failing the across-date SD check (one seed, D12) | **3 of 10** | 4 of 10 | 4 of 10 | 6 of 10 |

Trial 43 fails on rides per veh-rev-h, cancelled % and p90 peak wait. Trial 47 fails on those three and on peak rejected %.

**Declines by period** (D8; `phase5/decline_by_period.py`, seed 42):

| Period | Trial 43 | Trial 47 | Trial 38 | Real |
|---|---|---|---|---|
| AM peak | 26.7 % | 26.7 % | 27.8 % | 23.7 % |
| PM peak | 26.8 % | 27.5 % | 28.1 % | 25.6 % |
| Off-peak | 22.5 % | 22.3 % | 21.8 % | 22.2 % |

**Cancellation timing** (D9, D18; `cancel_timing.py`, seed 42; `cancel_timing_phase6_vali.txt` now holds trials 32, 37, 38, 43 and 47):

| | Trial 43 | Trial 47 | Trial 38 | Real (15 dates) |
|---|---|---|---|---|
| Cancellations | 322 | 346 | 354 | 466 |
| Median, s | 1800 | 1800 | 1800 | 180 |
| % within 600 s | 0 | 0 | 0 | 78 |
| % within 900 s | 0 | 1.7 | 0.3 | 86 |
| % within 1200 s | 1.2 | 10.4 | 3.4 | 92 |
| % at the window end (1800 s) | 88 | 77 | 90 | – |

**Findings.**
- **Trial 43 ties trial 38 on validation.** It scores 2.396 against 2.326: paired +0.07 ± 0.14, better on 7 of 15 dates. Trial 43 has the best calibration score so far and is second on validation. Its lead over trials 37 and 54 (−0.22 and −0.28, about 1.6 SE, 9 of 15 dates) is weaker than trial 38's (2.2–2.9 SE, 11–12 of 15).
- **The off-peak delay effect repeats.** Trial 43 (15 s) has an off-peak wait 67 s shorter than trial 47 (120 s): bias +20 s against +88 s, with nearly everything else the same. That is the third time (D15, §4, §5).
  - The score difference is small: −0.08 ± 0.09 on validation and −0.07 on calibration. Trial 43 does slightly worse on AM wait, rejections and pooled %.
  - The two validated settings with a short off-peak delay (38, 43) are the two best on validation. The three with 120 s (32, 37, 47) score 2.47–2.63.
- **The calibration score barely responds to the off-peak delay** (Spearman −0.06 over the BO trials), even though the validation score does. One candidate is a smaller off-peak wait error on the calibration dates (§5: trial 54's off-peak bias is +46 s on the 48 calibration dates, +77 s on the 15 validation dates). Not checked for the Phase 6 trials.
- **The calibration and validation rankings agree better than in §5.** For the five validated Phase 6 trials, the calibration order is 43, 47, 37, 32, 38 and the validation order is 38, 43, 47, 37, 32. Only trial 38 is out of place, and it is the one with the near-zero off-peak delay.
- **Trial 43 fails the across-date SD check for 3 of 10 KPIs**, the first setting below 4. Its declines are the closest to real (+0.29 points). The D8 check passes (the peaks decline more than the off-peak), but the peaks are still +3.0 and +1.2 points high.
- **The cancellation model is "cancel if still waiting at 30 min" in trial 43 too, and now the time constant causes it.** The optimizer has pushed `decision_time_constant` to its 600 s upper bound.
  - With a threshold of 90, the state of a rider with the worst offer (settling at 100 × q with q = −1, little noise) reaches the threshold only after 600 × ln 10 ≈ 1400 s. No rider can cancel early.
  - Trial 43 has no cancellation within 900 s and 88 % at the window end. It also has the fewest cancellations (322, real 466) and the largest cancelled % bias (−1.95).
  - Capping the threshold alone (§5) would no longer prevent this. At a 600 s time constant, a threshold of 40 still gives an earliest cancellation of about 300 s. A timing KPI in the objective, or a lower upper bound on the time constant, would.

**Next steps (not decided; the HPC job keeps running).**
- Trials 38 and 43 are tied as the Phase 6 setting so far. The choice waits for the end of the run, and promising trials from the remaining 18 go to validation as before.
- The open structural issues for a later setup are those of §5, with the cancellation item widened:
  - cancellation timing: a timing KPI in the objective, or bounds on both `decision_threshold` and `decision_time_constant`;
  - the delay order (peak ≥ off-peak);
  - why the calibration score barely responds to the off-peak delay (the off-peak wait error on the calibration dates).

Reproduce (from the repo root; the validation runs overwrite the three input files, so back them up first):
```
python vali_script_sc_3.py --dates vali --params 43      # also 47
python vali_compare_sc_3.py t43=<run folder> t47=<run folder> t38=<run folder> t37=<run folder> t54=<run folder> --out <prefix>
python docs/analysis/phase5/decline_by_period.py <run folder>
python docs/analysis/phase6/cancel_timing.py <trial 32, 37, 38, 43, 47 run folders> > docs/analysis/phase6/cancel_timing_phase6_vali.txt
python parity_plot_sc_3.py <run folder>
```

## 7. The finished calibration and the validation of trials 49, 57 and 65 (65 of 65 trials, 2026-11-27)

**The run.** The HPC job (59933213) finished all 65 trials (25 Sobol, 40 BO) at 18:54 on 2026-11-27, after 124.5 h. The best calibration score stayed with **trial 43 (2.709)**: no BO trial after it improved on it, the last 22 included. Ax's model puts trial 43's expected score at 2.799, so its observed 2.709 is probably helped by noise. FleetPy failed twice in the whole run, and the script reran the date with the fleet at half size both times:
- Sobol trial 13, 2024-04-17 (§5);
- **BO trial 56, 2024-04-02** (2026-11-26 23:17). Trial 56's values are close to trial 47's (2.779), so its 2.931 probably overstates its true score and makes that region look worse to the optimizer. One point among many there; the cause would be in the slurm `.err` file, not checked.

Trials 48–65, by calibration score (bold = at a bound):

| Trial | Calibration score | `op_max_wait_time`, s | `op_detour_time_factor` | `diffusion_wait_time_bound_lower`, s | `decision_time_constant`, s | `decision_threshold` | `random_term_variance` | `rider_decline_base` | `op_dispatch_delay` (peak), s | `op_dispatch_delay_offpeak`, s |
|---|---|---|---|---|---|---|---|---|---|---|
| 65 | 2.774 | 2395 | 51.7 | 1602 | **600** | **100.0** | **0.5** | 0.106 | **60** | **0** |
| 49 | 2.803 | 2287 | 51.9 | 1720 | **600** | 94.4 | **0.5** | 0.111 | **60** | 45 |
| 57 | 2.809 | 2378 | 54.1 | 1592 | **600** | **100.0** | **0.5** | 0.092 | **60** | **0** |
| 48 | 2.811 | 2318 | 52.0 | 1516 | **600** | **100.0** | **0.5** | 0.100 | **60** | **120** |
| 50 | 2.844 | 2300 | 49.7 | 1602 | 448 | 80.4 | **0.5** | 0.107 | **60** | **0** |
| 51 | 2.848 | 2329 | 54.0 | 1617 | **600** | **100.0** | **5.0** | 0.109 | **60** | **120** |
| 59 | 2.874 | 2379 | 53.2 | 1633 | **600** | **100.0** | **0.5** | 0.099 | **60** | **120** |
| 60 | 2.876 | 2301 | 53.0 | 1557 | 540 | **100.0** | **0.5** | 0.104 | **60** | **0** |
| 58 | 2.920 | 2210 | 42.5 | 1625 | **30** | 45.0 | **0.5** | 0.106 | **60** | **0** |
| 56 | 2.931 | 2349 | 52.7 | 1586 | **600** | 87.0 | **0.5** | 0.115 | **60** | **120** |
| 52 | 3.043 | 2377 | 53.3 | 1564 | **600** | **100.0** | **0.5** | 0.106 | **200** | 22 |
| 62 | 3.088 | **2700** | 55.2 | 1457 | **600** | **100.0** | **0.5** | 0.122 | **60** | **0** |
| 55 | 3.360 | **2700** | **70.0** | 1415 | **600** | **100.0** | **0.5** | 0.081 | **60** | **0** |
| 64 | 3.414 | 2100 | 44.5 | 1868 | **30** | **10.0** | **0.5** | 0.095 | **60** | **120** |
| 63 | 3.483 | **2700** | 54.8 | **1000** | **600** | **100.0** | **0.5** | 0.053 | **60** | **0** |
| 53 | 3.529 | 2235 | **70.0** | **1900** | **600** | **100.0** | **0.5** | 0.121 | **60** | **120** |
| 61 | 4.777 | 1773 | **70.0** | **1000** | **600** | **100.0** | **5.0** | 0.144 | **60** | 55 |
| 54 | 5.018 | **1700** | 52.6 | 1700 | **30** | **100.0** | **0.5** | 0.156 | **200** | **120** |

- **The late trials mostly probed bound corners** (52–55, 61–64) and scored 3.0–5.0. Only trials 65, 49 and 57 came within 0.1 of trial 43.
- **Spearman with the score over the 40 BO trials:** peak delay +0.69, `random_term_variance` +0.36, `diffusion_wait_time_bound_lower` +0.14, `rider_decline_base` +0.08, `op_max_wait_time` −0.01, off-peak delay −0.02, `op_detour_time_factor` −0.05, `decision_threshold` −0.15, `decision_time_constant` −0.36. The peak delay stayed at its 60 s lower bound throughout; the calibration score never responded to the off-peak delay.
- **The two trials with fast cancellation decisions scored worse:** trial 58 (time constant 30 s, threshold 45) 2.920 and trial 64 (30 s, threshold 10) 3.414. This fits §6 (the objective rewards cancelling at the window end), but their other values differ too.

### Validation of trials 49, 57 and 65, and all validated settings

Run folders: `calibration_outputs/vali_fit_of_calibration_sc_3_phase6-recalibration_Nov_22nd_no_tt_obj_claude_trial{49,57,65}_vali`, with the parity plots there (not in git). 5 seeds; 65–70 min per run.

| Run | Validation score | Calibration score | Off-peak delay, s | Trial 65 − this run (paired, ± SE) | Trial 65 better on |
|---|---|---|---|---|---|
| **Trial 65** | **2.287** | 2.774 | 0 | | |
| Trial 49 | 2.319 | 2.803 | 45 | −0.03 ± 0.12 | 10 / 15 dates |
| Trial 38 | 2.326 | 2.879 | 0.8 | −0.04 ± 0.13 | 7 / 15 |
| Trial 43 | 2.396 | **2.709** | 15 | −0.11 ± 0.12 | 7 / 15 |
| Trial 57 | 2.424 | 2.809 | 0 | −0.14 ± 0.10 | 10 / 15 |
| Trial 47 | 2.472 | 2.779 | 120 | −0.19 ± 0.11 | 12 / 15 |
| Trial 37 | 2.620 | 2.828 | 120 | −0.33 ± 0.12 | 11 / 15 |
| Trial 32 | 2.631 | 2.868 | 120 | −0.34 ± 0.13 | 11 / 15 |
| Phase 5 trial 54 | 2.674 | 3.138 | – | −0.39 ± 0.16 | 11 / 15 |

Among the new ones: trial 49 − trial 38 −0.01 ± 0.17 (7 / 15); trial 57 − trial 38 +0.10 ± 0.16 (4 / 15); trial 57 − trial 43 +0.03 ± 0.12 (6 / 15).

Bias (sim − real, mean over the 15 dates):

| KPI | Trial 65 | Trial 49 | Trial 38 | Trial 43 | Trial 57 | Trial 54 |
|---|---|---|---|---|---|---|
| Rejected % | −0.12 | +0.38 | −0.13 | −0.37 | −0.06 | −0.84 |
| Peak rejected % | −0.62 | +0.18 | −0.90 | −1.11 | −0.34 | −2.07 |
| Declined % | +0.32 | +0.87 | +1.29 | +0.29 | −0.93 | +1.57 |
| Rides per veh-rev-h | +0.21 | +0.20 | +0.12 | +0.20 | +0.24 | +0.20 |
| AM wait, s | −33 | −32 | −43 | −39 | −29 | −12 |
| PM wait, s | −42 | −28 | −58 | −61 | −37 | −33 |
| Off-peak wait, s | **+4** | +41 | −10 | +20 | +9 | +77 |
| p90 peak wait, s | −63 | −64 | −99 | −90 | −68 | −152 |
| Cancelled % | −1.82 | −2.85 | −1.23 | −1.95 | −1.86 | −0.66 |
| Pooled % | +0.97 | +1.68 | −0.90 | +2.42 | +2.82 | +1.63 |

Acceptance checks (plan.md, Phase 6):

| Check | Trial 65 | Trial 49 | Trial 38 | Trial 43 | Trial 57 | Trial 54 |
|---|---|---|---|---|---|---|
| Peak-wait bias < 80 s | met | met | met | met | met | met |
| Score no worse than trial 54 (2.674) | met | met | met | met | met | – |
| KPIs failing the across-date SD check (one seed, D12) | 4 of 10 | 3 of 10 | 4 of 10 | 3 of 10 | 3 of 10 | 6 of 10 |

Failing KPIs: trial 65 rides per veh-rev-h, PM wait, cancelled %, p90 peak wait; trial 49 rides per veh-rev-h, p90 peak wait, pooled %; trial 57 rides per veh-rev-h, cancelled %, p90 peak wait.

**Declines by period** (D8; `phase5/decline_by_period.py`, seed 42):

| Period | Trial 65 | Trial 49 | Trial 57 | Trial 38 | Trial 43 | Real |
|---|---|---|---|---|---|---|
| AM peak | 25.8 % | 27.1 % | 24.3 % | 27.8 % | 26.7 % | 23.7 % |
| PM peak | 25.3 % | 27.3 % | 24.8 % | 28.1 % | 26.8 % | 25.6 % |
| Off-peak | 21.6 % | 23.3 % | 20.7 % | 21.8 % | 22.5 % | 22.2 % |

All pass D8 (the peaks decline more than the off-peak).

**Cancellation timing** (D9, D18; `cancel_timing.py`, seed 42; `cancel_timing_phase6_vali.txt` now holds all eight validated Phase 6 trials):

| | Trial 65 | Trial 49 | Trial 57 | Trial 38 | Trial 43 | Real (15 dates) |
|---|---|---|---|---|---|---|
| Cancellations | 330 | 265 | 344 | 354 | 322 | 466 |
| Median, s | 1800 | 1800 | 1800 | 1800 | 1800 | 180 |
| % within 1200 s | 0 | 0.8 | 0 | 3.4 | 1.2 | 92 |
| % at the window end (1800 s) | 97.9 | 93.2 | 99.4 | 90.4 | 88.2 | – |

**Findings.**
- **Trial 65 has the best validation score, 2.287, but it is tied with trials 49 and 38** (paired −0.03 and −0.04, about 0.3 SE). Trials 43 and 57 are about 1 SE behind. Against the settings with a 120 s off-peak delay and trial 54, trial 65 is better by 0.19–0.39 on 11–12 of 15 dates (1.7–2.9 SE), as consistent as trial 38's margins (§5).
- **Trial 65 is the only setting near the top on both date sets:** second on calibration (2.774, within noise of trial 43, whose expected score in Ax's model is 2.799) and first on validation. Over the eight validated Phase 6 trials, the two scores agree only loosely (Spearman 0.40).
- **The off-peak delay sets the off-peak wait, on all eight trials.** Off-peak wait bias at a delay of 0–1 s: −10 to +9 s (trials 38, 57, 65); 15 s: +20 s (43); 45 s: +41 s (49); 120 s: +68 to +88 s (32, 37, 47). The three 120 s settings are also the three worst on validation (2.47–2.63, against 2.29–2.42). The calibration score does not reflect this (Spearman −0.02); see §5–6 for the candidate cause.
- **Trial 65's other KPIs:** rejections (−0.12) and declines (+0.32) are close to real; peak waits are 33–42 s short; p90 peak wait is 63 s short, the smallest p90 bias of all settings; cancelled % is −1.82 points; it fails the SD check on 4 of 10 KPIs (trial 54: 6), with PM wait newly in the list.
- **Cancellation timing is the same in every top setting:** 88–99 % of cancellations at the 30 min window end, none earlier than 900 s in trials 43, 49, 57 and 65 (real median 180 s). Trial 65 (threshold 100) cannot cancel before the window end at all, because the decision state never reaches the threshold (§2). The cancellation share is 1.2–2.9 points low in all of them. No setting from this calibration has realistic cancellation timing.

**Recommendation for the Phase 6 setting: trial 65** (decision open, user). It has the best validation score and the second-best calibration score, consistent margins over trial 54 and the 120 s settings, the smallest off-peak wait bias (+4 s), and passes the plan's Phase 6 checks except the cancellation timing. Trials 49 and 38 are tied with it on validation. Trial 49 fails one KPI fewer on the SD check but has the fewest cancellations (265) and a +41 s off-peak bias. Trial 38 has the most cancellations (cancelled % −1.23) but the worst calibration score of the three (2.879).

**For a later setup** (unchanged from §5–6): cancellation timing (a timing KPI in the objective, or bounds on both `decision_threshold` and `decision_time_constant`); the delay order (peak ≥ off-peak; the peak delay never left its 60 s bound); and why the calibration score does not see the off-peak delay.

Reproduce (from the repo root; the validation runs overwrite the three input files, so back them up first):
```
python vali_script_sc_3.py --dates vali --params 65      # also 49, 57
python vali_compare_sc_3.py t65=<run folder> t49=<run folder> t38=<run folder> t43=<run folder> t57=<run folder> t47=<run folder> t37=<run folder> t32=<run folder> t54=<run folder> --out <prefix>
python docs/analysis/phase5/decline_by_period.py <run folder>
python docs/analysis/phase6/cancel_timing.py <trial 32, 37, 38, 43, 47, 49, 57, 65 run folders> > docs/analysis/phase6/cancel_timing_phase6_vali.txt
python parity_plot_sc_3.py <run folder>
```

## 8. Trial 38 with the travel-time CVs at their upper bounds (D5, 2026-12-06)

**Question.** Phase 6 fixes the six `CV_group_*` at trial 54's low values (D5), because in Phase 5 the optimizer could not place them. How much do they matter in the Phase 6 model? This is the test D5 set for after Phase 6.

**Run.** Trial 38 with all six CVs at the upper bounds of their Phase 5 range, everything else at trial 38's values, on the 15 validation dates with 5 seeds. It ran in a copy of the repo at `f5a9027`; the code is the same as on disk. Run folder `<scratchpad copy>/calibration_outputs/t38_cv_upper_vali` (not kept in the repo). It took 70 min, with no FleetPy failure and no fallback.

| CV (peak / off-peak) | Group 1 | Group 2 | Group 3 |
|---|---|---|---|
| Trial 38 (fixed, trial 54's values) | 0.05 / 0.05 | 0.05 / 0.10 | 0.30 / 0.20 |
| This run (Phase 5 upper bounds) | 0.70 / 0.50 | 0.70 / 0.70 | 1.10 / 0.90 |

| | Trial 38 | Trial 38, upper-bound CVs |
|---|---|---|
| Validation score | **2.326** | 2.657 |
| This run − trial 38 (paired, ± SE) | | **+0.33 ± 0.14**, worse on 10 / 15 dates |
| Peak-wait bias < 80 s | met (AM −43, PM −58 s) | **not met** (AM −56, PM −90 s) |
| KPIs failing the across-date SD check (one seed, D12) | 4 of 10 | 2 of 10 |
| Mean ride time, all served riders (5 seeds) | 719 s | 695 s (−3.4 %) |
| Median ride time / direct time (seed 42) | 1.128 | 1.098 |

The largest per-date changes are 2024-05-28 +1.28, 2024-02-27 +1.19, 2024-05-30 +1.04, and 2024-02-29 −0.49.

Bias (sim − real, mean over the 15 dates):

| KPI | Trial 38 | Upper-bound CVs |
|---|---|---|
| Rejected % | −0.13 | −0.40 |
| Peak rejected % | −0.90 | −1.38 |
| Declined % | +1.29 | +0.94 |
| Rides per veh-rev-h | +0.12 | +0.20 |
| AM wait, s | −43 | −56 |
| PM wait, s | −58 | −90 |
| Off-peak wait, s | −10 | −19 |
| p90 peak wait, s | −99 | −130 |
| Cancelled % | −1.23 | −1.90 |
| Pooled % | −0.90 | −1.34 |

Across-date SD ratio, one seed (sim / real): p90 peak wait 0.49 → 0.50, rejected % 0.77 → 0.76, AM wait 0.72 → 0.75, rides per veh-rev-h 0.65 → 0.72, pooled % 0.66 → 0.79, cancelled % 1.54 → 1.31. Seed SD of the peak waits: AM 84 → 71 s, PM 81 → 70 s.

**Findings.**
- **The upper-bound CVs make the vehicles faster, as in Phase 5 §2.** The direct times are the same (610 vs 612 s, seed 42), but the median ratio of ride time to direct time drops from 1.128 to 1.098, and the mean ride time by 3.4 %. Phase 5 §2 found 4–5 % on the two quick-test dates, with the cause most likely the 5-min redraw (D6): a vehicle on a slow draw finishes its link at the next, usually faster, draw, which cuts the slow tail of the lognormal. Confirmed on 2026-12-15 ([det_vs_full/findings.md](../det_vs_full/findings.md) §9); the worse score was not confirmed there for trial 65.
- **Everything else follows from the faster fleet.** More rides per veh-rev-h, shorter waits in every period, fewer rejections and fewer cancellations. Only declines move towards real, through the shorter offered waits. Since trial 38's waits were already short, the score gets worse by 0.33, about the same as in Phase 5 §2 (0.35 on two dates). The PM peak-wait bias fails the 80 s check.
- **The CVs do not add the missing across-date variation.** The p90 peak wait stays as flat across dates as before (SD ratio 0.50), and rejections and waits barely change. The SD check passes for two more KPIs only because rides per veh-rev-h and pooled % cross the 0.7 line. The spread of peak waits between seeds goes down, not up. Link-level noise averages out over a trip and over a day, so it cannot make a whole day harder (D14).
- **So the CVs act as a speed factor at the high end, not as travel-time variability.** Up to the trial-32 values they change nothing beyond noise (Phase 5 §2); at the upper bounds they speed up the fleet through the redraw artefact. That explains why the optimizer could not place them in Phase 5: the score is flat over most of the range, and at the high end the speed-up can be offset by other parameters (dispatch delay, maximum wait).

**Where this leaves the CVs.**
- **Fixing them (D5) holds.** The test confirms Phase 5 §2 on the 15 validation dates with the Phase 6 model. The fixed low values sit in the flat range, where ride times match real (Phase 5 §2: same-trip ride-time error −0.6 / +0.5 % at the lower bounds), so the network speeds stay those of the WI-4 fit.
- **The reason for fixing them needs one correction.** "The CVs have little impact because a trip crosses many links" holds for the low and middle range. At high values they do have an impact, through a bias in the speeds, not through variability.
- **Higher CVs would need D6 first.** If real link travel times vary more than the fixed values, the model cannot represent it without changing the redraw (keep a vehicle's draw until it leaves the link, or redraw per traversal). D6 (no change) is fine while the CVs stay low.
- **D14 needs a different route.** Hard days that are too mild will not be fixed by the CVs; a per-date travel-time factor or per-date fleet shortfalls remain the candidates.
- One-at-a-time effects of the six CVs were not tested, and the model was not recalibrated at high CVs. A calibration could offset part of the speed-up, but only by bending other parameters away from their real meaning.

Reproduce (from the repo root; the validation runs overwrite the three input files, so back them up first, or run in a copy):
```
python vali_script_sc_3.py --dates vali --params 38 --name t38_cv_upper_vali --set CV_group_1_peak=0.7 --set CV_group_1_offpeak=0.5 --set CV_group_2_peak=0.7 --set CV_group_2_offpeak=0.7 --set CV_group_3_peak=1.1 --set CV_group_3_offpeak=0.9
python vali_compare_sc_3.py t38=<trial 38 run folder> t38cv=calibration_outputs/t38_cv_upper_vali --out <prefix>
```

## 9. One dispatch delay or two? Trial 65 with a single delay all day (to-do item 2, 2026-12-06)

**Question.** Phase 6 split the dispatch delay into a peak and an off-peak delay (D15). The calibration put the peak delay at its 60 s lower bound and the off-peak delay near 0 s. Phase 6 never ran with a single delay, so is the split needed?

**Runs.** Trial 65 on the 15 validation dates, 5 seeds, with one delay all day. Everything else stays at trial 65's values.
- A: 0 s all day (`--set op_dispatch_delay=0`).
- B: 60 s all day (`--set op_dispatch_delay_offpeak=60`).

Each ran in its own copy of the repo at `6697d96` (the code is the same as on disk), in parallel, 74 min each, with no FleetPy failure and no fallback. Run folders `<scratchpad copy>/calibration_outputs/t65_delay{0,60}_allday_vali`, with parity plots (not kept in the repo).

| Run | Peak / off-peak delay | Validation score | Run − trial 65 (paired, ± SE) | Better than trial 65 on |
|---|---|---|---|---|
| Trial 65 (calibrated) | 60 / 0 s | 2.287 | | |
| B: 60 s all day | 60 / 60 s | **2.273** | −0.01 ± 0.10 | 7 / 15 dates |
| A: 0 s all day | 0 / 0 s | 2.469 | **+0.18 ± 0.13** | 4 / 15 |

B − A: −0.20 ± 0.14, B better on 12 / 15 dates. B − trial 65 per date runs from −0.55 (2024-04-30) to +0.88 (2024-02-29).

Bias (sim − real, mean over the 15 dates) and parity RMSE across dates:

| KPI | Trial 65 | 60 s all day | 0 s all day |
|---|---|---|---|
| AM wait, s (RMSE) | −33 (111) | **−16 (100)** | −77 (119) |
| PM wait, s (RMSE) | −42 (123) | **−36 (116)** | −66 (138) |
| Off-peak wait, s (RMSE) | **+4 (64)** | +42 (85) | −10 (72) |
| p90 peak wait, s (RMSE) | −63 (153) | −55 (157) | −89 (163) |
| Declined % | +0.32 | +0.83 | −0.17 |
| Rejected % | −0.12 | −0.11 | −0.23 |
| Peak rejected % | −0.62 | −0.55 | −0.70 |
| Rides per veh-rev-h | +0.21 | +0.20 | +0.22 |
| Cancelled % | −1.82 | −1.92 | −2.02 |
| Pooled % (RMSE) | +0.97 (4.5) | +0.61 (5.2) | +2.15 (5.1) |
| Peak-wait bias < 80 s | met | met | met |
| KPIs failing the across-date SD check (one seed, D12) | 4 of 10 | 5 of 10 | 4 of 10 |

**Findings.**
- **On the score, the split is not needed.** One 60 s delay all day scores the same as trial 65's calibrated split (−0.01 ± 0.10). The two are a trade: the split fits the off-peak wait (+4 vs +42 s) and pooling, the single 60 s delay fits the AM and PM peak waits (−16 / −36 vs −33 / −42 s). The objective weighs these about equally.
- **The off-peak delay reaches into the AM peak.** With the off-peak delay at 60 s instead of 0, the AM peak wait is 17 s longer, though the peak delay is the same. Requests made shortly before 08:00 and the vehicles they occupy carry the delay into the peak window, so the two delays are not independent knobs.
- **The off-peak wait follows the off-peak delay, as in §7.** +60 s of off-peak delay gives +38 s of off-peak wait bias (trial 49, 45 s: +41 s).
- **The 60 s peak delay matters.** With no delay at all, the peak waits drop well below real (AM −77, PM −66, p90 −89 s) and pooling rises by 1.2 points; the score is 0.18 ± 0.13 worse than trial 65 (about 1.4 SE, 11 of 15 dates). The calibration score favoured shorter peak delays over the BO trials (Spearman +0.69, §7), but on the validation dates going from 60 to 0 s at trial 65's other values makes the fit worse. With the peak delay's lower bound at 0 (to-do item 1), the rerun could move towards a setting that the validation does not support (D16).
- **The parity plots show the same trade.** The 60 s single delay puts the AM peak points closest to the 1:1 line and lifts the off-peak points above it, mostly on the quieter days. The 0 s delay drops the AM and PM peak points below the line on the busy days. Rejections, rides per veh-rev-h, cancellations, p90 peak wait and pooling look alike in all three.

**For the next run.**
- The calibration score cannot place the off-peak delay (Spearman −0.02 over the 40 BO trials, §7), while the validation places it clearly: off-peak wait bias −10 to +9 s at 0–1 s in trials 38, 57 and 65, and on the line again in this test. A free off-peak delay is therefore a dimension the objective does not use.
- The real data have the longer fixed delay at the peaks (§4). Peak ≥ off-peak holds automatically if the off-peak delay is 0.
- Recommended: keep the two delays in the code, fix the off-peak delay at 0 s, and calibrate only the peak delay. This keeps the better off-peak fit of the split, uses one search dimension as a single delay would, and settles the order of the delays (to-do item 3). Caveat: the value 0 comes from the validation dates, so the validation is then no longer fully independent for this one parameter.
- Whether the peak delay's lower bound should be 0 (item 1) is open: see the fourth finding.

Reproduce (from the repo root; the validation runs overwrite the three input files, so back them up first, or run in a copy):
```
python vali_script_sc_3.py --dates vali --params 65 --name t65_delay0_allday_vali --set op_dispatch_delay=0
python vali_script_sc_3.py --dates vali --params 65 --name t65_delay60_allday_vali --set op_dispatch_delay_offpeak=60
python vali_compare_sc_3.py t65=<trial 65 run folder> d0=calibration_outputs/t65_delay0_allday_vali d60=calibration_outputs/t65_delay60_allday_vali --out <prefix>
python parity_plot_sc_3.py calibration_outputs/t65_delay0_allday_vali      # also t65_delay60_allday_vali
```

## 10. What realistic cancellation timing costs: trial 65 with early cancellations (to-do item 4, 2026-12-07)

**Question.** No Phase 6 setting cancels at realistic times. Trial 65 (`decision_threshold` 100, `decision_time_constant` 600 s) puts 98 % of its cancellations at the 1800 s window end, against a real median of 180 s (§7). The objective has no timing KPI. How much score does realistic timing cost, and through which KPIs?

**Runs.** Trial 65 on the 15 validation dates, 5 seeds, with only the two timing parameters changed. Everything else stays at trial 65's values.
- C1: time constant 120 s, threshold 30 (`--set decision_time_constant=120 --set decision_threshold=30`). This is the setting planned in item 4, as in test C1 of §3.
- C2: time constant 250 s, threshold 20 (test C2 of §3).

Each ran in its own copy of the repo with the same code as on disk, in parallel, about 80 min each, with no FleetPy failure and no fallback. Run folders `<scratchpad copy>/calibration_outputs/t65_tau120_th30_vali` and `t65_tau250_th20_vali`, with parity plots (not kept in the repo).

| Run | Time constant / threshold | Validation score | Run − trial 65 (paired, ± SE) | Better than trial 65 on |
|---|---|---|---|---|
| Trial 65 (calibrated) | 600 s / 100 | **2.287** | | |
| C1 | 120 s / 30 | 2.899 | **+0.61 ± 0.15** | 0 / 15 dates |
| C2 | 250 s / 20 | 2.795 | **+0.51 ± 0.16** | 3 / 15 |

C2 − C1: −0.10 ± 0.09, C2 better on 9 / 15 dates. C1 − trial 65 per date runs from +0.03 (2024-03-28) to +2.09 (2024-04-25).

Bias (sim − real, mean over the 15 dates):

| KPI | Trial 65 | C1 | C2 |
|---|---|---|---|
| Rejected % | **−0.12** | −2.00 | −1.99 |
| Peak rejected % | **−0.62** | −3.96 | −3.83 |
| Declined % | +0.32 | +0.29 | +0.37 |
| Rides per veh-rev-h | **+0.21** | +0.29 | +0.30 |
| AM wait, s | −33 | −23 | **−11** |
| PM wait, s | −42 | −22 | **−8** |
| Off-peak wait, s | +4 | +15 | **+3** |
| p90 peak wait, s | −63 | −67 | −68 |
| Cancelled % | −1.82 | −1.72 | −1.69 |
| Pooled % | **+0.97** | +3.64 | +3.19 |
| Peak-wait bias < 80 s | met | met | met |
| KPIs failing the across-date SD check (one seed, D12) | 4 of 10 | 4 of 10 | 5 of 10 |

In C1 and C2, rejected % and peak rejected % fail the SD check (SD ratio 0.47 and 0.45–0.47, trial 65: 0.81 and 0.77). In trial 65, PM wait and rides per veh-rev-h fail it instead.

Cancellation times (seed 42, `cancel_timing.py`):

| | Trial 65 | C1 | C2 | Real (15 dates) |
|---|---|---|---|---|
| Cancellations | 330 | 342 | 353 | 466 |
| Median, s | 1800 | 108 | 124 | 180 |
| % within 60 s | 0 | 23 | 9 | 40 |
| % within 200 s | 0 | 67 | 69 | 53 |
| % within 600 s | 0 | 80 | 88 | 78 |
| % within 1200 s | 0 | 87 | 94 | 92 |
| % at the window end (1800 s) | 98 | 11 | 2 | – |
| Mean time to cancel, s | 1794 | 393 | 282 | |
| Rider-hours waiting before cancelling (sum over the dates) | 165 | 37 | 28 | |

**Findings.**
- **Both settings bring the timing close to real.** C1 is nearer on the early cancellations (23 vs 40 % within 60 s), C2 on the tail (88 vs 78 % within 600 s). As in §3, no single setting matches both the early mass and the tail.
- **The share of riders who cancel hardly changes** (−1.7 to −1.8 points from real in all three). What changes is how long the riders who cancel stay in the system: about 30 min each in trial 65, about 5–7 min in C1 and C2.
- **The cost is in rejections.** With early cancellations, rejected % drops by 1.9 points and peak rejected % by 3.2–3.3, to 2 and 4 points below real. Pooling rises by 2.2–2.7 points and rides per veh-rev-h by 0.08–0.09. Waits move closer to real, most of all in C2 (AM −11, PM −8 s), but this gain is small against the rejections. Every date gets worse in C1. The loss is largest on the busy days, where trial 65 already rejected too few: on 2024-04-25, 2024-04-30 and 2024-02-29 the rejected % error goes from −1.9, −2.2 and −0.9 to −6.2, −6.5 and −4.0 points (C1; peak rejected % from −4.1, −4.9, −2.2 to −12.5, −10.7, −8.0). 2024-04-25 alone adds 2.1 to the score.
- **So trial 65's rejection fit relies on the late cancellations.** A rider who will cancel at 1800 s keeps a place in a vehicle's plan for half an hour. That most likely blocks the insertion of other riders, so they are rejected. With early cancellations that capacity is freed. The mechanism was not checked in the vehicle plans; the evidence is that only rejections, pooling and rides per veh-rev-h move while the cancellation share stays the same. It is the same mechanism as in §3, from the other side: there, slowing cancellations from seconds to about 100 s raised rejections.
- **This explains why the calibration pushed the threshold to its 100 upper bound and the time constant towards 600 s (§2, §7).** Late cancellations act as a capacity sink that the objective rewards with correct rejections, and no KPI sees the timing (§6, trials 58 and 64 in §7). The cancellation model therefore takes part in the hard-day question (D14): on busy days trial 65 gets its rejections partly from riders who are about to cancel, not from a real capacity limit.
- **+0.5 to +0.6 is an upper bound on the cost.** All other parameters stay at trial 65's values. A calibration with early cancellations would have to recover the 2 points of rejections elsewhere, for example through `op_max_wait_time` or the dispatch delay. Whether it can, without breaking the waits, is the open question.

**For the next run.**
- Bound the cancellation parameters so that cancellations come early, for example `decision_threshold` 10–50 and `decision_time_constant` 60–300 s (both settings above lie inside), and let the calibration rebalance the other parameters. With the current ranges it will choose the window end again.
- A timing KPI alone is the weaker route. To keep the optimizer away from the window end, it would have to outweigh a score gain of about 0.5. It can be added on top of the bounds.
- If the rerun cannot recover the rejections with early cancellations, that is itself a finding: the model misses a capacity loss on busy days that the late cancellations now stand in for (D14).
- The choice between the bounds and a timing KPI is the user's (to-do item 4).

Reproduce (from the repo root; the validation runs overwrite the three input files, so back them up first, or run in a copy):
```
python vali_script_sc_3.py --dates vali --params 65 --name t65_tau120_th30_vali --set decision_time_constant=120 --set decision_threshold=30
python vali_script_sc_3.py --dates vali --params 65 --name t65_tau250_th20_vali --set decision_time_constant=250 --set decision_threshold=20
python vali_compare_sc_3.py t65=<trial 65 run folder> c1=calibration_outputs/t65_tau120_th30_vali c2=calibration_outputs/t65_tau250_th20_vali --out <prefix>
python docs/analysis/phase6/cancel_timing.py <trial 65 run folder> calibration_outputs/t65_tau120_th30_vali calibration_outputs/t65_tau250_th20_vali
python parity_plot_sc_3.py calibration_outputs/t65_tau120_th30_vali      # also t65_tau250_th20_vali
```

## 11. Error of the operator's stop-time prediction: trial 65 at 0 % and 100 % (to-do item 9, 2026-12-07)

**Question.** The operator plans each stop with a predicted stop time, ceil(real × U(1 − e, 1 + e)) clipped to 10–400 s. Vehicles then stop for the real time. The error e = `max_rel_error_black_box_PUDO_duration` is fixed at 65.6 % in the constant config and is not calibrated. Phase 5 §1 found no effect beyond noise for 0, 30, 65.6 and 100 %, but only on the two quick-test dates with the Phase 3 hand setting. Does the error matter with the Phase 6 model on the 15 validation dates?

**Runs.** Trial 65 on the 15 validation dates, 5 seeds, with only the error changed:
- e0: error 0 %, so the operator knows each stop time exactly;
- e100: error 100 %.

`--set` does not cover this row, so each copy had the error set in its constant config (FleetPy's `00_config.json` of the runs confirms 0 and 100) and put back to 65.6 % afterwards. Each ran in its own copy of the repo with the same model code as on disk, in parallel, 74 min each, with no FleetPy failure and no fallback. Run folders `<scratchpad copy>/calibration_outputs/t65_pudoerr{0,100}_vali`, with parity plots (not kept in the repo).

| Run | Prediction error | Validation score | Run − trial 65 (paired, ± SE) | Better than trial 65 on |
|---|---|---|---|---|
| e0 | 0 % | 2.414 | +0.13 ± 0.09 | 6 / 15 dates |
| Trial 65 | 65.6 % | 2.287 | | |
| e100 | 100 % | **2.219** | −0.07 ± 0.09 | 7 / 15 |

e100 − e0: −0.20 ± 0.11, e100 better on 11 / 15 dates.

Bias (sim − real, mean over the 15 dates):

| KPI | 0 % | 65.6 % (trial 65) | 100 % |
|---|---|---|---|
| Rejected % | −0.78 | −0.12 | +0.10 |
| Peak rejected % | −1.00 | −0.62 | −0.56 |
| Declined % | +0.58 | +0.32 | +0.29 |
| Rides per veh-rev-h | +0.22 | +0.21 | +0.21 |
| AM wait, s | −29 | −33 | −37 |
| PM wait, s | −32 | −42 | −46 |
| Off-peak wait, s | +9 | +4 | −15 |
| p90 peak wait, s | −62 | −63 | −76 |
| Cancelled % | −1.94 | −1.82 | −1.96 |
| Pooled % | +1.51 | +0.97 | +1.16 |
| Peak-wait bias < 80 s | met | met | met |
| KPIs failing the across-date SD check (one seed, D12) | 3 of 10 | 4 of 10 | 3 of 10 |

**Findings.**
- **The error has a small effect that runs in one direction.** The score improves from 0 % to 65.6 % to 100 %, by 0.20 ± 0.11 over the whole range. Only the step from 65.6 % down to 0 % is larger than 1 SE (1.5 SE); 100 % is within noise of 65.6 %. Phase 5 §1 could not see this effect on two dates.
- **It works mainly through rejections.** With a larger error, rejected % rises from 0.8 points below real to on target, and declines fall slightly. A likely reason is that predictions that overestimate a stop time make some insertions look infeasible, so more requests are rejected. This was not checked in the insertion code's decisions.
- **The waits move the other way, but only a little.** With a larger error, the peak and off-peak waits get shorter (PM −32 → −46 s, off-peak +9 → −15 s, p90 −62 → −76 s). So part of the rejection gain at 100 % is given back in the waits.
- Rides per veh-rev-h and cancellations do not change.

**Update (2026-12-16, [det_vs_full/findings.md](../det_vs_full/findings.md) §10).** The "real" stop time here is the demand file's random draw. The 65.6 % is not supported by the data, and the rule rejects riders with long boarding times. For the recalibration the operator plans pickups with a calibrated constant instead, so the advice below applies only to the Phase 6 model.

**For the next run.**
- **Keep the error fixed at 65.6 %.** The effect over the whole plausible range (0.2) is about the size of the spread between the top Phase 6 settings (trials 65, 38, 49: within 0.04 ± 0.13). 100 % is not better than 65.6 % beyond noise.
- **Do not calibrate it.** Like the late cancellations in §10, it would mainly act as one more knob on rejections rather than estimate a property of the operator.
- **Do not set it to 0 %.** That was the only change that made the fit clearly worse (+0.13 ± 0.09).

Reproduce (in a copy of the repo; set `max_rel_error_black_box_PUDO_duration` in `studies/example_study/scenarios/constant_config_depot_cali_sc_1.csv` to 0, then to 100, before each run, and back to 65.60244936 after):
```
python vali_script_sc_3.py --dates vali --params 65 --name t65_pudoerr0_vali      # error 0 % in the constant config
python vali_script_sc_3.py --dates vali --params 65 --name t65_pudoerr100_vali    # error 100 %
python vali_compare_sc_3.py t65=<trial 65 run folder> e0=calibration_outputs/t65_pudoerr0_vali e100=calibration_outputs/t65_pudoerr100_vali --out <prefix>
python parity_plot_sc_3.py calibration_outputs/t65_pudoerr0_vali      # also t65_pudoerr100_vali
```
