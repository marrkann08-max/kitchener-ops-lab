# Detailed results

The findings behind the [README](README.md), by area. Each links to its full report; every figure quoted here is computed from `reports/data` and checked by `tests/test_headlines.py`.

## Contact-centre calls and staffing ([report](reports/demand-forecast.md))

The City publishes daily statistics for its main phone queue (February 2019 to July 2023): calls presented, handle time, speed of answer and service level. Calls are the demand staffing has to meet, so they are the main forecast target.

| Next-day call forecast, Jul 2022 – Jul 2023 | Daily error (WAPE) | Weekly error |
| --- | ---: | ---: |
| Same weekday last week | 19.9% | 10.5% |
| Mean of last 4 same weekdays | 18.1% | 10.8% |
| **Gradient boosting** | **12.1%** | **5.5%** |

- **Service is slipping.** Calls answered within 30 seconds (the City's threshold) fell from 85% in 2019 to 75% in 2023, and average speed of answer went from 24 to 61 seconds, while calls barely rose: over the same 21 February to 31 December window (the 2019 data starts on 21 February), from about 80,700 in 2019 to 83,400 in 2022, 3% more.
- **Logged requests undercount the phones.** Phone requests logged per call presented fell from 0.68 in 2019 to 0.31 in 2023. Most of the apparent drop in requests is a change in recording, not in demand.
- **Agent time on the phones, inferred two ways.** The City publishes no staffing data, but calls, handle time and wait give an estimate. Erlang C says the agents needed for 80% in 30 seconds exceeded the agents implied by the wait by about 0.3 in 2019–2021 and 0.7 in 2022–2023. In 2022 the implied agents fell (2.8 to 2.5) while the agents needed barely moved, so the waits are consistent with fewer agent-hours on the phones; that direction holds under six assumptions about opening hours, hourly peaks and abandoned calls.
- **A call-by-call simulation corrects the size.** Erlang C assumes nobody hangs up, calls arrive evenly and handle times are exponential; the published data contradicts all three (about 7% hang up, two thirds of them within 30 seconds). A simulation that drops them, with two settings chosen on 2019–2020 only, reproduces service level on 662 later weekdays within about 4 points. It confirms the 2022 drop (−0.43 agents, 90% interval −0.53 to −0.33) but puts the shortfall since then at about 0.19 agents, under two agent-hours a day, against 0.68 by Erlang C, after a margin of about 0.22 in 2019–2021. Those figures correct a bias found by fitting synthetic days with known staffing: one day's fit reads the gap about 0.12 agents too low. Erlang C asks for about 40% more agents than the simulation needs. This is an inverse estimate from published waits; no roster was available to check it against. The data cannot tell fewer staff from staff doing other work.
- **Forecast to roster.** The call forecast, the City's own handle time and the 80/30 target feed Erlang C per hour and an integer program that mixes 8-hour and 4-hour shifts to cover every hour with the fewest paid hours.

## Logged service requests

Daily requests forecast with gradient boosting (Poisson loss), refit every Monday and backtested on every day from January 2024 to April 2025.

| Next-day forecast | Daily error (WAPE) | Weekly error | Bias |
| --- | ---: | ---: | ---: |
| Same weekday last week | 45.2% | 21.3% | -0.6% |
| Mean of last 4 same weekdays | 42.1% | 23.5% | -0.7% |
| **Gradient boosting** | **34.9%** | **17.1%** | **-0.2%** |

- The 80% prediction interval is calibrated on the model's own recent errors (conformal prediction) and covers 81% of days. The raw quantile models covered 70%.
- **The published timestamps are local time labelled as UTC.** Treating them as UTC moves every request 4–5 hours earlier. The raw values peak 9am–4pm and don't shift with daylight saving time.
- About a dozen weekdays a year since 2022 drop below 40% of normal volume across the whole day: likely closures, flagged from past data only and scored separately.
- Observed weather does not improve daily accuracy. Storm surges are the biggest misses.
- **Settings checked on earlier years.** The model settings were tuned while looking at the test period, so `kops select` re-picks them on a validation year that ends before testing starts. It agrees for next-day requests; elsewhere its pick scores between 0.6 points better and 1.4 points worse than the reported one (week-ahead requests), so tuning moved the headline numbers by at most 1.4 points.

## Water main break risk ([report](reports/water-main-risk.md))

Each pipe's breaks over the next 3 years, predicted from breaks before a cutoff date only. The score is the share of those breaks found in the riskiest 10% of network length, the way a renewal budget is spent.

| Ranking | 2021–23 breaks | 2024–26 breaks |
| --- | ---: | ---: |
| Pipe age | 29% | 24% |
| Past breaks on the pipe | 49% | 46% |
| **Gradient boosting (public data only)** | **51%** | **52%** |
| City condition score (today's value) | 76%* | 53%* |

Across five test windows from 2012 to 2026, the model beats ranking by past breaks every time, by 2 to 8 points. Window by window that lead is uncertain: resampling whole 1 km squares of the network (breaks cluster in space, so single pipes are not independent), its 90% range clears zero in two of the five windows. The consistent sign across all five is the stronger evidence.

**A simpler model nearly matches it** ([benchmark](reports/model-benchmark.md)). On the same five windows, a Poisson GLM with pipe length as exposure catches 49.1% on average against 49.9% for gradient boosting, and logistic regression 49.4%; they trade places window to window. What helps is using the break history well, not the choice of learner, so a City team could use the GLM and read its coefficients. A readable GLM with one input per idea (one age term instead of age and install year, three break-history terms instead of six) loses almost nothing: the readable GLM catches 48.9%, and cast iron breaks about 9.5 times as often as PVC of the same age, size and history. Gradient boosting and the GLM both expect too many cast-iron breaks and too few on ductile iron and PVC, so break counts from them should be rescaled to recent totals.

**A forecast fixed in advance.** The backtests use years already published, and some choices were made after seeing them. So on 27 December 2026 both the break model and the readable GLM were frozen: every pipe's expected breaks for December 2026 to December 2029, with the file's SHA-256 committed and the per-pipe list kept private. `kops score-frozen` scores it on breaks the City publishes from now on ([frozen forecast](reports/frozen-forecast.md)).

**What did not help.** Hydrant static pressure, traffic counts, truck and bus routes, road class and service connections per km were each added to the model and tested on the same five windows. None raised capture: the history features already carry what these layers know. Each snapshot only sees service connections and hydrants installed before it, and traffic counts from earlier years; pressure, truck and bus routes and road class exist only as today's values.

**Pipes that are gone now.** The inventory lists only active mains, so breaks on replaced pipes drop out of older test windows. Counting those breaks as all missed or all caught bounds capture at 41–60% for 2012 but 50–53% for 2024. Rebuilding 230 removed mains from break records and adding them to training moved capture by −5 to +3 points, in both directions. Soil was checked too, but the provincial soil survey marks 82% of Kitchener's pipe length as "urban" with no soil class, and the surficial geology map is not openly licensed.

**Against published work.** Boloukasli Ahmadgourabi and Dziedzic ([Engineering Proceedings 69(1), 13, 2024](https://doi.org/10.3390/engproc2024069013)) trained gradient boosting on the same Kitchener data, trained to 2017 and tested on 2018–2023, and reported per-pipe AUC-PR of 0.40 and 0.34. On that split this model scores 0.29 at a 2.5% break rate (12× random), against 0.22 for past breaks and 0.17 for age. The paper reports neither its break rate nor any baselines, so the two figures can't be lined up directly. Its own random split scored 0.79 but about 0.5 on recent years, which is why every number here comes from a past-only split.

\*The City's score is today's value, so it has already seen the breaks inside both test windows. It is an optimistic comparison, not a fair one. The model gets close to it on the latest window using only the history available at each cutoff.

- Breaks on pipes that have since been replaced (17%) can't be targets, but they still count as breaks near each pipe.
- The current ranking is by road segment, because pipes are renewed a street at a time. The riskiest 10% of the network (94 km) is 71% cast iron and is expected to carry about half of the next three years' breaks.

## Water network and renewal planning ([report](reports/water-network.md))

The break model says which mains are likely to break. Asset management needs two more things: what a break shuts off, and what to renew first with a fixed budget.

- **The network as crews see it.** The City's 8,404 valves, each tied to its main, turn 16,487 pipe sections into 6,930 segments that can be shut off on their own. For each one, the graph gives the customers, hydrants and metres of main that lose water while it is closed, including pipes cut off beyond it. A median break shuts off 7 customers; mains carrying a whole area of zone KIT 5 shut off up to 4,500.
- **Valves worth exercising first.** If the worst single valve sticks, an outage grows by about 4,200 customers, and 31 valves would each add 100 or more.
- **Weak points stay off the public record.** Which valves, segments and pipes those are, and each one's exact consequence of failure, is a map of the network's single points of failure. `kops network` writes it to `data/restricted/` (not committed) for the City; the published tables, report and renewal map give sizes, zones and customer bands only, and a test fails if a public table ever ties an exact consequence to a place or an asset id.
- **Against the City's criticality score.** The City's 0–10 score follows pipe size (AUC 0.92 for the top classes) rather than customers shut off: it measures a main's hydraulic role. This graph measures the other half, customers out of water during a repair, which the AMP tracks as connection-days lost to breaks.
- **Renewal order matters more than renewal money.** A 20-year simulation (break rates growing with age at rates fitted within install cohorts, renewal at the AMP's $1,515 a metre, winter swings fitted to 21 years of totals) compares priority rules. At $8.3M a year, ranking by the break model has 22% fewer breaks than oldest-first (1,045 against 1,341); at $4M a year it beats oldest-first at $10M. Ranking by risk per dollar has 10% fewer customer outages for 7% more breaks. Under every change to the growth, cost, calibration and renewed-pipe assumptions tested, the lead stays at 20% to 25% fewer breaks; if half the true risk followed age instead of the model, the model's plan still has 3% fewer breaks, and if all of it did, oldest-first would win, so the result rests on the ranking the backtests and the frozen forecast test.
- **The chance of missing the AMP's target** of 9.0 breaks per 100 km in a given year is 37% with no renewal, 20% with oldest-first at $8.3M, and 5% ranking by the break model.
- **Within the model, a simple rule is close to the best plan.** The linear relaxation of the full multi-year programme bounds what any plan could avoid under the simulation's assumptions (one cost per metre, a fixed yearly budget, no crew limits or road coordination); ranking by benefit per dollar reaches 99.9% of it. That says the rule is near the bound of this model, not that the plan is optimal for the City.

## Facility energy ([report](reports/facility-energy.md))

Yearly energy for about 85 City facilities, 2021–2025, restated at normal weather and compared with similar buildings.

- **Weather sensitivity, estimated within buildings:** gas rises 0.75% for each 1% more heating degree days, though with only four distinct weather years that slope is uncertain and its conventional error is not meaningful; the rankings barely depend on it. Electricity barely responds to cooling degree days (0.14%). 2021 is left out because COVID closures were still lowering use.
- **Flat use:** for the 53 buildings that reported every year, weather-normalized energy changed +0.7% from 2022 to 2025.
- **Energy above peers:** the facilities above their peer-group median use about 25,700 GJ a year more than it, 16% of those buildings' energy. That is a gap to a benchmark, not a savings estimate: hours and use can explain part of it. City Hall, Forest Heights Pool and Library, and Centre In The Square carry the most energy above their peers.
- **Against other municipalities:** every Ontario municipality files the same report, so each facility is also placed among 1,164 municipal facilities from 92 organizations in southwestern Ontario (same years, so about the same weather). 58% of Kitchener's compared facilities are above the regional median for their type. Fire stations show the widest gap (median 1.39 GJ/m² against 0.77 regionally), and City Hall alone is about 7,200 GJ a year above the regional office median.
- **Data checks:** pumping and wastewater sites (26) are tracked by trend only, since their energy follows pumped volume. Facilities whose floor area moves between years, or whose intensity is over 3× their peers', are listed as data to check rather than as waste.

## What the data already shows

From the [data quality report](reports/data-quality.md):

- **Fewer requests logged, not fewer calls.** Email's share of logged requests rose from 4.2% in 2019 to 14.9% in 2025, and logged requests fell from 62.8K in 2020 to 24.2K in 2024. But calls to the main phone queue rose over the same years (see above), so the drop is mostly in what gets recorded. Phone is still 84% of logged requests.
- **By-law enforcement is 41% of all requests,** the largest single division.
- **Cast iron is 12% of water mains but about half of recorded breaks,** which is why material is central to the risk model.
- **17% of recorded main breaks are on pipes no longer in the inventory.** A model trained only on today's pipes sees the survivors, so the risk model must account for this.
- **Placeholder values hide in the City's ratings:** 501 pipes have a condition score of -1 and 26% have a criticality of -1 or 0. They mean "not rated" and are treated as missing, not as scores.
- **Break records are sparse before the 1990s** (6 in the 1980s), so the risk model trains on later years.

## How the pipeline is built

<details>
<summary>Paging, weather stitching, backtest guards, energy columns, phone records</summary>

- **ArcGIS layers** are read page by page in object-ID order, then the row count is checked against the server's total, so a dropped page fails loudly instead of silently shrinking the data.
- **Weather** comes from three airport stations that replaced one another (1970, 2002, 2010). Their records are stitched into one daily series, preferring the newest station where they overlap.
- **What the backtests guard against, and what they don't.** Each demand forecast is issued `horizon` days before its day: its features, its model's training targets and its interval's calibration errors all end on that issue date, and a test changes all later data and checks the forecast does not move. Pipe features use only breaks before each snapshot date, and pipe models are trained only on windows that closed before the test window. Two limits remain: the demand model's settings were first tuned while looking at test years (`kops select` finds that moved scores by at most 1.4 points), and the pipe inventory lists only mains that survive today (bounded above).
- **Energy** comes from Ontario's yearly public-sector reports, under stable column names, because the source column names change between years. Kitchener's facilities are benchmarked on their own and against every other municipality's.
- **Phone queue** records in the City's file run together with no line breaks. They are parsed by pattern; exact duplicates are collapsed and the three dates with conflicting copies are dropped.

</details>
