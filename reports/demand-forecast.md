# Contact centre demand forecast

Generated 2026-12-26 by `kops forecast`. Backtest period 2024-01-01 to 2025-04-28 (484 days), model refit every Monday on all earlier data.

## What is being forecast

Service requests logged by the City of Kitchener contact centre per day. These are requests staff recorded, not calls offered, so they measure the workload that reached the system.

- `CREATE_DATE` is published with a UTC label but holds Kitchener wall-clock time: raw values peak 9am to 4pm and the peak does not move when daylight saving time changes. The label is dropped, not converted.
- Weekdays averaged 273 requests in 2019 and 78 in 2024, the first test year.
- 20 of the 484 test days are ordinary weekdays where logging fell below 40% of the previous four same weekdays (median 22 requests). They look like closures or reduced service, which a real schedule would know about in advance, so results are also shown without them.

## Accuracy

WAPE is the total absolute error as a share of total requests. Bias below zero means the forecast is too low.

### Next day (1-day horizon)

| | WAPE | WAPE normal days | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 45.2% | 42.9% | 31.4 | -0.6% | 21.4% |
| Mean of last 4 same weekdays | 42.1% | 39.0% | 29.2 | -0.7% | 23.6% |
| Gradient boosting | 34.9% | 32.5% | 24.2 | -0.2% | 17.3% |

### Next day + weather (1-day horizon, observed weather)

| | WAPE | WAPE normal days | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 45.2% | 42.9% | 31.4 | -0.6% | 21.4% |
| Mean of last 4 same weekdays | 42.1% | 39.0% | 29.2 | -0.7% | 23.6% |
| Gradient boosting | 34.9% | 32.6% | 24.3 | +0.9% | 17.0% |

### Week ahead (7-day horizon)

| | WAPE | WAPE normal days | MAE | bias | weekly WAPE |
|---|---:|---:|---:|---:|---:|
| Same weekday last week | 45.2% | 42.9% | 31.4 | -0.6% | 21.4% |
| Mean of last 4 same weekdays | 42.1% | 39.0% | 29.2 | -0.7% | 23.6% |
| Gradient boosting | 35.6% | 32.8% | 24.7 | -0.3% | 18.4% |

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

The last backtest week turned into a staffing plan. Each day's forecast is spread over the hours using the weekday's hourly pattern from the 12 weeks before, Erlang C gives the agents needed on the phones each hour, shrinkage turns that into staff to schedule, and an integer program picks the fewest 8-hour shifts that cover every hour.

Assumptions, since the open data has no call or staffing figures: open 8:00 to 17:00, 6 minutes handle time, 80% of contacts answered within 60 seconds, 30% shrinkage, 1 contact per logged request.

| day | forecast requests | peak contacts/hour | peak agents on phones | staff | shift starts |
|---|---:|---:|---:|---:|---|
| 2025-04-22 Tue | 70 | 6.7 | 2 | 6 | 3×08:00, 3×09:00 |
| 2025-04-23 Wed | 71 | 8.0 | 2 | 6 | 3×08:00, 3×09:00 |
| 2025-04-24 Thu | 60 | 6.6 | 2 | 6 | 3×08:00, 3×09:00 |
| 2025-04-25 Fri | 46 | 5.6 | 2 | 6 | 3×08:00, 3×09:00 |
| 2025-04-26 Sat | 32 | 3.8 | 2 | 5 | 3×08:00, 2×09:00 |
| 2025-04-27 Sun | 42 | 4.1 | 2 | 5 | 2×08:00, 3×09:00 |
| 2025-04-28 Mon | 79 | 10.8 | 3 | 6 | 3×08:00, 3×09:00 |

## Limitations

- The public extract ends on 2025-04-28, so the model cannot be checked against later demand.
- Snowstorms and one-off surges drive the biggest misses (see the table above). Daily weather totals do not capture them well; storm warnings or hourly snowfall might.
- The next-day forecast is close to unbiased (-0.2%) over the test period, but demand moved a lot between years, so the level needs watching after any service change.
- Staffing numbers depend entirely on the assumptions above and are a method demonstration, not a roster.
