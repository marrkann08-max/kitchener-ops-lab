"""Write ``reports/water-network.md``: what a break shuts off, and what renewal order buys."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from ..data import store
from ..outputs import save_tables
from . import renewal as R
from . import segments as G
from .model import WINDOW_YEARS, current_scores, snapshots
from .network import main_breaks, pipes, street_names

BUDGETS = (0, 2e6, 4e6, 6e6, 8.3e6, 10e6, 12e6, 15e6)
# Mains are 44.9% of the water utility's replacement value (AMP Table 17.1); the same share of the
# AMP's $18.4M a year of water renewal needs is a reference budget for mains alone.
REFERENCE_BUDGET = 0.449 * 18.4e6
MAINS_SHARE_NOTE = "44.9% of the AMP's $18.4M a year of water renewal, the mains' share of replacement value"


def _md(df: pd.DataFrame, fmt: dict[str, str]) -> list[str]:
    cols = list(df.columns)
    lines = ["| | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for i, r in df.iterrows():
        lines.append(f"| {i} | " + " | ".join(format(r[c], fmt.get(c, "")) if not isinstance(r[c], str) else r[c]
                                             for c in cols) + " |")
    return lines


def network_section(edges, nodes, valves, links, cons, pc, w) -> list[str]:
    deg = np.bincount(np.r_[edges["u"], edges["v"]], minlength=len(nodes))
    real = cons[cons["own_length_m"] > 0]
    cut = (cons["segments_cut_off"] > 0).mean()
    crit = pc[pc["criticality"] >= 0]
    rho_d = crit["diameter_mm"].corr(crit["criticality"], method="spearman")
    rho_c = crit["customers_out"].corr(crit["criticality"], method="spearman")
    top = crit["criticality"] >= 9
    auc_d, auc_c = roc_auc_score(top, crit["diameter_mm"].fillna(0)), roc_auc_score(top, crit["customers_out"])
    big = crit.loc[crit["criticality"] == crit["criticality"].max(), "customers_out"].median()
    return [
        "## The network as crews see it",
        "",
        f"A break is repaired by closing the valves around it. The City publishes {len(valves):,} valves, each tied to its "
        f"main, so the network can be rebuilt as a graph: {len(edges):,} pipe sections meeting at {len(nodes):,} "
        f"junctions ({(deg >= 3).mean():.0%} of them tees or crosses). Valves split it into {len(real):,} segments that "
        "can be shut off on their own; normally closed valves mark the pressure-zone boundaries and stay shut.",
        "",
        f"The median segment is {real['own_length_m'].median():.0f} m of main with {real['own_customers'].median():.0f} "
        f"customers; the 95th percentile holds {real['own_customers'].quantile(.95):.0f}. Closing a segment can also "
        "cut pipes beyond it off from supply. The City's supply points are not published, so each pressure zone's "
        "supply is taken to stay with the longest remaining part of that zone. "
        f"For {cut:.1%} of segments, mostly on branches and dead ends, closing them cuts off pipes beyond; the rest "
        "sit on loops, where water can come round the other way.",
        "",
        f"**Against the City's own criticality score.** The mains layer carries a 0–10 criticality for {len(crit):,} "
        f"mains. It follows pipe size (Spearman {rho_d:.2f}) more than customers shut off ({rho_c:+.2f}): for "
        f"criticality 9 and above, diameter separates them with AUC {auc_d:.2f} and customers shut off with "
        f"{auc_c:.2f}. Mains rated {crit['criticality'].max():.0f} do shut off a median {big:,.0f} customers here. The "
        "City's score describes a main's hydraulic role, which needs a hydraulic model with demands and sources; this "
        "graph measures something it does not: how many homes and businesses lose water while a break is fixed. The "
        "two are complementary.",
        "",
    ]


RESTRICTED = Path("data/restricted")  # not committed: asset-level weak points stay with whoever runs the model


PLAN_YEARS = 5  # years of each plan the site's map shows
CUSTOMER_BANDS = ([-1, 9.5, 99.5, 999.5, float("inf")], ["under 10", "10 to 99", "100 to 999", "1,000 or more"])


def customer_band(customers: pd.Series) -> pd.Series:
    """Customers out per break as a band: enough to compare segments, not a list of exact weak points."""
    return pd.cut(customers, CUSTOMER_BANDS[0], labels=CUSTOMER_BANDS[1]).astype(str)


def valve_section(vf: pd.DataFrame, valves: pd.DataFrame, n_customers: float) -> list[str]:
    bad = vf[vf["extra_customers"] >= 100]
    bands = pd.cut(vf["extra_customers"], [-1, 0, 99, 299, 999, float("inf")],
                   labels=["none", "1 to 99", "100 to 299", "300 to 999", "1,000 or more"])
    table = bands.value_counts().reindex(bands.cat.categories[::-1]).rename("valves").to_frame()
    table.index.name = "extra customers out if the valve sticks"
    return [
        "### Valves that matter most",
        "",
        "Old valves often will not turn. If one sticks, the shutdown spreads to the segment on its other side. "
        f"Of {len(vf):,} open valves between two segments, {len(bad):,} would add 100 or more customers to an outage "
        "if they stuck; exercising those first gets the most out of a valve programme. Open valves by the extra "
        "customers who would lose water if each one stuck:",
        "",
        *_md(table, {"valves": ",.0f"}),
        "",
        "Which valves these are is a list of the network's weak points, so it is not published: `kops network` writes "
        f"it to `{RESTRICTED.as_posix()}/network_valves.csv`, which is not committed, for the City to use.",
        "",
    ]


def risk_section(u: pd.DataFrame) -> list[str]:
    r = u[u["renewable"]].copy()
    r["per_km"] = r["rate"] / r["km"].clip(lower=0.05)
    r["risk_per_km"] = r["rate"] * r["customers_per_break"] / r["km"].clip(lower=0.05)
    budget_km = 0.10 * r["km"].sum()

    def top(col):
        s = G.ranked(r, [col, "segment"], ascending=[False, True])
        return set(s.loc[s["km"].cumsum() <= budget_km, "segment"])

    a, b = top("per_km"), top("risk_per_km")
    share = r.loc[r["segment"].isin(a & b), "km"].sum() / r.loc[r["segment"].isin(a), "km"].sum()
    return [
        "## Likelihood times consequence",
        "",
        "Asset management plans rank by risk: the chance of a break times what it shuts off. Ranking the riskiest "
        f"10% of City-owned main length by expected customer outages instead of expected breaks keeps {share:.0%} "
        "of the same kilometres. The rest trades lightly used mains with many breaks for busier ones with fewer.",
        "",
    ]


def sensitivity_section(sens: pd.DataFrame) -> list[str]:
    model_world = sens[~sens["assumption"].isin([label for label, _ in R.AGE_WORLDS])]
    base, rest = model_world.iloc[0], model_world.iloc[1:]
    lo, hi = model_world["fewer_breaks"].min(), model_world["fewer_breaks"].max()
    always = bool((model_world["fewer_breaks"] > 0).all())
    risk_lo, risk_hi = model_world["fewer_outages_risk"].min(), model_world["fewer_outages_risk"].max()
    worst = rest.loc[rest["fewer_breaks"].idxmin()]
    half, age = (sens.set_index("assumption").at[label, "fewer_breaks"] for label, _ in R.AGE_WORLDS)
    table = sens.set_index("assumption")[["breaks_oldest", "breaks_model", "fewer_breaks", "fewer_outages_risk",
                                          "miss_target_oldest", "miss_target_model"]].rename(columns={
        "breaks_oldest": "breaks, oldest first", "breaks_model": "breaks, break model",
        "fewer_breaks": "fewer breaks", "fewer_outages_risk": "risk rule: fewer outages",
        "miss_target_oldest": "chance a year misses target, oldest first",
        "miss_target_model": "same, break model"})
    table.index.name = None
    return [
        "### How much the conclusions depend on the assumptions",
        "",
        f"The simulation rests on fitted growth rates, one cost per metre, a calibration factor and a guess at how "
        f"renewed mains behave. Each was pushed both ways and the comparison rerun at ${REFERENCE_BUDGET / 1e6:.1f}M a "
        "year over 20 years. Scoring the plans on the model's own rates would grade the model against itself, so in "
        "the last two rows the plans still use the model's rates but are scored in worlds where age matters more than "
        "the model thinks: each segment's true rate per km is half or all the model's rates reassigned oldest-first. "
        "In the last row oldest-first is right by construction:",
        "",
        *_md(table, {"breaks, oldest first": ",.0f", "breaks, break model": ",.0f", "fewer breaks": ".0%",
                     "risk rule: fewer outages": ".0%", "chance a year misses target, oldest first": ".0%",
                     "same, break model": ".0%"}),
        "",
        (f"With the model's rates as the truth, ranking by the break model beats oldest-first under every change tested, "
         f"by {lo:.0%} to {hi:.0%} fewer "
         f"breaks ({base['fewer_breaks']:.0%} as published). " if always else
         f"With the model's rates as the truth, ranking by the break model does not beat oldest-first under every "
         f"change: {lo:.0%} to {hi:.0%}. ")
        + f"The smallest lead is when {worst['assumption']}. "
        f"If half of the true risk follows age instead, the model's plan still has {half:.0%} fewer breaks; only in a "
        f"world where risk follows age alone does oldest-first win ({-age:.0%} more breaks for the model's plan). So the "
        "benefit rests on the model ranking pipes better than age does. The backtests are the evidence that it does (it "
        "catches about half of breaks in its riskiest tenth, age about a quarter), and the frozen forecast is the clean "
        "test. "
        f"Ranking by risk per dollar cuts customer outages by {risk_lo:.0%} to {risk_hi:.0%} against the break model. "
        "The absolute numbers of breaks move a lot with the assumptions, so the simulation supports choosing a "
        "ranking rule more firmly than it supports any single forecast of breaks.",
        "",
    ]


def renewal_section(u: pd.DataFrame, curve: pd.DataFrame, info: dict) -> list[str]:
    c = curve.set_index(["budget_m", "strategy"])
    ref = round(REFERENCE_BUDGET / 1e6, 1)
    show = c.xs(ref, level="budget_m")[["breaks", "customer_outages", "chance_over_target", "per_100km_final"]]
    base = c.xs(0.0, level="budget_m").iloc[0]
    old10 = c.loc[(10.0, "oldest")]
    cheaper = curve[(curve["strategy"] == "likelihood") & (curve["breaks"] <= old10["breaks"])]["budget_m"].min()
    best = show["breaks"].idxmin()
    calm = show["customer_outages"].idxmin()
    tbl = curve.pivot(index="budget_m", columns="strategy", values="chance_over_target")[list(R.STRATEGIES)]
    return [
        "## Which mains to renew, and when",
        "",
        f"A {R.HORIZON}-year simulation of the City-owned network. Every road segment starts at the break model's rate, "
        f"scaled by {info['calibration']:.2f} to match breaks recorded on today's pipes over the last five full years. "
        "Rates then grow each year with age, at "
        + ", ".join(f"{g:.1%} for {m}" for m, g in info["growth"].items())
        + " (fitted within install-decade cohorts; cast iron's fitted rate falls as its worst pipes are replaced, "
        "so it is held flat). A renewed segment drops to the rate of PVC, "
        f"{info['new_rate'] * 100:.1f} breaks per 100 km a year. Renewal costs ${info['unit_cost']:,.0f} a metre: the AMP's "
        f"$1,254.0M mains replacement value over {info['owned_km']:,.0f} km of City and jointly owned main. Yearly "
        f"totals swing with the winter far more than chance alone, a year-to-year spread of {info['cv']:.0%} in "
        f"{info['spread_years']}, and that spread sets the chance that a year breaks the AMP's target of "
        f"{R.TARGET_PER_100KM:g} breaks per 100 km.",
        "",
        f"With no renewal, a year has a {base['chance_over_target']:.0%} chance of missing the target on average, and "
        f"{base['chance_over_target_final']:.0%} by year {R.HORIZON}. At ${ref:g}M a year ({MAINS_SHARE_NOTE}):",
        "",
        *_md(show.rename(columns={"breaks": f"breaks over {R.HORIZON} y", "customer_outages": "customer outages",
                                  "chance_over_target": "chance a year misses target",
                                  "per_100km_final": f"breaks per 100 km, year {R.HORIZON}"}),
             {f"breaks over {R.HORIZON} y": ",.0f", "customer outages": ",.0f", "chance a year misses target": ".0%",
              f"breaks per 100 km, year {R.HORIZON}": ".1f"}),
        "",
        f"Ranking by the break model ({best}) avoids the most breaks; ranking by risk per dollar ({calm}) avoids the "
        f"most customer outages, {1 - show.loc[calm, 'customer_outages'] / show.loc[best, 'customer_outages']:.0%} fewer "
        f"for {show.loc[calm, 'breaks'] / show.loc[best, 'breaks'] - 1:.0%} more breaks. That is a policy choice, not "
        f"a modelling one. Oldest-first, at the same money, has "
        f"{show.loc['oldest', 'breaks'] / show.loc[best, 'breaks'] - 1:.0%} more breaks than {best}. "
        + (f"Ranking by the break model at ${cheaper:g}M a year has fewer breaks than oldest-first at $10M."
           if pd.notna(cheaper) and cheaper < 10 else ""),
        "",
        "Chance that a year misses the target, by budget ($M a year) and rule:",
        "",
        *_md(tbl.rename(index=lambda b: f"${b:g}M"), {s: ".0%" for s in R.STRATEGIES}),
        "",
        f"**How close is a simple rule to the best plan?** The linear relaxation of the full multi-year programme (every "
        f"segment, every year, the budget each year) bounds what any plan could avoid. At ${ref:g}M, ranking by the "
        f"break model reaches {info['gap_breaks']:.2%} of that bound for breaks and ranking by risk per dollar "
        f"{info['gap_outages']:.2%} for customer outages. Without crew, corridor or road-work constraints, "
        "ordering by benefit per dollar is all but optimal; those constraints are where a solver would earn its keep.",
        "",
    ]


def road_names(roads: pd.DataFrame | None, raw_breaks: pd.DataFrame) -> pd.Series:
    """Street name per road segment id (``R`` + ROADSEGMENTID): the roads layer, else break records."""
    names = street_names(raw_breaks)
    if roads is not None and "STREET" in roads:
        r = roads.dropna(subset=["ROADSEGMENTID", "STREET"])
        ids = "R" + pd.to_numeric(r["ROADSEGMENTID"], errors="coerce").astype("Int64").astype(str)
        names = pd.Series(r["STREET"].astype(str).str.title().to_numpy(), index=ids).combine_first(names)
    return names[~names.index.duplicated()]


def build_report(mains, raw_breaks, valves, services, hydrants, log: Callable[[str], None] = print, roads=None):
    log("network graph")
    edges, nodes = G.pipe_graph(mains)
    placed = G.place_valves(valves, edges)
    se, sn, links = G.segments(edges, nodes, placed)
    w = G.edge_weights(edges, services, hydrants)
    zone = edges["PRESSURE_ZONE"]
    cons = G.consequences(se, links, w, zone)
    pc = G.pipe_consequence(edges, se, cons)
    log("valve failure")
    vf = G.valve_failure(se, links, cons, w, zone)

    log("renewal inputs")
    P = pipes(mains)
    B = main_breaks(raw_breaks, P["pipe_id"])
    now, _ = current_scores(P, B)
    last_full = int(B["date"].max().year) - 1
    snaps = snapshots(P, B, [f"{y}-01-01" for y in range(2005, last_full - WINDOW_YEARS + 2)])
    growth = R.growth_rates(snaps)
    pvc = snaps[snaps["material"].astype(str) == "PVC"]
    new_rate = pvc["future_breaks"].sum() / (pvc["length_m"].sum() / 1000) / WINDOW_YEARS
    owned = P[~P["ownership"].astype(str).str.upper().eq("REGION")]["length_m"].sum()
    unit = R.MAINS_REPLACEMENT_VALUE / owned
    u = R.candidates(now, pc["customers_out"], growth, new_rate, unit)
    k = R.calibration(u, B, last_full)
    u["rate"] *= k
    first = last_full - 20
    cv = R.year_spread(B, first, last_full)
    network_km = P["length_m"].sum() / 1000
    log("renewal simulation")
    budgets = sorted(set(BUDGETS) | {round(REFERENCE_BUDGET / 1e5) * 1e5})
    curve = R.budget_curve(u, budgets, network_km, cv)
    ref = round(REFERENCE_BUDGET / 1e5) * 1e5
    log("sensitivity")
    sens = R.sensitivity(u, ref, network_km, cv)
    log("LP bound")
    gap_b = R.plan_benefit(u, R.greedy_plan(u, "likelihood", ref)) / R.lp_bound(u, ref)
    gap_o = (R.plan_benefit(u, R.greedy_plan(u, "risk", ref), objective="customer_outages")
             / R.lp_bound(u, ref, objective="customer_outages"))
    info = {"calibration": k, "growth": growth, "new_rate": new_rate, "unit_cost": unit, "owned_km": owned / 1000,
            "cv": cv, "spread_years": f"{first}–{last_full}", "gap_breaks": gap_b, "gap_outages": gap_o}

    streets = road_names(roads, raw_breaks)
    seg_street = (pd.DataFrame({"segment": se.to_numpy(), "road": P.set_index("pipe_id")["segment"]
                                .reindex(edges["pipe_id"]).to_numpy()})
                  .assign(street=lambda d: d["road"].map(streets)).dropna(subset=["street"])
                  .groupby("segment")["street"].agg(lambda s: s.mode().iat[0]))
    worst = G.ranked(cons, ["customers_out", "hydrants_out", "length_m_out"]).head(10)
    seg_zone = pd.Series(zone.astype(str).to_numpy()).groupby(se.to_numpy()).agg(lambda z: z.mode().iat[0])
    worst_named = worst.assign(street=seg_street.reindex(worst.index).fillna("(unnamed)"),
                               pressure_zone=seg_zone.reindex(worst.index).fillna(""))
    # Public: how large the worst shutdowns are and in which zone, not where they are. The named list is
    # a map of single points of failure, so it goes to RESTRICTED with the other asset-level tables.
    worst_tbl = worst_named.assign(rank=range(1, len(worst_named) + 1)).set_index("rank")[
        ["pressure_zone", "customers_out", "own_customers", "hydrants_out", "length_m_out"]]
    out = [
        "# Water network: what a break shuts off, and what renewal order buys",
        "",
        "*Generated by `kops network` from City of Kitchener open data and the 2025 Asset Management Plan.*",
        "",
        *network_section(edges, nodes, placed, links, cons, pc, w),
        "### Segments whose closure shuts off the most customers",
        "",
        *_md(worst_tbl.rename(columns={"pressure_zone": "zone", "customers_out": "customers out",
                                       "own_customers": "on the segment itself",
                                       "hydrants_out": "hydrants out", "length_m_out": "m of main out"}),
             {"customers out": ",.0f", "on the segment itself": ",.0f", "hydrants out": ",.0f", "m of main out": ",.0f"}),
        "",
        f"The largest figures come from mains that carry a whole area of zone {worst_tbl['pressure_zone'].iat[0]}: "
        "nearly none of their customers are on the segment itself. Which side keeps water depends on where the zone's "
        "supply enters, which is not published, so read these as single points of failure rather than exact counts. "
        "For that reason the segments are not named here: `kops network` writes the named list, and every pipe's and "
        f"segment's consequence of failure, to `{RESTRICTED.as_posix()}/`, which is not committed, for the City to use.",
        "",
        *valve_section(vf, placed, w["customers"].sum()),
        *risk_section(u),
        *renewal_section(u, curve, info),
        *sensitivity_section(sens),
        "## Limitations",
        "",
        "- No hydraulics: the graph knows which pipes connect, not how much water they carry, so it cannot see a "
        "trunk main's role in keeping pressure up elsewhere. The City's criticality score covers that.",
        "- Supply points are not published; within each pressure zone the longest remaining part is assumed to keep "
        "its supply.",
        "- Every valve is assumed to close when needed, apart from the stuck-valve check.",
        "- Renewal cost is one average per metre; larger mains and busy roads cost more. All results are expected "
        "values from the break model, and the growth rates are fitted, not known.",
        "",
    ]
    # For the site's map: every pipe section as a straight line in metres from the south-west corner,
    # tagged with its road segment, and a street name for every renewal candidate.
    road = P.set_index("pipe_id")["segment"].reindex(edges["pipe_id"]).to_numpy()
    ox, oy = edges[["x0", "x1"]].min().min(), edges[["y0", "y1"]].min().min()
    lines = pd.DataFrame({"segment": road, "x0": edges["x0"] - ox, "y0": edges["y0"] - oy,
                          "x1": edges["x1"] - ox, "y1": edges["y1"] - oy}).round(0).dropna(subset=["segment"])
    u = u.assign(street=u["segment"].map(streets).fillna(""))
    real = cons[cons["own_length_m"] > 0]
    tables = {
        # Public tables carry sizes, bands and plans; anything tying an exact consequence of failure to a
        # place or an asset id goes to RESTRICTED (see write_report).
        "network_summary": pd.DataFrame({"segments": [len(real)], "median_customers": [real["own_customers"].median()]}),
        "network_valves": vf.head(500)[["customers_if_stuck", "extra_customers"]].reset_index(drop=True),
        "renewal_candidates": u.drop(columns="customers_per_break").assign(
            customers_band=customer_band(u["customers_per_break"])),
        "renewal_plans": R.first_years(u, budgets, PLAN_YEARS),
        "restricted/network_valves": vf,
        "restricted/network_segments": cons,
        "restricted/network_worst_segments": worst_named,
        "restricted/network_pipe_consequence": pc[["customers_out", "hydrants_out", "length_m_out", "criticality",
                                                    "diameter_mm"]],
        "restricted/renewal_candidates": u,
        "renewal_budget_curve": curve,
        "renewal_sensitivity": sens,
        "network_map_lines": lines.astype({c: "int64" for c in ("x0", "y0", "x1", "y1")}),
    }
    return "\n".join(out), tables


def write_report(path: Path = Path("reports/water-network.md"), log: Callable[[str], None] = print) -> Path:
    text, tables = build_report(store.load("water_mains"), store.load("water_main_breaks"), store.load("water_valves"),
                                store.load("water_service_pipes"), store.load("water_hydrants"), log=log,
                                roads=store.load("roads"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    restricted = {k.split("/", 1)[1]: v for k, v in tables.items() if k.startswith("restricted/")}
    save_tables({k: v for k, v in tables.items() if not k.startswith("restricted/")}, path.parent / "data")
    save_tables(restricted, RESTRICTED)
    return path
