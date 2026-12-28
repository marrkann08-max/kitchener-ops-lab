# Model cards

One card per model: what it is for, the decision it supports, what it was tested on, where it fails, and who decides. Every figure here comes from a report in [reports/](reports/), and those reports are rebuilt by `kops reproduce`.

All models are **historical prototypes on public data**. None runs live and none has been checked against City records that are not published (rosters, work orders, metered sub-loads). Each one ranks or sizes things for a person to review. None of them makes a decision.

| Model | Decision it supports | Who decides | Report |
| --- | --- | --- | --- |
| [Call demand forecast](#1-call-demand-forecast) | How many calls to staff for tomorrow and next week | Contact centre supervisor | [demand-forecast.md](reports/demand-forecast.md) |
| [Queue simulation](#2-queue-simulation) | Whether a service drop is a staffing gap, and roughly how big | Contact centre manager | [demand-forecast.md](reports/demand-forecast.md#a-call-by-call-simulation-of-the-queue) |
| [Water main break model](#3-water-main-break-model) | Which pipes to inspect or put on the renewal shortlist | Water asset engineers | [water-main-risk.md](reports/water-main-risk.md) |
| [Renewal simulation](#4-renewal-simulation) | Which ranking rule and budget level to plan around | Asset management and Council | [water-network.md](reports/water-network.md) |
| [Facility energy benchmark](#5-facility-energy-benchmark) | Which buildings to audit first | Facilities and sustainability staff | [facility-energy.md](reports/facility-energy.md) |

---

## 1. Call demand forecast

**What it does.** Forecasts calls presented to the main phone queue for the next day and for the same day next week.

**Model.** Gradient boosting (scikit-learn histogram gradient boosting) on calendar, holiday, lag and rolling-mean features. It is refit every Monday on all earlier data. The 80% prediction interval is calibrated by conformal scores from earlier forecasts only.

**Data.** Phone Queue Metrics, February 2019 to July 2023 (25 days missing). Logged service requests to April 2025 are forecast separately.

**Evaluation.** A rolling backtest. Each forecast uses only data available on the day it would have been issued, and a test checks this.

| Calls, test period | Daily error (WAPE) | Weekly error |
| --- | ---: | ---: |
| Best baseline (mean of last 4 same weekdays) | 18.1% | 10.8% |
| Next day, gradient boosting | 12.1% | 5.5% |
| Week ahead, gradient boosting | 14.1% | 8.7% |

The 80% interval contains 80.9% of days.

**Limits.**
- Snowstorms and one-off surges cause the largest misses, and daily weather totals don't capture them.
- The public data ends in July 2023, so the model's accuracy has not been checked since then.
- The data has no hourly breakdown, so the forecast is a daily total, not a roster.

**Human in the loop.** The forecast is a starting number for the schedule. A supervisor still adds what they know is coming that the data cannot see, such as a tax bill mailing, a storm warning or a system outage.

## 2. Queue simulation

**What it does.** Works out how many agents each day's published wait and hang-up figures imply. It then compares that with the number of agents needed to answer 80% of calls within 30 seconds.

**Model.** A simulation of every call. Callers arrive unevenly through the day, hang up when they run out of patience, and have skewed handle times. These are the three things Erlang C assumes away.

This is an *inverse* estimate. It reads staffing from outcomes, and it does not forecast.

**Evaluation.** Three checks, each against a known answer:
- **Synthetic days with known staffing.** One day's fit lands within 0.56 agents of the truth nine times in ten.
- **Bias.** The fit reads the gap about 0.12 agents too low, and the reported gaps are corrected for this.
- **Random noise.** Changing the random seed, or using four times as many runs, moves no year's average gap by more than 0.10 agents.

**What it found.** Agent time fell in 2022 by −0.43 agents (90% interval −0.53 to −0.33). The resulting shortfall is about 0.19 agents, about 3.5 times smaller than Erlang C suggests.

**Limits.**
- Real rosters are not published, so no estimate has been checked against actual staffing.
- Shrinkage and opening hours are assumed.
- The 2022 drop is well supported. The exact size of the shortfall is less certain.

**Human in the loop.** The simulation says whether a service drop looks like a staffing gap or like something else, such as longer calls or an IT change. The manager checks that against the rosters before acting.

## 3. Water main break model

**What it does.** Ranks every pipe in service by expected breaks per kilometre over the next three years.

**Model.** Gradient boosting (scikit-learn) with a Poisson loss. Inputs are material, age, diameter and length, plus past breaks on the pipe and nearby. It was compared with a Poisson GLM, logistic regression and a random forest ([model-benchmark.md](reports/model-benchmark.md)). The GLM is within a point of it and is easier to explain.

**Recommended starting point: the readable GLM.** A Poisson GLM with one input per idea (age, diameter, length, the pipe's own breaks, breaks per km, breaks nearby, material, pressure zone, owner): the readable GLM catches 48.9% of breaks in the riskiest 10% of length, against 49.9% for gradient boosting. Every effect can be read and challenged: cast iron breaks about 9.5 times as often as PVC of the same age, size and history, and each decade of age adds about 8%. Its inputs were chosen after the backtest windows had been scored, so both models are frozen in a dated forecast and will be scored on breaks recorded after it ([frozen-forecast.md](reports/frozen-forecast.md)). Gradient boosting stays as the challenger.

**Data.** 16,234 pipes (940 km) and 2,964 breaks from 1985 to December 2026.

**Evaluation.** Yearly snapshots from 2006 onwards. Features use only breaks before the snapshot date, and each test window uses a model trained only on windows that had already closed.

- The riskiest 10% of network length holds about half of the next three years' breaks (46.5% to 51.6%). Random choice would give 10%, and pipe age alone gives about 28%.
- The model beats ranking by past breaks in all five windows, by 2 to 8 points.
- The 90% interval resamples whole 1 km squares, and it clears zero in two of the five windows. The lead over past breaks is consistent but small.

**Limits.**
- Only pipes still in service are in the inventory, so the older training snapshots look safer than they were.
- There is no soil, pressure or traffic data at pipe level.
- Overall the model predicts slightly more breaks than happen (observed/expected 0.92). It expects too many on cast iron and too few on ductile iron and PVC.

**Human in the loop.** The ranking is a shortlist for engineers. They weigh it against the City's own condition and criticality scores, road works already planned, and what crews know about each street. The list of critical valves is kept for the City rather than published.

## 4. Renewal simulation

**What it does.** Plays out 20 years of renewal at a fixed budget under four ranking rules: oldest first, past breaks, break model (likelihood), and risk per dollar.

**Model.** Each road segment starts at the break model's rate. Rates then grow with age at a rate fitted per material. Each year's budget renews the top-ranked segments. A linear-programming bound shows how close each simple rule gets to the best possible plan.

**Evaluation.** At $8.3M a year:

| Rule | Breaks over 20 years | Customer outages | Chance a year misses target |
| --- | ---: | ---: | ---: |
| Oldest first | 1,341 | 32,786 | 20% |
| Break model | 1,045 | 25,537 | 5% |
| Risk per dollar | 1,116 | 23,109 | 7% |

- Ranking by the break model has 22% fewer breaks than oldest-first.
- Ranking by risk per dollar has 10% fewer customer outages for 7% more breaks.
- **Sensitivity** ([water-network.md](reports/water-network.md#how-much-the-conclusions-depend-on-the-assumptions)). With growth rates halved or raised by half, one growth rate for every material, costs ±30%, starting rates ±20%, renewed mains breaking three times as often and wider yearly swings, the break model's ranking keeps 20% to 25% fewer breaks than oldest-first.
- The lead depends on the ranking being right. Scored in a world where half the true risk follows age, the model's plan still has 3% fewer breaks; where risk follows age alone, oldest-first wins. The backtests (the model catches about half of breaks in its riskiest tenth, age about a quarter) and the frozen forecast are the evidence on which world Kitchener is in.

**Limits.**
- Every result is an expected value from the break model, so how good the plan is depends on how good its ranking is (above).
- The age growth rates are fitted, not known; the sensitivity table shows how much that matters.
- Cost is one average per metre.
- There are no hydraulics: the model knows which pipes connect, not how much water they carry.
- Supply points are assumed.

**Human in the loop.** The choice between fewer breaks and fewer customer outages is a policy choice, not a modelling one. The simulation puts numbers on the trade-off, and staff and Council make the choice.

## 5. Facility energy benchmark

**What it does.** Restates each City building's energy use at normal weather. It then compares the building's energy per m² with the median of its peer group (offices, pools, arenas and so on), and with similar buildings in other Ontario municipalities.

**Model.** A weather normalisation fitted within facilities, plus peer medians. Facilities with suspect data are flagged and kept out of the medians.

**Data.** Ontario's Broader Public Sector energy reports (2011 onwards) and Environment Canada degree days.

**Evaluation.**
- Ranked facilities use about 25,700 GJ a year (16%) more than their peer medians.
- The weather slope is uncertain, because every building shares one weather record. The report shows that the ranking barely depends on that slope.

**Limits.**
- The reports give yearly totals only.
- Floor area is as reported to the province.
- There is no occupancy, opening-hours or equipment data.

**Human in the loop.** Energy above peers is a gap to a benchmark, not a saving. A building can sit above its peers for good reasons, such as a pool, long hours or heavy use. The benchmark decides which buildings get an audit, and the audit decides what to change.
