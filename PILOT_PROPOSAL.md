# Pilot proposal: testing the Operations Lab on the City's own records

**For:** Digital Kitchener Innovation Lab, and the service areas named below · **From:** Keshav Markan, Conestoga College · **Status:** proposal, open to change

## The question

This project built five models on public data: a call forecast, a queue simulation, a water main break model, a renewal simulation and an energy benchmark ([model cards](MODEL_CARDS.md)). On public data they do better than the simple rules they are compared with, but public data stops short of what the City holds. The phone data ends in July 2023, there are no rosters, and nothing about work orders or metered sub-loads.

**The pilot asks one thing: do these results hold up on the City's internal records, well enough to be useful to the staff who would use them?** If they don't, the City learns that cheaply. If they do, it has a tested, documented starting point it owns.

## Proposed scope: 90 days, one track to start

Each track stands alone. I'd suggest starting with the one whose team has the most interest and the data most readily to hand.

| Track | What gets tested | City data needed | Who would use it |
|---|---|---|---|
| **A. Contact centre** | Does the call forecast hold on 2023–2026 data? Does the queue simulation's staffing estimate match real rosters? | Daily or hourly queue statistics since July 2023; anonymised staffing counts by interval, with no names | Contact centre supervisors |
| **B. Water mains** | Does the break ranking beat the current prioritisation on breaks the public file lacks? How does it compare with the City's condition and criticality scores? | Work-order break records with pipe IDs; the condition and criticality inputs; the renewal programme already planned | Water asset engineers |
| **C. Facilities** | Do the flagged buildings have explainable reasons, such as hours, use or equipment? Would monthly data sharpen the ranking? | Monthly utility data for a handful of flagged buildings; operating hours | Facilities and sustainability staff |

## Plan

| Weeks | Work | Output |
|---|---|---|
| 1–2 | Agree the track, the data and where it is stored; data-sharing agreement; set the success measures below | A one-page test plan, signed off by the service area |
| 3–6 | Load the internal data under the same checks as the public data (data contracts, hashes); rerun the backtests | A data-quality note and first results |
| 7–10 | Compare with the method staff use today, side by side, on periods neither has seen; review with the service area | A short report: where it helps, where it doesn't, and why |
| 11–13 | Write up; hand over code, documentation and a decision on what (if anything) should continue | A final report and a working session with staff |

## How success is measured, agreed before any results are seen

- **Contact centre:** the forecast's daily error against the City's current planning numbers on the same days. Does the simulation's staffing estimate fall within a stated tolerance of rostered agents?
- **Water mains:** the share of next-period breaks caught by the riskiest 10% of network length, against the current priority list. Do engineers judge the top of the list sensible?
- **Facilities:** of the flagged buildings, how many staff confirm as worth an audit, and how many have a known reason that the model should take into account?

A result is "no better than what you do now" counts as an answer, not a failure, and the report will say so plainly.

## Data, privacy and security

- **Minimum data.** Only the fields each test needs. No resident personal information, and no staff names. Staffing counts can be aggregated by interval.
- **Location.** The City decides where the data stays. The work can run on a City machine or account, so nothing leaves City systems.
- **Sensitive infrastructure detail.** This includes critical valves, single points of failure, and security-relevant asset data. It stays internal and is never published, as the public project already does for its valve list.
- **Record of work.** Every step is code with tests, so the City can audit what was done and rerun it.

## Human oversight

None of these models makes a decision. The forecast is a starting number for a scheduler, and the break ranking is a shortlist for engineers. The energy flags pick which buildings get an audit. In each track, the people who own the decision review the output before it influences anything, and the pilot measures how useful they find it, not just its accuracy.

## Limits to keep in mind

- Results so far are historical backtests on public data. They show promise, not proof.
- The staffing figures are inferred from published waits. They have never been checked against a roster, and that check is exactly what Track A provides.
- The break model sees only pipes still in service, and has no soil or pressure data. Internal records may fix some of this.
- Energy data is yearly totals, so the gap to peers is a reason to look, not a saving.

## What the City would get

- A tested answer to whether the approach works on its data.
- All code, documentation and tests, under the MIT licence or the City's preferred terms.
- A written report suited to a staff or Council audience.
- A student partner for the term, at the level of commitment the Lab's usual student projects take.

**Contact:** see the [project page](https://marrkann08-max.github.io/kitchener-ops-lab/) and [repository](https://github.com/marrkann08-max/kitchener-ops-lab).
