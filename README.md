# Kitchener Operations Lab

[![CI](https://github.com/marrkann08-max/kitchener-ops-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/marrkann08-max/kitchener-ops-lab/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**Forecasting, risk and benchmarking models for City of Kitchener operations, built only on public open data.**

Kitchener's [Digital Kitchener 2.0](https://www.kitchener.ca/digitalkitchener) strategy (2026–2030) sets goals that this project takes as its questions:

- *"Use AI and data to inform predictive maintenance and monitor infrastructure."* Which water mains are most likely to break next?
- *"Use AI-enabled solutions to streamline customer-facing service delivery."* When will residents contact the City, about what, and how many staff does that need?
- *Facilities that run efficiently.* Which City buildings use more energy than they should, once weather and building type are accounted for?

## Status

| Stage | Status |
| --- | --- |
| 1. Data pipeline: reproducible downloads, licences, quality report | **Done** |
| 2. Contact-centre demand forecasting and staffing | Next |
| 3. Water main break risk, compared with the City's condition score | Planned |
| 4. Facility energy benchmarking, weather-normalized | Planned |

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
pytest         # tests use fakes, never the live servers
```

Downloads are cached in `data/` with a manifest recording each file's source URL, licence, download time, row count and SHA-256 checksum. `kops fetch --force` refreshes them.

## How the pipeline is built

- **ArcGIS layers** are read page by page in object-ID order, then the row count is checked against the server's total, so a dropped page fails loudly instead of silently shrinking the data.
- **Weather** comes from three airport stations that replaced one another (1970, 2002, 2010). Their records are stitched into one daily series, preferring the newest station where they overlap.
- **Energy** comes from Ontario's yearly public-sector reports. Only the City of Kitchener's facilities are kept, under stable column names, because the source column names change between years.

## Disclaimer

This is an independent project. It is not affiliated with or endorsed by the City of Kitchener. It uses only data published under open licences, and its findings are analysis of that public data, not City positions.

## Licences and attribution

Code: [MIT](LICENSE). Data stays under each source's licence:

- Contains information licensed under the [Open Government Licence – The Corporation of the City of Kitchener](https://www.kitchener.ca/council-and-city-administration/data-and-maps/open-data-licence/).
- Contains information licensed under the [Open Government Licence – Ontario](https://www.ontario.ca/page/open-government-licence-ontario).
- Data provided by Environment and Climate Change Canada, under its [data licence agreement](https://climate.weather.gc.ca/prods_servs/attachment1_e.html).
