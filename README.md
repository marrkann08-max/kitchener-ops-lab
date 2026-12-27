# Kitchener Operations Lab

[![CI](https://github.com/marrkann08-max/kitchener-ops-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/marrkann08-max/kitchener-ops-lab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**Forecasting, risk and benchmarking models for City of Kitchener operations, built only on public open data.**

**[See the results page →](https://marrkann08-max.github.io/kitchener-ops-lab/)** (charts for all three models; the full write-ups are in [reports/](reports/))

Kitchener's [Digital Kitchener 2.0](https://www.kitchener.ca/digitalkitchener) strategy (2026–2030) sets goals that this project takes as its questions:

- *"Use AI and data to inform predictive maintenance and monitor infrastructure."* Which water mains are most likely to break next?
- *"Use AI-enabled solutions to streamline customer-facing service delivery."* When will residents contact the City, about what, and how many staff does that need?
- *Facilities that run efficiently.* Which City buildings use more energy than they should, once weather and building type are accounted for?

## Status

| Stage | Status |
| --- | --- |
| 1. Data pipeline: reproducible downloads, licences, quality report | **Done** |
| 2. Contact-centre demand forecasting and staffing | **Done**, [report](reports/demand-forecast.md) |
| 3. Water main break risk, compared with the City's condition score | **Done**, [report](reports/water-main-risk.md) |
| 4. Facility energy benchmarking, weather-normalized | **Done**, [report](reports/facility-energy.md) |

## Results

### Contact-centre demand ([report](reports/demand-forecast.md))

Daily requests forecast with gradient boosting (Poisson loss), refit every Monday and backtested on every day from January 2024 to April 2025.

| Next-day forecast | Daily error (WAPE) | Weekly error | Bias |
| --- | ---: | ---: | ---: |
| Same weekday last week | 45.2% | 21.4% | -0.6% |
| Mean of last 4 same weekdays | 42.1% | 23.6% | -0.7% |
| **Gradient boosting** | **34.9%** | **17.3%** | **-0.2%** |

- The 80% prediction interval is calibrated on the model's own recent errors (conformal prediction) and covers 81% of days. The raw quantile models covered 70%.
- **The published timestamps are local time labelled as UTC.** Treating them as UTC moves every request 4–5 hours earlier. The raw values peak 9am–4pm and don't shift with daylight saving time.
- About a dozen weekdays a year since 2022 drop below 40% of normal volume across the whole day: likely closures, flagged from past data only and scored separately.
- Observed weather does not improve daily accuracy. Storm surges are the biggest misses.
- Forecasts turn into staff via Erlang C and an integer program for shift start times. Handle time, service level and shrinkage are stated assumptions, since the open data has no call or staffing figures.

### Water main break risk ([report](reports/water-main-risk.md))

Each pipe's breaks over the next 3 years, predicted from breaks before a cutoff date only. The score is the share of those breaks found in the riskiest 10% of network length, the way a renewal budget is spent.

| Ranking | 2021–23 breaks | 2024–26 breaks |
| --- | ---: | ---: |
| Pipe age | 29% | 24% |
| Past breaks on the pipe | 49% | 46% |
| **Gradient boosting (public data only)** | **51%** | **52%** |
| City condition score (today's value) | 76%* | 53%* |

Across five test windows from 2012 to 2026, the model beats ranking by past breaks every time, by 2 to 8 points; in four of the five, a paired bootstrap's 90% range stays at or above zero.

\*The City's score is today's value, so it has already seen the breaks inside both test windows. It is an optimistic comparison, not a fair one. The model gets close to it on the latest window using only the history available at each cutoff.

- Breaks on pipes that have since been replaced (17%) can't be targets, but they still count as breaks near each pipe.
- The current ranking is by road segment, because pipes are renewed a street at a time. The riskiest 10% of the network (94 km) is 71% cast iron and is expected to carry about half of the next three years' breaks.

### Facility energy ([report](reports/facility-energy.md))

Yearly energy for about 85 City facilities, 2021–2025, restated at normal weather and compared with similar buildings.

- **Weather sensitivity, estimated within buildings:** gas rises 0.75% for each 1% more heating degree days (± 0.20). Electricity barely responds to cooling degree days (0.14%). 2021 is left out because COVID closures were still lowering use.
- **Flat use:** for the 53 buildings that reported every year, weather-normalized energy changed +0.7% from 2022 to 2025.
- **Room to save:** bringing every facility above its peer-group median down to that median would save about 21,700 GJ a year, 13% of those buildings' energy. City Hall, Forest Heights Pool and Library, and Centre In The Square carry the most energy above their peers.
- **Data checks:** pumping and wastewater sites (26) are tracked by trend only, since their energy follows pumped volume. Facilities whose floor area moves between years, or whose intensity is over 3× their peers', are listed as data to check rather than as waste.

## Data

Nine public sources, downloaded with one command and checked by [an automated report](reports/data-quality.md).

| Source | Publisher | Rows | Covers |
| --- | --- | ---: | --- |
| Corporate Contact Centre Requests | City of Kitchener | 274,409 | Jun 2019 – Apr 2025 |
| Water Main Breaks | City of Kitchener | 3,042 | 1985 – Dec 2026 |
| Water Mains (material, age, condition score) | City of Kitchener | 16,236 | current inventory |
| Traffic Collisions | City of Kitchener | 8,928 | 2015 – Jul 2022 |
| Buildings City-Owned | City of Kitchener | 306 | current |
| Facility energy use, 2021 onward | Government of Ontario | 422 | 77–88 facilities a year |
| Facility energy intensity, 2011–2020 | Government of Ontario | 659 | 64–70 facilities a year |
| Daily weather, Kitchener-Waterloo airport | Environment and Climate Change Canada | 20,755 | Mar 1970 – today |
| Hourly weather, Kitchener-Waterloo airport | Environment and Climate Change Canada | 146,192 | Apr 2010 – today |

### What the data already shows

From the [data quality report](reports/data-quality.md):

- **Residents are moving away from phone calls.** Email's share of requests rose from 4.2% in 2019 to 14.9% in 2025, and total requests fell from 62.8K in 2020 to 24.2K in 2024. Phone is still 84% of requests.
- **By-law enforcement is 41% of all requests,** the largest single division.
- **Cast iron is 12% of water mains but about half of recorded breaks,** which is why material is central to the risk model.
- **17% of recorded main breaks are on pipes no longer in the inventory.** A model trained only on today's pipes sees the survivors, so the risk model must account for this.
- **Placeholder values hide in the City's ratings:** 501 pipes have a condition score of -1 and 26% have a criticality of -1 or 0. They mean "not rated" and are treated as missing, not as scores.
- **Break records are sparse before the 1990s** (6 in the 1980s), so the risk model trains on later years.

## Reproduce

Python 3.11 or newer.

```sh
git clone https://github.com/marrkann08-max/kitchener-ops-lab.git
cd kitchener-ops-lab
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e . pytest ruff

kops sources   # what is available and what is downloaded
kops fetch     # download everything into data/ (a few minutes)
kops check     # rewrite reports/data-quality.md
kops forecast  # backtest the demand models (about 7 minutes), rewrite reports/demand-forecast.md
kops risk      # backtest the break risk model (about 1 minute), rewrite reports/water-main-risk.md
kops energy    # benchmark facility energy (seconds), rewrite reports/facility-energy.md
kops site      # rebuild docs/data.js for the results page from reports/data
pytest         # tests use fakes and synthetic data, never the live servers
```

Downloads are cached in `data/` with a manifest recording each file's source URL, licence, download time, row count and SHA-256 checksum. `kops fetch --force` refreshes them.

## How the pipeline is built

- **ArcGIS layers** are read page by page in object-ID order, then the row count is checked against the server's total, so a dropped page fails loudly instead of silently shrinking the data.
- **Weather** comes from three airport stations that replaced one another (1970, 2002, 2010). Their records are stitched into one daily series, preferring the newest station where they overlap.
- **Backtests never look ahead.** Demand lags are always at least the forecast horizon old; pipe features use only breaks before each snapshot date; and models are trained only on windows that had closed by the test date.
- **Energy** comes from Ontario's yearly public-sector reports. Only the City of Kitchener's facilities are kept, under stable column names, because the source column names change between years.

## Disclaimer

This is an independent project. It is not affiliated with or endorsed by the City of Kitchener. It uses only data published under open licences, and its findings are analysis of that public data, not City positions.

## Licences and attribution

Code: [MIT](LICENSE). Data stays under each source's licence:

- Contains information licensed under the [Open Government Licence – The Corporation of the City of Kitchener](https://www.kitchener.ca/council-and-city-administration/data-and-maps/open-data-licence/).
- Contains information licensed under the [Open Government Licence – Ontario](https://www.ontario.ca/page/open-government-licence-ontario).
- Data provided by Environment and Climate Change Canada, under its [data licence agreement](https://climate.weather.gc.ca/prods_servs/attachment1_e.html).
