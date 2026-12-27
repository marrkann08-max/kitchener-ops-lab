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
        f"type. The widest gap is {worst.lower()}. Bringing every facility above the regional median down to it "
        f"would save about {excess:,.0f} GJ a year, {excess / total:.0%} of their energy, against {internal:,.0f} GJ "
        "measured against the City's own peer medians above. Some of the gap may be longer hours or heavier use, "
        "which the data cannot show.",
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


def build_report(energy: pd.DataFrame, daily_weather: pd.DataFrame,
                 ontario: pd.DataFrame | None = None) -> tuple[str, dict[str, pd.DataFrame]]:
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
        f"Within facilities, gas rises {gas.value:.2f}% for each 1% more heating degree days (± {gas.se:.2f}, "
        f"{gas.n} building-years) and electricity {elec.value:.2f}% for each 1% more cooling degree days "
        f"(± {elec.se:.2f}). {', '.join(map(str, EXCLUDE_FROM_FIT))} is left out of the fit and the benchmarks "
        "because COVID closures were still lowering use.",
        "- **Weather is yearly.** Degree days are the same for every facility in a year, so these sensitivities "
        "come from a few years and any city-wide change in those years. Monthly meter data would pin them down.",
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
        f"Bringing every ranked facility above its peer median down to that median would save about "
        f"{excess_total:,.0f} GJ a year, {excess_total / ranked_total:.0%} of those facilities' energy.",
        "",
        "## Largest energy above peers",
        "",
        *_rows(top, [("facility", "facility", "s"), ("group", "group", "s"), ("floor_area_m2", "m²", ",.0f"),
                     ("eui", "GJ/m²", ".2f"), ("ratio_to_peers", "× peer median", ".2f"),
                     ("excess_gj", "GJ/yr above peers", ",.0f"), ("trend_per_year", "trend per year", "+.1%")]),
        "",
        *ontario_lines,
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
    return "\n".join(out), {"energy_benchmark": s[cols], "energy_by_year": by_year, **ontario_tables}


def write_report(path: Path = Path("reports/facility-energy.md")) -> Path:
    text, tables = build_report(store.load("facility_energy"), store.load("weather_daily"),
                                store.load("ontario_municipal_energy"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    save_tables(tables, path.parent / "data")
    return path
