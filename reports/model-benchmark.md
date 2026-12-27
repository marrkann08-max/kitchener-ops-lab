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
| random forest | 46.4% (39.8%–49.5%) | 0.911 | 0.175 | 0.92 | 0 |
| past breaks on the pipe | 44.3% (39.0%–48.6%) | 0.858 | 0.139 |  | 0 |
| pipe age | 28.2% (24.2%–30.3%) | 0.882 | 0.101 |  | 0 |

Breaks caught in the riskiest 10% of network length, by test window:

| model | 2012 | 2015 | 2018 | 2021 | 2024 |
|---|---:|---:|---:|---:|---:|
| gradient boosting | 50.2% | 50.2% | 46.5% | 51.0% | 51.6% |
| logistic regression | 49.4% | 50.7% | 48.4% | 48.1% | 50.7% |
| Poisson GLM | 49.4% | 51.2% | 47.4% | 46.6% | 51.2% |
| random forest | 39.8% | 49.3% | 44.6% | 49.5% | 48.8% |
| past breaks on the pipe | 44.2% | 44.2% | 39.0% | 48.6% | 45.6% |
| pipe age | 30.3% | 27.6% | 29.6% | 29.3% | 24.2% |

Gradient boosting catches the most on average (49.9%), but the learned models are within 3.5 points of one another on average, and window to window they trade places. The Poisson GLM, which a reviewer can read coefficient by coefficient, is 0.8 points behind gradient boosting. Every learned model beats past breaks (by at least 2.1 points) and pipe age (by at least 18.2). What helps is using the break history well, not the choice of learner. ROC-AUC counts every pipe equally, while capture weights by length the way a renewal budget does, so the two can disagree.

## Calibration

Observed over expected breaks, all windows together (1.00 is right; above 1 means the model expects too few). Materials with fewer than 10 breaks in a window are left out of that window.

| material | Poisson GLM | gradient boosting | random forest |
|---|---:|---:|---:|
| CI | 0.79 | 0.83 | 0.97 |
| DI | 1.19 | 1.15 | 0.96 |
| PVC | 1.18 | 1.44 | 0.74 |

Over all windows, gradient boosting's observed breaks were 0.92 of what it expected. By material it expects too many on CI and too few on DI and PVC (beyond ±10%). The ranking is what the renewal order uses, but a budget or break-count forecast built on these models should be rescaled to recent observed totals, as the renewal simulation does with its calibration factor.
