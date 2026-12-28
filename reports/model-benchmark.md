# Water main break model: benchmark

Generated 2026-12-27 by `kops benchmark`.

The break model in [water-main-risk.md](water-main-risk.md) is gradient boosting with a Poisson loss. This report asks whether that complexity earns its place. Every model below gets the same point-in-time features, is trained only on snapshots whose window had closed before the test year, and is scored on the same 5 windows (2012–2024, each the 3 years after 1 January).

- **Poisson GLM**: breaks per km, weighted by length (an exposure model), with counts on a log scale.
- **Logistic regression**: whether the pipe breaks at all in the window; ranked per km like the others.
- **Random forest**: Poisson splitting on breaks per km, weighted by length.
- **Past breaks** and **pipe age**: the rules a utility might use without a model.

## Ranking

| model | breaks caught in top 10% of length (range) | ROC-AUC | avg precision | observed / expected breaks | windows best |
|---|---:|---:|---:|---:|---:|
| gradient boosting | 49.9% (46.5%–51.6%) | 0.910 | 0.177 | 0.92 | 3 |
| logistic regression | 49.4% (48.1%–50.7%) | 0.912 | 0.184 |  | 1 |
| Poisson GLM | 49.1% (46.6%–51.2%) | 0.911 | 0.186 | 0.90 | 1 |
| readable GLM | 48.9% (47.1%–50.7%) | 0.911 | 0.184 | 0.85 | 0 |
| random forest | 46.4% (39.8%–49.5%) | 0.911 | 0.175 | 0.92 | 0 |
| past breaks on the pipe | 44.3% (39.0%–48.6%) | 0.858 | 0.139 |  | 0 |
| pipe age | 28.2% (24.2%–30.3%) | 0.882 | 0.101 |  | 0 |

Breaks caught in the riskiest 10% of network length, by test window:

| model | 2012 | 2015 | 2018 | 2021 | 2024 |
|---|---:|---:|---:|---:|---:|
| gradient boosting | 50.2% | 50.2% | 46.5% | 51.0% | 51.6% |
| logistic regression | 49.4% | 50.7% | 48.4% | 48.1% | 50.7% |
| Poisson GLM | 49.4% | 51.2% | 47.4% | 46.6% | 51.2% |
| readable GLM | 48.5% | 50.7% | 47.4% | 47.1% | 50.7% |
| random forest | 39.8% | 49.3% | 44.6% | 49.5% | 48.8% |
| past breaks on the pipe | 44.2% | 44.2% | 39.0% | 48.6% | 45.6% |
| pipe age | 30.3% | 27.6% | 29.6% | 29.3% | 24.2% |

Gradient boosting catches the most on average (49.9%), but the learned models are within 3.5 points of one another on average, and window to window they trade places. The Poisson GLM, which a reviewer can read coefficient by coefficient, is 0.8 points behind gradient boosting. Every learned model beats past breaks (by at least 2.1 points) and pipe age (by at least 18.2). What helps is using the break history well, not the choice of learner. ROC-AUC counts every pipe equally, while capture weights by length the way a renewal budget does, so the two can disagree.

## A model engineers can read

The full GLM above also carries install year, which across snapshots is nearly the same as age, and several overlapping break counts. Near-copies split one effect between them, so its single coefficients mislead: older pipe came out as *less* likely to break. The readable GLM keeps one term for each idea (age, size, length, the pipe's own breaks, its breaks per km, breaks nearby) plus material, pressure zone and owner. It catches 48.9% of breaks in the riskiest 10% of length on average, against 49.9% for gradient boosting. Its inputs were chosen for readability after these windows had been scored, so the clean test of it is the frozen forecast in [water-main-risk.md](water-main-risk.md), scored on breaks not yet recorded.

Fitted on every snapshot whose window has closed (2006–2023), each row is how much the expected break rate per km changes with one input, the others held fixed (above 1 means more breaks):

| change | break rate × |
|---|---:|
| 10 years older | 1.08 |
| 100 mm wider | 0.78 |
| twice as long | 0.94 |
| twice the past breaks (1 + count) | 1.22 |
| twice the past breaks per km (1 + rate) | 1.20 |
| twice the breaks within 300 m in 10 years (1 + count) | 1.27 |

| change | break rate × |
|---|---:|
| cast iron instead of PVC | 9.47 |
| ductile iron instead of PVC | 5.56 |
| asbestos cement instead of PVC | 4.78 |
| polyethylene instead of PVC | 3.22 |
| CPP (City code) instead of PVC | 3.06 |
| PVCO (City code) instead of PVC | 2.00 |

Materials on fewer than 50 pipes are in the model but not listed: their multipliers rest on too few pipes to read.

Material carries most of the risk: cast iron breaks about 9.5 times as often as PVC of the same age, size and history. Because gradient boosting is barely ahead and this model can be checked line by line, it is the one to start from with City engineers; gradient boosting is kept as the challenger.

## Calibration

Observed over expected breaks, all windows together (1.00 is right; above 1 means the model expects too few). Materials with fewer than 10 breaks in a window are left out of that window.

| material | Poisson GLM | gradient boosting | random forest | readable GLM |
|---|---:|---:|---:|---:|
| CI | 0.79 | 0.83 | 0.97 | 0.75 |
| DI | 1.19 | 1.15 | 0.96 | 1.12 |
| PVC | 1.18 | 1.44 | 0.74 | 0.96 |

Over all windows, gradient boosting's observed breaks were 0.92 of what it expected. By material it expects too many on CI and too few on DI and PVC (beyond ±10%). The ranking is what the renewal order uses, but a budget or break-count forecast built on these models should be rescaled to recent observed totals, as the renewal simulation does with its calibration factor.
