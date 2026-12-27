"""Backtest the break risk model and write ``reports/water-main-risk.md``."""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from ..data import store
from ..outputs import save_tables
from .context import STATIC, ablation
from .features import FEATURES
from .model import (
    FIRST_CUTOFF,
    SCORES,
    WINDOW_YEARS,
    BreakRateModel,
    backtest,
    bootstrap_capture,
    capture,
    paired_bootstrap,
    score_table,
    snapshots,
)
from .network import main_breaks, pipes, street_names
from .survivorship import ghost_pipes, with_ghosts

TEST_CUTOFFS = (2012, 2015, 2018, 2021, 2024)
DETAILED = 2  # full tables for the latest windows; the rest are summarised
# Boloukasli Ahmadgourabi & Dziedzic (2024), Eng. Proc. 69(1), 13: train to 2017, test 2018-2023, per pipe.
PAPER = {"cutoff": 2018, "window": 6, "ap": {"LightGBM": 0.40, "XGBoost": 0.34}}
PAPER_CITATION = ("Boloukasli Ahmadgourabi and Dziedzic (Engineering Proceedings 69(1), 13, 2024, "
                  "doi:10.3390/engproc2024069013)")


def paper_comparison(P: pd.DataFrame, B: pd.DataFrame) -> pd.DataFrame:
    """Per-pipe scores on the published split: did each pipe break at least once in the test window?"""
    test = backtest(P, B, (PAPER["cutoff"],), window_years=PAPER["window"])[PAPER["cutoff"]]
    y, prevalence = test["broke"], test["broke"].mean()
    rows = {SCORES[k]: {"AUC-PR": average_precision_score(y, test[k]), "ROC AUC": roc_auc_score(y, test[k])} for k in SCORES}
    out = pd.DataFrame(rows).T
    out["× random"] = out["AUC-PR"] / prevalence
    out.attrs.update(pipes=len(test), prevalence=prevalence, breaks=int(test["future_breaks"].sum()))
    return out


def _table(df: pd.DataFrame, pct=(), dec2=(), dec0=()) -> str:
    cols = list(df.columns)
    lines = ["| | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for idx, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if isinstance(v, str):
                cells.append(v)
            elif c in pct:
                cells.append(f"{v:.1%}")
            elif c in dec2:
                cells.append(f"{v:.3f}")
            elif c in dec0:
                cells.append(f"{v:,.0f}")
            else:
                cells.append(f"{v:,.1f}")
        lines.append(f"| {idx} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def by_segment(df: pd.DataFrame, scores=()) -> pd.DataFrame:
    """Sum pipes into road segments, the unit a renewal project would replace."""
    agg = {"length_m": "sum", "future_breaks": "sum", **{c: "sum" for c in scores}}
    return df.groupby("segment", observed=True).agg(agg)


def importance(model: BreakRateModel, test: pd.DataFrame, n_repeats: int = 5, seed: int = 0) -> pd.Series:
    """Drop in top-10%-km capture when each feature is shuffled (bigger means it matters more)."""
    rng = np.random.default_rng(seed)
    base = capture(test.assign(s=model.expected_breaks(test)), "s", (0.10,))[0.10]
    out = {}
    for f in FEATURES:
        drops = []
        for _ in range(n_repeats):
            shuffled = test.copy()
            shuffled[f] = test[f].to_numpy()[rng.permutation(len(test))]
            drops.append(base - capture(test.assign(s=model.expected_breaks(shuffled)), "s", (0.10,))[0.10])
        out[f] = float(np.mean(drops))
    return pd.Series(out).sort_values(ascending=False)


def capture_curve(test: pd.DataFrame, steps: int = 100) -> pd.DataFrame:
    """Share of breaks caught against share of network length, for every ranking."""
    fractions = [i / steps for i in range(steps + 1)]
    return pd.DataFrame({col: capture(test, col, fractions) for col in SCORES}, index=pd.Index(fractions, name="network_share"))


def context_section(abl: pd.DataFrame) -> list[str]:
    """Words for the context ablation, from its numbers."""
    base = abl.loc["current features", "mean"]
    diff = (abl["mean"] - base).drop("current features")
    best, spread = diff.idxmax(), abl.drop(columns="mean").loc["current features"]
    latest = [c for c in abl.columns if c != "mean"][-1]
    today = [f"+ {c}" for c in STATIC + ["pressure_psi"] if f"+ {c}" in abl.index]
    late = (abl.loc[today, latest] - abl.loc["current features", latest]) * 100
    verdict = (f"None of them raises mean capture: the best, {best.lstrip('+ ')}, "
               f"changes it by {diff.max() * 100:+.1f} points, and "
               f"all six together by {diff['+ all six'] * 100:+.1f}. Window-to-window movement for the current model alone is "
               f"{(spread.max() - spread.min()) * 100:.1f} points, so these differences are noise." if diff.max() <= 0.005 else
               f"{best.lstrip('+ ')} raises mean capture by {diff.max() * 100:+.1f} points; all six together "
               f"change it by {diff['+ all six'] * 100:+.1f}.")
    return [
        "### Pressure, traffic and service connections",
        "",
        "Kitchener also publishes static pressure at every hydrant, traffic counts and truck and bus routes for each "
        "road segment, and every service pipe with its main and install date. Each is a known break driver in the "
        "literature, so each was added to the model, one at a time and all together, on the same test windows "
        "(share of breaks in the riskiest 10% of network length). Each snapshot only sees services and hydrants "
        "installed before it and traffic counts made in earlier years. Pressure readings are all dated 2025–2026, "
        "so they are today's values, as are truck routes, bus routes and road class, which have no history; the "
        f"latest window ({latest}) is the fairest test for those:",
        "",
        _table(abl.rename(columns=str), pct=[str(c) for c in abl.columns]),
        "",
        verdict + (f" In the latest window, today's-value features change capture by {late.min():+.1f} to "
                   f"{late.max():+.1f} points. " if len(late) else " ")
        + "Past breaks, breaks nearby, material and age already carry what these layers know, so the "
        "model keeps its current features. Soil was also checked: the provincial soil survey maps 82% of Kitchener's "
        "pipe length as \"urban\" with no soil class, and the surficial geology map is not under an open licence.",
        "",
    ]


def survivorship_section(sv: pd.DataFrame, n_ghosts: int) -> list[str]:
    """Words for the survivors-only inventory check, from its numbers."""
    width = (sv["high"] - sv["low"]) * 100
    first, last = sv.index[0], sv.index[-1]
    change = (sv["trained with ghost pipes"] - sv["capture"]) * 100
    show = sv.assign(**{"capture range": [f"{lo:.0%}–{hi:.0%}" for lo, hi in zip(sv["low"], sv["high"])]})
    show = show[["breaks on today's pipes", "breaks not on today's pipes", "capture", "capture range",
                 "trained with ghost pipes"]]
    mixed = change.min() < 0 < change.max()
    return [
        "### Pipes that are no longer in the inventory",
        "",
        "The open inventory lists only mains in service today. Its schema has an ABANDONED status, but no abandoned "
        "mains are published. A main that broke often and was replaced is missing from every past snapshot, so the "
        "older test windows lose breaks, and training sees a safer network than existed. Two checks:",
        "",
        "- **Bounds.** Breaks that cannot be matched to a pipe in today's inventory could not be scored. Counting "
        "every one as missed gives the low end of the capture range; counting every one as caught gives the high end.",
        f"- **Ghost pipes.** Break records keep the asset ID, and often the material, size and install year, of "
        f"{n_ghosts} mains that are gone now. They were rebuilt (length set to the median for their material) and "
        "added to training only, kept in service until the end of the year of their last break. The real removal "
        "date is later, so this still under-counts them.",
        "",
        _table(show.rename(columns=str), pct=["capture", "trained with ghost pipes"],
               dec0=["breaks on today's pipes", "breaks not on today's pipes"]),
        "",
        f"The range is {width[first]:.0f} points wide for {first} and {width[last]:.0f} for {last}: recent windows are "
        "barely affected, because few of their breaks were on mains that are gone now, while numbers for the oldest "
        "windows carry real doubt. "
        + (f"Adding ghost pipes to training moves capture by {change.min():+.1f} to {change.max():+.1f} points, in both "
           "directions, so the survivors-only training set is not what limits the model. " if mixed else
           f"Adding ghost pipes to training moves capture by {change.min():+.1f} to {change.max():+.1f} points. ")
        + "Publishing abandoned mains with their removal dates would remove this doubt.",
        "",
    ]


def build_report(mains: pd.DataFrame, raw_breaks: pd.DataFrame, log: Callable[[str], None] = print,
                 layers: dict[str, pd.DataFrame] | None = None) -> tuple[str, dict[str, pd.DataFrame]]:
    P = pipes(mains)
    B = main_breaks(raw_breaks, P["pipe_id"])
    data_end = B["date"].max().normalize()
    log("backtest")
    folds = backtest(P, B, TEST_CUTOFFS)

    out = [
        "# Water main break risk",
        "",
        f"Generated {dt.date.today().isoformat()} by `kops risk`.",
        "",
        "## Question",
        "",
        f"Which pipes are most likely to break in the next {WINDOW_YEARS} years, ranked so a fixed renewal "
        "budget (kilometres of pipe) catches as many future breaks as possible?",
        "",
        "## Data",
        "",
        f"- {len(P):,} pipes in service ({P['length_m'].sum() / 1000:,.0f} km) and {len(B):,} main breaks "
        f"from {B['date'].min().year} to {data_end.date()}.",
        f"- {B['pipe_id'].notna().mean():.1%} of breaks link to a pipe still in service. The rest were on "
        "pipes that have since been replaced: they cannot be targets, but they still count towards the "
        "breaks near each pipe.",
        f"- A snapshot is taken on 1 January of each year from {FIRST_CUTOFF}. Features use only breaks "
        f"before that day; the target is the pipe's breaks in the {WINDOW_YEARS} years after it.",
        "- Each test year is scored with a model trained only on snapshots whose windows had closed by then.",
        "",
        "## Backtest",
        "",
        "Pipes are ranked by expected breaks per km. *Top 10% km* is the share of the window's breaks on the "
        "riskiest 10% of network length. Random ranking would score about 10%.",
        "",
    ]
    rows = []
    for t, test in folds.items():
        c = {SCORES[k]: capture(test, k, (0.10,))[0.10] for k in SCORES}
        d, lo, hi = paired_bootstrap(test, "model", "past_breaks")
        rows.append({"window": f"{t}–{min(t + WINDOW_YEARS - 1, data_end.year)}", "breaks": int(test["future_breaks"].sum()),
                     **c, "model − past breaks": f"{d:+.1%} ({lo:+.1%} to {hi:+.1%})"})
    summary = pd.DataFrame(rows).set_index("window")
    wins = sum(1 for t in folds if capture(folds[t], "model", (0.10,))[0.10] > capture(folds[t], "past_breaks", (0.10,))[0.10])
    city = summary[SCORES["city_condition"]]
    out += [
        "### Every test window",
        "",
        "Share of breaks on the riskiest 10% of network length. The last column is the model's lead over "
        "ranking by past breaks, with a 90% paired bootstrap range (the same resampled pipes for both rankings).",
        "",
        _table(summary, pct=list(SCORES.values()), dec0=("breaks",)),
        "",
        f"The model beats ranking by past breaks in {wins} of {len(folds)} windows. The City's condition score "
        f"catches {city.iloc[:-1].min():.0%}–{city.iloc[:-1].max():.0%} in the older windows but {city.iloc[-1]:.0%} in "
        "the latest one. That is the pattern of a score built after the breaks it is being tested on: it has "
        "absorbed older breaks and had less time to absorb recent ones.",
        "",
    ]
    if data_end.year >= PAPER["cutoff"] + PAPER["window"]:
        log("published split")
        pc = paper_comparison(P, B)
        first, last_year = PAPER["cutoff"], PAPER["cutoff"] + PAPER["window"] - 1
        paper_ap = PAPER["ap"]
        out += [
            "### Against published work",
            "",
            f"{PAPER_CITATION} trained gradient boosting on Kitchener's open data up to 2017 and tested on "
            f"{first}–{last_year}, reporting per-pipe AUC-PR of "
            + " and ".join(f"{v:.2f} ({k})" for k, v in paper_ap.items())
            + f". The same split here: features from data before {first}, training only on windows that had closed "
            f"by the end of {first - 1}, target at least one break in {first}–{last_year}. "
            f"{pc.attrs['pipes']:,} pipes, {pc.attrs['prevalence']:.1%} of them break.",
            "",
            _table(pc, pct=(), dec2=("AUC-PR", "ROC AUC")),
            "",
            f"The model's AUC-PR is {pc.loc[SCORES['model'], 'AUC-PR']:.2f}, below the paper's figures. AUC-PR moves "
            "with the share of positives, and the paper gives neither its prevalence, its pipe filter nor its code, so "
            "the numbers cannot be lined up directly. Two things the comparison does show: the paper reports no "
            f"baselines, and here ranking by past breaks ({pc.loc[SCORES['past_breaks'], 'AUC-PR']:.2f}) and age "
            f"({pc.loc[SCORES['age'], 'AUC-PR']:.2f}) already get a large part of the way. The paper's own random "
            "split scored 0.79 but about 0.5 on the latest years, which is why every number in this report comes "
            "from a past-only split. The City's condition score again looks strongest because it was built after "
            "these breaks.",
            "",
        ]
        tables_extra = {"risk_paper_split": pc}
    else:
        tables_extra = {}
    if layers is not None:
        log("context ablation")
        abl = ablation(P, B, layers["water_service_pipes"], layers["water_hydrants"], layers["roads"], TEST_CUTOFFS)
        out += context_section(abl)
        tables_extra["risk_context_ablation"] = abl
    if len(ghost_pipes(raw_breaks, P)):
        log("survivorship check")
        sv = with_ghosts(P, raw_breaks, TEST_CUTOFFS)
        out += survivorship_section(sv, len(ghost_pipes(raw_breaks, P)))
        tables_extra["risk_survivorship"] = sv
    for t, test in list(folds.items())[-DETAILED:]:
        end = min(pd.Timestamp(f"{t + WINDOW_YEARS}-01-01"), data_end + pd.Timedelta(days=1))
        table = score_table(test)
        ci = {SCORES[s]: bootstrap_capture(test, s) for s in SCORES}
        table["top 10% km, 90% range"] = [f"{ci[i][0]:.0%}–{ci[i][1]:.0%}" for i in table.index]
        out += [
            f"### Pipes in service on {t}-01-01, breaks to {(end - pd.Timedelta(days=1)).date()}",
            "",
            f"{len(test):,} pipes, {int(test['future_breaks'].sum())} breaks on them in the window.",
            "",
            _table(table, pct=[c for c in table.columns if c.startswith("top") and "range" not in c],
                   dec2=("AUC", "avg precision")),
            "",
        ]
    last = folds[max(folds)]
    tm = score_table(last)
    m10, c10 = tm.loc[SCORES["model"], "top 10% km"], tm.loc[SCORES["city_condition"], "top 10% km"]
    versus = "close to" if abs(m10 - c10) < 0.05 else ("ahead of" if m10 > c10 else "behind")
    seg = by_segment(last, SCORES)
    seg_cap = {SCORES[c]: capture(seg, c, (0.10,))[0.10] for c in SCORES}
    out += [
        f"On the latest window the model finds {m10:.0%} of breaks in 10% of the network, against "
        f"{tm.loc[SCORES['past_breaks'], 'top 10% km']:.0%} for ranking by past breaks and "
        f"{tm.loc[SCORES['age'], 'top 10% km']:.0%} for age. The City's condition score ({c10:.0%}) is today's "
        "value, so it has already seen the breaks inside the test windows and is an optimistic comparison; the "
        f"model, using only the public break history before each cutoff, is {versus} it.",
        "",
        "Ranked by road segment instead of single pipes, top 10% km captures: "
        + ", ".join(f"{k} {v:.0%}" for k, v in seg_cap.items()) + ".",
        "",
        "### Predicted against actual, by material (latest window)",
        "",
    ]
    by = last.groupby("material", observed=True).agg(km=("length_m", lambda s: s.sum() / 1000), predicted=("model", "sum"),
                                                     actual=("future_breaks", "sum"))
    by = by[by["km"] >= 1].sort_values("km", ascending=False)
    by["actual per 100 km"] = by["actual"] / by["km"] * 100
    big = by[by["actual"] >= 10]
    ratio = (big["predicted"] / big["actual"]).sort_values()
    out += [_table(by, dec0=("km", "predicted", "actual"), dec2=()), ""]
    if len(ratio) >= 2:
        out += [f"The model over-predicts {ratio.index[-1]} ({ratio.iloc[-1]:.2f}× actual) and under-predicts "
                f"{ratio.index[0]} ({ratio.iloc[0]:.2f}×) in this window. The ranking is still useful, but "
                "expected break counts by material should not be read as exact.", ""]

    log("current ranking")
    closed = range(FIRST_CUTOFF, data_end.year - WINDOW_YEARS + 1)
    train = snapshots(P, B, [f"{y}-01-01" for y in closed])
    model = BreakRateModel().fit(train)
    now = snapshots(P, B, [data_end + pd.Timedelta(days=1)])
    for c in ("material", "pressure_zone", "ownership"):
        now[c] = pd.Categorical(now[c].astype(str), categories=train[c].cat.categories)
    imp = importance(model, last.assign(**{c: pd.Categorical(last[c].astype(str), categories=train[c].cat.categories)
                                          for c in ("material", "pressure_zone", "ownership")}))
    out += [
        "### What drives the ranking (latest window)",
        "",
        "Drop in top-10%-km capture when a feature is shuffled. Bigger means the ranking depends on it more.",
        "",
        "| feature | drop |",
        "|---|---:|",
        *[f"| {f} | {v:+.1%} |" for f, v in imp.head(8).items()],
        "",
    ]
    now["expected"] = model.expected_breaks(now)
    now["cond_x_len"] = now["condition_score"] * now["length_m"]
    now["cond_len"] = now["length_m"].where(now["condition_score"].notna(), 0)
    segs = now.groupby("segment", observed=True).agg(
        pipes=("pipe_id", "size"), length_m=("length_m", "sum"), expected=("expected", "sum"),
        breaks_all=("breaks_all", "sum"), breaks_5y=("breaks_5y", "sum"), oldest=("install_year", "min"),
        cond_x_len=("cond_x_len", "sum"), cond_len=("cond_len", "sum"),
    )
    main_mat = now.groupby(["segment", "material"], observed=True)["length_m"].sum().reset_index()
    main_mat = main_mat.sort_values("length_m").drop_duplicates("segment", keep="last").set_index("segment")["material"]
    segs["material"] = main_mat
    segs["condition"] = segs["cond_x_len"] / segs["cond_len"].replace(0, np.nan)
    segs["street"] = street_names(raw_breaks).reindex(segs.index).fillna("")
    segs["per_km"] = segs["expected"] / (segs["length_m"].clip(lower=10) / 1000)
    # Very short segments are stubs, not projects: rank segments of at least 50 m.
    ranked = segs[segs["length_m"] >= 50].sort_values("per_km", ascending=False)
    top = ranked[ranked["length_m"].cumsum() <= 0.10 * now["length_m"].sum()]
    top_pipes = now[now["segment"].isin(top.index)]
    mix = top_pipes.groupby("material", observed=True)["length_m"].sum().div(top_pipes["length_m"].sum())
    mix = mix.sort_values(ascending=False)
    head = ranked.head(15)
    out += [
        f"## Current ranking ({data_end.date()} onward)",
        "",
        f"Trained on snapshots {closed.start} to {closed.stop - 1}, ranked by road segment (at least 50 m). "
        f"The riskiest 10% of the network is {top['length_m'].sum() / 1000:,.0f} km on {len(top):,} segments, "
        f"expected to carry {top['expected'].sum() / now['expected'].sum():.0%} of the next {WINDOW_YEARS} years' "
        f"breaks on pipes in service ({top['expected'].sum():.0f} of {now['expected'].sum():.0f}). By length it is "
        + ", ".join(f"{v:.0%} {m}" for m, v in mix.head(3).items()) + ".",
        "",
        "| segment | street (from break records) | pipes | m | main material | oldest | past breaks | last 5 y "
        "| expected next 3 y | per km | City condition |",
        "|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|",
        *[f"| {i} | {r.street} | {r.pipes} | {r.length_m:.0f} | {r.material} | {r.oldest:.0f} | {r.breaks_all:.0f} | "
          f"{r.breaks_5y:.0f} | {r.expected:.2f} | {r.per_km:.1f} | "
          f"{'' if pd.isna(r.condition) else f'{r.condition:.1f}'} |" for i, r in head.iterrows()],
        "",
        "## Limitations",
        "",
        "- Only pipes in service today are in the inventory. Older snapshots miss pipes that broke and were "
        "replaced, so training sees a network that looks safer than it was.",
        "- Break records before 2000 are sparse, so history features for older snapshots are thinner.",
        "- There is no soil, pressure, traffic or temperature data at pipe level. Break season and winter "
        "severity drive yearly totals but not which pipe breaks.",
        "- Road segments approximate renewal projects. A real programme would also weigh criticality, "
        "road works already planned, and the cost per metre.",
        "",
    ]
    tables = {
        "risk_capture_curve": capture_curve(last),
        "risk_segments": ranked.head(100)[["street", "pipes", "length_m", "material", "oldest", "breaks_all",
                                          "breaks_5y", "expected", "per_km", "condition"]],
        "risk_scores": tm,
        **tables_extra,
    }
    return "\n".join(out), tables


def write_report(path: Path = Path("reports/water-main-risk.md"), log: Callable[[str], None] = print) -> Path:
    layers = {name: store.load(name) for name in ("water_service_pipes", "water_hydrants", "roads")}
    text, tables = build_report(store.load("water_mains"), store.load("water_main_breaks"), log=log, layers=layers)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    save_tables(tables, path.parent / "data")
    return path
