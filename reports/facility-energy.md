# Facility energy benchmarking

Generated 2026-12-27 by `kops energy`. Source: Ontario's Broader Public Sector energy reports for City of Kitchener facilities, 2021 to 2025, and daily weather at the Kitchener-Waterloo airport.

## Method

- **Weather.** Each year's gas is restated at the 1996–2025 normal of 4,081 heating degree days, and electricity at 216 cooling degree days. Within facilities, gas rises 0.75% for each 1% more heating degree days and electricity 0.14% for each 1% more cooling degree days. 2021 is left out of the fit and the benchmarks because COVID closures were still lowering use.
- **That slope is uncertain.** Every facility shares one weather record, so the 224 building-years carry only 4 distinct degree-day values. Any city-wide change in those years looks like weather, and the conventional error (± 0.20) is not meaningful. See *How sure is the weather adjustment?* below: the conclusions here barely depend on it.
- **Peers.** Each facility's normalized energy per m², averaged over 2022–2025, is compared with the median of its peer group. Groups with fewer than four facilities, and water and wastewater sites (whose energy follows flow, not floor area), are not ranked.
- **Energy above peers** is (intensity − peer median) × floor area. It is a first screen for audits, not a saving: a facility can be above its peers for good reasons (a pool, longer hours, more users).

## City buildings, year by year

| year | facilities | heating degree days | reported GJ | weather-normalized GJ |
|---:|---:|---:|---:|---:|
| 2021 | 53 | 3,802 | 172,738 | 175,234 |
| 2022 | 61 | 4,187 | 210,578 | 209,100 |
| 2023 | 61 | 3,715 | 203,292 | 215,822 |
| 2024 | 61 | 3,515 | 196,623 | 208,243 |
| 2025 | 64 | 4,229 | 214,674 | 211,058 |

For the 53 buildings that reported every year, weather-normalized energy changed +0.7% from 2022 to 2025.

## Peer groups

| group | facilities | median GJ/m² | lowest | highest | energy above peers, GJ/yr |
|---|---:|---:|---:|---:|---:|
| Community centres and halls | 18 | 0.76 | 0.50 | 1.59 | 2,299 |
| Arenas and rinks | 7 | 1.13 | 0.90 | 1.51 | 4,936 |
| Fire stations | 7 | 1.42 | 1.16 | 1.61 | 265 |
| Culture (arts, museums, libraries) | 6 | 0.67 | 0.50 | 0.91 | 3,294 |
| Pools | 6 | 1.92 | 0.79 | 3.35 | 6,228 |
| Offices | 5 | 0.78 | 0.50 | 1.20 | 8,704 |

The ranked facilities above their peer median use about 25,725 GJ a year more than it, 16% of their energy. That is a gap to a benchmark, not an estimate of savings.

## Largest energy above peers

| facility | group | m² | GJ/m² | × peer median | GJ/yr above peers | trend per year |
|---|---|---:|---:|---:|---:|---:|
| Kitchener City Hall | Offices | 20,130 | 1.20 | 1.53 | 8,318 | +1.2% |
| Forest Heights Pool And Library | Pools | 2,686 | 3.35 | 1.75 | 3,839 | -7.9% |
| Centre In The Square | Culture (arts, museums, libraries) | 13,239 | 0.91 | 1.36 | 3,231 | -0.9% |
| Sportsworld Arena | Arenas and rinks | 7,417 | 1.51 | 1.34 | 2,821 | -4.3% |
| Grand River Recreation Complex | Pools | 2,271 | 2.96 | 1.54 | 2,367 | +0.5% |
| Activa Sportsplex | Arenas and rinks | 10,283 | 1.32 | 1.17 | 2,010 | +1.0% |
| Doon Valley Golf Club House | Community centres and halls | 1,085 | 1.59 | 2.08 | 895 | -1.5% |
| Rockway Golf Club House | Community centres and halls | 1,405 | 1.12 | 1.46 | 493 | -0.6% |
| 2 King St W | Offices | 994 | 1.17 | 1.49 | 385 | +7.1% |
| Williamsburg Cemetery: Office & Maint. And Dedication Centre & Crematorium | Community centres and halls | 603 | 1.28 | 1.67 | 308 | -3.3% |
| Victoria Hills Community Centre | Community centres and halls | 1,521 | 0.93 | 1.22 | 257 | -0.3% |
| Mill Courtland Community Centre | Community centres and halls | 929 | 1.01 | 1.32 | 225 | +0.9% |

## Against southwestern Ontario municipalities

The same provincial reports cover every municipality, so each Kitchener facility can also be placed among 1,164 municipal facilities from 92 other organizations with postal codes starting in N (southwestern Ontario), over 2022–2025. This uses reported site energy, not the weather-normalized figure above: peers in the same region and years saw about the same weather, and Portfolio Manager's own normalized figure is missing for most of them. Groups need at least 20 regional peers; the top and bottom 2% of each group's intensities are trimmed as likely reporting errors.

| group | regional peers | municipalities | regional median GJ/m² | Ontario median | Kitchener facilities | Kitchener median | Kitchener GJ/yr above regional median |
|---|---:|---:|---:|---:|---:|---:|---:|
| Arenas and rinks | 192 | 62 | 0.96 | 1.04 | 7 | 1.10 | 8,220 |
| Offices | 269 | 86 | 0.81 | 0.84 | 6 | 0.95 | 7,752 |
| Culture (arts, museums, libraries) | 161 | 57 | 0.79 | 0.87 | 6 | 0.66 | 1,442 |
| Community centres and halls | 228 | 68 | 0.71 | 0.80 | 19 | 0.74 | 2,607 |
| Fire stations | 241 | 73 | 0.77 | 0.90 | 7 | 1.39 | 4,711 |

58% of the compared Kitchener facilities use more energy per m² than the regional median for their type. The widest gap is fire stations. Together, the facilities above the regional median use about 24,511 GJ a year more than it, 17% of their energy, against 25,725 GJ measured against the City's own peer medians above. That is a gap to a benchmark, not a saving: some of it may be longer hours or heavier use, which the data cannot show, and only an audit can say what is avoidable.

### Furthest above the regional median

| facility | group | m² | GJ/m² | regional median | percentile in region | GJ/yr above |
|---|---|---:|---:|---:|---:|---:|
| Kitchener City Hall | Offices | 20,130 | 1.17 | 0.81 | 70% | 7,205 |
| Sportsworld Arena | Arenas and rinks | 7,417 | 1.47 | 0.96 | 83% | 3,779 |
| Activa Sportsplex | Arenas and rinks | 10,283 | 1.29 | 0.96 | 75% | 3,426 |
| Fire Station 1 | Fire stations | 3,084 | 1.42 | 0.77 | 87% | 1,992 |
| Centre In The Square | Culture (arts, museums, libraries) | 13,239 | 0.89 | 0.79 | 61% | 1,442 |
| Doon Valley Golf Club House | Community centres and halls | 1,085 | 1.56 | 0.71 | 92% | 914 |
| Fire Station #5 & Forest Heights Community Centre | Fire stations | 1,965 | 1.13 | 0.77 | 78% | 697 |
| Rockway Golf Club House | Community centres and halls | 1,405 | 1.09 | 0.71 | 79% | 526 |
| Fire Station 2 | Fire stations | 648 | 1.56 | 0.77 | 93% | 514 |
| Grand River Arena | Arenas and rinks | 2,688 | 1.14 | 0.96 | 66% | 487 |

## How sure is the weather adjustment?

Ontario's file has the same kind of facilities in hundreds of cities, which saw different winters in the same year. With year effects absorbing anything province-wide, the slope comes only from how each city's winter differed from the province's. Each city takes its degree days from one station within 30 km that is complete in every year, and errors are clustered by station, with a wild cluster bootstrap 95% interval:

| fit | slope | clustered error | 95% low | 95% high | facilities | clusters |
|---|---:|---:|---:|---:|---:|---:|
| Kitchener buildings, errors clustered by year | 0.76 | 0.10 | 0.62 | 0.90 | 56 | 4 |
| Ontario municipal buildings, facility effects only | 0.79 | 0.08 | 0.64 | 0.94 | 2913 | 44 |
| Ontario, facility and year effects | 0.17 | 0.33 | -0.44 | 0.80 | 2913 | 44 |

Without year effects Ontario agrees with Kitchener, but both rest on the same few years. With them the slope is 0.17 (-0.44 to 0.80): the differences between cities' winters are too small for the open data to measure the effect. Four clusters are also too few for the first row's interval to be trusted. So the open data cannot pin the slope down, and the table below shows how much that matters.

The main results, recomputed with other gas slopes (0 means no weather adjustment):

| gas slope | buildings' energy, 2022–2025 | energy above peers, GJ/yr | same top 10 as fitted |
|---|---:|---:|---:|
| 0.75 (fitted) | +0.7% | 25,725 | 10 |
| 0.00 | +1.1% | 25,418 | 10 |
| 0.40 | +0.9% | 25,578 | 10 |
| 1.00 | +0.6% | 25,839 | 10 |

Across slopes from 0 to 1 the buildings' energy changes by +0.6% to +1.1% over 2022–2025, energy above peers stays within 25,418–25,839 GJ a year, and the top 10 facilities are the same. Every facility is restated with the same yearly factor, so the peer ranking barely moves. The southwestern Ontario comparison uses reported energy in the same years and does not depend on the slope at all.

## Rising fastest (weather-normalized)

Change per year over 2022–2025, buildings with at least three years.

| facility | group | GJ/yr | change per year |
|---|---|---:|---:|
| The Boathouse | Other | 782 | +151.7% |
| Bridgeport Community Centre | Community centres and halls | 276 | +13.2% |
| Rockway Centre | Community centres and halls | 967 | +9.0% |
| Victoria Park Machine Shop | Works yards and repair | 156 | +8.3% |
| Huron Natural Area Comfort Station | Other | 76 | +7.8% |
| Lions Arena | Arenas and rinks | 3,330 | +7.4% |
| Kitchener Market | Other | 8,656 | +7.4% |
| 2 King St W | Offices | 1,165 | +7.1% |

## Water and wastewater sites

26 sites, 9,481 GJ a year: tracked by trend only, because their energy depends on pumped volume, which is not in the data.

| facility | GJ/yr | change per year |
|---|---:|---:|
| Harry Class Pool Pumphouse | 1,937 | +11.0% |
| Pumping Station 18 King | 1,141 | +1.8% |
| Pumping Station 16 Woolner Trail | 964 | +0.4% |
| Pumping Station 09 Victoria North | 812 | -3.4% |
| Pumping Station 22 Homer Watson | 498 | +1.8% |
| Pumping Station 12 Otterbein | 475 | +3.3% |
| Kiwanis Park Pool Pump House & Change Rooms | 460 | +3.8% |
| Pumping Station 13 Springmount | 397 | +3.3% |

## Data to check

Not ranked above, because the floor area moves between years by more than 10% or the intensity is more than three times (or under a third of) the peer median. These are more likely data errors than waste.

| facility | group | m² (median) | floor area range | GJ/m² | × peer median |
|---|---|---:|---:|---:|---:|
| Woodland Cemetery Office | Offices | 91 | 0% | 3.32 | 4.23 |
| Williamsburg Community Centre | Community centres and halls | 1,579 | 0% | 0.25 | 0.32 |

## Limitations

- Yearly totals only: no monthly or interval data, so weather effects and schedules can't be separated well.
- Floor area is as reported to the province. Errors there move intensity one-for-one.
- No occupancy, opening hours or equipment data, so peers are only roughly comparable.
