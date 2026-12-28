"""The ``kops`` command."""
from __future__ import annotations

import argparse
import sys

from .data import store
from .data.sources import SOURCES


def cmd_sources(args) -> int:
    manifest = store.read_manifest()
    for s in SOURCES.values():
        rows = manifest.get(s.name, {}).get("rows")
        status = f"{rows:,} rows" if rows is not None else "not downloaded"
        print(f"{s.name:<26} {status:<16} {s.publisher}: {s.title}")
    return 0


def cmd_fetch(args) -> int:
    if getattr(args, "snapshot", None):
        from .data.snapshot import fetch as fetch_snapshot

        report = fetch_snapshot(args.snapshot)
        return 0 if (report["status"] == "ok").all() else 1
    store.fetch(args.names or None, force=args.force)
    return 0


def cmd_snapshot(args) -> int:
    from .data.snapshot import build

    path = build(args.tag)
    print(f"Wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return 0


def cmd_verify(args) -> int:
    report = store.verify(lock=args.lock)
    print(report.to_string(index=False))
    bad = report[report["status"] != "ok"]
    if len(bad):
        print(f"{len(bad)} source(s) differ from data/manifest.json: results may differ from the published ones")
    return 1 if len(bad) else 0


# Each step runs after everything it reads: the demand report reads the settings check (select) and the
# simulation tables, the site reads every report's tables, and the headlines read the final tables.
REPRODUCE_ORDER = ("check", "select", "simulate", "forecast", "risk", "benchmark", "network", "energy", "brief", "site",
                   "headlines")
# --quick leaves out the slow demand steps (about 4 hours together) and reuses their committed result tables.
SLOW = ("select", "simulate", "forecast")
READS = {"forecast": ("select", "simulate"), "site": ("forecast", "risk", "network", "energy", "simulate"),
         "headlines": ("network", "simulate", "forecast")}


def reproduce_steps(quick: bool = False) -> tuple[str, ...]:
    return tuple(name for name in REPRODUCE_ORDER if not (quick and name in SLOW))


def cmd_reproduce(args) -> int:
    """Rebuild every published report and the site from the data in data/raw."""
    if args.fetch:
        cmd_fetch(argparse.Namespace(names=[], force=False, snapshot=None))
    if cmd_verify(argparse.Namespace(lock=False)) and not args.allow_changed:
        print("kops reproduce: stopping; the data differs from the manifest (use --allow-changed to go on)")
        return 1
    steps = {"check": cmd_check, "select": cmd_select, "simulate": lambda a: cmd_simulate(argparse.Namespace(
        checks_only=False)), "forecast": cmd_forecast, "risk": cmd_risk, "benchmark": cmd_benchmark,
        "network": cmd_network, "energy": cmd_energy, "brief": cmd_brief, "site": cmd_site, "headlines": cmd_headlines}
    steps = [(name, steps[name]) for name in reproduce_steps(args.quick)]
    if args.quick:
        print(f"kops reproduce --quick: skipping {', '.join(SLOW)}; their result tables in reports/data are reused")
    for name, step in steps:
        print(f"== kops {name}")
        if step(args):
            return 1
    return 0


def cmd_benchmark(args) -> int:
    from .risk.benchmark import write_report

    path = write_report()
    print(f"Wrote {path}")
    return 0


def cmd_headlines(args) -> int:
    from .headlines import main as show

    show()
    return 0


def cmd_check(args) -> int:
    from .data.quality import write_report

    path = write_report()
    print(f"Wrote {path}")
    return 0


def cmd_forecast(args) -> int:
    from .demand.report import write_report

    path = write_report()
    print(f"Wrote {path}")
    return 0


def cmd_select(args) -> int:
    from .data import store
    from .demand.report import SELECTION
    from .demand.selection import compare
    from .demand.series import daily_counts
    from .demand.service import daily_calls

    sel = compare({"requests": daily_counts(store.load("contact_centre_requests"))["requests"],
                   "calls": daily_calls(store.load("phone_queue_metrics"))})
    SELECTION.parent.mkdir(parents=True, exist_ok=True)
    sel.to_csv(SELECTION, index=False)
    print(f"Wrote {SELECTION}")
    return 0


def _water():
    from .data import store
    from .risk.network import main_breaks, pipes

    P = pipes(store.load("water_mains"))
    return P, main_breaks(store.load("water_main_breaks"), P["pipe_id"])


def cmd_freeze(args) -> int:
    """Fix today's break forecast for the next three years, to be scored on breaks published later."""
    from .risk import frozen

    P, B = _water()
    try:
        rec = frozen.freeze(P, B, force=args.force)
    except FileExistsError as e:
        print(f"kops freeze: {e} (use --force only to start a new test on purpose)")
        return 1
    frozen.REPORT.write_text(frozen.report(rec), encoding="utf-8")
    print(f"Froze {rec['pipes']:,} pipes for {rec['window_start']} to {rec['window_end']}; "
          f"SHA-256 {rec['forecast_sha256'][:16]}... recorded in {frozen.RECORD}")
    return 0


def cmd_score_frozen(args) -> int:
    """Score the frozen forecast on breaks published since it was made."""
    import json

    from .risk import frozen

    _, B = _water()
    scores, status = frozen.score(B)
    rec = json.loads(frozen.RECORD.read_text(encoding="utf-8"))
    frozen.REPORT.write_text(frozen.report(rec, scores, status), encoding="utf-8")
    print(scores.to_string(index=False) if status["breaks_since"] else "No breaks published for the window yet.")
    print(f"Wrote {frozen.REPORT}")
    return 0


def cmd_risk(args) -> int:
    from .risk.report import write_report

    path = write_report()
    print(f"Wrote {path}")
    return 0


def cmd_simulate(args) -> int:

    from .data import store
    from .demand import simulation as S
    from .demand.service import phone_request_shares
    from .outputs import TABLE_DIR, load_table, save_tables

    shares = phone_request_shares(store.load("contact_centre_requests"))
    if args.checks_only:
        cal = load_table("calls_simulation_calibration", index_col=0)
        fit = load_table("calls_simulation_daily", parse_dates=["date"]).set_index("date")
    else:
        cal, fit = S.run_all(store.load("phone_queue_metrics"), shares, log=print)
        save_tables({"calls_simulation_calibration": cal, "calls_simulation_daily": fit}, TABLE_DIR)
    q, cv = float(cal.iloc[0]["q"]), float(cal.iloc[0]["cv"])
    bias = S.bias_check(fit, shares, q, cv, log=print)
    years = S.correct_gap(S.yearly(fit), bias)
    reps = S.replication_check(S.observed(store.load("phone_queue_metrics")), shares, q, cv, log=print)
    ident = S.identifiability(shares, q, cv, calls=int(fit["calls"].median()), handle_s=float(fit["handle_s"].median()),
                              seeds=tuple(range(1, 16)))
    save_tables({"calls_simulation_yearly": years, "calls_simulation_replication": reps,
                 "calls_simulation_identifiability": ident}, TABLE_DIR)
    print(f"Wrote calls_simulation_* to {TABLE_DIR}")
    return 0


def cmd_brief(args) -> int:
    from .brief import write

    path = write()
    print(f"Wrote {path}")
    return 0


def cmd_network(args) -> int:
    from .risk.network_report import write_report

    path = write_report()
    print(f"Wrote {path}")
    return 0


def cmd_energy(args) -> int:
    from .energy.report import write_report

    path = write_report()
    print(f"Wrote {path}")
    return 0


def cmd_site(args) -> int:
    from .site import write

    path = write()
    print(f"Wrote {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kops", description="Kitchener Operations Lab")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("sources", help="list data sources and what is downloaded").set_defaults(func=cmd_sources)
    f = sub.add_parser("fetch", help="download sources into data/")
    f.add_argument("names", nargs="*", help="sources to fetch (default: all)")
    f.add_argument("--force", action="store_true", help="download again even if cached")
    f.add_argument("--snapshot", metavar="TAG", help="download a release's data snapshot (e.g. v0.1.0), not the live sources")
    f.set_defaults(func=cmd_fetch)
    sn = sub.add_parser("snapshot", help="zip data/raw, the manifest and attribution for a release")
    sn.add_argument("tag", help="release tag, e.g. v0.1.0")
    sn.set_defaults(func=cmd_snapshot)
    v = sub.add_parser("verify", help="check downloaded data against data/manifest.json")
    v.add_argument("--lock", action="store_true",
                   help="adopt the downloaded data as the new reference (then rerun everything)")
    v.set_defaults(func=cmd_verify)
    r = sub.add_parser("reproduce", help="verify the data, then rebuild every report and the site (about 4 to 5 hours)")
    r.add_argument("--fetch", action="store_true", help="download any missing sources first")
    r.add_argument("--allow-changed", action="store_true", help="go on even if the data differs from the manifest")
    r.add_argument("--quick", action="store_true",
                   help="skip the slow demand steps (select, simulate, forecast) and reuse their tables: about 5 minutes")
    r.set_defaults(func=cmd_reproduce)
    sub.add_parser("check", help="write the data quality report").set_defaults(func=cmd_check)
    sub.add_parser("headlines", help="print the headline figures the README and brief quote, from reports/data"
                   ).set_defaults(func=cmd_headlines)
    sub.add_parser("forecast", help="backtest the demand models and write the forecast report").set_defaults(func=cmd_forecast)
    sub.add_parser("select", help="check the demand model settings on validation years (slow)").set_defaults(func=cmd_select)
    sub.add_parser("risk", help="backtest the water main break model and write the risk report").set_defaults(func=cmd_risk)
    sub.add_parser("benchmark", help="compare the break model with a Poisson GLM, logistic regression and a random forest"
                   ).set_defaults(func=cmd_benchmark)
    fr = sub.add_parser("freeze", help="fix today's water main break forecast, to be scored on breaks published later")
    fr.add_argument("--force", action="store_true", help="replace an existing frozen forecast (starts a new test)")
    fr.set_defaults(func=cmd_freeze)
    sub.add_parser("score-frozen", help="score the frozen forecast on breaks published since it was made"
                   ).set_defaults(func=cmd_score_frozen)
    sim = sub.add_parser("simulate", help="simulate the phone queue call by call and save its staffing reading "
                         "(about 45 minutes)")
    sim.add_argument("--checks-only", action="store_true",
                     help="reuse the saved daily fit and rerun only the bias, replication and identifiability checks")
    sim.set_defaults(func=cmd_simulate)
    sub.add_parser("brief", help="render reports/brief.md as docs/brief.html for printing").set_defaults(func=cmd_brief)
    sub.add_parser("network", help="valve segments, consequence of failure and renewal simulation").set_defaults(
        func=cmd_network)
    sub.add_parser("energy", help="benchmark facility energy and write the energy report").set_defaults(func=cmd_energy)
    sub.add_parser("site", help="build docs/data.js for the results site from reports/data").set_defaults(func=cmd_site)
    args = p.parse_args(argv)
    try:
        return args.func(args)
    except (KeyError, FileNotFoundError) as e:
        p.exit(1, f"kops: error: {e}\n")


if __name__ == "__main__":
    sys.exit(main())
