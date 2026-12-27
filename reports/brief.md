# Kitchener Operations Lab: three findings from the City's open data

*An independent student project by Keshav Markan (Conestoga College), built only on public open data. It is not affiliated with or endorsed by the City of Kitchener. Full methods and numbers: [results page](https://marrkann08-max.github.io/kitchener-ops-lab/) · [code and reports](https://github.com/marrkann08-max/kitchener-ops-lab).*

Every result below was tested on periods the models were not trained on: each forecast uses only data up to the day it would have been issued, and each pipe ranking only breaks before the period it is scored on.

## 1. Contact centre: phone service slipped in 2022 while calls barely changed

**What the data shows.** On the main phone queue, the share of calls answered within 30 seconds fell from 85% in 2019 to 75% in 2023. Average speed of answer went from 24 to 61 seconds, while calls barely rose: over the same 21 February to 31 December window (the data starts on 21 February 2019), from about 80,700 in 2019 to 83,400 in 2022, 3% more.

The queue data has no staffing figures, so I worked back from calls, handle time and wait. In 2022 the agent time on the phones implied by the waits fell by about 0.4 agents, while calls rose only 3% and handle time fell. That holds under every assumption I tried: 8- to 12-hour days, calls peaked through the day, and a call-by-call simulation in which callers hang up. The simulation reproduces each year's published service level on years it was not tuned on, and it says the shortfall since 2022 is small, about 0.19 agents, under two agent-hours a day: the City went from a little to spare to just short of 80% in 30 seconds. The textbook formula (Erlang C) put that shortfall about 3.5 times higher, at 0.68. These are inferred from published waits, not rosters, and corrected for a small bias the method showed on synthetic days with known staffing. The data cannot tell fewer staff from the same staff spending more time on email or other work.

**Logged requests undercount the phones.** Phone requests logged per call presented fell from 0.68 to 0.31 between 2019 and 2023. The apparent drop in service requests is mostly a change in what gets recorded. That matters for any dashboard or AI tool trained on request counts.

**What it could be used for.** A next-day call forecast that is off by 12% a day and 6% a week, against 18% for the best simple rule. It plugs into an hourly staffing plan built on the City's own handle time and 80/30 target. Mixing 4-hour shifts in with 8-hour ones covered the same hours with 19% fewer paid hours in the test week.

**What would make it real.** Interval-level (15- or 30-minute) call data and actual staffing would replace the two biggest assumptions: even arrivals over a 9-hour day and 30% shrinkage.

## 2. Water mains: ranking pipes from break history alone

**Why it matters.** The 2025 Asset Management Plan puts water renewal needs at about $18.4M a year for the proposed level of service, while the long-run lifecycle average is about $38.0M a year (replacement value over service life). Most of the network is in good condition today, so renewal is spent below the long-run rate for now. That makes it more important which kilometres get renewed first.

**What the data shows.** A model trained on each year's break history alone catches 46–52% of the next three years' breaks in the riskiest 10% of network length. Ranking by past breaks on the same pipe catches 39–49%, and ranking by age 24–30%. The model wins in all five test windows from 2012 to 2024. The riskiest 10% of the network today is about 94 km, 71% of it cast iron, ranked by road segment so it lines up with how renewal projects are scoped.

**What renewal order buys.** The City's published valves split the network into 6,930 segments that crews can shut off, so each break's consequence (customers out of water during the repair) can be counted. In a 20-year simulation at $8.3M a year for mains, ranking by the break model has 22% fewer breaks than renewing the oldest pipes first (1,045 against 1,341), and cuts the chance that a year misses the AMP's target of 9.0 breaks per 100 km from 20% to 5%. Ranking by risk per dollar instead has 10% fewer customer outages for 7% more breaks, which is a policy choice. The same analysis finds 31 valves that would each add 100 or more customers to an outage if they stuck; that list is kept for the City rather than published.

**What did not help, and why that is useful.** Hydrant static pressure, traffic counts, truck and bus routes, road class, and service connections per km were each added and tested. None improved the ranking. The provincial soil survey marks 82% of Kitchener's pipe length as "urban" with no soil class. The City's own condition score ranks very well, but only today's value is published, and its accuracy falling in the most recent window suggests it has absorbed the older breaks it would be tested on. It can't be scored fairly with open data.

**What would make it real.** Break records with the cause and the pipe's condition at the time, and the condition score as it stood in past years, would allow a fair head-to-head with the City's own model.

## 3. Facilities: where energy use stands out against other municipalities

**What the data shows.** Every Ontario municipality files the same energy report, so Kitchener's facilities can be placed among 1,164 municipal facilities in southwestern Ontario over the same years. 58% are above the regional median energy per m² for their type.
- **Fire stations** stand out most: median 1.39 GJ/m² against 0.77 regionally.
- **City Hall** is about 7,200 GJ a year above the regional office median.
- **Sportsworld Arena and Activa Sportsplex** together are about 7,200 GJ a year above the regional arena median.

**What it could be used for.** A first screen for audits under the Corporate Climate Action Plan's goal to maximize facility-level efficiency. It is not a savings estimate: longer hours, 24/7 use (fire stations) or heavier programming can all explain part of a gap.

**What would make it real.** Monthly meter data per facility would separate weather from schedules and show which buildings respond most to cold.

## Asks

1. **Feedback on which of the three would be most useful to the Innovation Lab**, and who owns that question at the City.
2. **For the contact centre:** interval call data and staffing for a past period, even anonymized or aggregated. This would confirm or overturn the reading above.
3. **For water:** past condition scores, and the abandoned mains the inventory schema already has a status for, with their removal dates. Older backtests carry up to ±10 points of doubt without them.

*Sources: City of Kitchener open data (Open Government Licence – The Corporation of the City of Kitchener), Ontario Broader Public Sector energy reporting (Open Government Licence – Ontario), Environment and Climate Change Canada weather data, and the City of Kitchener Asset Management Plan, Proposed Levels of Service (2025).*
