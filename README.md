<h1><img src="https://raw.githubusercontent.com/marrkann08-max/kitchener-ops-lab/main/docs/logo.svg" width="46" height="46" align="absmiddle" alt="">&nbsp;Kitchener Operations Lab</h1>

[![CI](https://github.com/marrkann08-max/kitchener-ops-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/marrkann08-max/kitchener-ops-lab/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/marrkann08-max/kitchener-ops-lab)](https://github.com/marrkann08-max/kitchener-ops-lab/releases)
[![PyPI](https://img.shields.io/pypi/v/kitchener-ops)](https://pypi.org/project/kitchener-ops/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://pypi.org/project/kitchener-ops/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/LICENSE)

**Forecasting, risk and benchmarking models for City of Kitchener operations, built only on public open data.**

**[Results page](https://marrkann08-max.github.io/kitchener-ops-lab/)** · [Detailed results](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/RESULTS.md) · [Two-page brief (PDF)](https://github.com/marrkann08-max/kitchener-ops-lab/raw/main/reports/brief.pdf) · [Model cards](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/MODEL_CARDS.md) · [Full reports](https://github.com/marrkann08-max/kitchener-ops-lab/tree/main/reports/)

<a href="https://marrkann08-max.github.io/kitchener-ops-lab/#overview"><img src="https://raw.githubusercontent.com/marrkann08-max/kitchener-ops-lab/main/docs/video-thumb.jpg" width="49%" alt="Play the one-minute overview video"></a>
<a href="https://marrkann08-max.github.io/kitchener-ops-lab/"><img src="https://raw.githubusercontent.com/marrkann08-max/kitchener-ops-lab/main/docs/screenshot-wide.png" width="49%" alt="The results page: call forecast, staffing gap, water main risk, renewal planner and energy benchmarks"></a>

<sub>Left: the one-minute overview, plays on the results page. Right: the results page.</sub>

### Three findings

- **Phone service slipped in 2022 while calls barely changed.** A call-by-call simulation of the queue puts the staffing shortfall since then at about 0.19 agents, under two agent-hours a day, where the textbook Erlang C formula says 0.68.
- **About half of the next three years' water main breaks fall on a tenth of the pipe**, when pipes are ranked by the break model; ranking by age finds about a quarter. Over 20 simulated years at the same budget, renewing by that ranking means 22% fewer breaks than replacing the oldest pipes first.
- **Ranked City buildings use about 25,700 GJ a year more than their peer medians**, once weather and building type are accounted for: a shortlist for energy audits, not a promised saving.

### Try it in five minutes

```sh
pip install kitchener-ops        # the package alone, from PyPI

# or the full project, to rebuild every result:
git clone https://github.com/marrkann08-max/kitchener-ops-lab.git && cd kitchener-ops-lab
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
kops fetch --snapshot v0.1.0   # the exact data the published results used (17 MB)
kops reproduce --quick         # rebuild the reports, site and headline figures (about 5 minutes)
```

`--quick` reruns every step except the three slow demand steps (`select`, `simulate`, `forecast`, about 4 hours together), whose committed result tables it reuses. `kops reproduce` reruns those too.

**Built with** Python, pandas, scikit-learn and SciPy (including its linear-programming solver), a discrete-event simulation of the phone queue, plain JavaScript charts, and GitHub Actions and Pages.

---

Kitchener's [Digital Kitchener 2.0](https://www.kitchener.ca/digitalkitchener) strategy (2026–2030) sets goals that this project takes as its questions:

- *"Use AI and data to inform predictive maintenance and monitor infrastructure."* Which water mains are most likely to break next?
- *"Use AI-enabled solutions to streamline customer-facing service delivery."* When will residents contact the City, about what, and how many staff does that need?
- *Facilities that run efficiently.* Which City buildings use more energy than they should, once weather and building type are accounted for?

**A historical analysis, not a live system.** Every result is a backtest on data as published: the phone queue data ends in July 2023 and the logged requests in April 2025, so nothing here describes today's workload. The models are prototypes for the City to test against its own records, not tools that make staffing or renewal decisions.

## What each model is for

Each model supports one decision that stays with City staff. The [model cards](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/MODEL_CARDS.md) give the purpose, evidence, limits and human check for each.

| Model | Decision it supports | Evidence | Report |
| --- | --- | --- | --- |
| Call demand forecast | How many calls to staff for tomorrow and next week | 33% less daily error than the best simple rule, on days it was not trained on | [demand](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/reports/demand-forecast.md) |
| Queue simulation | Whether a service drop is a staffing gap, and roughly how big | Checked on synthetic days with known staffing; corrected for its own bias | [demand](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/reports/demand-forecast.md#a-call-by-call-simulation-of-the-queue) |
| Water main break model | Which pipes go on the inspection and renewal shortlist | Riskiest 10% of length holds about half of the next 3 years' breaks, in all 5 test windows | [break risk](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/reports/water-main-risk.md), [benchmark](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/reports/model-benchmark.md) |
| Renewal simulation | Which ranking rule and budget to plan around | 22% fewer breaks than oldest-first over 20 years, at the same money | [network](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/reports/water-network.md) |
| Facility energy benchmark | Which buildings to audit first | Weather-normalized, with peers in Kitchener and across Ontario | [energy](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/reports/facility-energy.md) |

```mermaid
flowchart LR
    A["17 public sources<br/>City open data, Ontario energy,<br/>Environment Canada weather"] --> B["Download<br/>content hashes, staff names dropped"]
    B --> C["Checks<br/>data contracts,<br/>match to published data"]
    C --> D1["Call forecast<br/>and queue simulation"]
    C --> D2["Break model<br/>and renewal simulation"]
    C --> D3["Energy benchmark"]
    D1 & D2 & D3 --> E["Result tables<br/>reports/data/*.csv"]
    E --> F["Reports, brief,<br/>results page"]
    E -.->|tests check every<br/>quoted figure| F
```

**[Detailed results →](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/RESULTS.md)** calls and staffing, service requests, water main risk, the water network and renewal planning, and facility energy, with every figure checked against the result tables.

## Data

Seventeen public sources, downloaded with one command and checked by [an automated report](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/reports/data-quality.md).

<details>
<summary>The seventeen sources, their publishers, rows and dates</summary>

| Source | Publisher | Rows | Covers |
| --- | --- | ---: | --- |
| Corporate Contact Centre Requests | City of Kitchener | 274,409 | Jun 2019 – Apr 2025 |
| Phone Queue Metrics (main queue) | City of Kitchener | 1,601 | Feb 2019 – Jul 2023 |
| Water Main Breaks | City of Kitchener | 3,042 | 1985 – Dec 2026 |
| Water Mains (material, age, condition score) | City of Kitchener | 16,236 | current inventory |
| Water Service Pipes (service connections per main) | City of Kitchener | 71,573 | current, with install dates |
| Water Hydrant (static pressure) | City of Kitchener | 4,860 | current |
| Water Valve (isolation segments) | City of Kitchener | 8,405 | current |
| Roads (traffic, truck and bus routes) | City of Kitchener | 6,151 | current |
| Traffic Collisions | City of Kitchener | 8,928 | 2015 – Jul 2022 |
| Buildings City-Owned | City of Kitchener | 306 | current |
| Facility energy use, 2021 onward | Government of Ontario | 422 | 77–88 facilities a year |
| Facility energy use, every Ontario municipality | Government of Ontario | 48,747 | 405 organizations, 2021–2025 |
| Facility energy intensity, 2011–2020 | Government of Ontario | 659 | 64–70 facilities a year |
| Daily weather, Kitchener-Waterloo airport | Environment and Climate Change Canada | 20,755 | Mar 1970 – today |
| Hourly weather, Kitchener-Waterloo airport | Environment and Climate Change Canada | 146,192 | Apr 2010 – today |
| Monthly climate, every Ontario station (heating degree days for the provincial energy panel) | Environment and Climate Change Canada | 12,640 | 2020 onward |
| Canadian Geographical Names (locating the cities in the energy file) | Natural Resources Canada | 1,085 | current |

</details>

## Reproduce

Python 3.11 or newer.

<details>
<summary>Every step, one command each</summary>

```sh
git clone https://github.com/marrkann08-max/kitchener-ops-lab.git
cd kitchener-ops-lab
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e . pytest ruff

kops sources    # what is available and what is downloaded
kops fetch      # download everything into data/raw (a few minutes)
kops verify     # check the downloads against data/manifest.json, the data the published results used
kops check      # rewrite reports/data-quality.md
kops forecast   # backtest the demand models (about 10 minutes), rewrite reports/demand-forecast.md
kops select     # re-pick the demand model settings on validation years (slow: about 3 hours)
kops simulate   # call-by-call queue simulation and its bias checks (about 45 minutes)
kops risk       # backtest the break risk model (about 1 minute), rewrite reports/water-main-risk.md
kops benchmark  # compare it with a Poisson GLM, logistic regression and a random forest (seconds)
kops freeze     # fix today's break forecast for the next 3 years (done once: 2026-12-27)
kops score-frozen  # score that forecast on breaks the City has published since
kops network    # valve segments and the 20-year renewal simulation (about 2 minutes), rewrite reports/water-network.md
kops energy     # benchmark facility energy (seconds), rewrite reports/facility-energy.md
kops brief      # render reports/brief.md as docs/brief.html
kops site       # rebuild docs/data.js for the results page from reports/data
kops headlines  # the figures the README and brief quote, computed from reports/data
pytest          # tests use fakes and synthetic data, never the live servers

kops reproduce --fetch   # all of the above in order (about 4 to 5 hours); stops if the data differs from the manifest
kops reproduce --quick   # the same, but reusing the slow demand steps' committed tables (about 5 minutes)
```

</details>

City sources change, so to rebuild from exactly the data a release used, take its snapshot instead of the live sources:

```sh
kops fetch --snapshot v0.1.0   # downloads the release's data zip and checks every table against its manifest
kops reproduce
```

Each [release](https://github.com/marrkann08-max/kitchener-ops-lab/releases) carries the package, that data snapshot (with an attribution file for each source's licence) and the brief as a PDF.

`requirements.lock` pins the exact package versions the published results were built with (`pip install -r requirements.lock`); CI runs the tests on it, on Python 3.11 to 3.14, and on the oldest versions `pyproject.toml` allows. A weekly [Reproduce](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/.github/workflows/reproduce.yml) workflow reruns `kops reproduce --quick` from the v0.1.0 snapshot on a clean machine (every step but the three slow demand steps, whose tables it reuses) and fails if a result table moves (`python scripts/compare_outputs.py` does the same check locally).

Downloads are cached in `data/raw/`. `data/manifest.json` is committed: it records each source's URL, licence, download time, row count, file checksum and a checksum of the table's column names and values. `kops verify` passes a file whose bytes match, or whose values match when another pyarrow or pandas wrote or read it; CI checks this on the oldest supported versions as well as the newest. City sources change, so `kops verify` says whether your copy matches the one the reports were built from. `kops fetch --force` refreshes them. `tests/test_headlines.py` fails if a figure quoted in the README or brief no longer matches the result tables.

## Disclaimer

This is an independent project. It is not affiliated with or endorsed by the City of Kitchener. It uses only data published under open licences, and its findings are analysis of that public data, not City positions.

## Licences and attribution

Code: [MIT](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/LICENSE). Data stays under each source's licence:

- Contains information licensed under the [Open Government Licence – The Corporation of the City of Kitchener](https://www.kitchener.ca/council-and-city-administration/data-and-maps/open-data-licence/).
- Contains information licensed under the [Open Government Licence – Ontario](https://www.ontario.ca/page/open-government-licence-ontario).
- Data provided by Environment and Climate Change Canada, under its [data licence agreement](https://climate.weather.gc.ca/prods_servs/attachment1_e.html).
- Contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada) (Natural Resources Canada place names).

Columns that name City staff (editor usernames and free-text notes) are dropped on download and are not in the snapshots.

To cite this project, see [CITATION.cff](https://github.com/marrkann08-max/kitchener-ops-lab/blob/main/CITATION.cff).
