# Bin test: full against deterministic model, within origin-destination-period bins

**Status, 2026-12-24: verdict: no difference** (§6.2). On the top 3 trials of the two D19 recalibrations (full hazard 54 / 63 / 42, deterministic 54 / 60 / 65), the full model's mean composite is lower by 0.11 ± 0.09 (1.2 SE), short of the 2 SE the rule needs. Both models miss in the same bins, by about the same amounts. Design fixed 2026-12-18 (user decisions); debug pair det 40 / full 65 in §6.1.

The 10-KPI score compares whole days. This test asks whether the full model reproduces the KPIs **within groups of trips**, split by where they start, where they end and whether they are requested at peak, better than the deterministic model does. Ride time is included.

## 1. Bins

The existing 3×3 origin and destination zones (`New folder/3_by_3_ODT_bin_lookups.json`, looked up by stop id), split by the **model's** periods: peak = requests at 8:00–9:59 and 15:00–17:59 (the AM and PM windows of the wait KPIs, `calibration_kpis.AM` / `PM`, and of the peak dispatch delay), off-peak = all other times. 3 × 3 × 2 = **18 bins**.

- The origin and the destination clusterings give the same three areas under different numbers: west = origin zone 1 = destination zone 2, middle = zone 0 in both, east = origin zone 2 = destination zone 1. Each bin is one clean pair, such as west → west.
- The demand files' own `time_bin` (peak 9:00–12:59 and 16:00–19:59) is **not** used: it agrees with the model's periods for only 49 % of requests. The period is taken from each request's time, the same way for the real and the simulated requests.
- Figure: [bins_3x3.png](../../figures/det_vs_full/bins_3x3.png) (`bin_map.py`).

Completed real trips on the 15 validation dates (4,481 in all):

| Origin → destination | Peak | Off-peak |
|---|---|---|
| West → west | 927 (21 %) | 1,236 (28 %) |
| Middle → west | 280 | 427 |
| West → middle | 251 | 289 |
| Middle → middle | 150 | 205 |
| West → east | 111 | 92 |
| East → west | 93 | 76 |
| East → east | 60 | 81 |
| Middle → east | 60 | 56 |
| East → middle | 40 | 47 |

The bins are uneven: west → west holds 48 % of the trips, and eight bins have fewer than 100 (together about 12 %). Their real-side noise is large (SE over dates of the mean wait 69–110 s, of the ride SD up to 112 s, against tolerances of 90 and 60 s). The weighting and noise correction of §3 keep them from distorting the verdict; in practice the verdict rests on the four large flows (west → west, middle → west, west → middle, middle → middle, both periods). The alternative considered, a merged 6×6 structure, is kept in the appendix.

## 2. KPIs per bin

| KPI | Real | Simulated | Tolerance |
|---|---|---|---|
| Rejected % | Seat Unavailable ÷ requests | no offer ÷ requests | 2 points |
| Declined % | Not Accepted ÷ offers (requests − Seat Unavailable) | rider declined ÷ offers | 3 points |
| Cancelled % | Cancelled ÷ offers | diffusion, deterministic or hazard cancelled ÷ offers (as `sim_cancelled_pct`) | 2 points |
| Mean wait | request → pickup stamp (minute stamps; 0–18,000 s, same day) | request → **end of the rider's own boarding stop, cut to the minute** (`calibration_kpis.sim_recorded_pickup`, D19) | 90 s |
| Mean ride | `diff_dropoff_pickup` (seconds) | end of the own boarding stop → start of the alighting stop | 60 s |
| Ride SD | same | same | 60 s |

Real requests are the raw file's rows without the outcomes Invalid, Out of Service Hours, Other Error, Other Error / Skip Billing and Booked (as for the real KPI files). These definitions reproduce the real KPI files' rejected, declined and cancelled columns exactly (checked on 2024-01-09 and 2024-01-16).

**Boarding time and the ride.** The real pickup stamp is the moment the rider boards, after the van has waited at the stop (D19 in `docs/plan.md`: the van's wait never exceeds the recorded wait; the recorded ride does not grow with it). So the real ride does not contain the rider's own boarding, and the simulated ride starts at the end of the rider's own boarding stop. A model that predicts boarding better still gains from it fairly: through the wait (the rider's own stop ends the wait) and through the ride (the stops for other riders during the ride are in both the real and the simulated ride). Not known from the data: whether the real drop-off stamp is set when the van arrives or after the rider has got off; the simulated ride ends at the start of the alighting stop, so the error is at most the 30 s drop-off.

## 3. Measure

For each run, bin b and KPI k:

1. **Gap** g = simulated − real. The simulated value pools all seeds and dates (rider records of every seed, `riders_by_seed/`, written by `vali_script_sc_3.py` since D19), the real value pools the dates.
2. **Noise.** A bootstrap over the 15 dates (dates drawn with replacement; the same draws for the real data and every run) gives the SE of each gap. Since E[g²] = true² + SE², the bin's true squared error is estimated by g² − SE².
3. **Weighting.** Bins are weighted by their real denominator: requests for rejected, offers for declined and cancelled, trips for the wait and the ride. Error of KPI k = √( Σ_b w_b (g_b² − SE_b²) / Σ_b w_b ), clipped at 0, in the KPI's unit.
4. **Composite** = mean over the six KPIs of (error ÷ tolerance)². Also reported without the cancelled KPI (five KPIs), as in the findings.

## 4. Decision rule (fixed before any result)

- **Main test:** the mean composite of the full trials against the mean of the deterministic trials. One model is better if its mean is lower by more than 2 SE, the SE from the same date bootstrap. Otherwise: no difference.
- Also reported: the rank pairs (by calibration score: first with first, second with second, third with third), each KPI's error, and each bin's gap with its SE. For the old trials these were full 43 – det 40, full 65 – det 32 and full 47 – det 37; for the D19 trials, used in the verdict, they are full 54 – det 54, full 63 – det 60 and full 42 – det 65.
- The 10-KPI rule's second condition (wins on at least 8 of 15 dates) is not used: one date has only about 3–80 trips per bin.

## 5. Runs

- Debug pair, now: det 40 and full 65 on the 15 validation dates, new seeds (seed block 1), with the D19 code.
- Then the remaining four trials (det 32, det 37, full 43, full 47), the same way, for the main test on the current trials.
- Later: the best trials of the hazard recalibration and of the deterministic recalibration, both run with D19. **Done 2026-12-24** (§6.2). The four old trials were not run (§6.1).

Usage: `python docs/analysis/det_vs_full/bin_test.py full:full65=<run folder> det:det40=<run folder> [--out <folder>]`.

## 6. Results

### 6.1 Debug pair: det 40 and full 65 (2026-12-18)

**Caveat:** these are the old trials, calibrated under the old wait rule (before D19). This run checks the script and shows where the models miss; it is not the verdict. The verdict comes from the best trials of the two D19 recalibrations (HPC jobs launched 2026-12-18, studies `calibration_sc_3_full_hazard_D19_Dec_18th_no_tt_obj_claude` and `calibration_sc_3_deterministic_D19_Dec_18th_no_tt_obj_claude`).

Runs: the 15 validation dates × 5 new seeds (seed block 1), with the D19 code. Checks: every KPI except the four waits is identical to the earlier runs with the same seeds (`ns_b1_det40`, `ns_b1_full65`); the waits rose by 46–49 s on average for det 40 and 17–25 s for full 65, the rider's own stop (77.5 s; about 48 s) minus about 30 s from the minute cut. The simulation has 6,898 requests per seed against 6,899 real (on 2024-02-29 the raw file has one row more than the demand file).

**Error per KPI** (trip-weighted, noise-corrected), in the KPI's unit and in tolerance units:

| KPI | Full 65 | Det 40 | Tolerance |
|---|---|---|---|
| Rejected % | 2.0 (0.98) | 1.5 (0.76) | 2 |
| Declined % | 6.0 (2.01) | 6.2 (2.05) | 3 |
| Cancelled % | 2.2 (1.10) | 1.8 (0.89) | 2 |
| Mean wait | 104 s (1.16) | 129 s (1.43) | 90 s |
| Mean ride | 32 s (0.53) | 36 s (0.60) | 60 s |
| Ride SD | 19 s (0.31) | 23 s (0.39) | 60 s |

**Composite:** full 65 1.320, det 40 1.357; full − det = −0.04 ± 0.20 (−0.2 SE). Without cancelled %: 1.343 against 1.468, −0.13 ± 0.18 (−0.7 SE). **No difference beyond 2 SE** on this pair.

**Where the models miss.** Both models miss in the same bins, so the misfit lies in what they share, not in the stochastic parts:

- **Waits by origin.** Trips from the west wait too long, trips from the east too short, in both models. The full model is closer for the west, which carries most trips (sim − real, west → west: +59 s full, +159 s det at peak, +81 and +121 s off-peak; west → middle peak +29 and +149 s). From the east both models are 170–430 s short (east → west peak −276 and −240 s, east → east off-peak −391 and −347 s). This points to where the vehicles are placed and sent, not to randomness.
- **Declined by origin and destination.** Real riders decline far more often from the east and towards destination zone 1 (east) than elsewhere (35–40 % against about 20 %). Both models decline at about the same rate everywhere (the decline model has only a base and a slope on the offered wait), so they are 10–20 points short in those bins and 5 points over on west → west. This makes declined % the largest error of both models (about 2 tolerance units).
- **Rides from the east.** Both models are within tolerance overall but 100–170 s short on trips from the east to the east or the middle (east → east 2→1 −114 and −119 s at peak, −170 and −176 s off-peak), with too little spread there. The full model is slightly closer elsewhere (west → middle peak +15 against +37 s).
- **Rejected and cancelled.** The deterministic model is somewhat closer (rejected 1.5 against 2.0 points; cancelled 1.8 against 2.2). The full model under-cancels in most off-peak bins (−2.5 to −7.6 points; this is the old diffusion model of trial 65, replaced by the hazard model in the recalibration).

The remaining four old trials (det 32 and 37, full 43 and 47) were not run: they were tuned under the old wait rule as well, so the main test waits for the recalibrated trials.

Per-bin table (gaps and SEs, every KPI): written by `bin_test.py --out`; for this run in the session scratchpad (`bin_test_out/bin_test_3x3.csv`), not kept in the repo.

### 6.2 Verdict: the D19 recalibrations (2026-12-24)

**Runs.** The top 3 trials by calibration score of each D19 study, each run on the 15 validation dates × 5 seeds (seed block 1) with `vali_script_sc_3.py --seed-block 1`:
- Full hazard 54, 63 and 42, from `calibration_sc_3_full_hazard_D19_Dec_18th_no_tt_obj_claude`.
- Deterministic 54, 60 and 65, from `calibration_sc_3_deterministic_D19_Dec_18th_no_tt_obj_claude`.

Run folders: `calibration_outputs/vali_fit_of_<study>_trial<N>_vali_<model>_seeds1`, with the rider records in `riders_by_seed/` (75 files each; not in git). Each run has 34,490 simulated requests (6,898 a seed) against 6,899 real. Bootstrap: 1,000 draws over the dates. The 10-KPI results and the calibration are in [findings.md](findings.md) §12.

**Error per KPI** (trip-weighted, noise-corrected), in the KPI's unit and, in brackets, in tolerance units:

| KPI | Full 54 | Full 63 | Full 42 | Det 54 | Det 60 | Det 65 | Tolerance |
|---|---|---|---|---|---|---|---|
| Rejected % | 1.6 (0.79) | 1.4 (0.68) | 1.2 (0.61) | 1.0 (0.49) | 1.1 (0.56) | 1.1 (0.54) | 2 |
| Declined % | 6.1 (2.02) | 6.2 (2.07) | 5.8 (1.95) | 6.4 (2.12) | 6.5 (2.16) | 6.3 (2.09) | 3 |
| Cancelled % | 0.9 (0.45) | 1.0 (0.48) | 0.6 (0.29) | 1.8 (0.92) | 1.6 (0.78) | 1.5 (0.73) | 2 |
| Mean wait | 116 s (1.29) | 110 s (1.22) | 113 s (1.25) | 108 s (1.20) | 107 s (1.19) | 111 s (1.23) | 90 s |
| Mean ride | 33 s (0.55) | 31 s (0.52) | 34 s (0.57) | 35 s (0.57) | 32 s (0.54) | 36 s (0.59) | 60 s |
| Ride SD | 21 s (0.35) | 22 s (0.36) | 23 s (0.39) | 22 s (0.36) | 25 s (0.41) | 22 s (0.37) | 60 s |

**Composite** (mean of (error ÷ tolerance)²; full − det, so a negative value means the full model is closer):

| | Full 54 / 63 / 42 | Det 54 / 60 / 65 | Mean of full − mean of det | Pairs 54–54, 63–60, 42–65 |
|---|---|---|---|---|
| **All 6 KPIs** | 1.170 / 1.145 / 1.047 | 1.243 / 1.241 / 1.202 | **−0.108 ± 0.093 (1.2 SE)** | −0.07 ± 0.12, −0.10 ± 0.10, −0.16 ± 0.14 |
| Without cancelled % | 1.363 / 1.328 / 1.240 | 1.324 / 1.366 / 1.337 | −0.032 ± 0.140 (0.2 SE) | +0.04 ± 0.18, −0.04 ± 0.13, −0.10 ± 0.19 |

**Verdict (decision rule of §4): no difference.** The full model's mean is lower, but by 1.2 SE, not 2. No rank pair differs by more than 1.1 SE. Without the cancellation KPI the two models are level (0.2 SE).

**The full model's lead comes from cancellations alone.** It is closer on cancelled % in all three pairs: an error of 0.6–1.0 points against 1.5–1.8. Most of this lead comes from one bin, the largest (west → west at peak, 1→2). There the coin cancels 3.2–3.9 points too few riders, and the hazard model 1.4–1.8 (SE 0.6–0.8). On the other KPIs the two models are level, apart from small edges: the deterministic model is closer on rejected % (1.0–1.1 against 1.2–1.6 points), and the full model on declined % (5.8–6.2 against 6.3–6.5).

**Where both models miss** (sim − real, the range over the six runs; bin labels as in the output: origin 1 = west, 0 = middle, 2 = east; destination 2 = west, 0 = middle, 1 = east). These misses are the same in the two models, to within the noise, and the same as in the debug pair (§6.1):

- **Waits: too short from the east, too long from the west.**
  - East → middle (2→0): −447 to −507 s at peak, −227 to −276 s off-peak.
  - East → east (2→1): −259 to −318 s at peak, −372 to −403 s off-peak.
  - East → west (2→2): −282 to −341 s at peak, −199 to −241 s off-peak.
  - West → east off-peak (1→1): −114 to −155 s.
  - West → west, the largest flow: +60 to +96 s at peak and +61 to +85 s off-peak.
- **Declines: too few from or towards the east, too many on west → west.**
  - East → east (2→1): −14 to −16 points at peak, −20 to −21 off-peak.
  - Middle → east (0→1): −11 to −16 at peak, −11 to −15 off-peak.
  - West → east off-peak (1→1): −10 to −13.
  - West → west: +4 to +7 in both periods (full 4.3–5.3 at peak, det 6.0–6.9).

  Declined % stays the largest error of every run (about 2 tolerance units). The decline model has only a base and a slope on the offered wait, so it cannot produce the much higher real decline rates towards the east (30–40 %, against about 18–21 % on west → west).
- **Rides from the east: too short, with too little spread.**
  - East → east (2→1): −120 to −133 s at peak, −174 to −183 s off-peak; ride SD −77 to −85 s off-peak.
  - East → middle (2→0): −99 to −147 s.
  - Middle → east at peak (0→1): −100 to −121 s.
- **Rejections: too few in the small bins.**
  - Middle → east at peak (0→1): −4 to −5 points.
  - East → east, east → middle and west → east off-peak: −3 to −8 points.
  - West → west at peak: +0.7 to +2.5.

**Compared with the debug pair** (old trials full 65 and det 40: 1.320 and 1.357), both models are closer to real. The full model gained mostly on cancellations (an error of 2.2 → 0.6–1.0 points; the hazard model replaced the diffusion model). The deterministic model gained mostly on the waits (129 → 107–111 s).

Usage for this run: `python docs/analysis/det_vs_full/bin_test.py full:full54=<run> full:full63=<run> full:full42=<run> det:det54=<run> det:det60=<run> det:det65=<run> --out <folder>`. The per-bin table is [tables/bin_test_3x3_D19.csv](tables/bin_test_3x3_D19.csv) (regenerated 2026-12-29, the same results as above): one row per bin and KPI, with the real denominator (`real_n`), the real value and, for each run, sim − real (`<run>_gap`) and its SE (`<run>_se`); the waits and rides in seconds, the others in points.

## Appendix: the merged 6×6 alternative (kept for later)

Proposed on 2026-12-18 and set aside by the user in favour of the 3×3 bins; kept so it can be revisited. `bin_test.py --bins 6x6merge` runs it.

**Rule** (decided on the 48 calibration dates only; applied unchanged to the validation dates): start from the 6×6 origin and destination zones (`6_by_6_ODT_bin_lookups.json`; two separate clusterings, origin 0 in the west, destination 0 in the east) and the model's periods. A cell (origin, destination, period) keeps its own bin if it has at least 500 completed real trips on the calibration dates (about 10 a day). The origin's other cells of that period are pooled into "origin → rest" if together they reach 500, otherwise into "other" for that period.

**Result with the model's periods** (from the raw 6×6 file): 15 bins, 6 peak and 9 off-peak, 167–556 validation trips per bin (median 268):

- Off-peak (9): 3→1, 3→5, 0→1, 0→5, 2→1, 3→rest, 2→rest, 0→rest, other.
- Peak (6): 3→1, 3→5, 0→rest, 2→rest, 3→rest, other.

Real-side SE over dates: median 48 s for the mean wait and 16 s for the ride SD (3×3: 62 and 23 s).

**For:** every bin has enough trips for its gap to be mostly signal; detail goes where the trips are (the main corridors keep their own bins); merging within the origin row keeps the origin, which drives the wait.

**Against (why not chosen):** the bins are shaped by which cells happen to cross 500 (built from the 3×3 file's rows instead of the raw file, the same rule gives 16 bins with a partly different set); "rest" and "other" mix destinations, so their ride SD partly reflects the mix; origin zones 1, 4 and 5 have no bins of their own; the 3×3 zones already existed and each 3×3 bin is a clean pair.

With the time split of the demand files (peak 9:00–12:59 and 16:00–19:59) the same rule gave 16 bins (10 peak, 6 off-peak); that split does not match the model's periods and is not used.
