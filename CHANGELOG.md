# Changelog

## Unreleased

- **Staffing planner** on the results page: enter a day's calls, handle time and service target, and see the workload floor, the Erlang C staffing and an estimate calibrated on the City's queue simulation. Its Erlang C is tested against the Python model.
- **`kops reproduce --quick`** rebuilds every report, the site and the headline figures in about 5 minutes, reusing the committed tables of the three slow demand steps.
- A logo drawn from Kitchener's water mains, a section menu on the results page, and a shorter README first screen.
- **Readable GLM.** A Poisson GLM with one input per idea catches 48.9% of breaks in the riskiest 10% of length (gradient boosting 49.9%), and the benchmark lists its effects as break-rate multipliers (cast iron about 9.5 times PVC). The model card recommends it as the starting point, with gradient boosting as the challenger.
- **Frozen forecast.** `kops freeze` fixed every pipe's expected breaks for 9 Dec 2026 to 8 Dec 2029 under both models; the file's SHA-256 is committed and the file kept private. `kops score-frozen` scores it on breaks the City publishes later, the one test no modelling choice here could have seen.
- **Asset-level consequence data is no longer published.** The per-pipe and per-segment consequence tables, the full renewal candidate table and the named list of segments whose closure shuts off the most customers now go to `data/restricted/` with the valve list. The report keeps the sizes and zones; the renewal map shows a customer band instead of an exact count and draws the plans the report simulated (computed before rounding, so they now match it exactly). A test fails if any public table ties an exact consequence to a place or asset id.
- The one-minute overview video is on the results page and in the README. The README is a short overview (about 1,700 words, from 4,100); the detailed findings moved to [RESULTS.md](RESULTS.md), still checked by the headline tests. It says plainly that `kops reproduce --quick` and the weekly workflow reuse the three slow demand steps' tables.
- **Fixed:** `kops verify` reported every source as changed under pandas 2.2, because the content checksum used pandas' type names and text forms. It now passes a file whose bytes match the manifest, and otherwise compares a checksum of column names and plain values that is the same under every supported pandas (checked: 17 of 17 sources under pandas 2.2.3, numpy 1.26 and pyarrow 15, including files rewritten by that pyarrow). Older manifests still verify. A new CI job runs the tests on the oldest supported versions.
- **Fixed:** network and renewal rankings depended on the order numpy summed fractional customer counts and install years, so tied segments could swap between platforms. They now rank on rounded keys with stated tie-breakers (most customers, then hydrants, then main length; valve and segment ids last). Customer counts are unchanged; oldest-first renewal moves by under 0.3 breaks and at most 36 customer outages over 20 years.
- **Fixed:** one README line still gave the tuning effect as 0.7 points after `kops select` was rerun (1.4). That figure is now computed and checked like the other headlines.
- A weekly **Reproduce** workflow downloads the v0.1.0 data snapshot, runs `kops verify` and `kops reproduce --quick` with the locked versions, and fails if any result table moves beyond a relative 1e-4 (`scripts/compare_outputs.py`).
- The results page now scores weekly error on complete weeks with every day published, as the report does (calls: 5.5%).

## 0.1.0 (2026-12-27)

First release. The GitHub release carries the package, a snapshot of the exact data the published results were built from (`kops fetch --snapshot v0.1.0`), and the two-page brief.

- **Contact centre.** Next-day and week-ahead call and request forecasts with conformal intervals, backtested so that each forecast's features, training data and interval calibration end on the day it would have been issued. Staffing read from published waits two ways: Erlang C, and a call-by-call simulation with callers who hang up, calibrated on 2019–2020, corrected for its own measured bias and given week-bootstrap intervals.
- **Water mains.** Break-risk model on point-in-time snapshots, scored on five test windows from 2012 with intervals that resample whole 1 km squares, with bounds for pipes no longer in the inventory, and benchmarked against a Poisson GLM, logistic regression and a random forest. Valve isolation segments, customers affected by each break, and a 20-year renewal simulation comparing priority rules against a linear-programming bound.
- **Facility energy.** Weather-normalized energy per m² for City facilities against 1,164 municipal facilities in southwestern Ontario.
- **Reproducibility.** Data contracts for every column the models read, a committed data manifest with content hashes, `kops verify`, `kops reproduce`, pinned versions in `requirements.lock`, and a test that fails if a figure quoted in the README or brief no longer matches the results. CI reports test coverage and fails below 75%.
- **Model cards.** [MODEL_CARDS.md](MODEL_CARDS.md) gives each model's purpose, the decision it supports, its evidence, its limits and who decides.
- **Privacy.** Columns naming City staff are dropped before any table is stored or shared.
