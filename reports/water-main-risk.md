# Water main break risk

Generated 2026-12-27 by `kops risk`.

## Question

Which pipes are most likely to break in the next 3 years, ranked so a fixed renewal budget (kilometres of pipe) catches as many future breaks as possible?

## Data

- 16,234 pipes in service (940 km) and 2,964 main breaks from 1985 to 2026-12-08.
- 82.7% of breaks link to a pipe still in service. The rest were on pipes that have since been replaced: they cannot be targets, but they still count towards the breaks near each pipe.
- A snapshot is taken on 1 January of each year from 2006. Features use only breaks before that day; the target is the pipe's breaks in the 3 years after it.
- Each test year is scored with a model trained only on snapshots whose windows had closed by then.

## Backtest

Pipes are ranked by expected breaks per km. *Top 10% km* is the share of the window's breaks on the riskiest 10% of network length. Random ranking would score about 10%.

### Every test window

Share of breaks on the riskiest 10% of network length. The last column is the model's lead over ranking by past breaks, with a 90% paired bootstrap range. The bootstrap resamples whole 1 km squares of the network, not single pipes, because breaks cluster in space; both rankings are scored on the same squares.

| | breaks | Gradient boosting | Past breaks on the pipe | Pipe age | City condition score (today) | model − past breaks |
|---|---:|---:|---:|---:|---:|---:|
| 2012–2014 | 231 | 50.2% | 44.2% | 30.3% | 79.2% | +6.1% (+0.5% to +12.2%) |
| 2015–2017 | 217 | 50.2% | 44.2% | 27.6% | 73.7% | +6.0% (-1.3% to +17.1%) |
| 2018–2020 | 213 | 46.5% | 39.0% | 29.6% | 74.2% | +7.5% (+3.5% to +14.2%) |
| 2021–2023 | 208 | 51.0% | 48.6% | 29.3% | 76.4% | +2.4% (-4.5% to +8.6%) |
| 2024–2026 | 215 | 51.6% | 45.6% | 24.2% | 53.5% | +6.0% (-2.8% to +9.8%) |

The model beats ranking by past breaks in 5 of 5 windows. The City's condition score catches 74%–79% in the older windows but 53% in the latest one. That is the pattern of a score built after the breaks it is being tested on: it has absorbed older breaks and had less time to absorb recent ones.

### Against published work

Boloukasli Ahmadgourabi and Dziedzic (Engineering Proceedings 69(1), 13, 2024, doi:10.3390/engproc2024069013) trained gradient boosting on Kitchener's open data up to 2017 and tested on 2018–2023, reporting per-pipe AUC-PR of 0.40 (LightGBM) and 0.34 (XGBoost). The same split here: features from data before 2018, training only on windows that had closed by the end of 2017, target at least one break in 2018–2023. 13,702 pipes, 2.5% of them break.

| | AUC-PR | ROC AUC | × random |
|---|---:|---:|---:|
| Gradient boosting | 0.294 | 0.912 | 12.0 |
| Past breaks on the pipe | 0.218 | 0.860 | 8.9 |
| Pipe age | 0.168 | 0.888 | 6.8 |
| City condition score (today) | 0.383 | 0.948 | 15.6 |

The model's AUC-PR is 0.29, below the paper's figures. AUC-PR moves with the share of positives, and the paper gives neither its prevalence, its pipe filter nor its code, so the numbers cannot be lined up directly. Two things the comparison does show: the paper reports no baselines, and here ranking by past breaks (0.22) and age (0.17) already get a large part of the way. The paper's own random split scored 0.79 but about 0.5 on the latest years, which is why every number in this report comes from a past-only split. The City's condition score again looks strongest because it was built after these breaks.

### Pressure, traffic and service connections

Kitchener also publishes static pressure at every hydrant, traffic counts and truck and bus routes for each road segment, and every service pipe with its main and install date. Each is a known break driver in the literature, so each was added to the model, one at a time and all together, on the same test windows (share of breaks in the riskiest 10% of network length). Each snapshot only sees services and hydrants installed before it and traffic counts made in earlier years. Pressure readings are all dated 2025–2026, so they are today's values, as are truck routes, bus routes and road class, which have no history; the latest window (2024) is the fairest test for those:

| | 2012 | 2015 | 2018 | 2021 | 2024 | mean |
|---|---:|---:|---:|---:|---:|---:|
| current features | 50.2% | 50.2% | 46.5% | 51.0% | 51.6% | 49.9% |
| + pressure_psi | 46.8% | 49.8% | 48.4% | 50.5% | 47.9% | 48.7% |
| + log_aadt | 45.5% | 50.2% | 46.5% | 49.0% | 52.1% | 48.7% |
| + truck_route | 45.5% | 48.4% | 46.0% | 51.4% | 50.7% | 48.4% |
| + bus_route | 49.4% | 48.4% | 44.1% | 50.0% | 51.2% | 48.6% |
| + road_class | 46.3% | 49.3% | 44.6% | 51.0% | 51.2% | 48.5% |
| + services_per_km | 48.5% | 50.7% | 46.5% | 50.5% | 48.4% | 48.9% |
| + all six | 46.8% | 47.0% | 44.6% | 48.6% | 46.0% | 46.6% |

None of them raises mean capture: the best, services_per_km, changes it by -1.0 points, and all six together by -3.3. Window-to-window movement for the current model alone is 5.1 points, so these differences are noise. In the latest window, today's-value features change capture by -3.7 to -0.5 points. Past breaks, breaks nearby, material and age already carry what these layers know, so the model keeps its current features. Soil was also checked: the provincial soil survey maps 82% of Kitchener's pipe length as "urban" with no soil class, and the surficial geology map is not under an open licence.

### Pipes that are no longer in the inventory

The open inventory lists only mains in service today. Its schema has an ABANDONED status, but no abandoned mains are published. A main that broke often and was replaced is missing from every past snapshot, so the older test windows lose breaks, and training sees a safer network than existed. Two checks:

- **Bounds.** Breaks that cannot be matched to a pipe in today's inventory could not be scored. Counting every one as missed gives the low end of the capture range; counting every one as caught gives the high end.
- **Ghost pipes.** Break records keep the asset ID, and often the material, size and install year, of 230 mains that are gone now. They were rebuilt (length set to the median for their material) and added to training only, kept in service until the end of the year of their last break. The real removal date is later, so this still under-counts them.

| | breaks on today's pipes | breaks not on today's pipes | capture | capture range | trained with ghost pipes |
|---|---:|---:|---:|---:|---:|
| 2012 | 231 | 54 | 50.2% | 41%–60% | 45.5% |
| 2015 | 217 | 51 | 50.2% | 41%–60% | 49.3% |
| 2018 | 213 | 40 | 46.5% | 39%–55% | 46.9% |
| 2021 | 208 | 14 | 51.0% | 48%–54% | 51.0% |
| 2024 | 215 | 5 | 51.6% | 50%–53% | 54.9% |

The range is 19 points wide for 2012 and 2 for 2024: recent windows are barely affected, because few of their breaks were on mains that are gone now, while numbers for the oldest windows carry real doubt. Adding ghost pipes to training moves capture by -4.8 to +3.3 points, in both directions, so the survivors-only training set is not what limits the model. Publishing abandoned mains with their removal dates would remove this doubt.

### Pipes in service on 2021-01-01, breaks to 2023-12-31

15,220 pipes, 208 breaks on them in the window.

| | AUC | avg precision | top 1% km | top 5% km | top 10% km | top 20% km | top 10% km, 90% range |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gradient boosting | 0.925 | 0.192 | 7.7% | 24.0% | 51.0% | 80.3% | 43%–58% |
| Past breaks on the pipe | 0.879 | 0.144 | 3.8% | 25.0% | 48.6% | 65.9% | 40%–56% |
| Pipe age | 0.899 | 0.096 | 0.0% | 12.5% | 29.3% | 66.3% | 20%–42% |
| City condition score (today) | 0.954 | 0.247 | 14.4% | 52.4% | 76.4% | 95.7% | 71%–85% |

### Pipes in service on 2024-01-01, breaks to 2026-12-08

15,965 pipes, 215 breaks on them in the window.

| | AUC | avg precision | top 1% km | top 5% km | top 10% km | top 20% km | top 10% km, 90% range |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gradient boosting | 0.917 | 0.165 | 10.2% | 24.7% | 51.6% | 69.8% | 40%–58% |
| Past breaks on the pipe | 0.882 | 0.141 | 7.9% | 29.3% | 45.6% | 64.7% | 38%–54% |
| Pipe age | 0.896 | 0.080 | 1.9% | 9.8% | 24.2% | 57.2% | 16%–31% |
| City condition score (today) | 0.909 | 0.158 | 10.2% | 31.6% | 53.5% | 68.4% | 42%–59% |

On the latest window the model finds 52% of breaks in 10% of the network, against 46% for ranking by past breaks and 24% for age. The City's condition score (53%) is today's value, so it has already seen the breaks inside the test windows and is an optimistic comparison; the model, using only the public break history before each cutoff, is close to it.

Ranked by road segment instead of single pipes, top 10% km captures: Gradient boosting 49%, Past breaks on the pipe 43%, Pipe age 24%, City condition score (today) 49%.

### Predicted against actual, by material (latest window)

| | km | predicted | actual | actual per 100 km |
|---|---:|---:|---:|---:|
| PVC | 374 | 7 | 10 | 2.7 |
| DI | 322 | 72 | 98 | 30.4 |
| CI | 151 | 152 | 106 | 70.1 |
| CPP | 45 | 1 | 1 | 2.2 |
| PVCO | 24 | 1 | 0 | 0.0 |
| AC | 5 | 1 | 0 | 0.0 |
| HDPE | 3 | 0 | 0 | 0.0 |
| PVCF | 1 | 0 | 0 | 0.0 |

The model over-predicts CI (1.44× actual) and under-predicts PVC (0.69×) in this window. The ranking is still useful, but expected break counts by material should not be read as exact.

### What drives the ranking (latest window)

Drop in top-10%-km capture when a feature is shuffled. Bigger means the ranking depends on it more.

| feature | drop |
|---|---:|
| install_year | +18.5% |
| breaks_per_km | +6.3% |
| diameter_mm | +5.6% |
| material | +5.3% |
| age_years | +4.1% |
| log_length_m | +3.5% |
| pressure_zone | +2.6% |
| years_since_break | +0.8% |

## Current ranking (2026-12-08 onward)

Trained on snapshots 2006 to 2023, ranked by road segment (at least 50 m). The riskiest 10% of the network is 94 km on 484 segments, expected to carry 52% of the next 3 years' breaks on pipes in service (102 of 195). By length it is 71% CI, 26% DI, 2% PVC.

| segment | street (from break records) | pipes | m | main material | oldest | past breaks | last 5 y | expected next 3 y | per km | City condition |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| R12658 | Spring Valley Rd | 6 | 69 | CI | 1924 | 6 | 0 | 0.48 | 6.9 | 5.0 |
| R8719 | Inwood Dr | 1 | 95 | CI | 1975 | 7 | 1 | 0.38 | 4.0 | 4.0 |
| R10016 | Clifford Rd | 2 | 54 | COP | 1954 | 2 | 2 | 0.21 | 3.9 | 6.6 |
| R6272 | Uplands Dr | 2 | 240 | CI | 1974 | 5 | 2 | 0.65 | 2.7 | 5.2 |
| R23056 | Kinzie Ave | 2 | 84 | CI | 1961 | 2 | 0 | 0.22 | 2.6 | 4.5 |
| R11512 | Hickson Dr | 4 | 74 | CI | 1960 | 3 | 0 | 0.19 | 2.6 | 5.7 |
| R6293 | Valleyview Rd | 5 | 92 | CI | 1971 | 2 | 0 | 0.22 | 2.4 | 4.2 |
| R21871 | Farrier Dr | 3 | 239 | DI | 1974 | 7 | 1 | 0.57 | 2.4 | 5.5 |
| R15729 | Rosemount Dr | 3 | 193 | CI | 1961 | 8 | 3 | 0.45 | 2.3 | 4.2 |
| R8717 | Inwood Dr | 2 | 124 | DI | 1975 | 2 | 1 | 0.29 | 2.3 | 6.2 |
| R22309 | Morgan Ave | 4 | 199 | DI | 1971 | 4 | 2 | 0.45 | 2.3 | 6.8 |
| R10594 | Sunset Pl | 2 | 50 | CI | 1954 | 3 | 0 | 0.11 | 2.3 | 3.6 |
| R13298 | Fourth Ave | 4 | 328 | CI | 1960 | 10 | 2 | 0.72 | 2.2 | 4.4 |
| R11371 | Stirling Ave S | 5 | 533 | CI | 1940 | 12 | 2 | 1.16 | 2.2 | 2.4 |
| R20506 | Westwood Dr | 2 | 280 | DI | 1969 | 11 | 3 | 0.60 | 2.1 | 4.7 |

## Limitations

- Only pipes in service today are in the inventory. Older snapshots miss pipes that broke and were replaced, so training sees a network that looks safer than it was.
- Break records before 2000 are sparse, so history features for older snapshots are thinner.
- There is no soil, pressure, traffic or temperature data at pipe level. Break season and winter severity drive yearly totals but not which pipe breaks.
- Road segments approximate renewal projects. A real programme would also weigh criticality, road works already planned, and the cost per metre.
