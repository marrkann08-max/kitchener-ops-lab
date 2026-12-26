# Facility energy benchmarking

Generated 2026-12-26 by `kops energy`. Source: Ontario's Broader Public Sector energy reports for City of Kitchener facilities, 2021 to 2025, and daily weather at the Kitchener-Waterloo airport.

## Method

- **Weather.** Each year's gas is restated at the 1996–2025 normal of 4,081 heating degree days, and electricity at 216 cooling degree days. Within facilities, gas rises 0.75% for each 1% more heating degree days (± 0.20, 224 building-years) and electricity 0.14% for each 1% more cooling degree days (± 0.09). 2021 is left out of the fit and the benchmarks because COVID closures were still lowering use.
- **Weather is yearly.** Degree days are the same for every facility in a year, so these sensitivities come from a few years and any city-wide change in those years. Monthly meter data would pin them down.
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
| Community centres and halls | 18 | 0.76 | 0.50 | 1.59 | 2,336 |
| Arenas and rinks | 7 | 1.13 | 0.90 | 1.51 | 4,936 |
| Fire stations | 7 | 1.42 | 1.16 | 1.61 | 265 |
| Culture (arts, museums, libraries) | 6 | 0.67 | 0.50 | 0.91 | 3,294 |
| Pools | 6 | 1.92 | 0.79 | 3.35 | 6,228 |
| Offices | 5 | 0.78 | 0.50 | 1.20 | 4,608 |

Bringing every ranked facility above its peer median down to that median would save about 21,666 GJ a year, 13% of those facilities' energy.

## Largest energy above peers

| facility | group | m² | GJ/m² | × peer median | GJ/yr above peers | trend per year |
|---|---|---:|---:|---:|---:|---:|
| Kitchener City Hall | Offices | 20,130 | 1.20 | 1.22 | 4,415 | +1.2% |
| Forest Heights Pool And Library | Pools | 2,686 | 3.35 | 1.75 | 3,839 | -7.9% |
| Centre In The Square | Culture (arts, museums, libraries) | 13,239 | 0.91 | 1.36 | 3,231 | -0.9% |
| Sportsworld Arena | Arenas and rinks | 7,417 | 1.51 | 1.34 | 2,821 | -4.3% |
| Grand River Recreation Complex | Pools | 2,271 | 2.96 | 1.54 | 2,367 | +0.5% |
| Activa Sportsplex | Arenas and rinks | 10,283 | 1.32 | 1.17 | 2,010 | +1.0% |
| Doon Valley Golf Club House | Community centres and halls | 1,085 | 1.59 | 2.09 | 899 | -1.5% |
| Rockway Golf Club House | Community centres and halls | 1,405 | 1.12 | 1.47 | 499 | -0.6% |
| Williamsburg Cemetery: Office & Maint. And Dedication Centre & Crematorium | Community centres and halls | 603 | 1.28 | 1.68 | 311 | -3.3% |
| Victoria Hills Community Centre | Community centres and halls | 1,521 | 0.93 | 1.23 | 263 | -0.3% |
| Mill Courtland Community Centre | Community centres and halls | 929 | 1.01 | 1.32 | 229 | +0.9% |
| 2 King St W | Offices | 994 | 1.17 | 1.20 | 193 | +7.1% |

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
| Woodland Cemetery Office | Offices | 91 | 0% | 3.32 | 3.39 |
| Williamsburg Community Centre | Community centres and halls | 1,579 | 0% | 0.25 | 0.32 |

## Limitations

- Yearly totals only: no monthly or interval data, so weather effects and schedules can't be separated well.
- Floor area is as reported to the province. Errors there move intensity one-for-one.
- No occupancy, opening hours or equipment data, so peers are only roughly comparable.
