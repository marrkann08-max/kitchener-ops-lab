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
    store.fetch(args.names or None, force=args.force)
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


def cmd_risk(args) -> int:
    from .risk.report import write_report

    path = write_report()
    print(f"Wrote {path}")
    return 0


def cmd_simulate(args) -> int:
    from .data import store
    from .demand.service import phone_request_shares
    from .demand.simulation import run_all, yearly
    from .outputs import TABLE_DIR, save_tables

    cal, fit = run_all(store.load("phone_queue_metrics"), phone_request_shares(store.load("contact_centre_requests")),
                       log=print)
    save_tables({"calls_simulation_calibration": cal, "calls_simulation_daily": fit,
                 "calls_simulation_yearly": yearly(fit)}, TABLE_DIR)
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
    f.set_defaults(func=cmd_fetch)
    sub.add_parser("check", help="write the data quality report").set_defaults(func=cmd_check)
    sub.add_parser("forecast", help="backtest the demand models and write the forecast report").set_defaults(func=cmd_forecast)
    sub.add_parser("select", help="check the demand model settings on validation years (slow)").set_defaults(func=cmd_select)
    sub.add_parser("risk", help="backtest the water main break model and write the risk report").set_defaults(func=cmd_risk)
    sub.add_parser("simulate", help="simulate the phone queue call by call and save its staffing reading (about 7 minutes)"
                   ).set_defaults(func=cmd_simulate)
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
