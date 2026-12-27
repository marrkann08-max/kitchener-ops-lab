# Contact centre demand forecast and staffing

Generated 2026-12-27 by `kops forecast`. Backtest period 2024-01-01 to 2025-04-28 (484 days), model refit every Monday on all earlier data.

## Phone calls

The City also publishes daily statistics for its main phone queue (2019-02-21 to 2023-07-30, 25 days missing). Calls presented are the demand that staffing has to meet, so they are the better target. Same model and backtest as for requests below, tested from 2022-07-01 with every Monday a new origin; missing days are left out of training and scoring.

### Calls next day (1-day horizon)

| | WAPE | WAPE without low days* | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 19.9% | 19.8% | 53.5 | +0.2% | 10.5% |
| Mean of last 4 same weekdays | 18.1% | 17.7% | 48.6 | +0.6% | 10.8% |
| Gradient boosting | 12.1% | 11.7% | 32.4 | +1.1% | 5.5% |

### Calls week ahead (7-day horizon)

| | WAPE | WAPE without low days* | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 19.9% | 19.8% | 53.5 | +0.2% | 10.5% |
| Mean of last 4 same weekdays | 18.1% | 17.7% | 48.6 | +0.6% | 10.8% |
| Gradient boosting | 14.1% | 13.8% | 38.0 | +2.2% | 8.7% |

Next-day gradient boosting cuts 33% off daily error against the best baseline. The calibrated 80% interval contains 80.9% of days (mean width 103 calls).

\*Leaves out ordinary weekdays below 40% of the previous four same weekdays. The flag uses the day's own count, so this column is a diagnostic, not a forecast score.

## What the queue statistics show

Handle time and speed of answer are call-weighted means; service level is the share of handled calls answered within 30 seconds, the City's own threshold.

| year | days | calls | handle (s) | speed of answer (s) | service level | abandoned | phone requests logged per call |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2019 | 313 | 80,662 | 118 | 24 | 85.4% | 7.7% | 0.68 |
| 2020 | 362 | 86,798 | 127 | 27 | 84.7% | 7.4% | 0.63 |
| 2021 | 361 | 94,532 | 135 | 35 | 83.8% | 5.9% | 0.47 |
| 2022 | 361 | 96,952 | 127 | 62 | 75.9% | 8.9% | 0.43 |
| 2023 | 204 | 57,727 | 132 | 61 | 75.0% | 8.9% | 0.31 |

- Service level fell from 85% in 2019 to 75% in 2023 while average speed of answer went from 24 to 61 seconds.
- Phone requests logged per call presented went from 0.68 in 2019 to 0.31 in 2023. Calls rose over the same years, so most of the drop in logged requests is a change in what gets recorded, not in demand. Request counts are a weak proxy for workload.

### Agents on the phones

The data has no staffing figures, but Erlang C links calls, handle time and wait. For each weekday, "implied agents" is the whole number of agents whose predicted average wait is closest to the observed one, and "needed" is the fewest that would answer 80% of calls within 30 seconds. Both assume calls spread evenly over 9 open hours, so they are daily averages; peak hours need more. The last column is the mean of the City's published daily percentage, which counts calls slightly differently from the call-weighted figure above.

| | weekdays | calls/day | implied agents | needed for 80/30 | gap | days short | published service level |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2019 | 223 | 323.5 | 2.6 | 2.9 | 0.3 | 32.3% | 87.4% |
| 2020 | 259 | 298.9 | 2.6 | 2.9 | 0.3 | 29.7% | 86.5% |
| 2021 | 260 | 324.8 | 2.8 | 3.1 | 0.3 | 33.5% | 85.1% |
| 2022 | 256 | 334.4 | 2.5 | 3.1 | 0.7 | 62.9% | 76.1% |
| 2023 | 146 | 344.6 | 2.6 | 3.2 | 0.7 | 65.8% | 76.5% |

Over 1,144 weekdays the gap between needed and implied agents correlates -0.62 with service level (offered load alone: -0.50). Since implied agents come from the observed wait, this is a consistency check rather than an independent result. What it adds is the split: the gap widened most in 2022, when agents needed went from 3.15 to 3.11 and agents implied by the wait from 2.81 to 2.45. The workload barely changed, so the change is on the agent side: the waits are consistent with fewer agent-hours on the phones.

### How much the staffing reading depends on the assumptions

Each number above rests on an assumption the daily data cannot check. The same calculation was rerun with calls spread over shorter and longer days, with calls peaked through the day the way weekday phone requests are (the queue data has no hours), and with load counted from handled calls only:

| assumption | gap before 2022 | gap 2022 on | change in needed, 2022 | change in implied, 2022 |
|---|---:|---:|---:|---:|
| even over 9 h (base) | 0.31 | 0.68 | -0.04 | -0.36 |
| even over 8 h | 0.31 | 0.66 | -0.10 | -0.39 |
| even over 10 h | 0.36 | 0.69 | -0.06 | -0.38 |
| even over 12 h | 0.34 | 0.65 | -0.08 | -0.33 |
| peaked like phone requests | 0.27 | 0.61 | -0.08 | -0.36 |
| handled calls only | 0.34 | 0.65 | -0.12 | -0.40 |

Under 6 of 6 assumptions, the 2022 change is mostly on the agent side. The size of the gap moves with the assumptions (0.61 to 0.69 agents from 2022 on), so it is a rough estimate; the direction is what holds up. What the data cannot separate:

- **Fewer staff, or the same staff doing other work.** Implied agents measure agent-hours on the phones. Email's share of logged requests went from 6.1% in 2021 to 7.2% in 2022 and 14.9% by 2025. Time spent on email, training or leave looks the same in this data as fewer people.
- **Callers who hang up.** Erlang C assumes nobody abandons. With abandonment, the same wait needs fewer agents, so implied agents are if anything too high, more so in years with more abandonment (5.9% to 8.9% of calls here).
- **The hourly pattern.** The profile above is borrowed from logged requests. Real call arrivals by 15-minute interval, and the staffing roster for the same days, would settle all three.

### A call-by-call simulation of the queue

Erlang C is a formula with three assumptions the published data contradicts: nobody hangs up, calls arrive evenly, and handle times are exponential. A simulation of every call drops all three (`kops simulate`). Calls arrive through the day the way phone requests do; handle times keep each day's published mean but can vary more; a share of callers is very impatient and the rest have a patience solved each day to match the published abandonment rate; and staffing is counted in agent-hours, with extra agents in the busiest hours. The agent-hours whose simulated speed of answer matches the published one are the day's implied staffing.

This is an inverse estimate: it reads the staffing that each day's published wait and abandonment imply. It does not forecast a day it has not seen, and it has not been checked against real rosters, which are not published.

Two settings were chosen on 2019–2020 days only, by how well the simulation reproduced what it was not fitted to: service level and the share of hang-ups within 30 seconds. The best has 15% of callers very impatient and handle times with a coefficient of variation of 2.5; the textbook queue (nobody very impatient, exponential handle times) misses service level by 7.1 points a day against 3.8. On 662 later weekdays, which played no part in choosing them, it misses the published service level by 1.3 points a year on average. Service level is not fitted, but it moves with the wait, which is, so this check tests the shape of the wait more than the staffing:

| year | implied agents | needed for 80/30 | gap as fitted | gap corrected for bias (90% interval) | gap by Erlang C | published service level | simulated |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2019 | 2.34 | 2.00 | -0.34 | -0.22 (-0.30 to -0.13) | +0.31 | 87% | 86% |
| 2020 | 2.34 | 2.00 | -0.34 | -0.22 (-0.31 to -0.12) | +0.28 | 86% | 86% |
| 2021 | 2.68 | 2.34 | -0.34 | -0.21 (-0.31 to -0.12) | +0.34 | 85% | 86% |
| 2022 | 2.25 | 2.32 | +0.07 | +0.19 (+0.10 to +0.29) | +0.66 | 76% | 78% |
| 2023 | 2.34 | 2.41 | +0.07 | +0.19 (+0.09 to +0.30) | +0.69 | 77% | 78% |

**Bias.** A real day happens once, and one day's wait is skewed: usually a little below its long-run average, sometimes far above it. Matching it to a simulated average therefore tends to find too many agents. To measure this, the fit was run on synthetic days with the calls, handle time, staffing and patience it found for 40 real days a year, each simulated once and fitted with other random callers. It overstates agents by 0.07 on average and so reads the gap 0.12 agents too low (standard error 0.03). The years' own estimates do not differ by more than their noise, so the corrected column subtracts that one pooled bias. Its interval resamples whole weeks of the real days and adds the bias's own uncertainty.

**Random noise.** Each day is fitted with three runs. Refitting every fifth day with other random callers, and again with 12 runs a day, moves no year's mean gap by more than 0.10 agents.

**Can staffing and patience be told apart?** On 135 synthetic days with known staffing (2.2 to 3.1 agents) and patience (2.5 to 20 minutes), one day's fit lands within 0.56 agents of the truth nine times in ten. Patience is harder to pin down: the middle half of its estimates run from 60% to 139% of the truth, so the table reports staffing, not patience. Single days are noisy; yearly means of about 250 days are what it reports.

The 2022 drop in agent time holds: -0.43 agents in the simulation (90% interval -0.53 to -0.33, resampling whole weeks), against -0.36 by Erlang C. The size of the shortfall does not. With callers who hang up and uneven calls, fewer agents meet the target than Erlang C says (it asks for 39% more), so the simulation, after the bias correction, finds a margin of 0.22 agents before 2022 and a shortfall of 0.19 from 2022 on, against 0.68 by Erlang C. That fits the published service level slipping just below 80%; the Erlang C figures above overstate the shortfall, and the gap the staffing plan below works from is Erlang C's.

## Logged service requests

Service requests logged by the City of Kitchener contact centre per day. These are requests staff recorded, not calls offered, so they measure the workload that reached the system.

- `CREATE_DATE` is published with a UTC label but holds Kitchener wall-clock time: raw values peak 9am to 4pm and the peak does not move when daylight saving time changes. The label is dropped, not converted.
- Weekdays averaged 273 requests in 2019 and 78 in 2024, the first test year. Part of that drop is recording, not demand (see requests logged per call above).
- 20 of the 484 test days are ordinary weekdays where logging fell below 40% of the previous four same weekdays (median 22 requests). They look like closures or reduced service. Results are also shown without them (*), but the flag uses each day's own count, so that column is a diagnostic: a real forecast would only know about a closure if it was announced.

## Accuracy

WAPE is the total absolute error as a share of total requests. Bias below zero means the forecast is too low.

### Next day (1-day horizon)

| | WAPE | WAPE without low days* | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 45.2% | 42.9% | 31.4 | -0.6% | 21.3% |
| Mean of last 4 same weekdays | 42.1% | 39.0% | 29.2 | -0.7% | 23.5% |
| Gradient boosting | 34.9% | 32.5% | 24.2 | -0.2% | 17.1% |

### Next day + weather (1-day horizon, observed weather)

| | WAPE | WAPE without low days* | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 45.2% | 42.9% | 31.4 | -0.6% | 21.3% |
| Mean of last 4 same weekdays | 42.1% | 39.0% | 29.2 | -0.7% | 23.5% |
| Gradient boosting | 34.9% | 32.6% | 24.3 | +0.9% | 16.8% |

### Week ahead (7-day horizon)

| | WAPE | WAPE without low days* | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 45.2% | 42.9% | 31.4 | -0.6% | 21.3% |
| Mean of last 4 same weekdays | 42.1% | 39.0% | 29.2 | -0.7% | 23.5% |
| Gradient boosting | 37.8% | 34.7% | 26.2 | +0.4% | 20.5% |

Next-day gradient boosting cuts 17% off daily error against the best baseline. Adding observed weather, an upper bound on what a weather forecast could add, adds 0.1% to it.

### Prediction interval (next day)

An 80% interval should contain 80% of days. The raw 10% and 90% quantile models contain 70.0% (mean width 69 requests; pinball loss 4.9 and 6.9). After conformal calibration on the previous 26 weeks of out-of-sample errors, the interval contains 81.2% with a mean width of 85 requests.

### By day of week (next day)

| | mean requests | MAE | WAPE |
|---|---:|---:|---:|
| Monday | 80 | 26.5 | 33.2% |
| Tuesday | 102 | 30.8 | 30.3% |
| Wednesday | 92 | 21.2 | 23.0% |
| Thursday | 72 | 23.8 | 33.1% |
| Friday | 59 | 25.4 | 42.8% |
| Saturday | 32 | 19.2 | 59.7% |
| Sunday | 49 | 22.8 | 46.8% |

### Largest misses (next day)

| date | day | actual | forecast | 80% interval | low day |
|---|---|---:|---:|---:|---|
| 2025-02-16 | Sun | 188 | 50 | 25–92 |  |
| 2025-02-22 | Sat | 155 | 54 | 14–137 |  |
| 2025-02-14 | Fri | 187 | 93 | 38–149 |  |
| 2024-01-14 | Sun | 131 | 44 | 25–67 |  |
| 2025-01-13 | Mon | 154 | 67 | 31–132 |  |
| 2024-07-02 | Tue | 192 | 107 | 65–157 |  |
| 2025-02-25 | Tue | 88 | 171 | 103–239 |  |
| 2025-03-04 | Tue | 190 | 109 | 64–161 |  |

## From forecast to staff

The last backtest week of calls turned into a staffing plan. Each day's forecast is spread over the hours using the weekday's hourly pattern from the 12 weeks before, Erlang C gives the agents needed on the phones each hour, shrinkage turns that into staff to schedule, and an integer program picks the shifts that cover every hour with the fewest paid hours, mixing 8-hour and 4-hour shifts.

Inputs from the City's phone queue: 138 seconds handle time (call-weighted mean of the 12 weeks before), 80% of calls answered within 30 seconds. Calls are spread over the hours using the timing of phone requests, since the queue data is daily only. Still assumed: open 8:00 to 17:00 and 30% shrinkage.

| day | forecast calls | peak contacts/hour | peak agents on phones | staff | staff-hours needed | paid hours | shift starts |
|---|---:|---:|---:|---:|---:|---:|---|
| 2023-07-24 Mon | 414 | 55.9 | 4 | 6 | 43 | 48 | 3×08:00 (8h), 3×09:00 (8h) |
| 2023-07-25 Tue | 354 | 40.9 | 3 | 10 | 45 | 60 | 5×08:00 (8h), 5×13:00 (4h) |
| 2023-07-26 Wed | 342 | 47.4 | 4 | 8 | 44 | 52 | 4×08:00 (8h), 1×09:00 (8h), 1×08:00 (4h), 2×13:00 (4h) |
| 2023-07-27 Thu | 344 | 39.4 | 3 | 8 | 43 | 52 | 5×08:00 (8h), 3×13:00 (4h) |
| 2023-07-28 Fri | 335 | 50.4 | 4 | 9 | 42 | 56 | 5×08:00 (8h), 1×08:00 (4h), 3×13:00 (4h) |
| 2023-07-29 Sat | 151 | 23.0 | 3 | 5 | 28 | 32 | 1×08:00 (8h), 2×09:00 (8h), 2×08:00 (4h) |
| 2023-07-30 Sun | 101 | 11.3 | 2 | 6 | 27 | 36 | 3×08:00 (8h), 3×13:00 (4h) |

A 9-hour day cannot be covered by 8-hour shifts without overlap, so full shifts alone pay for 416 hours this week. Allowing 4-hour shifts cuts that by 19%, leaving 19% of paid hours above the hourly requirement.

## Limitations

- The public extract ends on 2025-04-28, so the model cannot be checked against later demand.
- Snowstorms and one-off surges drive the biggest misses (see the table above). Daily weather totals do not capture them well; storm warnings or hourly snowfall might.
- The next-day forecast is close to unbiased (-0.2%) over the test period, but demand moved a lot between years, so the level needs watching after any service change.
- The staffing plan uses the City's own call volumes and handle time, but shrinkage and opening hours are assumed, and the queue data has no hourly breakdown.
- Agent figures are inferred, not observed: the City publishes no staffing data, and Erlang C assumes patient callers and steady arrivals, while real callers abandon and arrivals peak.

## How the settings were chosen

The model settings (shallow regularised trees, and the recent-level lags `last_known`, `mean_7d` and `ratio_7_28`) were tuned while looking at the test period, which can flatter test scores. To check, each combination was backtested the same way on a validation year that ends before testing starts (requests: 2023-01-02 to 2023-12-31; calls: 2021-07-05 to 2022-06-30), and the lowest validation error picks the settings:

| series | horizon | picked on validation | its test WAPE | used config's test WAPE |
|---|---:|---|---:|---:|
| requests | 1-day | both (used) | 34.9% | 34.9% |
| requests | 7-day | + recent lags | 39.2% | 37.8% |
| calls | 1-day | + recent lags | 11.9% | 12.1% |
| calls | 7-day | + recent lags | 13.5% | 14.1% |

Validation picks the settings the report uses in 1 of 4 runs. Where it picks something else, its test error is -0.6 to +1.4 points from the reported one (negative means the validation pick does better), so tuning on the test period moved the headline scores by at most 1.4 points either way.
