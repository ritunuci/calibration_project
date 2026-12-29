# Full vs deterministic model

The study setup, the hypothesis and the decision rule are in [plan.md](../../plan.md), section "Full vs deterministic model study". In short:
- **Full model:** the Phase 6 model.
- **Deterministic model:** the same code without random travel times, per-rider stop times, the diffusion cancellation model and no-shows. Every pickup takes the calibrated `const_PUDO_duration`, and each accepted rider cancels with the fixed probability 0.07997 at request time + 0.5 × offered wait.

**Correction (2026-12-16):** where the sections below say a rider's "real boarding time", they mean the boarding time in the demand file. That is a random draw with the right distribution, not the rider's own recorded time (§10).

Both models were calibrated with the same objective (10 KPIs, fixed tolerances) on the same 48 dates and seeds. For each model the top 3 trials by calibration score were validated on the 15 validation dates with 5 seeds.

## 1. Calibration of the deterministic model (2026-12-09 to 12-11)

**Run.** Study `calibration_sc_3_deterministic_Dec_8th_no_tt_obj_claude` on the HPC (branch `deterministic-model` at `305249a`), 6 free parameters.
- Job 60432617 stopped after 9 trials on a `/dfs6b` storage error, which lost trial 10. Job 60456102 resumed the study and ran trial 10 again; it scored exactly the same (3.434), so the runs repeat exactly.
- The run stopped after **40 of the planned 65 trials** (25 Sobol + 15 BO). There were no failed dates and no retries. Mean evaluation time was 5,430 s per trial; Phase 6 took about 6,780 s.

| Trial | Calibration score | `op_max_wait_time` | `op_detour_time_factor` | `const_PUDO_duration` | `rider_decline_base` | Peak / off-peak delay |
|---|---|---|---|---|---|---|
| 40 | **2.148** | 2060 s | 51.1 | 77 s | 0.109 | 86 / 0 s |
| 32 | 2.150 | 2046 s | 50.7 | 64 s | 0.110 | 102 / 0 s |
| 37 | 2.159 | 2097 s | 51.3 | 71 s | 0.114 | 91 / 0 s |
| Full model, trial 43 (best of 65) | 2.709 | 2358 s | 52.9 | 30 s (fixed) | 0.106 | 60 / 15 s |

**Findings.**
- **The search had levelled off.** The best score has been 2.15 since trial 32, six BO trials lie within 2.148–2.218, and the last trial improved by only 0.002.
- **The deterministic model scores 0.56 lower on the calibration dates than the full model** (2.148 against 2.709). After its first 40 trials the full model's best was 2.825, so the shorter run, if anything, works against the deterministic model.
- **The stop time per pickup settled at 64–85 s** in the 10 best trials, above the real mean boarding time of 52 s.
- **The peak delay settled inside its range** (86–102 s in the top 3). In the full model it sat at its 60 s lower bound in all 10 best trials.
- **The off-peak delay went to its 0 s lower bound** in 13 of the 15 BO trials, as in the full model (to-do item 2).
- **`op_max_wait_time` is about 300 s lower than in the full model.** The detour factor and decline base are almost the same.

## 2. Validation and the verdict (2026-12-12)

**Runs.** `vali_script_sc_3.py --study calibration_sc_3_deterministic_Dec_8th_no_tt_obj_claude --params {40,32,37}` on the 15 validation dates, 5 seeds; the model is read from the study's `model.json`. Each run took about 48 minutes locally, with no failures, and the input files were restored afterwards. Run folders: `calibration_outputs/vali_fit_of_<study>_trial{40,32,37}_vali_deterministic`, each with `parity.png` and `parity_vs_full65.png` (overlaid with full trial 65; not in git). Full model: the existing runs of trials 43, 65 and 47 (Phase 6 findings §6–7).

**Decision rule** (agreed 2026-12-12, before the comparison was run): paired by date, a model counts as better if its per-date score is lower by more than 2 SE and it wins on at least 8 of the 15 dates; otherwise no difference. The main test is the mean of the 3 trials against the mean of the 3 trials. It is also applied per rank pair. Sensitivity check: the same comparison without the cancellation KPI.

In the table below, the difference is full − deterministic, per date. A positive value means the deterministic model is better.

| Comparison | 10 KPIs: difference ± SE | Deterministic wins (of 15) | Verdict | Without cancellations: difference ± SE | Verdict |
|---|---|---|---|---|---|
| **Mean of the 3 against the mean of the 3** | **+0.46 ± 0.21 (2.2 SE)** | **12** | **deterministic better** | +0.30 ± 0.20 (1.5 SE), 10 / 15 | no difference |
| Full 43 against deterministic 40 | +0.49 ± 0.24 (2.0 SE) | 12 | deterministic better | +0.33 ± 0.22 (1.5 SE) | no difference |
| Full 65 against deterministic 32 | +0.40 ± 0.20 (2.0 SE) | 12 | no difference (short of 2 SE by 0.001) | +0.24 ± 0.19 (1.3 SE) | no difference |
| Full 47 against deterministic 37 | +0.50 ± 0.23 (2.2 SE) | 12 | deterministic better | +0.33 ± 0.23 (1.4 SE) | no difference |

Validation scores (10 KPIs): deterministic trial 40 1.911, trial 32 1.890, trial 37 1.976; full trial 43 2.396, trial 65 2.287, trial 47 2.472. Without the cancellation KPI: deterministic 1.85 / 1.82 / 1.94, full 2.18 / 2.07 / 2.26. In all 9 full × deterministic pairings the deterministic model wins on 9–12 of the 15 dates. The full model wins none of the 9 pairings; the three closest all involve trial 65 (1.2–2.0 SE).

**Verdict: the deterministic model is better, so the hypothesis (the calibrated full model is better) is not supported.** Without the cancellation KPI the result is no difference, with the deterministic model still ahead on the mean.

**Update 2026-12-15 (§8):** the seeds 42–46 share their luck across dates when random travel times are off, so the SEs in this table are too small. With independent seeds the verdict holds for full 65 against deterministic 40 (+0.42 ± 0.19, 11 / 15), the only pair rerun.

**Update 2026-12-24 (§12):** after both models were recalibrated with the D19 wait rule and new seeds, the full model with the hazard cancellation model, the verdict is **no difference**: full − deterministic −0.08 ± 0.12 (0.7 SE), the full model better on 9 of 15 dates. The bin test gives the same result.

Bias (sim − real, mean over the 15 dates):

| KPI | Det 40 | Det 32 | Det 37 | Full 43 | Full 65 | Full 47 |
|---|---|---|---|---|---|---|
| Rejected % | +0.37 | −0.10 | −0.27 | −0.37 | −0.12 | −0.23 |
| Declined % | +1.07 | +1.17 | +1.53 | +0.29 | +0.32 | +0.65 |
| Rides per veh-rev-h | +0.16 | +0.20 | +0.19 | +0.20 | +0.21 | +0.18 |
| AM wait, s | −45 | −54 | −33 | −39 | −33 | −23 |
| PM wait, s | +29 | +10 | +51 | −61 | −42 | −56 |
| Off-peak wait, s | +21 | +1 | +13 | +20 | +4 | +88 |
| Cancelled % | −0.53 | −0.50 | −0.52 | −1.95 | −1.82 | −1.83 |
| p90 peak wait, s | −3 | −35 | +34 | −90 | −63 | −78 |
| Peak rejected % | +1.10 | +0.45 | +0.35 | −1.11 | −0.62 | −1.01 |
| Pooled % | +1.62 | +1.56 | +1.45 | +2.42 | +0.97 | +0.83 |
| Peak-wait bias < 80 s | met | met | met | met | met | met |
| KPIs failing the across-date SD check (one seed, D12) | 4 / 10 | 3 / 10 | 3 / 10 | 3 / 10 | 4 / 10 | 4 / 10 |

- **The deterministic model fits the busy peaks better.** PM wait, p90 peak wait and peak rejections are close to real in all three trials (PM +10 to +51 s, p90 −35 to +34 s). The full model is short on all three (PM −42 to −61 s, p90 −63 to −90 s, peak rejected −0.6 to −1.1 points).
- **The deterministic model is worse on declines** (+1.1 to +1.5 points against +0.3 to +0.7).
- **The parity plots** (`parity_vs_full65.png`) show the deterministic model following the real peak rejections with slope about 1.0 (full trial 65: 0.63). The full model stays about 200–300 s low on the busiest PM peaks.
  - Cancellations follow neither model across dates. The deterministic model's are flat at about 6.5 %. Full trial 65's scatter from 2.4 to 9.2 % (per-seed SD ratio 1.46).
- **Across-date spread:** both models fail the SD check for 3–4 of 10 KPIs. p90 peak wait and cancellations fail in all six runs.

## 3. Why the deterministic model scores better

**Where the gap comes from.** The table shows the mean per-date squared error per KPI (seed-mean error ÷ tolerance, squared). This is the bias part of the energy score, averaged over the 3 trials of each model.

| KPI | Deterministic (3-trial mean) | Full (3-trial mean) | Full − deterministic | Share of the gap |
|---|---|---|---|---|
| Cancelled % | 0.49 | 1.62 | 1.12 | 39 % |
| Rides per veh-rev-h | 1.64 | 2.09 | 0.46 | 16 % |
| PM wait | 1.36 | 1.81 | 0.45 | 16 % |
| Peak rejected % | 0.40 | 0.76 | 0.36 | 13 % |
| Rejected % | 0.39 | 0.63 | 0.24 | 8 % |
| Pooled % | 0.80 | 1.03 | 0.23 | 8 % |
| Off-peak wait | 0.67 | 0.88 | 0.21 | 7 % (mostly full trial 47's 120 s off-peak delay) |
| p90 peak wait | 1.05 | 1.13 | 0.08 | 3 % |
| Declined % | 0.68 | 0.58 | −0.11 | −4 % |
| AM wait | 1.51 | 1.32 | −0.19 | −7 % |
| Sum | 8.99 | 11.83 | 2.85 | |

The per-date gap does not follow the day's load: trial 40 against trial 65, Spearman with real peak rejected % −0.01. The largest gains are on 2024-04-30 (heavy) and 2024-03-28 (quiet).

What the riders and vehicles do (seed 42, mean over the 15 dates, `mechanisms.py`):

| | Det 40 | Det 32 | Det 37 | Full 43 | Full 65 | Full 47 | Real |
|---|---|---|---|---|---|---|---|
| Stop time per pickup | 77 s | 64 s | 71 s | rider's real boarding (mean ~52 s) | same | same | mean 52 s |
| Served riders per date | 297 | 296 | 296 | 307 | 310 | 305 | ~299 |
| Ride time ÷ direct time | 1.26 | 1.23 | 1.25 | 1.19 | 1.18 | 1.19 | |
| Passengers per vehicle-hour (KPI definition) | 3.14 | 3.18 | 3.17 | 3.19 | 3.21 | 3.17 | 3.00 |
| Cancellations per date | 25 | 26 | 25 | 21 | 22 | 23 | |
| Median cancellation time after the request | 430 s | 403 s | 404 s | 1800 s | 1800 s | 1800 s | 180 s |
| Cancellations at the 1800 s window end | 0 % | 0 % | 0 % | 91 % | 98 % | 78 % | |

**Two causes.**

1. **The full model's cancellation component is degenerate in its calibrated setting (39 % of the gap).** The calibration pushed `decision_threshold` and `decision_time_constant` to their bounds (Phase 6 findings §6–7). Most of the full model's cancellations therefore fall at the 1800 s window end: a rider cancels only if they are still waiting after 30 minutes.
   - The cancellation rate is too low: −1.8 to −2.0 points.
   - It tracks how many riders wait that long on a day, not real cancelling, so it varies too much between dates.
   - The deterministic coin uses the real rate. It can't follow the dates either, but its level is right, so its error is a third of the full model's.
   - This is not evidence that a coin is the better cancellation model. It is evidence that the diffusion model, as calibrated, is worse than the real average rate. Realistic timing in the full model costs about 2 points of rejections (findings §10 of Phase 6).
2. **The deterministic model has a capacity lever the full model lacks** (most of the rest; tested in §4).
   - In the deterministic model `const_PUDO_duration` is every pickup's stop time and also the constant term of the maximum ride time. The calibration set it to 64–77 s, about 25 s above the real mean boarding time. Vehicles therefore spend longer per rider: rides are 23–26 % longer than the direct trip instead of 18–19 %, and the model serves 296–297 riders instead of 305–310 (real about 299).
   - Peaks get busier as a result, which is where the PM wait, p90 peak wait and peak rejection gains come from.
   - In the full model the stop times come from the data and the constant is fixed at 30 s, so nothing can absorb the capacity the model overstates. That fits the long-standing excess in rides per veh-rev-h (D17) and the hard days being too mild (D14).
   - So the calibrated 64–77 s most likely stands in for those missing capacity losses rather than being a truer stop time.

A further factor: the full model's peak delay was held at its 60 s lower bound (to-do item 1), while the deterministic model found 86–102 s. §7 tests it. On seeds 42–46 its effect on the score looked about as large as the stop time's. On the new seeds (§4 and §7 addenda) it is small: +0.06 ± 0.09, against +0.35 ± 0.18 for the stop time.

## 4. Test B: deterministic trial 40 with 30 s pickups (2026-12-12)

**Question.** Does the calibrated stop time explain the deterministic model's non-cancellation advantage?

**Run.** Trial 40 with `--set const_PUDO_duration=30`, everything else unchanged. This sets every pickup's stop to 30 s, below the full model's real boarding times (mean ~52 s). It also sets the ride-time constant to 30 s, which gives almost the full model's maximum ride time (detour factor 51.1 against trial 65's 51.7). So the test cannot separate the two roles of the constant. Run time 47 minutes. Folder `..._trial40_pudo30_vali_deterministic`, with `parity_vs_t40_full65.png` (all three runs overlaid).

| | Det 40 (77 s) | Det 40 at 30 s | Full 65 |
|---|---|---|---|
| Validation score (10 KPIs) | 1.911 | 2.130 | 2.287 |
| Without the cancellation KPI | 1.848 | 2.076 | 2.066 |
| Served riders per date (seed 42) | 297 | 305 | 310 |
| Ride time ÷ direct time | 1.26 | 1.15 | 1.18 |
| Rides per veh-rev-h bias | +0.16 | +0.28 | +0.21 |
| Rejected % / peak rejected % bias | +0.37 / +1.10 | −0.79 / −0.52 | −0.12 / −0.62 |
| AM / PM / off-peak wait bias, s | −45 / +29 / +21 | −66 / −20 / −26 | −33 / −42 / +4 |
| p90 peak wait bias, s | −3 | −38 | −63 |
| Pooled % bias | +1.62 | +3.09 | +0.97 |
| Cancelled % bias | −0.53 | −0.57 | −1.82 |

Paired by date: 30 s minus 77 s +0.22 ± 0.08 (2.9 SE, worse on 11 of 15 dates). Full 65 minus 30 s: +0.16 ± 0.20 (no difference); without the cancellation KPI −0.01 ± 0.20 (equal).

**Findings.**
- **With short stops the deterministic model loses its capacity advantage and moves past the full model.** It serves more riders, rides faster than the direct-time ratio of the full model (1.15 against 1.18), carries more passengers per vehicle-hour (+0.28), rejects too few (−0.8 points), waits shorter at all times of day and pools more. The overshoot is expected: 30 s stops are shorter than the full model's real boarding times.
- **Without the cancellation KPI, the 30 s deterministic model scores the same as the full model** (2.076 against 2.066). The non-cancellation part of the gap (0.22 for trial 40 against trial 65) comes from the calibrated stop time and ride-time constant. The random travel times, stop-time heterogeneity and no-shows make no measurable difference in either direction.
- **With 10 KPIs, the 30 s model still scores better than trial 65 by 0.16 ± 0.20, which is its cancellation advantage.** (New seeds: 0.07 ± 0.18, see the addendum.)

**Addendum (2026-12-18): new seeds.** Test B was rerun on the new seeds of §8 (`--seed-block 1`), from branch `hazard-recalibration` at `236c9e3`, in a copy of the repo. There were no FleetPy failures. Det 40 and full 65 are the new-seed runs of §8. Served riders and ride time ÷ direct time come from the first seed of each date.

| | Det 40 (77 s) | Det 40 at 30 s | Full 65 |
|---|---|---|---|
| Validation score (10 KPIs) | 1.959 | 2.308 | 2.375 |
| Without the cancellation KPI | 1.865 | 2.231 | 2.156 |
| Served riders per date (first seed) | 307 | 307 | 308 |
| Ride time ÷ direct time | 1.27 | 1.16 | 1.18 |
| Rides per veh-rev-h bias | +0.19 | +0.31 | +0.21 |
| Rejected % / peak rejected % bias | +0.34 / +1.32 | −0.71 / −0.53 | −0.23 / −0.88 |
| AM / PM / off-peak wait bias, s | −8 / +44 / +6 | −49 / −16 / −22 | −21 / −46 / +2 |
| p90 peak wait bias, s | +10 | −30 | −79 |
| Pooled % bias | +2.16 | +3.51 | +1.35 |
| Cancelled % bias | −0.91 | −0.91 | −1.96 |

Paired by date:
- **30 s minus 77 s:** +0.35 ± 0.18 (1.9 SE), worse on 10 of 15 dates. Without the cancellation KPI: +0.37 ± 0.19 (1.9 SE). By the rule this is no difference, but it leans towards worse. On seeds 42–46 it was worse (2.9 SE), with an SE that the shared seed luck understated (§8).
- **Full 65 minus 30 s:** +0.07 ± 0.18 (0.4 SE), no difference. Without the cancellation KPI: −0.08 ± 0.18 (0.4 SE), with full 65 better on 9 of 15 dates. The two are equal.

- **The main finding holds:** without the cancellation KPI, the 30 s deterministic model scores the same as full 65 (2.231 against 2.156). On the new seeds the deterministic model's lead on the 9 non-cancellation KPIs is 0.29 ± 0.19 (det 40 against full 65, §8). A 30 s stop time removes all of it.
- **The biases move the same way as on seeds 42–46.** Waits are shorter at all times of day, rejections fall below real, there is more pooling, and the ride ratio drops to 1.16.
- **With 10 KPIs, the 30 s model is now only 0.07 ± 0.18 ahead of full 65** (seeds 42–46: 0.16 ± 0.20). The cancellation KPI is still where it gains: about 0.14 between the two scores.

## 5. What this means

- **The comparison tests the full model in its Phase 6 calibrated form**, including a cancellation component that lands in a degenerate corner. The deterministic model wins because of:
  - (a) that cancellation component;
  - (b) two calibrated settings the full model could not use the same way: the stop time per pickup, a capacity lever the full model lacks, and the peak dispatch delay. The deterministic calibration set the delay to 86–102 s; the full model's stayed at its 60 s lower bound. On the new seeds the delay turns out to matter little (§7 addendum).

  Its simpler travel-time, stop-time and no-show treatment is not what wins.
- **Without the cancellation KPI, resetting the stop time makes the two models equal; resetting the peak delay does not.**
  - On seeds 42–46 both resets gave equal scores: 30 s stop time (test B, §4) 2.076 and no peak delay (§7) 2.049, against 2.066 for full 65. That suggested each setting on its own carried the whole advantage.
  - On the new seeds (§4 and §7 addenda), the 30 s stop time still gives an equal score (2.231 against 2.156). Without the delay, the deterministic model stays 0.24 ± 0.18 ahead (1.920 against 2.156), which is most of its 0.29 lead.
  - So the lead on the 9 non-cancellation KPIs comes from the calibrated stop time. The peak delay is a small part of it, if any. The old-seed reading had SEs that the shared seed luck understated (§8).

  In this setup the extra stochastic detail neither helps nor hurts the 10 calibration KPIs. §8 tests this directly on full trial 65 and finds no difference either.
- **The two settings do different things:**
  - **The stop time changes capacity.** The deterministic model's better fit at the peaks (PM wait, p90 peak wait, peak rejections) comes from it and reflects missing capacity losses that it absorbs. It doesn't show that pickups really take 64–77 s.
  - **The peak delay does not change capacity.** It shifts waits, mainly the AM peak wait. Without the delay the AM wait is 113 s short on seeds 42–46 and 62 s short on the new seeds. With the delay at 0 s the deterministic model still fits the PM wait and the peaks better than full trial 65.

Points for a later run (not decided):
- **Full-model rerun (to-do item 8):** the cancellation timing (item 4) and a capacity term (D17, D14) bear directly on this result. If the full model gets them, the deterministic model is recalibrated with the same updates, as agreed.
- **Splitting the deterministic model's constant** into a stop time and a ride-time term (the original D7 option) would show how much of test B's effect comes from each role.
- **Trial 40 with both settings reset together** (30 s stop time and no peak delay) would show whether the deterministic model then falls behind the full model on the 9 KPIs other than cancellations. On the new seeds the stop time alone already removes the lead (§4 addendum), so this run matters less.
- **The deterministic calibration ran 40 of 65 trials.** Its search had levelled off, so more trials would probably not change the verdict, but the budget differs from the full model's.

## 6. Where could the full model do better? Ride times and cancellations (2026-12-13)

The question was whether the full model could beat the deterministic model on outcomes the 10 KPIs don't score. The real data has no pickup time promised at booking, so the most direct test of the full model's randomness, promised against actual pickup, is not possible. Checked instead, on the existing validation runs (no new runs):

**Ride times** (`travel_time_comparison.csv` and `ODT_bins_std.csv` of each run, left from the travel time objective): no difference between the models.

| | Mean ride, sim (real 433 s) | Ride time SD within an origin–destination–time bin, sim ÷ real (median over ~216 bins) | Mean error of that SD |
|---|---|---|---|
| Deterministic 40 / 32 / 37 | 491 / 483 / 487 s | 0.94 / 0.94 / 0.92 | 117 / 109 / 119 s |
| Full 43 / 65 / 47 | 489 / 483 / 483 s | 1.05 / 0.95 / 0.97 | 122 / 116 / 110 s |

Probably most of the ride time variation comes from pooling (detours, other riders' stops), which both models have, and the random link times add little (not checked separately).

**When riders cancel** (`cancel_timing.py`, seed 42, counted from the request; real: `TIME_OUTCOME` − `REQUEST_TIME`, minute resolution, so the within-60 s share is approximate). C1 and C2 are full trial 65 with realistic timing settings (time constant 120 s / threshold 30 and 250 s / 20), the tests of [phase6/findings.md](../phase6/findings.md) §10. Their runs had been deleted; they were rerun on 2026-12-13 (15 validation dates, 5 seeds, each in a copy of the repo) and reproduce §10 exactly (scores 2.899 and 2.795, same KPI biases and timing).

| | Deterministic 40 / 32 / 37 | Full 43 / 65 / 47 | C1 | C2 | Real |
|---|---|---|---|---|---|
| Cancellations | 381 / 388 / 370 | 322 / 330 / 346 | 342 | 353 | 466 |
| Median, s | 409–421 | 1800 | 108 | 124 | **180** |
| Mean, s | 442–453 | 1665–1794 | 393 | 282 | **394** |
| % within 60 s | 4 | 0 | 23 | 9 | **40** |
| % within 200 s | 20–21 | 0 | 67 | 69 | **53** |
| % within 600 s | 71–74 | 0 | 80 | 88 | **78** |
| % within 1200 s | 100 | 0–10 | 87 | 94 | **92** |
| Largest gap to real at 60 / 200 / 600 / 1200 s, points | 35–36 | 81–92 | 17 | 31 | |
| Rider-hours waiting before cancelling (sum over the dates) | 47 | 158–165 | 37 | 28 | **51** |

- The calibrated full model is far the worst on timing: nearly all its cancellations come at the 1800 s window end.
- The deterministic model (cancel at half the offered wait) gets the mean time and the total time cancelling riders spend in the system about right, but has almost no early cancellations (4 % within a minute, real 40 %).
- A diffusion model with realistic settings (C1) halves the coin's largest gap, but also misses the early cancellations, and its cancelling riders leave the system sooner than real ones (37 against 51 rider-hours). This is the likely reason its rejections fell 2 points below real (phase 6 §10).

**Cancellations from day to day** (seed means per date, 15 validation dates):

| | Deterministic 40 / 32 / 37 | Full 43 / 65 / 47 | Real |
|---|---|---|---|
| SD of cancelled % between dates | 0.31 / 0.34 / 0.40 | 1.57 / 1.73 / 1.72 | **1.33** |
| Correlation of cancelled % with the day's mean wait | 0.09 / −0.05 / −0.01 | 0.84 / 0.85 / 0.81 | **0.37** |
| Correlation of cancelled % with the day's rejected % | 0.00 / −0.15 / −0.06 | 0.89 / 0.85 / 0.86 | **0.26** |
| Correlation with real cancelled %, date by date | −0.20 / −0.09 / 0.44 | 0.23 / 0.32 / 0.38 | |

- The deterministic model's cancellation rate is nearly the same every day; the full model's follows the day's load far more closely than the real rate does. Neither tracks the real rate date by date.
- **This is a check of whole days, not of single riders.** The real cancellation rate of a day follows the day's mean wait only weakly (0.37 over 15 dates, not distinguishable from zero). Days differ little in their mean wait, while riders within a day differ a lot, so this says nothing about whether a rider's decision depends on their wait. The rider-level check below shows that it does.

**Rider level: do riders cancel more when the wait they face is long?** (`cancel_vs_wait.py`). The real data has no offered wait, and a rider who cancels is never picked up. As a stand-in for the wait a rider faced, each rider who accepted an offer gets the median actual wait of the riders picked up who requested within ±15 min on the same day (at least 3 of them). Simulated riders (seed 42) get the same stand-in from their own run, so real and simulated are measured the same way. Odds ratio: logistic regression of cancelling on the stand-in, with AM peak / PM peak / off-peak dummies, with and without date fixed effects.

| Cancelled % of accepted riders, by stand-in wait | 5–10 min | 10–15 | 15–20 | 20–25 | 25–30 | Odds ratio per +5 min (95 % CI) |
|---|---|---|---|---|---|---|
| Real, all 282 dates (76,676 riders) | 5.0 | 7.0 | 9.3 | 10.6 | 11.4 | **1.26–1.27** (1.23–1.30) |
| Real, 63 study dates | 5.8 | 8.0 | 10.1 | 12.1 | 13.4 | **1.24–1.27** (1.19–1.34) |
| Real, 15 validation dates | 6.2 | 7.5 | 9.2 | 12.6 | 16.1 | **1.29** (1.17–1.42) |
| Deterministic 40 | 9.0 | 6.9 | 8.6 | 8.7 | 5.2 | 0.97–0.98 (0.88–1.07) |
| Deterministic 32 | 8.8 | 8.3 | 7.8 | 8.1 | 5.8 | 0.97–0.98 (0.88–1.08) |
| Deterministic 37 | 8.1 | 8.1 | 7.7 | 7.4 | 5.9 | 0.96–0.97 (0.88–1.07) |
| Full 43 | 2.0 | 2.8 | 6.0 | 13.4 | 22.3 | 2.00–2.09 (1.77–2.34) |
| Full 65 | 2.0 | 3.5 | 4.1 | 13.0 | 24.4 | 2.00–2.07 (1.79–2.30) |
| Full 47 | 2.1 | 3.5 | 5.9 | 13.7 | 22.3 | 1.99–2.05 (1.79–2.28) |
| C1 (full 65, 120 s / 30) | 2.9 | 3.6 | 5.3 | 13.5 | 19.2 | 1.85–1.88 (1.66–2.08) |
| C2 (full 65, 250 s / 20) | 2.6 | 3.8 | 5.8 | 13.8 | 20.3 | 1.87–1.95 (1.68–2.16) |

Median time to cancel also rises with the stand-in in the real data (all dates: 180 s at 5–15 min, 360–420 s at 20–30 min). In the deterministic model it rises by construction (half the offered wait: 240 → 810 s); in the calibrated full model it is 1800 s in every band; in C1 and C2 it is about 100–170 s in every band from 5 to 30 min, with no rise.

- **Real riders cancel more when the wait they face is longer:** the odds rise by about 25 % per 5 extra minutes, from about 5–6 % at 5–10 min to 11–16 % at 25–30 min. The result holds within each period and within each day (date fixed effects), on all dates, the 63 study dates and the 15 validation dates alone, and with neighbour windows of ±10 and ±30 min (odds ratio 1.21–1.28).
- **The stand-in is imprecise, which most likely understates the effect.** It is the wait other riders got, not the wait this rider was offered, and each cancellation frees vehicle time and shortens the neighbours' waits; both pull the estimate towards no effect. Busy times could also bring different riders, which the period and date controls only partly rule out.
- **The deterministic draw has no wait dependence** (odds ratio about 1): its cancellation probability is fixed. It could only reproduce the pattern with a wait-dependent probability, which is no longer the deterministic model of this study.
- **The calibrated full model has the right direction but far too much of it:** riders almost never cancel below 20 min (2–6 %) and then cancel heavily (22–24 % at 25–30 min), always at the window end. This matches its cancellation rate following the day's load too closely (table above).
- **Realistic timing settings do not change this.** C1 and C2 cancel at realistic times but respond to the wait almost as steeply as calibrated trial 65 (odds ratio 1.85–1.95 against 2.0; real 1.29): 3–6 % below 20 min against 6–9 % real, 19–20 % at 25–30 min against 16 %.
- **Why: in its current form the diffusion model is close to a hard cut-off on the expected wait** (`TravelerModels.py`). The expected wait is turned into an offer quality of +1 up to `diffusion_wait_time_bound_lower` (1602 s in trial 65), falling linearly to −1 at `op_max_wait_time` (2395 s). The decision state settles at 100 × that quality, and the rider cancels when it falls below −threshold: with trial 65's wait bounds and the C1 / C2 thresholds (30 / 20), at an expected wait above about 35 min. With trial 65's own threshold of 100, the state can only reach −100 at a wait of 2395 s or more, which is why its riders mostly cancel by the end-of-window rule instead. The noise has an SD of 7.09 × √`random_term_variance`: about 5 points at trial 65's 0.5 and 16 at the calibration's upper bound of 5, small against the ±100 scale. So whether a rider cancels is decided almost entirely by whether the expected wait passes the cut-off. The time constant and threshold move when the cancellation happens and where the cut-off sits, not how gradual the response is. The model also has no wait-independent part, while real riders cancel 5–6 % even at 5–10 min waits. The cancellations the model gives at short stand-in waits most likely come from riders whose own expected wait was long, or grew after the offer.

**Reading.** Real riders respond to the wait, gently and with a wait-independent baseline. The deterministic draw has the baseline but no response; the diffusion model, calibrated or with realistic timing, has a response but far too steep and no baseline. Recalibrating the diffusion model would improve the timing (C1: largest gap 17 against 35 points for the deterministic draw), but not the response to the wait. That needs a change of structure, for example a wait-independent baseline probability plus a gentler wait response (as done for rider declines, D8), or more variation between riders (rider-specific bounds or much larger noise). The rider-level test gives a measure to calibrate such a model against (the odds ratio, or the cancelled share at short against long stand-in waits, computed the same way on simulated riders), next to the cancelled % already in the objective. On the 10 KPIs the Phase 6 tests show that realistic timing costs rejections until the rest is recalibrated, so the likely outcome there is level. Not decided.

Reproduce (from the repo root; the validation runs overwrite the three input files, so back them up first, or run in a copy):
```
python vali_script_sc_3.py --study calibration_sc_3_deterministic_Dec_8th_no_tt_obj_claude --params 40     # also 32, 37
python vali_script_sc_3.py --study calibration_sc_3_deterministic_Dec_8th_no_tt_obj_claude --params 40 --set const_PUDO_duration=30 --name vali_fit_of_calibration_sc_3_deterministic_Dec_8th_no_tt_obj_claude_trial40_pudo30_vali_deterministic
python docs/analysis/det_vs_full/compare.py det40=<run> det32=<run> det37=<run> full43=<run> full65=<run> full47=<run>
python docs/analysis/det_vs_full/mechanisms.py det40=<run> ... full47=<run>
python vali_compare_sc_3.py det40=<run> ... full47=<run>
python docs/analysis/det_vs_full/cancel_timing.py det40=<run> ... full47=<run>     # needs the raw request file
python docs/analysis/det_vs_full/cancel_vs_wait.py det40=<run> ... full47=<run>    # also --window 10 / 30; needs the raw request file
python vali_script_sc_3.py --dates vali --params 65 --name t65_tau120_th30_vali --set decision_time_constant=120 --set decision_threshold=30   # C1; C2: 250 / 20, --name t65_tau250_th20_vali
python docs/analysis/det_vs_full/cancel_timing.py det40=<run> full65=<run> C1=<C1 run> C2=<C2 run>                                                # also cancel_vs_wait.py
python vali_script_sc_3.py --study calibration_sc_3_deterministic_Dec_8th_no_tt_obj_claude --params 40 --set op_dispatch_delay=0 --set op_dispatch_delay_offpeak=0 --name vali_fit_of_calibration_sc_3_deterministic_Dec_8th_no_tt_obj_claude_trial40_nodelay_vali_deterministic   # §7
python docs/analysis/det_vs_full/compare.py detND=<no-delay run> full40=<det 40 run>    # §7: a "full" label makes compare.py pair the two deterministic runs
python parity_plot_sc_3.py <det run> --label "Deterministic (trial 40)" --add "Full (trial 65)=<full 65 run>" --name parity_vs_full65
```

## 7. Test: deterministic trial 40 without dispatch delay (2026-12-13)

**Question.** How much of the deterministic model's fit rests on its calibrated peak dispatch delay? The deterministic calibration found 86–102 s in its top 3. The full model's delay sat at its 60 s lower bound (§3, last paragraph).

**Run.** Trial 40 with `--set op_dispatch_delay=0 --set op_dispatch_delay_offpeak=0`, everything else unchanged. The off-peak delay was already 0, so only the peak delay changes (86 → 0 s). 15 validation dates, 5 seeds, run in a copy of the repo (46 minutes; the run folder is not in `calibration_outputs`). Command in the Reproduce block above.

| | Det 40 (86 s) | Det 40 at 0 s | Full 65 |
|---|---|---|---|
| Validation score (10 KPIs) | 1.911 | 2.098 | 2.287 |
| Without the cancellation KPI | 1.848 | 2.049 | 2.066 |
| Served riders per date (seed 42) | 297 | 297 | 310 |
| Mean wait, seed 42 | 930 s | 909 s | 919 s |
| AM / PM / off-peak wait bias, s | −45 / +29 / +21 | **−113** / −11 / +16 | −33 / −42 / +4 |
| p90 peak wait bias, s | −3 | −21 | −63 |
| Rejected % / peak rejected % bias | +0.37 / +1.10 | +0.11 / +0.69 | −0.12 / −0.62 |
| Declined % bias | +1.07 | +0.85 | +0.32 |
| Rides per veh-rev-h bias | +0.16 | +0.19 | +0.21 |
| Pooled % bias | +1.62 | +2.79 | +0.97 |
| Cancelled % bias | −0.53 | −0.53 | −1.82 |
| Peak-wait bias < 80 s | met | **not met** (AM) | met |

Paired by date:
- **0 s minus 86 s:** +0.19 ± 0.10 (1.8 SE), worse on 10 of 15 dates. Without the cancellation KPI: +0.20 ± 0.11 (1.9 SE). By the rule this is no difference, but it leans towards worse.
- **Full 65 minus 0 s:** +0.19 ± 0.23 (0.8 SE), no difference. Without the cancellation KPI: +0.02 ± 0.22, equal (2.049 against 2.066).

**Findings.**
- **In the deterministic model the peak delay mostly sets the AM peak wait.** Without the delay the AM wait is 113 s short of real. Its mean per-date squared error, measured as in §3, doubles (1.47 → 2.92). That is +1.45 of the +1.50 rise summed over the 10 KPIs, so it is nearly all of the score loss, and the run fails the 80 s peak-wait check. On the new seeds the score loss is much smaller and is spread over several KPIs (addendum).
- **Most other KPIs get slightly better.** The PM wait bias goes from +29 to −11 s, rejected % from +0.37 to +0.11 points and peak rejected % from +1.10 to +0.69. Pooling moves further from real (+1.6 → +2.8 points).
- **The delay is not a capacity lever.** Served riders, ride time ÷ direct time and vehicle-hours with a pickup barely change. The delay shifts waits, the AM peak most, and does not change how much the fleet can carry.
- **Without the delay and without the cancellation KPI, trial 40 scores the same as full trial 65**, as with 30 s per pickup in test B (2.049 and 2.076 against 2.066). *This holds on seeds 42–46 only; it does not hold on the new seeds (addendum).*
  - Removing either calibrated setting on its own takes away the deterministic model's 0.2 advantage on the 9 non-cancellation KPIs.
  - So the two settings do not simply add up, and these tests cannot split the advantage between them.
  - §5 says the advantage comes from the calibrated stop time. This test adds the peak delay as a second, about equally large part.

**Addendum (2026-12-18): new seeds.** The test was rerun on the new seeds of §8, with the same branch, commit and setup as the §4 addendum. There were no FleetPy failures. Served riders and mean wait come from the first seed of each date.

| | Det 40 (86 s) | Det 40 at 0 s | Full 65 |
|---|---|---|---|
| Validation score (10 KPIs) | 1.959 | 2.015 | 2.375 |
| Without the cancellation KPI | 1.865 | 1.920 | 2.156 |
| Served riders per date (first seed) | 307 | 307 | 308 |
| Mean wait, first seed | 929 s | 908 s | 912 s |
| AM / PM / off-peak wait bias, s | −8 / +44 / +6 | **−62** / +4 / +7 | −21 / −46 / +2 |
| p90 peak wait bias, s | +10 | +4 | −79 |
| Rejected % / peak rejected % bias | +0.34 / +1.32 | +0.04 / +0.65 | −0.23 / −0.88 |
| Declined % bias | +0.09 | −0.25 | +0.35 |
| Rides per veh-rev-h bias | +0.19 | +0.22 | +0.21 |
| Pooled % bias | +2.16 | +2.26 | +1.35 |
| Cancelled % bias | −0.91 | −0.89 | −1.96 |
| Peak-wait bias < 80 s | met | met | met |

Paired by date:
- **0 s minus 86 s:** +0.06 ± 0.09 (0.6 SE), worse on 10 of 15 dates. Without the cancellation KPI: +0.06 ± 0.10 (0.5 SE). No difference. On seeds 42–46 it was +0.19 ± 0.10.
- **Full 65 minus 0 s:** +0.36 ± 0.19 (1.9 SE), with 0 s better on 10 of 15 dates. Without the cancellation KPI: +0.24 ± 0.18 (1.3 SE), 9 of 15. Both are no difference by the rule.

- **Removing the delay costs much less than on seeds 42–46** (+0.06 against +0.19).
  - It still shifts the waits the same way: AM −8 → −62 s, PM +44 → +4 s.
  - On the new seeds, det 40's AM wait starts near real (−8 s, against −45 s on seeds 42–46). Without the delay it ends 62 s short, not 113 s, and the gain at the PM peak nearly offsets that.
  - The squared-error sum, measured as in §3, rises from 8.60 to 9.61. The rise is spread over several KPIs, not concentrated in the AM wait. The largest parts are rides per veh-rev-h (+0.41), p90 peak wait (+0.18) and AM wait (+0.16).
- **"Without the delay and without the cancellation KPI, trial 40 equals full 65" does not hold on the new seeds.**
  - Without the delay, det 40 is still 0.24 ± 0.18 ahead of full 65 (1.920 against 2.156). By the rule that is no difference, but most of det 40's 0.29 lead (§8) remains.
  - The stop time (test B, §4 addendum) removes that lead; the peak delay removes only a small part of it, if any.
  - Two earlier statements came from seeds 42–46, whose SEs the shared seed luck understated (§8): that the delay is about as large a part as the stop time, and that the two settings do not add up. They are not supported.
- **The delay is still not a capacity lever.** Served riders, ride time ÷ direct time (1.27 in both runs) and vehicle-hours with a pickup (104 against 103) barely change.

## 8. New seeds, and whether the calibration pushes the full model towards a deterministic one (2026-12-15)

**Why new seeds.** Every run above uses the seeds 42–46 on every date. With random travel times off, a seed gives the same sequence of random draws on every date, so a lucky seed is lucky on all 15 dates. The dates are then not independent, and the paired SE is too small. In the full model the travel-time draws change the sequence from date to date, so it is not affected.

Check: the SD of the five seed means (over 15 dates), divided by the SD expected if the dates were independent. It should be about 1.

| | Cancelled % | Declined % | Rejected % |
|---|---|---|---|
| Deterministic 40, seeds 42–46 | 3.3 | 3.4 | 2.7 |
| Full 65, seeds 42–46 | 1.1 | 0.6 | 1.0 |
| Deterministic 40, new seeds | 1.0 | 0.6 | 0.9 |
| Full 65, new seeds | 0.4 | 1.2 | 0.5 |

For example, deterministic trial 40 cancels 9.0 % with seed 46 and 5.7–6.2 % with the other four. The deterministic calibration used the same five seeds, so it shares this luck with its validation.

**Runs.** The 15 validation dates with five new seeds per date, different on every date: `100000 + 10 × (days since 2024-01-01) + 0…4`. They ran in a copy of the repo; the seed option is not in the repo's `vali_script_sc_3.py`. With the original seeds, the copy reproduces the existing results on 2024-02-28 exactly for the first four settings below. All runs finished without a FleetPy failure.

| Setting | Seeds 42–46 | New seeds | New seeds, without cancelled % | All 10 seeds |
|---|---|---|---|---|
| Deterministic 40 | 1.911 | **1.959** | 1.865 | 1.935 |
| Full 65 | 2.287 | 2.375 | 2.156 | 2.335 |
| T-a2: full 65 with the deterministic coin and the wait cap at 2060 s ([recalibration_plan.md](recalibration_plan.md) §1) | 2.103 | 2.262 | 2.175 | 2.170 |
| T-a2 with random travel times off | 1.923 | 2.105 | 2.023 | 2.025 |
| Full 65, random travel times off | | 2.287 | 2.038 | |
| Full 65, `random_term_variance` 0.5 → 5 | | 2.341 | 2.137 | |
| Full 65, `random_term_variance` 0.5 → 0 | | 2.465 | 2.260 | |

Paired by date, new seeds (a positive difference means the second setting is better):

| Comparison | Difference ± SE | Second setting wins (of 15) | Verdict | Seeds 42–46 |
|---|---|---|---|---|
| Full 65 − deterministic 40 | +0.42 ± 0.19 (2.1 SE) | 11 | **deterministic better** | +0.38 ± 0.24 (1.6 SE) |
| the same, without cancelled % | +0.29 ± 0.19 (1.5 SE) | 10 | no difference | |
| T-a2 − deterministic 40 | +0.30 ± 0.11 (2.7 SE) | 12 | **deterministic better** | +0.19 ± 0.11 (1.8 SE) |
| Full 65 − T-a2 | +0.11 ± 0.19 (0.6 SE) | 11 | no difference | +0.18 ± 0.18 |
| T-a2 − T-a2 with random travel times off | +0.16 ± 0.10 (1.5 SE) | 8 | no difference | +0.18 ± 0.07 (2.8 SE) |
| T-a2 with random travel times off − deterministic 40 | +0.15 ± 0.11 (1.3 SE) | 10 | no difference | +0.01 ± 0.12 |

Bias (sim − real, mean over the 15 dates, new seeds):

| KPI | Det 40 | Full 65 | T-a2 | T-a2, random travel times off |
|---|---|---|---|---|
| Rejected % | +0.34 | −0.23 | +2.11 | +1.89 |
| Peak rejected % | +1.32 | −0.88 | +3.07 | +2.65 |
| Declined % | +0.09 | +0.35 | −0.96 | −0.55 |
| Cancelled % | −0.91 | −1.96 | −1.20 | −0.94 |
| AM / PM / off-peak wait, s | −8 / +44 / +6 | −21 / −46 / +2 | −39 / +5 / 0 | −33 / −7 / −1 |
| p90 peak wait, s | +10 | −79 | −7 | −17 |
| Rides per veh-rev-h | +0.19 | +0.21 | +0.22 | +0.19 |
| Pooled % | +2.16 | +1.35 | +2.24 | +0.99 |

**Findings.**
- **The verdict of §2 holds for the pair that was rerun**, deterministic 40 against full 65. Without the cancellation KPI it is still no difference. Deterministic 32 and 37 and full 43 and 47 were not rerun, so the main test (mean of 3 against mean of 3) has not been repeated with independent seeds. Its SE is understated by the shared luck.
- **T-a2 is not level with deterministic 40**, as the seeds 42–46 suggested. It is also no different from full 65, so the coin with a lower wait cap is not a proven improvement of the full model.
- **The gain from switching random travel times off in T-a2 is not confirmed.** With seeds 42–46 it was 2.8 SE, but leaving out one seed moved it between −0.06 and −0.29.

**Is the calibration pushing the full model towards a deterministic one?** No general push was found. The test changes only the randomness in full trial 65:

| Change to full 65 (2.375) | Score | Change − full 65 (negative = better) | Verdict |
|---|---|---|---|
| Random travel times off | 2.287 | −0.09 ± 0.15 | no difference |
| Cancellation noise to 0 | 2.465 | +0.09 ± 0.07 | no difference |
| Cancellation noise × 10 (variance 5) | 2.341 | −0.03 ± 0.11 | no difference |

- If less randomness helped, the first two would be better than trial 65 and the third worse. That pattern does not appear.
- The calibration logs agree. A Gaussian process fitted to all trials of the Phase 6 calibration puts the effect of `random_term_variance`, from its lower to its upper bound, at about 1 % of the score (about 1 SE). The best trials sit at its lower bound, but the score hardly depends on it.
- What the calibration did push is the cancellation rule: `decision_threshold` (−14 %) and `decision_time_constant` (−10 %, both about 3 SE) went to their upper bounds. That gives a late, sharp cut-off (§3, §6). It changes who cancels and when; it does not remove randomness.
- Limits: a small effect of either kind of randomness cannot be excluded. The tests use the validation dates, not the calibration score. No-shows and the boarding-time error were not part of the calibration, so they were not tested here.

**For later runs (suggested, not decided):** different seeds on each date, in both calibration and validation. This matters most for the deterministic model.

**Addendum (2026-12-17): new seeds for all six trials.** Deterministic 32 and 37 and full 43 and 47 were run on the new seeds too, from branch `hazard-recalibration` at `236c9e3` (`vali_script_sc_3.py --seed-block 1`, the same seeds as above). No FleetPy failures.

| Trial | Seeds 42–46 | New seeds | All 10 seeds |
|---|---|---|---|
| Deterministic 40 | 1.911 | 1.959 | 1.935 |
| Deterministic 32 | 1.890 | 1.948 | 1.930 |
| Deterministic 37 | 1.976 | 1.949 | 1.992 |
| Full 43 | 2.396 | 2.487 | 2.451 |
| Full 65 | 2.287 | 2.375 | 2.335 |
| Full 47 | 2.472 | 2.605 | 2.560 |

The main test of §2 on the new seeds (positive = deterministic better):

| Comparison | New seeds | Deterministic better on | Verdict | Seeds 42–46 |
|---|---|---|---|---|
| Mean of full 43/65/47 − mean of det 40/32/37 | +0.54 ± 0.18 (3.1 SE) | 11 / 15 | **deterministic better** | +0.46 ± 0.21 (2.2 SE) |
| the same, without cancelled % | +0.42 ± 0.17 (2.5 SE) | 13 / 15 | **deterministic better** | +0.30 ± 0.20 (1.5 SE), no difference |
| Rank pairs 43–40 / 65–32 / 47–37 | +0.53 ± 0.23 / +0.43 ± 0.18 / +0.66 ± 0.16 | 10 / 11 / 13 | all **deterministic better** | 2 of 3 |

- **The verdict of §2 holds with the new seeds, and is clearer.** All three rank pairs now favour the deterministic model.
- **Without the cancellation KPI the deterministic model is now also better** (2.5 SE). On seeds 42–46 this was no difference. So its lead is not only the cancellation KPI.
- All 10 seeds together: +0.50 ± 0.18 (2.8 SE, 13 / 15); without cancelled % +0.36 ± 0.17 (2.1 SE, 11 / 15).


## 9. Why high travel-time CVs speed up the fleet (2026-12-15)

**Question.** With all six `CV_group_*` at their upper bounds, rides get 3–5 % shorter ([phase5/findings.md](../phase5/findings.md) §2, [phase6/findings.md](../phase6/findings.md) §8). Both sections name the 5-min redraw as the likely cause, without testing it.

**The expected mechanism.** Each link gets a new random travel time every 5 min. A vehicle that is on a link at that moment finishes it with the new draw. A slow draw keeps the vehicle on the link longer, so it is more likely to be replaced, usually by a faster one. To first order, a link with mean time m is shortened by m × CV² / (2 × redraw interval), as a share of m.

**The test.** One change in `move_along_route` (`src/routing/NetworkBasic.py`): a vehicle keeps the travel time it got when it entered a link until it leaves the link. If the redraw is the cause, the speed-up must disappear. The change exists only in copies of the repo; with it switched off, the copy reproduces the existing full 65 run on 2024-02-28 exactly.

CVs (peak / off-peak, groups 1, 2, 3): low = the fixed Phase 6 values, 0.05/0.05, 0.05/0.10, 0.30/0.20; high = the Phase 5 upper bounds, 0.70/0.50, 0.70/0.70, 1.10/0.90.

**Links only, no riders.** 400 vehicles drive random routes on the real network with FleetPy's own movement code, 8:00–10:00, 3 seeds:

| CVs | Redraw | Link time against its mean | First-order prediction | Links redrawn while a vehicle is on them |
|---|---|---|---|---|
| Low | every 300 s | −0.1 % | −0.1 % | 4.9 % |
| Low | vehicle keeps its draw | 0.0 % | 0 | 0 |
| Trial 32 (0.24/0.24, 0.43/0.10, 0.38/0.74) | every 300 s | −0.8 % | −0.8 % | 4.9 % |
| High | every 300 s | **−3.3 %** | −3.5 % | 4.8 % |
| High | vehicle keeps its draw | **0.0 %** | 0 | 0 |
| High | every 900 s | −1.5 % | −1.2 % | 1.5 % |
| High | every 100 s | −8.1 % | −10.4 % | 13.8 % |

**Full simulation.** Full trial 65, 15 validation dates, the five new seeds per date of §8. Low CVs with the current redraw is the §8 run of full 65.

| | Low, current redraw | Low, keeps its draw | High, current redraw | High, keeps its draw |
|---|---|---|---|---|
| Mean ride time | 725 s | 723 s | **703 s** | 726 s |
| Median ride time ÷ direct time (seed 42) | 1.132 | 1.135 | 1.111 | 1.145 |
| Link time against its mean | not logged | 0.0 % | **−3.7 %** | +0.2 % |
| Validation score | 2.375 | 2.267 | 2.512 | 2.193 |
| AM / PM / off-peak wait bias, s | −21 / −46 / +2 | −3 / −53 / +2 | −46 / −67 / −37 | +11 / −18 / +9 |
| p90 peak wait bias, s | −79 | −61 | −89 | −14 |
| Rejected % / peak rejected % bias | −0.23 / −0.88 | −0.10 / −0.64 | −0.25 / −1.06 | +0.30 / 0.00 |
| Cancelled % bias | −1.96 | −2.01 | −2.63 | −1.65 |

Paired by date:

| Comparison | Ride time | Score | Verdict on the score |
|---|---|---|---|
| High − low, current redraw | **−3.1 ± 0.3 %**, shorter on 15 / 15 dates | +0.14 ± 0.13 | no difference |
| High − low, vehicle keeps its draw | +0.3 ± 0.3 % | −0.07 ± 0.12 | no difference |
| High CVs, keeps its draw − current redraw | +3.3 ± 0.3 %, longer on 14 / 15 dates | −0.32 ± 0.15 (2.2 SE), better on 12 / 15 dates | keeping the draw is better |
| Low CVs, keeps its draw − current redraw | −0.3 ± 0.3 % | −0.11 ± 0.14 | no difference |

In the high-CV run with the current redraw, the shortening grows with the link's mean time, as predicted: 0.7 % on links up to 10 s, 3.3 % at 20–40 s, 5.3 % at 40–80 s and 13.4 % above 160 s.

**Findings.**
- **The redraw is the cause.** The speed-up disappears when a vehicle keeps its draw, at link level and in the full simulation, and its size follows the prediction.
- **At the fixed low CVs the effect is about 0.1 %**, so the Phase 6 calibration and validation results are not affected.
- **The worse score at high CVs is not confirmed for trial 65** (+0.14 ± 0.13). Trial 38 gave +0.33 ± 0.14 with the seeds 42–46 (Phase 6 §8). The direction is the same.
- **Without the speed-up, high CVs neither improve nor worsen the score.** This agrees with §8: link-level randomness has little effect on the 10 KPIs.

**For later.** The redraw can stay as it is (D6) while the CVs stay low. Higher CVs, for example estimated from real travel times, would need the keep-the-draw rule first. Not decided.

## 10. How the operator plans stop times: boarding-time data and two tests (2026-12-16)

**Question.** The full model's operator plans each pickup with the rider's boarding time ± 65.6 % (`max_rel_error_black_box_PUDO_duration`). Does the 65.6 % come from the data, and what happens if the operator plans with one constant instead?

### What the data shows
- **The source of the 65.6 % was not found.** It appears only in constant configs. An old calibration script searched this error in 10–70 %, so it is probably an old calibration result.
- **The demand file's boarding times are not the riders' own.** `actual_pudo_boarding_duration` is unrelated to the same rider's recorded `van_wait_time` (correlation −0.005 over 18,044 matched completed trips). It fits draws from a gamma distribution (shape 0.80, scale 65 s), most likely fitted to `van_wait_time` (user agrees). The average is right (52.2 s against 51.7 s), but differences between riders are lost: wheelchair riders really take 109 s, other riders 51 s.
- **An operator can hardly predict a boarding time at booking.** The data has no planned stop time, so the operator's real error cannot be measured. What can be measured is how well any prediction could do, using only earlier trips (69,436 completed trips):

| Prediction | Typical error (RMSE) |
|---|---|
| The average for everyone | 61.8 s |
| The rider's own history | 58.2 s |
| Everything known at booking (boosted trees; explains 12 % of the variation) | 57.9 s |
| Model's rule, ± 65.6 % | 29.0 s |
| Model's rule, ± 100 % (the most the code accepts) | 43.6 s |

So the model's operator knows far more than a real one could. Matching the best real prediction would take an error of about 124–155 %.

### The tests
Full trial 65 in copies of the repo, 15 validation dates, the new seeds of §8. Vehicles always stop for the demand file's time, and for 30 s at drop-offs. With the change switched off, the copy reproduces the §8 run of full 65 on 2024-02-28 exactly. No FleetPy failures.

| Run | Planned pickup | Planned drop-off | Constant in the maximum ride time | Score | Run − full 65 |
|---|---|---|---|---|---|
| Full 65 | drawn time ± 65.6 % | 30 s ± 65.6 % | 30 s | 2.375 | |
| P1 | 52 s | 30 s ± 65.6 % | 30 s | 2.484 | +0.11 ± 0.10 |
| P2 | 52 s | 30 s | 30 s | 2.437 | +0.06 ± 0.14 |
| C52 | 52 s | 30 s | 52 s | 2.541 | +0.17 ± 0.10 |
| C85 | 85 s | 30 s | 85 s | 2.521 | +0.15 ± 0.12 |
| C120 | 120 s | 30 s | 120 s | 2.472 | +0.10 ± 0.11 |

Deterministic trial 40 scores 1.959 with these seeds. None of the runs differs from full 65 by the decision rule, and C52, C85 and C120 don't differ from each other (C120 − C52: −0.07 ± 0.11).

Bias (sim − real, mean over the 15 dates):

| KPI | Full 65 | P1 | P2 | C52 | C85 | C120 |
|---|---|---|---|---|---|---|
| Rejected % | −0.23 | −1.83 | −1.86 | −2.01 | −1.75 | −1.63 |
| Peak rejected % | −0.88 | −2.59 | −2.53 | −2.80 | −2.33 | −2.21 |
| Declined % | +0.35 | +1.15 | +0.53 | +0.67 | +0.54 | +0.68 |
| Cancelled % | −1.96 | −1.93 | −1.67 | −1.84 | −2.14 | −2.47 |
| AM / PM / off-peak wait, s | −21 / −46 / +2 | −16 / −56 / +5 | −13 / −51 / +7 | −25 / −50 / −4 | −19 / −27 / +4 | −20 / −51 / −2 |
| p90 peak wait, s | −79 | −65 | −70 | −67 | −62 | −70 |
| Rides per veh-rev-h | +0.21 | +0.21 | +0.21 | +0.25 | +0.25 | +0.23 |
| Pooled % | +1.35 | +0.68 | +0.40 | +2.55 | +1.72 | −0.27 |

Share of requests rejected, by the rider's boarding time in the demand file (one seed per date):

| Boarding time | Requests | Full 65 | P2 |
|---|---|---|---|
| up to 30 s | 3,288 | 3.4 % | 3.5 % |
| 30–60 s | 1,462 | 2.9 % | 3.9 % |
| 60–120 s | 1,396 | 4.7 % | 4.3 % |
| 120–180 s | 456 | 10.3 % | 4.6 % |
| over 180 s | 296 | **31.1 %** | 6.8 % |

### Findings
- **The ± 65.6 % rule lets the operator foresee slow boarders and reject them.** With constant planning this goes away, and rejections fall by 1.6 ± 0.2 points on all 15 dates (P2). So part of trial 65's good rejection rate comes from information a real operator would not have.
- **The score barely responds to the constant between 52 and 120 s**, at trial 65's other settings. A longer constant lowers pooling (−2.8 ± 0.7 points from 52 to 120 s) and cancellations (−0.6 ± 0.1), and raises rejections only a little (+0.4 ± 0.2).
- **The constant in the maximum ride time matters little.** Raising it from 30 to 52 s (C52 − P2) adds 2.1 ± 0.4 points of pooling; the score doesn't clearly change (+0.10 ± 0.14).
- **The planned stop time does not explain the deterministic model's better score.** There the constant is also how long vehicles actually stop, and that changes the fleet's capacity (§5).
- **Limit:** in C52–C120 the planned pickup and the ride-time limit change together, so their effects at 85 and 120 s cannot be separated.

### What the code supports
Read from the code; the second and third rows were also checked on 2024-02-28 by logging every planned stop and the time the vehicle was given. `insertion_with_heterogenous_PUDO_duration` switches the planning of pickups and drop-offs together, on every branch:

| Setting | Pickup planned / actual | Drop-off planned / actual |
|---|---|---|
| Switch TRUE, boarding column set (full model) | drawn time ± error / drawn time | 30 s ± error / 30 s |
| Switch TRUE, columns empty, error 0 (deterministic model) | constant / constant | **30 s / 30 s** |
| Switch FALSE, boarding column set | constant / drawn time | **constant** / 30 s |
| Wanted for the recalibration | constant / drawn time | 30 s / 30 s |

So constant pickup planning with drawn stop times needs no code change, and drop-offs planned at 30 s work in the deterministic model. **The two together need a small code change**: with the switch FALSE, drop-offs are planned at the constant as well.

**Decision (user, 2026-12-16).** In the recalibration the operator plans pickups with a constant, the same constant sets the maximum ride time, and **it is calibrated**, not fixed at 52 s ([recalibration_plan.md](recalibration_plan.md) §2; revises D7 in [plan.md](../../plan.md)).

## 11. Within-day distributions: does the full model reproduce them better? (2026-12-17)

**Question (user).** The score compares daily KPIs. Does the calibrated full (stochastic) model reproduce the distributions *within* a day better than the calibrated deterministic model, on the 15 validation dates?

### Test definition (written before the comparison was computed)

**Runs.** Full 43, 65 and 47 (Phase 6 study) and deterministic 40, 32 and 37, the top 3 of each model (§2). A validation run keeps the rider records of one seed per date (label `rs_42`):
- old seeds: seed 42 on every date (the runs of §2);
- new seeds: seed block 1, a different seed on every date (§8). Full 65 and deterministic 40 are the §8 runs. Full 43 and 47 and deterministic 32 and 37 were run on 2026-12-17 from branch `hazard-recalibration` at `236c9e3`, which reproduced the earlier runs of full 65 (old and new seeds) and deterministic 40 (old seeds) exactly on the two dates checked (recalibration_plan.md §5).

So each trial has two seeds per date. The real riders are the rows of the raw request file. They are the same requests as the simulated demand (450 on 2024-01-30 in both).

**Time grid.** The raw file's request, pickup, drop-off and outcome times are cut to the minute. The second-level `diff_pickup_request` differs from the difference of the minute stamps by −60 to +60 s (triangular, 99.98 % of completed trips), so the operator records seconds and the file truncates both stamps. The simulated request time is the truncated real request minute. So the simulated pickup, drop-off and cancel times are truncated to the minute in the same way before any difference is taken. Real waits are taken from the minute stamps, as in the real KPIs.
- **Served:** real `Completed` with a pickup on the same date and a wait of 0–5 h (as `kpis.real_checks`); simulated riders with a `pickup_time`.

**Distance.** Wasserstein-1 (W1) in seconds. For each date, it is computed for each seed separately (about 300 simulated against about 300 real riders) and then averaged over the seeds, not on the seeds pooled. *Shape only* means both distributions are centred on their own mean first. The **noise floor** is the W1 between the two seeds of the same trial on the same date, with the same grid and sample sizes.

**Verdict measure (one).** Shape-only W1 of the served waits over the whole day, per date, averaged over the two seeds. The rule is that of §2: the mean of full 43/65/47 against the mean of deterministic 40/32/37, and the rank pairs (43–40, 65–32, 47–37). The full model is better if its distance is lower by more than 2 SE and lower on at least 8 of 15 dates; the deterministic model is better by the same test in reverse; otherwise no difference. Also reported on the new seeds alone, because seed 42 is the same seed on every date (§8).

**Supporting results (no verdict).**
- **Served waits:** total W1 (its mean-bias part is already in the score); KS distance; SD and IQR relative to real; share of waits above 20, 30 and 35 min.
- **Ride times:** real drop-off − pickup (minute stamps). The simulated `pickup_time` is the start of the boarding stop and `dropoff_time` the start of the alighting stop ([plan.md](../../plan.md), Phase 1), so a simulated ride includes the rider's own boarding stop, while the real one does not. The kept records do not show when that stop ends. Reported twice: as recorded, and minus the rider's own boarding time (full model: the demand file's draw; deterministic: `const_PUDO_duration`). The second is approximate: a stop shared by several riders, or a wait for a no-show, lasts longer. So the ride-time shape partly reflects the stop-time model.
- **Time of day:** per request hour, the share served, rejected (real `Seat Unavailable`, simulated no offer), declined (`Not Accepted`, `rider_declined`) and cancelled (`Cancelled`, the model's flag), and the mean served wait. The distance is the mean absolute difference over the hours.
- **Time to cancel:** W1 on the minute grid (real outcome time − request; simulated cancel time as in `cancel_timing.py`, truncated to the minute).
- **Clustering:** SD of the hourly mean wait within a day, and the lag-1 correlation of served waits in request order, against real.
- **Day-to-day spread (new seeds only):** SD between dates of each daily KPI in `kpis_by_seed.csv`, for each seed and then averaged over the 5 seeds, against the real SD.
- **Which component moves the wait shape (new seeds only, one seed per date):**
  - full 65 → full 65 without random travel times: random link times, with the diffusion model;
  - full 65 → T-a2: the cancellation model (the coin of the deterministic model; the waiting-time cap also changes, 2395 → 2060 s);
  - T-a2 → T-a2 without random travel times: random link times, with the coin;
  - T-a2 without random travel times → deterministic 40: per-rider stop times and no-shows, together with deterministic 40's other parameters (not separable here).

  Cancellations remove long waits from the served waits, so the wait shape is also reported with both sides cut at 30 min. This shows how much of a difference comes from the cancellation model.

Script: [within_day.py](within_day.py).

### Results

All six trials ran without FleetPy failures. Checks: the real AM waits computed on the minute grid equal the real KPI file exactly; the simulated ones are 29–31 s below the run's own KPI (the effect of cutting to the minute).

**Verdict: no difference.** Shape-only W1 of served waits, in seconds (lower = closer to real):

| Seeds | Full 43 / 65 / 47 | Deterministic 40 / 32 / 37 | Mean of full − mean of det | Full closer on | Verdict |
|---|---|---|---|---|---|
| Both (old + new) | 74 / 71 / 66 | 74 / 70 / 74 | −2.1 ± 4.4 (0.5 SE) | 9 / 15 dates | no difference |
| New seeds alone | 71 / 71 / 68 | 75 / 75 / 70 | −3.3 ± 6.1 (0.5 SE) | 9 / 15 | no difference |
| Old seeds alone | 78 / 70 / 65 | 73 / 66 / 77 | −0.9 ± 4.0 (0.2 SE) | 7 / 15 | no difference |

The rank pairs (43–40, 65–32, 47–37) show no difference either: +0.6 ± 6.0, +0.5 ± 4.9 and −7.3 ± 7.6 s on both seeds; −4.1 ± 7.3, −3.6 ± 6.6 and −2.2 ± 8.8 s on the new seeds alone.

**Both models miss the real shape by the same amount, and by more than chance.** Two seeds of the same trial on the same date are 37–42 s apart (full) or 46–50 s (deterministic). Simulated against real is 66–75 s. So both models are about 25–30 s further from real than one seed is from another.

![Served waits, simulated and real](../../figures/det_vs_full/within_day_waits.png)

**Where the shape differs (figure), the same in both models:**
- Too many very short waits: 2–3 % of simulated served riders wait under 2 min, against 0.5 % of real ones.
- Too few waits around the real peak of 6–14 min.
- No long tail. 2.2 % of real served riders wait more than 35 min (up to 56 min); full 0.01–0.08 %, deterministic 0.2–0.4 %. A likely reason is the cap on the offered wait (`op_max_wait_time`, 34–40 min in these trials): real riders still end up waiting longer than that. Not checked further.

**Supporting results** (both seeds; mean of the three trials against mean of the three; no verdict):

| Measure | Real | Full 43 / 65 / 47 | Deterministic 40 / 32 / 37 | Full − det |
|---|---|---|---|---|
| Served waits: total W1 | | 97 / 95 / 82 s | 102 / 93 / 98 s | −6.1 ± 4.6 s (1.3 SE) |
| Served waits: shape-only W1, both sides cut at 30 min | | 59 / 57 / 45 s | 59 / 57 / 58 s | −4.1 ± 3.1 s (1.3 SE) |
| SD of served waits, sim ÷ real | 506 s | 0.99 / 1.02 / 0.95 | 1.05 / 1.03 / 1.07 | gap to 1: +0.01 ± 0.02 |
| Served waits above 30 min | 6.4 % | 3.6 / 4.7 / 4.1 % | 6.5 / 5.8 / 6.8 % | gap to real: +0.6 ± 0.6 pp |
| Served waits above 35 min | 2.2 % | 0.04 / 0.08 / 0.01 % | 0.29 / 0.22 / 0.41 % | gap to real: +0.24 ± 0.05 pp (4.9 SE); det closer on 12 / 15 |
| SD of the hourly mean wait within a day, sim ÷ real | 269 s | 0.98 / 1.00 / 0.88 | 1.10 / 1.09 / 1.12 | gap to 1: +0.04 ± 0.03 |
| Lag-1 correlation of successive served waits, sim − real | 0.32 | −0.00 / −0.02 / −0.05 | +0.03 / +0.03 / +0.01 | |
| Ride times: shape-only W1 | | 42 / 38 / 41 s | 42 / 40 / 41 s | −0.3 ± 0.9 s |
| the same, own boarding time taken out | | 41 / 38 / 40 s | 41 / 39 / 40 s | −0.5 ± 1.1 s |
| Time to cancel: W1 | median 180 s | 1,412 / 1,440 / 1,317 s | 238 / 231 / 231 s | +1,156 ± 43 s; det closer on 15 / 15 |
| Share rejected per hour: mean gap | | 3.8 / 4.1 / 4.1 pp | 3.4 / 3.3 / 3.7 pp | +0.53 ± 0.25 pp (2.1 SE); det closer on 10 / 15 |
| Share declined per hour: mean gap | | 7.9 / 7.9 / 7.9 pp | 8.1 / 8.4 / 8.8 pp | −0.56 ± 0.31 pp (1.8 SE) |
| Share cancelled per hour: mean gap | | 5.0 / 5.0 / 4.8 pp | 5.3 / 5.1 / 5.1 pp | −0.27 ± 0.25 pp |
| Mean wait per hour: mean gap | | 167 / 164 / 165 s | 176 / 167 / 179 s | −8.8 ± 5.3 s (1.7 SE) |

- **Ride times fit equally well.** Taking out the rider's own boarding time changes the distance by about 1 s or less, so the stop-time model hardly affects the ride-time shape here (with the caveat in the definition). Without it, simulated rides are still 7–15 s longer than real on average.
- **Waits come in runs in both models as in reality** (lag-1 correlation within 0.05 of real).

**Which component moves the wait shape** (new seeds, one seed per date; change = second run − first run, per date):

| Step | What changes | Shape-only W1 | Cut at 30 min | SD ÷ real | Above 30 min | Hourly-mean SD ÷ real |
|---|---|---|---|---|---|---|
| Full 65 without random travel times (62 s) → full 65 (71 s) | random link times, diffusion model | +9.1 ± 4.3 s (2.1 SE) | −1.3 ± 4.2 s | −0.02 ± 0.01 | −0.2 ± 0.3 pp | −0.04 ± 0.04 |
| Full 65 → T-a2 (75 s) | cancellation model: coin, cap 2395 → 2060 s | +4.3 ± 5.4 s | +6.6 ± 3.9 s (1.7 SE) | +0.05 ± 0.02 (3.4 SE) | +1.7 ± 0.5 pp (3.5 SE) | +0.18 ± 0.05 (3.9 SE) |
| T-a2 → T-a2 without random travel times (71 s) | random link times, coin | −4.4 ± 5.8 s | +0.8 ± 4.6 s | −0.01 ± 0.01 | −0.6 ± 0.5 pp | −0.03 ± 0.04 |
| T-a2 without random travel times → det 40 (75 s) | stop times, no-shows, det 40's other parameters | +3.8 ± 6.0 s | −0.5 ± 5.0 s | −0.01 ± 0.01 | 0.0 ± 0.5 pp | −0.04 ± 0.04 |

- **Only the cancellation model clearly changes the wait shape, and it moves two aspects in opposite directions.** With the coin, more long waits are served (above 30 min: 4.6 → 6.3 %, real 6.4 %), but the hourly mean wait swings more within the day (0.99 → 1.17 of real). The net distance does not change (+4.3 ± 5.4 s).
- **Random link times have no clear effect.** The one step at 2.1 SE (+9 s, with the diffusion model) disappears when the waits are cut at 30 min, so it sits in the tail; with one seed per date it is not confirmed.
- **Cancellations do not hide a difference between the models.** Cut at 30 min, full − deterministic is −4.1 ± 3.1 s, against −2.1 ± 4.4 s uncut.

**Day-to-day spread** (new seeds; SD between the 15 dates, sim ÷ real). For each seed separately, then averaged over the 5 seeds, which compares like with like: a real date is one draw too.

| KPI | Real SD | Full 43 / 65 / 47 | Deterministic 40 / 32 / 37 |
|---|---|---|---|
| Rejected % | 3.79 | 0.71 / 0.76 / 0.76 | 1.17 / 1.02 / 1.01 |
| Peak rejected % | 6.53 | 0.71 / 0.74 / 0.73 | 1.12 / 0.97 / 1.01 |
| Declined % | 2.81 | 0.92 / 0.91 / 0.85 | 0.85 / 0.86 / 0.79 |
| Cancelled % | 1.33 | 1.43 / 1.32 / 1.47 | 0.92 / 0.97 / 0.82 |
| AM peak wait | 275 s | 0.75 / 0.83 / 0.75 | 0.90 / 0.91 / 0.90 |
| PM peak wait | 200 s | 0.68 / 0.68 / 0.72 | 0.88 / 0.86 / 0.83 |
| Off-peak wait | 125 s | 0.88 / 0.97 / 0.85 | 1.08 / 1.13 / 1.14 |
| p90 peak wait | 216 s | 0.50 / 0.57 / 0.49 | 0.61 / 0.58 / 0.51 |
| Rides per veh-rev-h | 0.26 | 0.74 / 0.69 / 0.65 | 0.78 / 0.76 / 0.81 |
| Pooled % | 5.78 | 0.73 / 0.74 / 0.79 | 0.82 / 0.92 / 0.96 |

- **The deterministic model is closer on most KPIs:** rejections, the three mean waits, pooling and cancellations. Declines are about equal. Both models are too flat on the p90 peak wait and on rides per vehicle-hour.
- **Cancellations, the case quoted from §6:** §6 used the SD of the 5-seed means per date, which averages out each seed's own noise. On the new seeds that version gives deterministic 0.40–0.50 × real and full 1.08–1.27 × real. But a real date is a single draw, and the chance variation of one day's cancelled % alone is about 1.2–1.4 points (about 7 % of some 400 offers). Real's 1.33 is mostly that. So the deterministic model's per-seed SD (0.82–0.97 × real) is the fairer comparison.
- **The full model's spread comes from the diffusion model**, not from random link times. Full 65 without random travel times has the same spread as full 65. With the coin (T-a2), rejected goes 0.76 → 1.07 × real, peak rejected 0.74 → 1.05, PM wait 0.68 → 0.88 and cancelled 1.32 → 0.96. A likely mechanism: on busy days the diffusion model cancels more riders, which frees vehicles and damps the waits and rejections.

**Side finding: wait KPIs.** The real wait KPIs are computed from minute stamps, the simulated ones from unrounded times. So in the score, simulated waits look about 30 s longer than they would if recorded like the real ones (29–31 s here). Both models were calibrated this way, so it affects both alike. Changing it is not decided. **Questioned 2026-12-28 (§13):** the real minute stamps give unbiased waits, because both stamps are cut. If a simulated rider's pickup moves with its request, cutting only the simulated pickup shortens simulated waits by about 30 s, and the 29–31 s here is that shortening.

### What this means
- **The full model does not reproduce the within-day distribution of waits better than the deterministic model.** The difference is −2 ± 4 s on a distance of about 70 s. Both models are about 25–30 s further from real than chance alone.
- **Both models share the same shape errors**: too many very short waits, too few around 6–14 min, and no long tail. The model's randomness does not produce them.
- **Where the two differ, the deterministic model is mostly closer:** time to cancel (as in §6), the tail above 35 min (by 0.2 points), hourly rejections, and the day-to-day spread of rejections, waits and cancellations. The full model is slightly closer on hourly declines (1.8 SE). These are supporting results, not verdicts.
- **These results are for the full model with the diffusion cancellation model.** The hazard recalibration (recalibration_plan.md §4) can be checked with the same script.

## 12. Both models recalibrated with D19: full hazard against deterministic (2026-12-18 to 12-24)

**What changed since §1–2.** Both models were calibrated again, from scratch, under the same rules:
- **Waits measured like the real ones (D19):** a simulated wait ends at the end of the rider's own boarding stop, cut to the minute.
- **New seeds:** each date gets its own five seeds (seed block 1), in calibration and validation.
- **The full model is now the variant `full_hazard`** ([recalibration_plan.md](recalibration_plan.md) §4):
  - the hazard cancellation model, with its values fitted from data and fixed (early share 3.33 %, early mean 54.6 s, 0.289 % per minute at a 15 min wait, wait effect 4 % per minute);
  - pickups planned at the constant `const_PUDO_duration`, drop-offs at 30 s.

  Random travel times, the riders' own stop times and no-shows stay as before.
- **The deterministic model is unchanged:** the same 6 free parameters and bounds as the Dec 8th study (§1).

The scores are not comparable with §1–11: the wait rule and the seeds differ.

### Calibration

Studies `calibration_sc_3_full_hazard_D19_Dec_18th_no_tt_obj_claude` and `calibration_sc_3_deterministic_D19_Dec_18th_no_tt_obj_claude` (HPC, launched 2026-12-18). Both ran all 65 trials (25 Sobol + 40 BO) in one job each, with no failed dates. The mean evaluation time was 6,344 s per trial for the full model and 5,357 s for the deterministic model.

| Trial | Calibration score | `op_max_wait_time` | `op_detour_time_factor` | `const_PUDO_duration` | `rider_decline_base` | Peak / off-peak delay |
|---|---|---|---|---|---|---|
| Full hazard 54 | **2.284** | 2049 s | 44.0 | 30 s | 0.114 | 30 / 0 (fixed) s |
| Full hazard 63 | 2.285 | 2071 s | 45.8 | 30 s | 0.122 | 30 / 0 (fixed) s |
| Full hazard 42 | 2.302 | 2092 s | 44.5 | 30 s | 0.113 | 30 / 0 (fixed) s |
| Deterministic 54 | **2.301** | 2006 s | 51.2 | 68 s | 0.132 | 60 / 0 s |
| Deterministic 60 | 2.349 | 2005 s | 48.2 | 57 s | 0.128 | 60 / 0 s |
| Deterministic 65 | 2.363 | 2015 s | 49.1 | 62 s | 0.133 | 60 / 0 s |

Bounds: full model peak delay 30–200 s and `const_PUDO_duration` 30–120 s, off-peak delay fixed at 0. Deterministic model peak delay 60–200 s, off-peak delay 0–120 s, `const_PUDO_duration` 30–300 s.

- **On the calibration dates the two models now score about the same** (best 2.284 against 2.301). In §1 the deterministic model was 0.56 lower.
- **Both peak delays sit at their lower bound, and the bounds differ.**
  - Full model: the peak delay and `const_PUDO_duration` are both at 30 s in all of the 8 best trials.
  - Deterministic model: the peak delay is at 60 s in the 7 best. In §1 it settled inside its range, at 86–102 s.

  So the deterministic model could not go as low as the full model. This comparison does not show what a lower bound would have done.
- **The deterministic model's stop time settled at 57–71 s** in the 7 best trials (§1: 64–85 s). Its off-peak delay went to 0 in 6 of the 7.
- **Biases on the calibration dates** (sim − real, top 3):
  - Deterministic model: declined +0.9 to +1.3 points, cancelled −1.1.
  - Full model: declined −0.6 to 0.0, cancelled −0.4 to −0.5.
  - Both: rides per vehicle revenue hour +0.16 to +0.19.

### Validation: the 10-KPI score

Runs: `vali_script_sc_3.py --study <study> --params <trial> --seed-block 1` on the 15 validation dates × 5 seeds. Run folders: `calibration_outputs/vali_fit_of_<study>_trial<N>_vali_<model>_seeds1`, with rider records and parity plots (`parity.png`; for the full trials also `parity_vs_det<N>.png`, overlaid with their rank partner). Neither the rider records nor the plots are in git. All six runs finished without errors, and the input files were restored afterwards. The decision rule is the one in §2.

Validation scores (10 KPIs / without cancelled %):
- Full hazard 54: 1.950 / 1.877. Full hazard 63: 2.116 / 2.033. Full hazard 42: 1.913 / 1.855.
- Deterministic 54: 2.124 / 2.014. Deterministic 60: 1.983 / 1.878. Deterministic 65: 2.111 / 2.022.

The difference is full − deterministic, per date. A negative value means the full model is better.

| Comparison | 10 KPIs: difference ± SE | Full wins (of 15) | Verdict | Without cancellations: difference ± SE | Verdict |
|---|---|---|---|---|---|
| **Mean of the 3 against the mean of the 3** | **−0.08 ± 0.12 (0.7 SE)** | **9** | **no difference** | −0.05 ± 0.12 (0.4 SE), 8 / 15 | no difference |
| Full 54 against deterministic 54 | −0.17 ± 0.18 (1.0 SE) | 8 | no difference | −0.14 ± 0.18 (0.8 SE) | no difference |
| Full 63 against deterministic 60 | +0.13 ± 0.07 (1.8 SE) | 4 | no difference | +0.16 ± 0.08 (1.9 SE) | no difference |
| Full 42 against deterministic 65 | −0.20 ± 0.18 (1.1 SE) | 11 | no difference | −0.17 ± 0.17 (1.0 SE) | no difference |

All nine full × deterministic pairings give no difference (0.1–1.8 SE).

**Verdict: no difference.** The deterministic model's lead from §2 (+0.46 ± 0.21) is gone, and the full model is now slightly ahead on the mean, well under 2 SE. The hypothesis (the calibrated full model is better) is still not supported.

- **One date carries much of pair 1's spread:** on 2024-02-27, deterministic 54 scores 3.35 and full hazard 54 1.27.
- **The calibration score does not predict the validation ranking.** Full hazard 54 and 63 are level on calibration (2.284 and 2.285) and 0.17 apart on validation. The deterministic model's best on validation is its rank-2 trial (60). The same was seen in Phase 5 (D16).

Bias (sim − real, mean over the 15 dates):

| KPI | Full 54 | Full 63 | Full 42 | Det 54 | Det 60 | Det 65 |
|---|---|---|---|---|---|---|
| Rejected % | +0.11 | −0.75 | −0.11 | −0.32 | −0.06 | −0.26 |
| Declined % | −0.33 | +0.70 | −0.34 | +1.71 | +1.24 | +1.64 |
| Rides per veh-rev-h | +0.22 | +0.21 | +0.20 | +0.20 | +0.20 | +0.19 |
| AM wait, s | −24 | −47 | −26 | −37 | −38 | −48 |
| PM wait, s | −4 | −28 | +13 | −11 | −5 | +11 |
| Off-peak wait, s | +11 | −1 | +15 | +11 | +10 | +4 |
| Cancelled % | −0.60 | −0.59 | −0.50 | −1.04 | −1.09 | −0.91 |
| p90 peak wait, s | +2 | −7 | +30 | −40 | −33 | −25 |
| Peak rejected % | +0.97 | −0.59 | +0.52 | −0.02 | +0.50 | +0.33 |
| Pooled % | +0.57 | +0.88 | +1.02 | +2.06 | +1.21 | +0.83 |
| Peak-wait bias < 80 s | met | met | met | met | met | met |
| KPIs failing the across-date SD check (one seed, D12) | 2 / 10 | 3 / 10 | 2 / 10 | 1 / 10 | 1 / 10 | 1 / 10 |

- **The peak gap of §2 is closed.** The full model is now as close as the deterministic model on PM wait, p90 peak wait and peak rejections. In §2 it was short on all three.
- **Declines:** the deterministic model is still too high (+1.2 to +1.7 points, as in §2). The full model is within ±0.7.
- **Cancellations:** the full model is now closer (−0.5 to −0.6 points, against −1.8 to −2.0 with the diffusion model in §2). The deterministic model is lower than in §2 (−0.9 to −1.1, against −0.5); its coin probability is fixed.
- **Rides per vehicle revenue hour** are about +0.2 in all six runs (D17), and they give 18–23 % of each run's squared bias.
- **Across-date spread:**
  - Deterministic model: only the p90 peak wait fails the SD check (§2: 3–4 of 10).
  - Full model: the p90 peak wait and rides per vehicle revenue hour fail, and for trial 63 pooled % too.
  - The full model's cancelled-% spread is now 0.96–1.09 × real (one seed), against 1.32–1.47 with the diffusion model (§11).
- **Parity plots:** declines and cancellations do not follow the real values from date to date in either model.
  - Declined %: slope 0.24–0.43 for the full model, 0.26–0.31 for the deterministic model.
  - Cancelled %: correlation 0.05–0.36 for the full model, −0.31 to 0.10 for the deterministic model.
  - The waits and rejections follow the real values closely in both models (correlation 0.80–0.97).

### Bin test

[bin_test.md](bin_test.md) §6.2. 18 bins (3×3 zones × peak / off-peak), six KPIs.
- **Composite, all six KPIs:** full 1.047–1.170, deterministic 1.202–1.243. Full − deterministic −0.11 ± 0.09 (1.2 SE) → **no difference**.
- **Without cancelled %:** −0.03 ± 0.14 → no difference.
- **The full model's lead is cancellations.** It comes mostly from the largest bin, west → west at peak, where the coin cancels 3–4 points too few riders.
- **Otherwise both models miss in the same bins, by about the same amounts:**
  - waits from the east are 200–500 s too short, and west → west waits 60–95 s too long;
  - declines towards the east are 10–20 points too few;
  - rides from the east are 100–180 s too short.

### Cancellation realism (seed 42, the 15 validation dates)

| | Full 54 / 63 / 42 | Det 54 / 60 / 65 | Real (15 dates) |
|---|---|---|---|
| Cancellations | 420 / 449 / 427 | 403 / 403 / 426 | 466 |
| Median time to cancel | 230 / 290 / 260 s | 400 / 423 / 407 s | 180 s |
| Within 60 s (exact simulated times) | 31 / 28 / 32 % | 2 / 4 / 4 % | 40 % |
| Within 60 s, measured like the real data (all 5 seeds) | 35 / 35 / 34 % | | 40 % |
| Within 600 s (exact simulated times) | 68 / 68 / 67 % | 72 / 71 / 73 % | 78 % |
| Within 600 s, measured like the real data (all 5 seeds) | 68 / 71 / 69 % | | 78 % |
| Within 1200 s | 87 / 87 / 88 % | 100 % | 92 % |
| Largest gap to real in the timing bands, points | 10 / 12 / 11 | 38 / 36 / 36 | |
| Rider-hours waiting before cancelling | 55 / 61 / 56 | 50 / 50 / 52 | 51 |
| Odds ratio of cancelling per +5 min of stand-in wait | 1.22 / 1.29 / 1.22 | 0.89 / 0.91 / 0.94 | 1.29 (1.18–1.40) |
| Cancelled at a stand-in wait of 5–10 min | 7.1 / 6.2 / 6.3 % | 9.2 / 8.3 / 9.8 % | 6.2 % |

Scripts: `cancel_timing.py` and `cancel_vs_wait.py`; the rows measured like the real data from `cancel_timing.py --seeds all`. The odds ratios are without date fixed effects, as in recalibration_plan.md §4.3. With date fixed effects they are full 1.20 / 1.28 / 1.17, deterministic 0.86 / 0.89 / 0.91 and real 1.29 (1.17–1.42).

- **The hazard model reproduces the real wait response.** The odds ratio of all three full trials lies inside the real 95 % interval. The coin has no wait response (below 1).
- **Its timing is much closer to real:** the largest gap is 10–12 points against the coin's 36–38.
- **The early share is only slightly low once it is measured the same way** (corrected 2026-12-28; this note first gave 28–32 % against 40 %).
  - The real request and cancellation stamps are cut to the minute, and a real request falls at an unknown second within its minute. The simulated requests sit on whole minutes and the simulated cancel times are exact.
  - Measured like the real data (each simulated time spread over its minute, as in `hazard_fit.py`), 34–35 % of the full model's cancellations come within 60 s, against 40 % real.
  - The model's values were fitted on the 48 calibration dates, where the real share is 36 %. The validation dates have more early cancellations (40 %).
  - The tail is too long: 68–71 % within 600 s against 78 %. The next paragraph shows why.
- Recalibration_plan.md §3.1 set the targets for the hazard model: a baseline, a gentle response to the wait, and realistic timing. It meets the first two. Its timing is close, but too few riders cancel in the first 10 minutes and too many after.

**When the full model cancels too late** (2026-12-28; the three full trials, all 5 seeds, against the real data of the 15 validation dates and the 48 calibration dates). This is a life table: riders who accepted an offer and are still waiting, by minute since the request, and the share of them who cancel in that minute. Waiting ends at the cancellation, the pickup (simulated: vehicle arrival, where the model stops the risk; real: `ACTUAL_PICKUP_TIME`) or the no-show. The simulated times are measured like the real ones, as above.

| Minutes waited | Real rate, 48 calibration dates (%/min) | Real rate, 15 validation dates | Full 54 / 63 / 42 | Simulated ÷ real riders still waiting (validation dates) |
|---|---|---|---|---|
| 0 | 1.39 | 1.54 | 1.16 / 1.24 / 1.20 | 1.00 |
| 1 | 2.01 | 2.20 | 1.79 / 1.76 / 1.72 | 1.00 |
| 2–4 | 0.57 | 0.64 | 0.54 / 0.57 / 0.52 | 0.97–0.98 |
| 5–9 | 0.43 | 0.39 | 0.30 / 0.36 / 0.35 | 0.95–0.96 |
| 10–14 | 0.34 | 0.28 | 0.33 / 0.37 / 0.35 | 0.97–1.00 |
| 15–19 | 0.34 | 0.36 | 0.45 / 0.38 / 0.45 | 1.01–1.06 |
| 20–29 | 0.28 | 0.27 | 0.51 / 0.45 / 0.47 | 1.05–1.13 |
| 30–44 | 0.77 | 0.67 | 0.46 / 0.65 / 0.47 | 0.66–0.81 |

Standard errors of the real rates: 0.03–0.11 points on the calibration dates, 0.04–0.21 on the validation dates. The 219 other dates have the same shape.

Cancellations per day:

| | Minutes 0–1 | Minutes 2–9 | 10 minutes and later | Total |
|---|---|---|---|---|
| Real | 12.3 | 11.3 | 7.3 | 30.9 |
| Full 54 / 63 / 42 | 9.7 / 9.9 / 9.7 | 8.9 / 9.8 / 9.3 | 9.6 / 8.9 / 9.7 | 28.2 / 28.5 / 28.7 |

- **Not because riders wait longer in the model.** The number of riders still waiting matches the real one to within 5 % in every band up to 15 minutes, and is 1–13 % above it at 15–29 minutes. The model has fewer riders who wait 30 minutes or more. At the real rates, the model's waiting riders would cancel 30.0–30.7 times a day, and 4.4–4.8 times a day at 15 minutes and later (real 4.7; model 5.6–6.5).
- **The rate has the wrong shape over time.**
  - The real rate falls with time waited, from about 0.6 % per minute at 2–4 minutes to about 0.3 % at 10–29 minutes. It rises again after 30 minutes, where few riders are left.
  - The model's rate rises with time waited, from about 0.3 % at 5–9 minutes to 0.45–0.51 % at 20–29 minutes.
  - The rise comes from the wait effect. Riders still waiting late are mostly those with long waits (median 15 minutes among riders still waiting at 2 minutes, 26 minutes at 20 minutes). At 4 % per minute their rate is 0.42–0.47 % instead of the 0.289 % at the 15 min reference.
- **The level gap is in the first 10 minutes.** The model has 4–5 cancellations a day too few there, partly offset by 1.6–2.4 too many after 10 minutes. The net gap is −2.2 to −2.7 a day, the −0.5 to −0.6 points of cancelled % in the bias table.
- **Real riders also react to the wait at booking; the model's riders don't.**
  - Share of accepted riders who cancel within 1 minute, by stand-in wait: real 2.5 % at 5–10 minutes against 3.7–4.0 % at 15–30 minutes (63 study dates; 1.9 against 2.8–2.9 % on the 219 other dates). The full model's share is flat at about 2.5–3.5 % from 5 to 30 minutes (full 54 and 42), because its early share is a fixed 3.33 %.
  - Later cancellations respond to the stand-in wait the same way in the model and the data: 3.2–3.3 % at 5–10 minutes rising to 9.4 % real and 9.8–10.3 % in the model at 25–30 minutes.
- **What would change it (not done).** Make the early share rise with the offered wait at booking (as sketched in recalibration_plan.md §3: 3 % plus a little per minute of wait), and let the waiting rate fall with time waited, keeping a wait effect. This would mean refitting with `hazard_fit.py` on the 48 calibration dates. The gain on the score would be small: the cancelled-% bias is 0.5 points against a tolerance of 2.

Scripts: `cancel_timing.py --seeds all --life <runs>` (the life table and the cancellations per day) and `early_by_wait.py <runs>` (early and later cancellations by stand-in wait). Both read the run folders' `riders_by_seed/` and the raw request file.

**Long served waits** (all seeds; waits as in the bin test):

| | Full 54 / 63 / 42 | Det 54 / 60 / 65 | Real |
|---|---|---|---|
| Above 1800 s | 7.4 / 6.9 / 7.9 % | 6.1 / 6.4 / 6.6 % | 6.2 % |
| Above 2100 s | 1.1 / 1.1 / 1.5 % | 0.2 / 0.3 / 0.3 % | 2.1 % |
| Above 2400 s | 0.07 / 0.05 / 0.07 % | 0.02 / 0.02 / 0.03 % | 0.71 % |
| Longest | 3000 / 2820 / 2760 s | 2580 / 2580 / 2640 s | 3360 s |

Both models still lack the real tail beyond 35–40 min (§11). The full model, with its random travel times, reaches further into it.

### What this means
- **Recalibrated under the same rules, the two models fit equally well.** Both agreed tests give no difference. The full model is ahead on the mean in both, by 0.7 and 1.2 SE.
- **What the full model adds is a better cancellation model, not a better fit elsewhere.** Without the cancellation KPI the two models are level in both tests (0.4 and 0.2 SE). The hazard model gets the cancelled level, the timing and the wait response closer to real. Random travel times, the riders' own stop times and no-shows give no measurable gain on the other KPIs.
- **The remaining misfit is shared:** declines by area, waits by origin, rides from the east, the long-wait tail and rides per vehicle revenue hour. The models' random parts do not cause it. It lies in what the two models have in common, such as where vehicles are placed and sent, and the decline model.
- **Caveats:**
  - The peak delays of both models sit at their lower bounds, and the deterministic model's bound is 30 s higher.
  - The full model's stop constant is at its lower bound too.
  - The calibration score does not predict the validation ranking, so the top 3 are not necessarily each model's best on validation.

## 13. Within-day distributions on the D19 recalibrations (2026-12-28)

**Question.** §11 asked it for the old trials, with the diffusion model: does the full model reproduce the distributions within a day better than the deterministic model? This asks it again for the D19 trials: full hazard 54 / 63 / 42 against deterministic 54 / 60 / 65. It uses their validation runs (§12): 15 validation dates × 5 seeds (seed block 1).

**Changes to the test of §11** (`within_day.py`, runs given as `d19:<run>`):
- **All 5 seeds** per date from `riders_by_seed/`, instead of one seed per run. Each date's measures are averaged over the 5 seeds. The noise floor is the mean distance over all 10 pairs of seeds of a trial and date.
- **D19 definitions:** the pickup is the end of the rider's own boarding stop, and the ride runs from there to the start of the alighting stop (as in the bin test).
- **Times measured like the real ones.**
  - The real stamps are cut to the minute, and a real request falls at an unknown second of its minute. The simulated request sits on the whole minute.
  - So each simulated rider gets one random second of the minute (uniform 0–60 s, fixed seed), added to all its event times before they are cut.
  - `--no-offset` cuts without it, as the D19 wait KPIs do. The verdict is the same either way (+2.5 ± 3.0 s); the waits' level differs (below).
- Decision rule, verdict measure and supporting measures as in §11. The hourly and day-to-day measures are unchanged.

**Tables** (`within_day.py --out`, with the like-real offset; regenerated 2026-12-29, the same results as below):
- [tables/within_day_D19_per_date.csv](tables/within_day_D19_per_date.csv): every measure for each run, seed and date (6 runs × 5 seeds × 15 dates). W1 distances and differences in seconds, shares in % and gaps in points; `wait_shape` is the verdict measure.
- [tables/within_day_D19_noise_floor.csv](tables/within_day_D19_noise_floor.csv): the noise floor, per run and date (mean over the 10 pairs of seeds).
- [tables/within_day_D19_real.csv](tables/within_day_D19_real.csv): the real values per date (shares of waits above 20 / 30 / 35 min, lag-1 correlation, SDs).

The rider-level files the script also writes are not kept (about 14 MB); they can be regenerated from the run folders.

**Verdict: no difference.** Shape-only W1 of served waits, in seconds (lower = closer to real):

| Full 54 / 63 / 42 | Deterministic 54 / 60 / 65 | Mean of full − mean of det | Full closer on | Verdict |
|---|---|---|---|---|
| 72.0 / 68.6 / 73.7 | 69.4 / 69.7 / 68.3 | +2.3 ± 3.0 (0.8 SE) | 6 / 15 dates | no difference |

The rank pairs show no difference either: 54–54 +2.6 ± 3.2, 63–60 −1.2 ± 3.5 and 42–65 +5.4 ± 3.7 s.

**Both models still miss the real shape by more than chance, and by the same amount.** Two seeds of the same trial and date are 46–49 s apart in both models; simulated against real is 68–74 s.

![Served waits, simulated and real (D19 trials)](../../figures/det_vs_full/within_day_waits_D19.png)

**Where the shape differs (figure):**
- **Too many very short waits:** 1.4 % (full) and 0.8 % (deterministic) of served riders wait under 2 minutes, against 0.5 % real.
- **Too few waits at the real peak of 6–16 minutes, and too many at 20–36 minutes.** Both models do this.
- **The long tail.** The full model now has one; the deterministic model still hardly has any. Served waits above 35 minutes: real 2.2 %, full 1.4 / 1.4 / 1.9 %, deterministic 0.34–0.39 %. In §11 (diffusion model) the full model had 0.01–0.08 %.

**Supporting results** (mean of the three trials against mean of the three; no verdict):

| Measure | Real | Full 54 / 63 / 42 | Deterministic 54 / 60 / 65 | Full − det |
|---|---|---|---|---|
| Served waits: total W1 | | 88 / 92 / 94 s | 91 / 93 / 94 s | −1.0 ± 4.9 s |
| Served waits: shape-only W1, both sides cut at 30 min | | 52 / 51 / 51 s | 51 / 52 / 49 s | +0.8 ± 1.1 s |
| SD of served waits, sim ÷ real | 506 s | 1.07 / 1.06 / 1.08 | 1.02 / 1.03 / 1.03 | |
| Served waits above 30 min | 6.4 % | 8.3 / 7.7 / 8.9 % | 7.0 / 7.4 / 7.5 % | gap to real: +0.31 ± 0.24 pp (1.3 SE) |
| Served waits above 35 min | 2.2 % | 1.4 / 1.4 / 1.9 % | 0.34 / 0.35 / 0.39 % | gap to real: −0.51 ± 0.25 pp (2.0 SE); full closer on 11 / 15 |
| SD of the hourly mean wait within a day, sim ÷ real | 269 s | 1.06 / 1.05 / 1.12 | 1.06 / 1.07 / 1.08 | |
| Lag-1 correlation of successive served waits, sim − real | 0.32 | −0.00 / −0.01 / +0.01 | +0.02 / +0.03 / +0.02 | |
| Ride times: shape-only W1 | | 37 / 39 / 38 s | 40 / 39 / 39 s | −1.4 ± 0.9 s (1.6 SE) |
| Ride times: mean, sim − real | | −0.4 / +0.7 / +0.1 s | +9.8 / +5.2 / +4.8 s | |
| Time to cancel: W1 | median 180 s | 180 / 170 / 189 s | 248 / 256 / 250 s | −72 ± 11 s (6.3 SE); full closer on 13 / 15 |
| Share cancelled per hour: mean gap | | 4.6 / 4.6 / 4.6 pp | 5.0 / 4.9 / 5.0 pp | −0.37 ± 0.13 pp (2.9 SE); full closer on 12 / 15 |
| Share rejected per hour: mean gap | | 3.6 / 3.5 / 3.4 pp | 3.4 / 3.5 / 3.5 pp | +0.01 ± 0.09 pp |
| Share declined per hour: mean gap | | 7.8 / 7.8 / 8.0 pp | 8.1 / 8.1 / 8.0 pp | −0.19 ± 0.26 pp |
| Mean wait per hour: mean gap | | 167 / 178 / 176 s | 170 / 167 / 172 s | +3.7 ± 3.9 s |

**Day-to-day spread** (SD between the 15 dates for each seed, averaged over the 5 seeds, ÷ real SD; as in §11):

| KPI | Real SD | Full 54 / 63 / 42 | Deterministic 54 / 60 / 65 |
|---|---|---|---|
| Rejected % | 3.79 | 1.10 / 0.95 / 1.13 | 1.05 / 1.05 / 1.06 |
| Peak rejected % | 6.53 | 1.09 / 0.92 / 1.11 | 1.02 / 1.01 / 1.03 |
| Declined % | 2.81 | 0.73 / 0.81 / 0.79 | 0.81 / 0.77 / 0.78 |
| Cancelled % | 1.33 | 0.96 / 1.09 / 1.06 | 0.84 / 0.79 / 0.88 |
| AM peak wait | 275 s | 0.88 / 0.89 / 0.89 | 0.89 / 0.91 / 0.87 |
| PM peak wait | 200 s | 0.85 / 0.87 / 0.93 | 0.92 / 0.83 / 0.84 |
| Off-peak wait | 125 s | 0.94 / 0.90 / 1.01 | 1.02 / 1.05 / 1.04 |
| p90 peak wait | 216 s | 0.59 / 0.63 / 0.67 | 0.61 / 0.59 / 0.63 |
| Rides per veh-rev-h | 0.26 | 0.65 / 0.62 / 0.66 | 0.82 / 0.76 / 0.75 |
| Pooled % | 5.78 | 0.75 / 0.67 / 0.82 | 0.93 / 0.86 / 0.81 |

- **The full model's spread is no longer damped.** In §11 its rejections and peak waits varied too little between days (rejected 0.71–0.76 × real, PM wait 0.68–0.72), which §11 traced to the diffusion model. With the hazard model they are at 0.92–1.13 and 0.85–0.93, like the deterministic model's.
- **Remaining differences:** the full model's cancelled % varies about as much as real (0.96–1.09, against 0.79–0.88). The deterministic model's rides per vehicle-hour and pooled % vary a little more, closer to real. Both are too flat on the p90 peak wait and on rides per vehicle-hour.

**What this means:**
- **No difference on the shape of the waits**, as in §11. Both models miss it in the same way: too many very short waits, too few around 6–16 minutes, and too many at 20–36 minutes.
- **Where the two differ, the full model is now mostly closer:** time to cancel, hourly cancellations, the tail above 35 minutes, and the day-to-day spread of cancellations. Ride times are level, with the deterministic model's rides 5–10 s longer on average. These are supporting results. They follow from the hazard model and the random travel times; in §11 most of these went to the deterministic model because of the diffusion model.

### Side finding: the D19 minute cut may make simulated waits about 30 s too short (not decided)

**The facts:**
- **The real minute stamps give unbiased waits.** The raw file has the wait in seconds (`diff_pickup_request`) as well as the request and pickup stamps cut to the minute. Over 70,774 completed trips, the stamp wait minus the seconds wait is −0.2 s on average: triangular between −60 and +60 s, because both stamps are cut. So the real wait KPIs (from the stamps) equal the true waits on average.
- **The simulated request sits on the whole minute**: the real request's cut stamp, on average 30 s before the true request.
- **D19 cuts the simulated pickup to the minute** (docs/plan.md, D19 change 2). That lowers the mean simulated wait by about 30 s.

**Two readings:**
- **D19's reading** (docs/plan.md, "Why (2)"): the simulated vehicle reaches the rider at the same clock time as the real one, so the simulated wait from the cut stamp is too long by the stamp's lost seconds. Cutting the pickup removes them.
- **The other reading:** a rider's wait is the fleet's response to the request. The simulation moves the request to the start of its minute, and the pickup moves with it. The exact simulated wait then already matches the true wait, and the cut removes 30 s too much. Recorded like the real data, each simulated rider needs a random second of the minute added before cutting, as `within_day.py` does by default and as `cancel_timing.py` does for cancel times. That gives no shift on average.

The second reading seems the more likely one: FleetPy assigns and routes from the request time, so a request one minute earlier is served about one minute earlier. It is the reading used for the hazard model's cancel times (§12): the model draws cancel times from the simulated request.

**Seen in these runs.** Mean served wait, simulated − real (all day, 15 validation dates):
- D19 cut: full −13 to +9 s, deterministic +1 to +2 s (the calibration targets these);
- with a random second of the minute: full +17 to +40 s, deterministic +31 to +32 s.

**If the second reading holds:**
- Both calibrations fitted the four wait KPIs (AM, PM, off-peak, p90 peak) to simulated waits that read about 30 s short. Both models then serve riders about 30 s more slowly than real, against a tolerance of 90 s.
- It affects both models alike, so the det-vs-full verdicts (§12, the bin test, this section) stand either way.
- The boarding-stop part of D19 (change 1) is not affected.

Whether to change D19 (add the random second, or compare the exact simulated waits) is not decided.

Script: `within_day.py` (D19 mode, `d19:<run>`; `--no-offset` for the D19 cut). Per-date tables: [tables/](tables/) (see the start of §13).


## 14. Delay propagation: does a delay carry over the way it does in the real service? (2026-12-29)

**Question.** The real data has no promised pickup time, so lateness against a plan cannot be measured. It does have each trip's vehicle (`VEHICLE_ID`, hashed, all completed trips) and how long the van stood at the stop before the rider boarded (`van_wait_time`, seconds, 98 % of completed trips). The simulated rider records have the vehicle, the start and end of each boarding stop. So we can ask whether a delay at one stop is passed on to the van's next riders, and how long a busy spell lasts, as in the real service.

How the two models differ here, by design: the full model's vehicles stop for each rider's drawn boarding time (full hazard 54 on 2024-02-28: mean 53 s, SD 58 s; real `van_wait_time`: mean 53 s, SD 73 s), plus random travel times. The deterministic model stops for the same constant at every pickup (det 54: 68.2 s, SD 0).

### Test definition (written before the comparison was computed)

Runs: the six D19 validation runs of §12 (full hazard 54 / 63 / 42, deterministic 54 / 60 / 65), the 15 validation dates × 5 seeds (seed block 1), every seed file of `riders_by_seed/`. Real: the raw request file, completed trips on the same 15 dates.

**Stops and waits.**
- Wait: real `diff_pickup_request` (request → boarding, seconds); simulated: end of the rider's own boarding stop − request time (seconds, the D19 pickup, not cut to the minute). The simulated request sits on the whole minute, so its wait is about 30 s longer than the same service recorded in seconds; this shifts the level only, and every measure below is unaffected by a constant shift.
- Stops: a vehicle's served pickups on a date, ordered by pickup time, and grouped into stops by pickup minute (real: `ACTUAL_PICKUP_TIME`; simulated: the boarding-stop end with the like-real random second of §13, cut to the minute), so riders boarding together count as one stop. A stop's wait is the mean wait of its riders.
- Dwell of a stop: real: the largest `van_wait_time` of its riders; simulated: the largest boarding-stop length (end − start). Capped at 600 s in both.
- Pairs: each stop and the vehicle's next stop, if the next stop comes at most 30 minutes later.

**Verdict measure: what a long stop does to the next riders (measure 3).**
- b = slope of the next stop's wait on this stop's dwell, s per s, after removing the mean of both within each date × hour of this stop (simulated: date × seed × hour). Pooled over all pairs of the 15 dates.
- The deterministic model's dwell does not vary, so its slope is not defined; its delay from stop lengths is zero by construction, b_det = 0.
- Gap to real: |b_full − b_real| for each full trial, mean of the three; and |b_real| for the deterministic model.
- SE: bootstrap over the 15 dates (1,000 draws, the same dates for the real data and every run).
- Rule: the full model is better if its gap is smaller by more than 2 SE; the deterministic model is better if the full model's gap is larger by more than 2 SE; else no difference. Per-date slopes are too noisy for the usual count of dates won (about 300 pairs a date), so the rule uses only the SE.
- If b_real is within 2 SE of 0, the real data shows no measurable effect of stop length, and the full model cannot win this measure.

**Supporting measures** (rule of compare.py, paired by date: per-date |sim − real|, seed results averaged first, mean of the full trials against the mean of the deterministic trials):
- **Measure 2, delay passed along one vehicle:** correlation between a stop's wait and the next stop's wait (the pairs above), after removing the date × hour means; per date.
- **Measure 1, how long a busy spell lasts:** mean wait of the served riders in each 10-minute window of request time (windows with at least 3 served riders), and its autocorrelation at lags of 1 to 12 windows (10 to 120 minutes), per date. Distance per date: the mean over the 12 lags of |ACF_sim − ACF_real|.
- Also reported: b_real on all dates of the raw file (the real effect with more data), the dwell distributions, and b and the correlation of measure 2 without the date × hour means.

### Results

Stops paired: real 3,279 on the 15 dates (3,225 with a dwell); each run about 18,100–18,500 over the 5 seeds. Stop dwell, s (largest of the stop's riders, capped at 600 s):

| | Real | Full 54 / 63 / 42 | Deterministic 54 / 60 / 65 |
|---|---|---|---|
| Mean | 51.8 | 52.2 / 52.4 / 52.7 | 68.2 / 56.8 / 61.7 (constant) |
| SD | 63.4 | 56.8 / 57.0 / 57.5 | 0 |
| Median / 90th percentile | 27 / 139 | 33 / 125–126 | |

**Verdict measure: no difference by the rule; the full model passes on far more of a long stop than the real service does.** Slope of the next stop's wait on this stop's dwell, s per s (± bootstrap SE over the dates):

| | Real | Full 54 / 63 / 42 | Deterministic |
|---|---|---|---|
| b | +0.17 ± 0.10 | +0.71 ± 0.08 / +0.62 ± 0.08 / +0.68 ± 0.06 | 0 by design |
| Gap to real | | 0.50 (mean of the three) | 0.17 |

- Full − deterministic gap: **+0.32 ± 0.17 (1.9 SE) → no difference**, just short of "deterministic better".
- b_real on the 15 dates is 1.7 SE from 0, so by the definition the full model could not win this measure. On all 282 dates of the raw file the real effect is clear but small: **b = +0.27 ± 0.04** (48,514 pairs).
- Each full trial is 0.45–0.53 above real (4.5–5 SE). Against the all-dates value its gap would be about 0.40, still above the deterministic model's 0.27.
- In words: in the real service, a van that stands 60 s longer at a stop makes its next riders wait about 10–16 s longer; in the full model about 37–42 s. The deterministic model has no such effect at all, which is closer to the real size.
- Without removing the date × hour means: real +0.15, full +0.76 to +0.80.

**Supporting: delay passed along one vehicle (measure 2): no difference; both too weak.** Correlation of a stop's wait with the vehicle's next stop's wait, mean over dates:

| | Real | Full 54 / 63 / 42 | Deterministic 54 / 60 / 65 | Full − det, gap to real |
|---|---|---|---|---|
| Date × hour means removed (the measure) | +0.126 | +0.052 / +0.061 / +0.060 | +0.032 / +0.043 / +0.033 | −0.004 ± 0.008 (0.5 SE), full closer on 8/15 |
| Raw | +0.340 | +0.275 / +0.277 / +0.295 | +0.283 / +0.288 / +0.284 | +0.011 ± 0.007 (1.5 SE), full closer on 5/15 |

Real riders picked up one after the other by the same van have more similar waits, beyond the time of day, than in either model (about twice as similar as in the full model).

**Supporting: how long a busy spell lasts (measure 1): no difference; both last too long.** Autocorrelation of the 10-minute mean wait, mean over dates and seeds (all lags in [tables/delay_propagation_D19_acf.csv](tables/delay_propagation_D19_acf.csv)):

| Lag | Real | Full 54 / 63 / 42 | Deterministic 54 / 60 / 65 |
|---|---|---|---|
| 10 min | 0.55 | 0.62 / 0.61 / 0.64 | 0.66 / 0.64 / 0.66 |
| 30 min | 0.33 | 0.36 / 0.37 / 0.39 | 0.40 / 0.38 / 0.39 |
| 60 min | 0.14 | 0.15 / 0.14 / 0.16 | 0.15 / 0.16 / 0.17 |
| 90 min | 0.05 | 0.09 / 0.07 / 0.10 | 0.10 / 0.10 / 0.11 |
| 120 min | −0.03 | 0.02 / 0.03 / 0.03 | 0.04 / 0.03 / 0.04 |

Distance (mean |ACF_sim − ACF_real| over the 12 lags): full 0.165 / 0.166 / 0.159, deterministic 0.173 / 0.168 / 0.165; full − det −0.006 ± 0.005 (1.2 SE), full closer on 8/15 → no difference. The full model is slightly closer at almost every lag.

### What this means

- **No model is better at delay propagation by the rules fixed beforehand.** The one place where they differ by design, the delay passed on from a long stop, goes against the full model: it passes on 2.5–4 times as much as the real service. The deterministic model passes on none, which is wrong too, but by less.
- **Both models share two errors:**
  - waits along one van's run are less alike than in reality, so whatever keeps a real van's riders late together (a slow route, a driver, a run of late riders) is missing from both;
  - a busy spell for the whole fleet lasts longer than in reality: the waits of 10-minute windows are still correlated at 0.07–0.13 after 80–90 minutes, where the real ones have faded to about 0.05.
- **Possible reasons for the full model's strong stop effect** (not tested):
  - its operator plans every pickup at 30 s (the calibrated `const_PUDO_duration`, at its lower bound), while vehicles stop for 52 s on average, so every long stop is unplanned and runs straight into the next pickup;
  - the real service may have slack in its schedule, so a van that waits at one stop often still reaches the next rider on time;
  - errors in the recorded `van_wait_time` would weaken the real slope (b_real may be somewhat too small).
- Measurement limits: real stops are grouped by pickup minute, so two stops of one van in the same minute count as one; the real side has 3,279 pairs on the 15 dates.

Script: `delay_propagation.py`. Per-date table: [tables/delay_propagation_D19_per_date.csv](tables/delay_propagation_D19_per_date.csv) (per label and date: the measure-2 correlations, the sums of the slope, the measure-1 distance).
