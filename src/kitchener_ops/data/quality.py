"""Data quality report: what each source covers, and the problems a model would trip over."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import contracts, store
from .sources import SOURCES

REPORT = Path("reports") / "data-quality.md"


def pct(n: float, d: float) -> str:
    return f"{100 * n / d:.1f}%" if d else "n/a"


def date_span(s: pd.Series) -> str:
    s = pd.to_datetime(s, errors="coerce", utc=True).dropna()
    return f"{s.min():%Y-%m-%d} to {s.max():%Y-%m-%d}" if len(s) else "no dates"


def missing_days(s: pd.Series) -> tuple[int, list[str]]:
    """Calendar days inside the series' range with no records, and the longest such gaps."""
    days = pd.to_datetime(s, errors="coerce", utc=True).dropna().dt.tz_convert("America/Toronto").dt.normalize()
    if days.empty:
        return 0, []
    full = pd.date_range(days.min(), days.max(), freq="D", tz="America/Toronto")
    gaps = full.difference(pd.DatetimeIndex(days.unique()))
    runs, start, prev = [], None, None
    for d in gaps:
        if start is None or (d - prev).days > 1:
            if start is not None:
                runs.append((start, prev))
            start = d
        prev = d
    if start is not None:
        runs.append((start, prev))
    runs.sort(key=lambda r: (r[1] - r[0]).days, reverse=True)
    return len(gaps), [f"{a:%Y-%m-%d} to {b:%Y-%m-%d} ({(b - a).days + 1} days)" for a, b in runs[:3]]


def top(s: pd.Series, n: int = 5) -> str:
    vc = s.fillna("(blank)").value_counts()
    return ", ".join(f"{k} {pct(v, len(s))}" for k, v in vc.head(n).items())


def check_contact_centre(df: pd.DataFrame) -> list[str]:
    out = [f"Requests: {len(df):,}, created {date_span(df['CREATE_DATE'])}.",
           f"Duplicate request IDs: {df['REQUESTID'].duplicated().sum():,}.",
           f"Channel: {top(df['CHANNEL'])}.",
           f"Top divisions: {top(df['DIVISION'])}.",
           f"No location (generic): {pct((df['GENERIC_LOCATION'] == 'Y').sum(), len(df))}."]
    n, runs = missing_days(df["CREATE_DATE"])
    out.append(f"Days with no requests at all: {n:,}" + (f"; longest gaps: {'; '.join(runs)}." if runs else "."))
    local = pd.to_datetime(df["CREATE_DATE"], utc=True).dt.tz_convert("America/Toronto")
    per_year = local.dt.year.value_counts().sort_index()
    out.append("Requests per year: " + ", ".join(f"{y}: {c:,}" for y, c in per_year.items()) +
               f". The first and last months are partial (data runs {local.min():%Y-%m-%d} to {local.max():%Y-%m-%d}), "
               "so models must not treat them as full months.")
    email = pd.crosstab(local.dt.year, df["CHANNEL"], normalize="index").get("e-mail In")
    if email is not None:
        out.append("Share of requests by email: " + ", ".join(f"{y}: {v:.1%}" for y, v in email.items()) + ".")
    return out


def check_breaks(breaks: pd.DataFrame, mains: pd.DataFrame | None) -> list[str]:
    out = [f"Breaks: {len(breaks):,}, {date_span(breaks['INCIDENT_DATE'])}.",
           f"Break type: {top(breaks['BREAK_TYPE'])}.",
           f"Apparent cause: {top(breaks['BREAK_APPARENT_CAUSE'])}.",
           f"Missing install year on the broken asset: {pct(breaks['ASSET_YEAR_INSTALLED'].isna().sum(), len(breaks))}."]
    years = pd.to_datetime(breaks["INCIDENT_DATE"], utc=True).dt.year
    decade = (years // 10 * 10).value_counts().sort_index()
    out.append("Breaks per decade: " + ", ".join(f"{int(d)}s: {c:,}" for d, c in decade.items()) +
               ". Uneven counts by decade usually mean uneven record keeping, not only more breaks.")
    if mains is not None:
        main_breaks = breaks[breaks["BREAK_TYPE"].astype(str).str.upper() == "MAIN"]
        linked = main_breaks["ASSETID"].isin(mains["WATMAINID"])
        out.append(f"Main breaks whose ASSETID matches a pipe in today's inventory: {linked.sum():,} of "
                   f"{len(main_breaks):,} ({pct(linked.sum(), len(main_breaks))}). Unmatched breaks are mostly on "
                   "pipes since replaced or abandoned, so a model trained only on today's pipes sees survivors.")
    return out


def check_mains(df: pd.DataFrame) -> list[str]:
    inst = pd.to_datetime(df["INSTALLATION_DATE"], utc=True, errors="coerce")
    now = pd.Timestamp.now(tz="UTC")
    unrated = int((df["CRITICALITY"] <= 0).sum())
    return [f"Pipes: {len(df):,}; status: {top(df['STATUS'])}.",
            f"Material: {top(df['MATERIAL'], 6)}.",
            f"Installed {date_span(inst)}; missing install date: {pct(inst.isna().sum(), len(df))}; "
            f"install date in the future: {(inst > now).sum():,}.",
            f"Condition score of -1 (a placeholder for not scored): {(df['CONDITION_SCORE'] < 0).sum():,} "
            f"({pct((df['CONDITION_SCORE'] < 0).sum(), len(df))}); real scores run "
            f"{df.loc[df['CONDITION_SCORE'] >= 0, 'CONDITION_SCORE'].min()} to {df['CONDITION_SCORE'].max()}. "
            "Treat placeholders as missing, not as the worst score.",
            f"Criticality of -1 or 0 (not rated): {unrated:,} ({pct(unrated, len(df))})."]


def check_weather(df: pd.DataFrame, freq: str) -> list[str]:
    t = pd.to_datetime(df["LOCAL_DATE"])
    expected = pd.date_range(t.min(), t.max(), freq=freq)
    out = [f"Observations: {len(df):,}, {t.min():%Y-%m-%d} to {t.max():%Y-%m-%d}; "
           f"coverage {pct(t.nunique(), len(expected))} of expected {'hours' if freq == 'h' else 'days'}."]
    for col in ["TEMP", "MEAN_TEMPERATURE", "MIN_TEMPERATURE", "TOTAL_PRECIPITATION", "PRECIP_AMOUNT", "SNOW_ON_GROUND"]:
        if col in df:
            out.append(f"{col} missing: {pct(df[col].isna().sum(), len(df))}.")
    if "CLIMATE_IDENTIFIER" in df and df["CLIMATE_IDENTIFIER"].nunique() > 1:
        spans = df.groupby("CLIMATE_IDENTIFIER")["LOCAL_DATE"].agg(["min", "max"]).sort_values("min")
        out.append("Stations used: " + "; ".join(f"{i} {r['min']:%Y-%m-%d} to {r['max']:%Y-%m-%d}"
                                                for i, r in spans.iterrows()) + ".")
    return out


def check_energy(df: pd.DataFrame) -> list[str]:
    per_year = df.groupby("year")["facility"].nunique()
    eui = df["site_energy_gj"] / df["floor_area_m2"]
    out = ["Facilities reported per year: " + ", ".join(f"{y}: {n}" for y, n in per_year.items()) + ".",
           f"Facilities present in every year: {(df.groupby('facility')['year'].nunique() == df['year'].nunique()).sum()}.",
           f"Rows with no site energy: {df['site_energy_gj'].isna().sum() + (df['site_energy_gj'] == 0).sum()}; "
           f"no floor area: {df['floor_area_m2'].isna().sum() + (df['floor_area_m2'] == 0).sum()}.",
           f"Property types: {top(df['property_type'], 6)}.",
           f"Site energy intensity (GJ/m2): median {eui.median():.2f}, 95th percentile {eui.quantile(0.95):.2f}, "
           f"max {eui.max():.2f}. Very high values often mean a wrong floor area, not a wasteful building."]
    return out


def check_normalized_energy(df: pd.DataFrame) -> list[str]:
    per_year = df.groupby("year")["facility"].nunique()
    return ["Facilities per year: " + ", ".join(f"{y}: {n}" for y, n in per_year.items()) + ".",
            f"Missing weather-normalized intensity: {pct(df['intensity_ewh_per_hdd_sqft'].isna().sum(), len(df))}.",
            "Facility names differ from the 2021+ files, so linking the two periods needs a name match."]


def check_generic(df: pd.DataFrame) -> list[str]:
    nulls = df.isna().mean().sort_values(ascending=False)
    worst = ", ".join(f"{c} {v:.0%}" for c, v in nulls.head(4).items() if v > 0)
    return [f"Rows: {len(df):,}; columns: {len(df.columns)}." + (f" Most-missing columns: {worst}." if worst else "")]


def contract_section(loaded: dict[str, pd.DataFrame], data_dir: Path = store.DATA_DIR) -> list[str]:
    """One row per source: its contract, its latest date, and whether it matches the reference data."""
    status = store.verify(data_dir).set_index("source")["status"]
    rows = ["## Contracts and freshness", "",
            "Each source is checked against a contract for the columns the models read: type, missing values, "
            "plausible range and uniqueness (`src/kitchener_ops/data/contracts.py`). *Matches published data* compares "
            "it with `data/manifest.json`, the data the published results were built from.", "",
            "| Source | Contract | Latest date in data | Matches published data |", "| --- | --- | --- | --- |"]
    for name in SOURCES:
        if name not in loaded:
            rows.append(f"| `{name}` | not downloaded | | {status.get(name, '')} |")
            continue
        df = loaded[name]
        problems = contracts.check(name, df)
        dates = [c.name for c in contracts.CONTRACTS[name].columns if c.kind == "datetime" and c.name in df]
        years = [c for c in ("year", "LOCAL_YEAR") if c in df]
        latest = (str(df[dates[0]].max())[:10] if dates else f"year {int(df[years[0]].max())}" if years
                  else "current inventory")
        verdict = "passes" if not problems else "**fails**: " + "; ".join(problems)
        rows.append(f"| `{name}` | {verdict} | {latest} | {status.get(name, '')} |")
    return rows


def build_report(data_dir: Path = store.DATA_DIR) -> str:
    manifest = store.read_manifest(data_dir)
    loaded = {n: store.load(n, data_dir) for n in SOURCES if store.raw_path(n, data_dir).exists()}
    lines = ["# Data quality report", "",
             "Generated by `kops check` from the cached downloads. Re-run after `kops fetch --force` to refresh.", "",
             "| Source | Publisher | Rows | Retrieved | Licence |", "| --- | --- | ---: | --- | --- |"]
    for name, s in SOURCES.items():
        m = manifest.get(name, {})
        lines.append(f"| `{name}` | {s.publisher} | {m.get('rows', 0):,} | {m.get('retrieved_at', 'not fetched')[:10]} | "
                     f"[{s.licence['name']}]({s.licence['url']}) |")
    lines += ["", *contract_section(loaded, data_dir)]
    checks = {
        "contact_centre_requests": lambda d: check_contact_centre(d),
        "water_main_breaks": lambda d: check_breaks(d, loaded.get("water_mains")),
        "water_mains": check_mains,
        "weather_daily": lambda d: check_weather(d, "D"),
        "weather_hourly": lambda d: check_weather(d, "h"),
        "facility_energy": check_energy,
        "facility_energy_2011_2020": check_normalized_energy,
    }
    for name, df in loaded.items():
        lines += ["", f"## {SOURCES[name].title}", "", *[f"- {x}" for x in check_generic(df)],
                  *[f"- {x}" for x in checks.get(name, lambda d: [])(df)]]
    lines += ["", "## Attribution", ""] + sorted({f"- {s.licence['attribution']}." for s in SOURCES.values()})
    return "\n".join(lines) + "\n"


def write_report(path: Path = REPORT, data_dir: Path = store.DATA_DIR) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_report(data_dir), encoding="utf-8")
    return path
