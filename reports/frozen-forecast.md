# Frozen forecast: water main breaks, scored on breaks recorded after it

*Written by `kops freeze` and updated by `kops score-frozen`.*

On 2026-12-27, with breaks known through 2026-12-08, every pipe in service (16,234 pipes, 940.5 km) was given its expected breaks for 2026-12-09 to 2029-12-08 by the break model and by the readable GLM, next to the two rules a utility might use without a model. The backtests elsewhere were run on years already published, and some choices (the readable GLM's inputs among them) were made after seeing them; this forecast was fixed before its breaks happened, so it is the clean test of both models.

The per-pipe forecast is a ranking of the network's weak points, so it is kept in `data/restricted/frozen_forecast.csv` and not published. Its SHA-256 is recorded here and in [frozen-forecast.json](frozen-forecast.json); `kops score-frozen` refuses to score a file that does not match it, so the forecast cannot be edited after the fact:

`570280cac814a53df6cf5cb09094e3745a79851203837da860382082e578f689`

Expected breaks over the window: 195 (break model) and 260 (readable GLM). Only breaks dated from 2026-12-28 count: the day after the record was committed, so no break that had already happened when the forecast was frozen can help it.

## Score so far

No breaks have been published for the window yet. Rerun `kops fetch water_main_breaks --force` and `kops score-frozen` as the City adds them.
