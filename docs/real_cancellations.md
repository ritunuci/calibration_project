# When and why real riders cancel

December 2026. Cancellation pattern in the 2024 request data: 282 days, January to November. Written as background for the cancellation model of the recalibration ([recalibration_plan.md](analysis/det_vs_full/recalibration_plan.md)).

## Summary

- **About 1 in 12 riders who accept an offer cancels it** (8.0 %; 6,213 of 77,694).
- **Many cancel almost at once.** About a third of cancellations are recorded within a minute of the request, and 59 % within 5 minutes.
- **After that, riders cancel at a low, fairly steady rate** of about 0.3 % per minute while they wait.
- **Longer waits mean more cancellations, but the effect is gentle:** from 4.7 % when waits are 5–10 minutes to 11.3 % at 25–30 minutes. Almost all of the increase is in later cancellations. The share cancelling in the first minute hardly depends on the wait.
- **There is a separate closing-time effect.** In the last half hour before the service closes, 32 % of riders' trips are cancelled. This is 7.5 % of all cancellations.
- **Riders differ.** Those who cancelled often before keep cancelling often, and occasional users cancel more than regular ones.

What happened to all 110,668 requests with a recorded outcome:

| Outcome | Requests | Share |
|---|---|---|
| Completed | 70,781 | 64.0 % |
| Offer declined by the rider | 27,025 | 24.4 % |
| **Cancelled after accepting** | **6,213** | **5.6 %** |
| Refused, no seat available | 5,949 | 5.4 % |
| No-show | 700 | 0.6 % |

## How to read the figures

- **Cancelled share** is cancellations divided by riders who accepted an offer (completed, cancelled or no-show). The calibration KPI divides by all offers, including declined ones, so it is lower (about 7.1 % on the study dates).
- **The last half hour before closing is left out of every figure except 4 and 5**, because those cancellations follow a different pattern. Without it, the cancelled share is 7.5 %.
- **Times are recorded in whole minutes**, for both the request and the cancellation. "1 minute" can therefore mean anything from just over 0 to just under 2 minutes.
- **The wait a cancelling rider faced is not recorded.** Figure 3 uses the typical wait at that time: the median wait of riders who were picked up and had requested within 15 minutes before or after, on the same day.
- Thin vertical or horizontal lines are 95 % intervals.

## 1. When do riders cancel?

![Time to cancel](figures/real_cancellations/fig1_time_to_cancel.png)

The median is 4 minutes and the mean is 7. One in four cancellations comes after more than 10 minutes, and 3 % after more than 30.

![Cancellation rate while waiting](figures/real_cancellations/fig2_rate_while_waiting.png)

This figure counts only riders who are still waiting at each minute, so it shows how likely a waiting rider is to cancel next. The rate is highest in the first minute or so, falls over the next few minutes, and then stays between about 0.25 % and 0.4 %. Riders do not become more likely to cancel the longer they have already waited.

## 2. How much does the wait matter?

![Cancelled share by wait](figures/real_cancellations/fig3_share_by_wait.png)

- The odds of cancelling rise by 27 % for every 5 extra minutes of typical wait (95 % interval 24–30 %). The result is the same when only differences within a day are used (28 %).
- For later cancellations alone the rise is 35 % per 5 minutes. For those in about the first minute it is 10 %.
- Part of the rise in later cancellations is simply that a longer wait leaves more time to cancel.
- There is no wait at which riders suddenly start to cancel. Even at short waits, almost 5 % do.

| Typical wait, min | Accepted riders | Cancelled | In about the first minute | Later | Median minutes to cancel |
|---|---|---|---|---|---|
| 5–10 | 19,040 | 4.7 % | 1.9 % | 2.8 % | 3 |
| 10–15 | 24,388 | 6.7 % | 2.5 % | 4.2 % | 3 |
| 15–20 | 16,637 | 9.1 % | 3.1 % | 6.0 % | 4 |
| 20–25 | 10,181 | 10.6 % | 3.1 % | 7.5 % | 6 |
| 25–30 | 4,585 | 11.3 % | 2.7 % | 8.6 % | 7 |
| 30 or more | 628 | 11.9 % | 2.4 % | 9.6 % | 13 |

Riders with a typical wait under 5 minutes are few and are not shown.

## 3. Time of day and closing time

![Cancelled share and wait by time of day](figures/real_cancellations/fig4_time_of_day.png)

During the day the cancelled share broadly follows the wait: about 5–6 % in the late morning and 9–10 % in the afternoon peak. After 18:00 it keeps rising although waits fall.

![Cancelled share before closing](figures/real_cancellations/fig5_before_closing.png)

The same jump appears on Saturdays, two hours earlier, so it is linked to closing time and not to the hour. The closing times here are inferred from when requests stop (19:00 on weekdays, 17:00 on Saturdays). The data does not say who cancelled. Possible reasons are riders who see they would be picked up too late, or the operator cancelling trips it can no longer serve.

## 4. Months, weekdays and single days

![Cancelled share by month and weekday](figures/real_cancellations/fig6_month_weekday.png)

Cancellations were more common from January to May (8–9 %) than from June to September (about 6–7 %). Waits do not explain this: they were shortest in January. The reason is not known.

![Day-to-day variation](figures/real_cancellations/fig7_day_to_day.png)

The middle 80 % of days lie between 4.5 % and 10.6 %. Much of that spread is chance, because a day has only about 270 accepted riders: the standard deviation is 2.4 points, and chance alone would give 1.7. Days with longer waits have more cancellations, but the link is moderate (correlation 0.46).

## 5. Who cancels?

![Cancellations by rider](figures/real_cancellations/fig8_riders.png)

- **Past behaviour predicts later behaviour.** Riders with no cancellation in their first 10 accepted requests cancel 5.0 % of the later ones. Those with 3 or more cancel 12.9 %.
- **Cancellations are not caused by a small group.** 44 % of riders cancelled at least once. The most frequent 10 % of cancellers account for 61 % of cancellations, but the most frequent 10 % of users also account for 60 % of accepted requests.
- The high share for riders with a single request (16.9 %) may partly be the other way round: people who cancelled may not have come back.

![Cancellations by trip and party](figures/real_cancellations/fig9_trip_and_party.png)

- **Short trips are cancelled most:** 10.0 % under 1 mile against 6.5 % at 3 miles or more (straight-line distance), although their waits are slightly shorter. Walking or another option is probably easier on a short trip.
- **Wheelchair riders cancel less** (5.6 % against 7.6 %), although their median wait is almost twice as long (24 against 13 minutes). They probably have fewer alternatives.

## 6. A gap in the data: quick repeat requests are missing

After a request that was cancelled, declined, refused or a no-show, the same rider's next request is never less than 29 minutes later. After completed trips, shorter gaps do occur (1,255 times). The records were therefore almost certainly cleaned before we received them, with quick repeat requests removed or merged.

- We cannot tell how many riders cancel and book again straight away.
- Some real cancellations are probably missing, so the true share could be higher than 8.0 %.

It would be worth asking the data provider how repeat requests were handled.

## 7. What this means for the cancellation model

- **The pattern supports the two parts of the hazard model:** a small share of riders who cancel almost at once, whatever the wait, and a low rate for everyone else that rises gently with the wait.
- **It contradicts the diffusion model's cut-off.** Real riders cancel at every wait length, and there is at most a small bump around 30 minutes (figure 1), where trial 65 makes nearly all its cancellations.
- **The closing-time effect hardly changes the fitted hazard model.** Refitted without the last half hour (48 calibration dates), the rate is 0.372 % per minute instead of 0.383 %, and the early share stays at 3.3 %.
- **The closing-time effect does add to the calibration target.** It makes up about 0.3 points of the real cancellation KPI of 7.1 %. The simulation runs until 21:00 and has no closing-time effect, so a model that reproduces normal behaviour exactly would come out about 0.3 points low.
- **Not in the model:** lasting differences between riders, the higher share on short trips, and the difference between months. These would matter for predicting single riders, less for daily totals.

## Reproduce

From the repo root; needs the raw request file, which is not in the repo:

```
python docs/analysis/real_cancellations/real_cancellations.py
```

The script writes the figures to `docs/figures/real_cancellations/` and prints all the numbers behind them. The refit and the KPI check in section 7 were run separately and are not part of it.
