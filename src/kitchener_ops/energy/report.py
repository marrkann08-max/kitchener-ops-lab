"""Write ``reports/facility-energy.md``."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from ..data import store
from ..outputs import save_tables
from .benchmark import WATER, YEARS, benchmark, facility_summary, peer_group, trends
from .normalize import EXCLUDE_FROM_FIT, NORMAL_YEARS, weather_normalize
from .ontario import MIN_REGION_PEERS, compare, facilities
from .panel import fe_fit, panel


def _rows(df: pd.DataFrame, cols: list[tuple[str, str, str]]) -> list[str]:
    head = "| " + " | ".join(label for _, label, _ in cols) + " |"
    align = "|" + "|".join("---" if fmt == "s" else "---:" for _, _, fmt in cols) + "|"
    lines = [head, align]
    for _, r in df.iterrows():
        cells = []
        for c, _, fmt in cols:
            v = r[c]
            if not isinstance(v, str) and pd.isna(v):
                cells.append("")
            elif fmt == "s":
                cells.append(str(v))
            else:
                cells.append(format(int(round(v)) if fmt.endswith("d") else v, fmt))
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def ontario_section(ontario: pd.DataFrame, s: pd.DataFrame) -> tuple[list[str], dict[str, pd.DataFrame]]:
    """Kitchener's facilities against other municipalities' in southwestern Ontario."""
    f = facilities(ontario)
    groups, kit = compare(f)
    if groups.empty:
        return [], {}
    kit["check_data"] = s["check_data"].reindex(kit.index).fillna(False).astype(bool).to_numpy()
    kit["facility"] = kit["facility"].str.title()
    clean = kit[kit["regional_percentile"].notna() & ~kit["check_data"]]
    top = clean.sort_values("excess_gj", ascending=False).head(10)
    excess, total = clean["excess_gj"].sum(), clean["site_gj"].sum()
    above = (clean["regional_percentile"] > 0.5).mean()
    worst = groups.assign(gap=groups["Kitchener median"] / groups["regional median"]).sort_values("gap").index[-1]
    peers = f[~f["kitchener"] & (f["region"] == "N")]
    internal = s.loc[s["ranked"] & ~s["check_data"], "excess_gj"].sum()
    lines = [
        "## Against southwestern Ontario municipalities",
        "",
        f"The same provincial reports cover every municipality, so each Kitchener facility can also be placed among "
        f"{len(peers):,} municipal facilities from {peers.index.get_level_values(0).nunique()} other organizations "
        f"with postal codes starting in N (southwestern Ontario), over {min(YEARS)}–{max(YEARS)}. This uses reported "
        "site energy, not the weather-normalized figure above: peers in the same region and years saw about the same "
        f"weather, and Portfolio Manager's own normalized figure is missing for most of them. Groups need at least "
        f"{MIN_REGION_PEERS} regional peers; the top and bottom 2% of each group's intensities are trimmed as likely "
        "reporting errors.",
        "",
        *_rows(groups.reset_index(names="group"), [
            ("group", "group", "s"), ("regional peers", "regional peers", "d"), ("municipalities", "municipalities", "d"),
            ("regional median", "regional median GJ/m²", ".2f"), ("Ontario median", "Ontario median", ".2f"),
            ("Kitchener facilities", "Kitchener facilities", "d"), ("Kitchener median", "Kitchener median", ".2f"),
            ("excess GJ/yr", "Kitchener GJ/yr above regional median", ",.0f")]),
        "",
        f"{above:.0%} of the compared Kitchener facilities use more energy per m² than the regional median for their "
        f"type. The widest gap is {worst.lower()}. Together, the facilities above the regional median use about "
        f"{excess:,.0f} GJ a year more than it, {excess / total:.0%} of their energy, against {internal:,.0f} GJ "
        "measured against the City's own peer medians above. That is a gap to a benchmark, not a saving: some of it "
        "may be longer hours or heavier use, which the data cannot show, and only an audit can say what is avoidable.",
        "",
        "### Furthest above the regional median",
        "",
        *_rows(top, [("facility", "facility", "s"), ("group", "group", "s"), ("floor_area_m2", "m²", ",.0f"),
                     ("eui", "GJ/m²", ".2f"), ("regional_median", "regional median", ".2f"),
                     ("regional_percentile", "percentile in region", ".0%"), ("excess_gj", "GJ/yr above", ",.0f")]),
        "",
    ]
    return lines, {"energy_ontario_groups": groups, "energy_ontario_facilities": kit[[
        "facility", "group", "floor_area_m2", "site_gj", "eui", "regional_median", "regional_percentile", "excess_gj",
        "check_data"]]}


def headline(energy: pd.DataFrame, daily_weather: pd.DataFrame, is_building: pd.Series, slope: float | None = None) -> dict:
    """The numbers the conclusions rest on, for one gas slope."""
    e, _ = weather_normalize(energy, daily_weather, fit_on=is_building, gas_elasticity=slope)
    s = benchmark(facility_summary(e))
    ranked = s[s["ranked"] & ~s["check_data"]]
    b = e[peer_group(e["property_type"], e["facility"]) != WATER]
    every = b.groupby("pm_property_id")["year"].nunique()
    steady = b[b["pm_property_id"].isin(every[every == b["year"].nunique()].index)].groupby("year")["site_norm_gj"].sum()
    first, last = min(YEARS), max(YEARS)
    return {"steady_change": steady.get(last, np.nan) / steady.get(first, np.nan) - 1,
            "excess_gj": ranked["excess_gj"].sum(), "top10": set(ranked["excess_gj"].nlargest(10).index)}


def sensitivity(energy: pd.DataFrame, daily_weather: pd.DataFrame, is_building: pd.Series, fitted: float,
                slopes=(0.0, 0.4, 1.0)) -> pd.DataFrame:
    base = headline(energy, daily_weather, is_building)
    rows = {}
    for label, slope in [(f"{fitted:.2f} (fitted)", None)] + [(f"{x:.2f}", x) for x in slopes]:
        h = base if slope is None else headline(energy, daily_weather, is_building, slope)
        rows[label] = {"change in buildings' energy": h["steady_change"], "energy above peers, GJ/yr": h["excess_gj"],
                       "same top 10 as fitted": len(h["top10"] & base["top10"])}
    return pd.DataFrame(rows).T


def weather_check(p: pd.DataFrame, n_boot: int = 999) -> pd.DataFrame:
    """The gas slope three ways: Kitchener by year, Ontario without and with year effects."""
    kit = p[p["organization"].astype(str).str.strip().str.lower() == "city of kitchener"]
    fits = {
        "Kitchener buildings, errors clustered by year": fe_fit(kit, "natural_gas_gj", "hdd", "year", False, n_boot=n_boot),
        "Ontario municipal buildings, facility effects only": fe_fit(p, "natural_gas_gj", "hdd", "station", False,
                                                                     n_boot=n_boot),
        "Ontario, facility and year effects": fe_fit(p, "natural_gas_gj", "hdd", "station", True, n_boot=n_boot),
    }
    return pd.DataFrame(fits).T


def build_report(energy: pd.DataFrame, daily_weather: pd.DataFrame, ontario: pd.DataFrame | None = None,
                 places: pd.DataFrame | None = None, monthly: pd.DataFrame | None = None,
                 n_boot: int = 999) -> tuple[str, dict[str, pd.DataFrame]]:
    is_building = peer_group(energy["property_type"], energy["facility"]) != WATER
    e, info = weather_normalize(energy, daily_weather, fit_on=is_building)
    s = benchmark(facility_summary(e)).join(trends(e))
    norm, gas, elec, dd = info["normal"], info["gas"], info["electricity"], info["degree_days"]
    first, last = min(YEARS), max(YEARS)

    buildings = e.assign(group=s["group"].reindex(e["pm_property_id"]).to_numpy())
    buildings = buildings[buildings["group"] != WATER]
    by_year = buildings.groupby("year").agg(reported=("site_energy_gj", "sum"), normalized=("site_norm_gj", "sum"),
                                            facilities=("pm_property_id", "nunique"))
    by_year["hdd"] = dd["hdd"].reindex(by_year.index)
    # Facilities reporting every year, so the total is not moved by facilities joining or leaving.
    steady_ids = buildings.groupby("pm_property_id")["year"].nunique()
    steady_ids = steady_ids[steady_ids == buildings["year"].nunique()].index
    steady = buildings[buildings["pm_property_id"].isin(steady_ids)].groupby("year")["site_norm_gj"].sum()
    steady_change = steady.loc[last] / steady.loc[first] - 1 if {first, last} <= set(steady.index) else np.nan

    ranked = s[s["ranked"] & ~s["check_data"]]
    groups = ranked.groupby("group").agg(facilities=("eui", "size"), median_eui=("eui", "median"),
                                         low=("eui", "min"), high=("eui", "max"), excess=("excess_gj", "sum"))
    groups = groups.sort_values("facilities", ascending=False)
    top = ranked.sort_values("excess_gj", ascending=False).head(12)
    excess_total = ranked["excess_gj"].sum()
    ranked_total = ranked["site_norm_gj"].sum()
    rising = s[s["trend_per_year"].notna() & (s["group"] != WATER)].sort_values("trend_per_year", ascending=False)
    water = s[s["group"] == WATER].sort_values("site_norm_gj", ascending=False)
    checks = s[s["check_data"]].sort_values("ratio_to_peers", ascending=False)
    ontario_lines, ontario_tables = ontario_section(ontario, s) if ontario is not None else ([], {})
    sens = sensitivity(energy, daily_weather, is_building, gas.value)
    check_lines, check_tables = [], {"energy_weather_sensitivity": sens}
    if ontario is not None and places is not None and monthly is not None:
        wc = weather_check(panel(ontario, places, monthly), n_boot=n_boot)
        check_tables["energy_weather_check"] = wc
        fe = wc.iloc[2]
        check_lines = [
            "Ontario's file has the same kind of facilities in hundreds of cities, which saw different winters in the "
            "same year. With year effects absorbing anything province-wide, the slope comes only from how each city's "
            "winter differed from the province's. Each city takes its degree days from one station within "
            "30 km that is complete in every year, and errors are clustered by station, with a wild cluster "
            "bootstrap 95% interval:",
            "",
            *_rows(wc.reset_index(names="fit"), [("fit", "fit", "s"), ("slope", "slope", ".2f"),
                                                 ("se_clustered", "clustered error", ".2f"), ("low", "95% low", ".2f"),
                                                 ("high", "95% high", ".2f"), ("facilities", "facilities", "d"),
                                                 ("clusters", "clusters", "d")]),
            "",
            f"Without year effects Ontario agrees with Kitchener, but both rest on the same few years. With them the "
            f"slope is {fe['slope']:.2f} ({fe['low']:.2f} to {fe['high']:.2f}): the differences between cities' "
            "winters are too small for the open data to measure the effect. Four clusters are also too few for the "
            "first row's interval to be trusted. So the open data cannot pin the slope down, and the table below shows "
            "how much that matters.",
            "",
        ]
    span = f"buildings' energy, {min(YEARS)}–{max(YEARS)}"
    chg, exc = sens["change in buildings' energy"].astype(float), sens["energy above peers, GJ/yr"].astype(float)
    weather_lines = [
        "## How sure is the weather adjustment?",
        "",
        *check_lines,
        "The main results, recomputed with other gas slopes (0 means no weather adjustment):",
        "",
        *_rows(sens.reset_index(names="slope"), [("slope", "gas slope", "s"),
                                                 ("change in buildings' energy", span, "+.1%"),
                                                 ("energy above peers, GJ/yr", "energy above peers, GJ/yr", ",.0f"),
                                                 ("same top 10 as fitted", "same top 10 as fitted", "d")]),
        "",
        f"Across slopes from 0 to 1 the buildings' energy changes by {chg.min():+.1%} to {chg.max():+.1%} over "
        f"{min(YEARS)}–{max(YEARS)}, energy above peers stays within {exc.min():,.0f}–{exc.max():,.0f} GJ a year, and "
        + ("the top 10 facilities are the same. " if sens["same top 10 as fitted"].min() == 10 else
           f"at least {int(sens['same top 10 as fitted'].min())} of the top 10 facilities stay the same. ")
        + "Every facility "
        "is restated with the same yearly factor, so the peer ranking barely moves. The southwestern Ontario "
        "comparison uses reported energy in the same years and does not depend on the slope at all.",
        "",
    ]

    out = [
        "# Facility energy benchmarking",
        "",
        f"Generated {dt.date.today().isoformat()} by `kops energy`. Source: Ontario's Broader Public Sector energy "
        f"reports for City of Kitchener facilities, {int(e['year'].min())} to {int(e['year'].max())}, and daily "
        "weather at the Kitchener-Waterloo airport.",
        "",
        "## Method",
        "",
        f"- **Weather.** Each year's gas is restated at the {NORMAL_YEARS.start}–{NORMAL_YEARS.stop - 1} normal of "
        f"{norm['hdd']:,.0f} heating degree days, and electricity at {norm['cdd']:,.0f} cooling degree days. "
        f"Within facilities, gas rises {gas.value:.2f}% for each 1% more heating degree days and electricity "
        f"{elec.value:.2f}% for each 1% more cooling degree days. {', '.join(map(str, EXCLUDE_FROM_FIT))} is left "
        "out of the fit and the benchmarks because COVID closures were still lowering use.",
        f"- **That slope is uncertain.** Every facility shares one weather record, so the {gas.n} building-years "
        f"carry only {gas.years} distinct degree-day values. Any city-wide change in those years looks like weather, "
        f"and the conventional error (± {gas.se:.2f}) is not meaningful. See *How sure is the weather adjustment?* "
        "below: the conclusions here barely depend on it.",
        f"- **Peers.** Each facility's normalized energy per m², averaged over {first}–{last}, is compared with the "
        "median of its peer group. Groups with fewer than four facilities, and water and wastewater sites (whose "
        "energy follows flow, not floor area), are not ranked.",
        "- **Energy above peers** is (intensity − peer median) × floor area. It is a first screen for audits, not a "
        "saving: a facility can be above its peers for good reasons (a pool, longer hours, more users).",
        "",
        "## City buildings, year by year",
        "",
        *_rows(by_year.reset_index(), [("year", "year", "d"), ("facilities", "facilities", "d"),
                                       ("hdd", "heating degree days", ",.0f"), ("reported", "reported GJ", ",.0f"),
                                       ("normalized", "weather-normalized GJ", ",.0f")]),
        "",
        f"For the {len(steady_ids)} buildings that reported every year, weather-normalized energy changed "
        f"{steady_change:+.1%} from {first} to {last}.",
        "",
        "## Peer groups",
        "",
        *_rows(groups.reset_index(), [("group", "group", "s"), ("facilities", "facilities", "d"),
                                      ("median_eui", "median GJ/m²", ".2f"), ("low", "lowest", ".2f"),
                                      ("high", "highest", ".2f"), ("excess", "energy above peers, GJ/yr", ",.0f")]),
        "",
        f"The ranked facilities above their peer median use about {excess_total:,.0f} GJ a year more than it, "
        f"{excess_total / ranked_total:.0%} of their energy. That is a gap to a benchmark, not an estimate of savings.",
        "",
        "## Largest energy above peers",
        "",
        *_rows(top, [("facility", "facility", "s"), ("group", "group", "s"), ("floor_area_m2", "m²", ",.0f"),
                     ("eui", "GJ/m²", ".2f"), ("ratio_to_peers", "× peer median", ".2f"),
                     ("excess_gj", "GJ/yr above peers", ",.0f"), ("trend_per_year", "trend per year", "+.1%")]),
        "",
        *ontario_lines,
        *weather_lines,
        "## Rising fastest (weather-normalized)",
        "",
        f"Change per year over {first}–{last}, buildings with at least three years.",
        "",
        *_rows(rising.head(8), [("facility", "facility", "s"), ("group", "group", "s"),
                                ("site_norm_gj", "GJ/yr", ",.0f"), ("trend_per_year", "change per year", "+.1%")]),
        "",
        "## Water and wastewater sites",
        "",
        f"{len(water)} sites, {water['site_norm_gj'].sum():,.0f} GJ a year: tracked by trend only, because their "
        "energy depends on pumped volume, which is not in the data.",
        "",
        *_rows(water.head(8), [("facility", "facility", "s"), ("site_norm_gj", "GJ/yr", ",.0f"),
                               ("trend_per_year", "change per year", "+.1%")]),
        "",
        "## Data to check",
        "",
        "Not ranked above, because the floor area moves between years by more than 10% or the intensity is more "
        "than three times (or under a third of) the peer median. These are more likely data errors than waste.",
        "",
        *_rows(checks, [("facility", "facility", "s"), ("group", "group", "s"), ("floor_area_m2", "m² (median)", ",.0f"),
                        ("area_change", "floor area range", ".0%"), ("eui", "GJ/m²", ".2f"),
                        ("ratio_to_peers", "× peer median", ".2f")]),
        "",
        "## Limitations",
        "",
        "- Yearly totals only: no monthly or interval data, so weather effects and schedules can't be separated well.",
        "- Floor area is as reported to the province. Errors there move intensity one-for-one.",
        "- No occupancy, opening hours or equipment data, so peers are only roughly comparable.",
        "",
    ]
    cols = ["facility", "group", "floor_area_m2", "site_norm_gj", "eui", "peer_median_eui", "ratio_to_peers", "excess_gj",
            "trend_per_year", "ranked", "check_data"]
    return "\n".join(out), {"energy_benchmark": s[cols], "energy_by_year": by_year, **ontario_tables, **check_tables}


def write_report(path: Path = Path("reports/facility-energy.md")) -> Path:
    text, tables = build_report(store.load("facility_energy"), store.load("weather_daily"),
                                store.load("ontario_municipal_energy"), store.load("ontario_places"),
                                store.load("ontario_climate_monthly"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    save_tables(tables, path.parent / "data")
    return path
