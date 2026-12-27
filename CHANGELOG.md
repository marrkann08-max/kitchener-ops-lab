# Changelog

## 0.1.0 (2026-12-27)

First release. The GitHub release carries the package, a snapshot of the exact data the published results were built from (`kops fetch --snapshot v0.1.0`), and the two-page brief.

- **Contact centre.** Next-day and week-ahead call and request forecasts with conformal intervals, backtested so that each forecast's features, training data and interval calibration end on the day it would have been issued. Staffing read from published waits two ways: Erlang C, and a call-by-call simulation with callers who hang up, calibrated on 2019–2020, corrected for its own measured bias and given week-bootstrap intervals.
- **Water mains.** Break-risk model on point-in-time snapshots, scored on five test windows from 2012, with bounds for pipes no longer in the inventory, and benchmarked against a Poisson GLM, logistic regression and a random forest. Valve isolation segments, customers affected by each break, and a 20-year renewal simulation comparing priority rules against a linear-programming bound.
- **Facility energy.** Weather-normalized energy per m² for City facilities against 1,164 municipal facilities in southwestern Ontario.
- **Reproducibility.** Committed data manifest with content hashes, `kops verify`, `kops reproduce`, pinned versions in `requirements.lock`, and a test that fails if a figure quoted in the README or brief no longer matches the results.
- **Privacy.** Columns naming City staff are dropped before any table is stored or shared.
