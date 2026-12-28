"""A dated forecast of water main breaks, frozen before the breaks happen, and its scoring.

Every backtest here was run on years already published, and some modelling choices were made
after seeing them. The clean test is a forecast fixed in advance: ``kops freeze`` writes each
pipe's expected breaks for the next three years under the break model and the readable GLM, plus
the two simple rankings, to ``data/restricted`` (a per-pipe ranking of weak points is not
published). Only a record goes into the repository: the date, the window, the totals and the
file's SHA-256. ``kops score-frozen`` later checks the file still has that checksum and scores it
on the breaks the City has published since, which no model or choice here could have seen.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd

from .model import FIRST_CUTOFF, WINDOW_YEARS, baseline_scores, capture, current_scores, km, snapshots

RESTRICTED = Path("data/restricted")
FORECAST = RESTRICTED / "frozen_forecast.csv"
RECORD = Path("reports/frozen-forecast.json")
REPORT = Path("reports/frozen-forecast.md")
RANKINGS = {"gbm_expected": "Gradient boosting (break model)", "glm_expected": "Readable GLM",
            "past_breaks": "Past breaks on the pipe", "age": "Pipe age"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def forecast(pipes: pd.DataFrame, breaks: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Each pipe in service: expected breaks over the next window from both models, and the two baselines."""
    from .benchmark import _design, readable_glm

    now, _ = current_scores(pipes, breaks)
    data_end = breaks["date"].max().normalize()
    train = snapshots(pipes, breaks, [f"{y}-01-01" for y in range(FIRST_CUTOFF, data_end.year - WINDOW_YEARS + 1)])
    glm = readable_glm(train)
    base = baseline_scores(now)
    out = pd.DataFrame({
        "pipe_id": now["pipe_id"].astype("int64"), "material": now["material"].astype(str),
        "length_m": now["length_m"].round(2),
        "gbm_expected": now["expected"].round(6),
        "glm_expected": (glm.predict(_design(now)) * km(now).to_numpy()).round(6),
        "past_breaks": base["past_breaks"].round(6), "age": base["age"].round(6),
    }).sort_values("pipe_id", ignore_index=True)
    return out, data_end + pd.Timedelta(days=1)


def freeze(pipes: pd.DataFrame, breaks: pd.DataFrame, path: Path = FORECAST, record: Path = RECORD,
           force: bool = False) -> dict:
    """Write the forecast and its public record. Refuses to overwrite a record unless ``force``."""
    if record.exists() and not force:
        raise FileExistsError(f"{record} already holds a frozen forecast; a new one would replace the test")
    out, start = forecast(pipes, breaks)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False, lineterminator="\n")
    end = start + pd.DateOffset(years=WINDOW_YEARS) - pd.Timedelta(days=1)
    rec = {
        "frozen_on": dt.date.today().isoformat(),
        "breaks_known_through": (start - pd.Timedelta(days=1)).date().isoformat(),
        "window_start": start.date().isoformat(), "window_end": end.date().isoformat(),
        "scored_from": scored_from(dt.date.today().isoformat(), start).date().isoformat(),
        "pipes": int(len(out)), "km": round(float(out["length_m"].sum()) / 1000, 1),
        "expected_breaks": {"gbm_expected": round(float(out["gbm_expected"].sum()), 1),
                            "glm_expected": round(float(out["glm_expected"].sum()), 1)},
        "forecast_file": path.as_posix(), "forecast_sha256": _sha256(path),
    }
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    return rec


def scored_from(frozen_on: str, window_start) -> pd.Timestamp:
    """Breaks count only from the day after the record was made public, never from the window's start.

    The window starts the day after the last known break, which can be weeks before the forecast is
    committed; breaks in that gap had already happened when it was frozen, so they are left out.
    """
    return max(pd.Timestamp(window_start), pd.Timestamp(frozen_on) + pd.Timedelta(days=1))


def score(breaks: pd.DataFrame, path: Path = FORECAST, record: Path = RECORD,
          today: pd.Timestamp | None = None) -> tuple[pd.DataFrame, dict]:
    """Share of breaks since the freeze that fell in each ranking's riskiest 10% of length."""
    rec = json.loads(record.read_text(encoding="utf-8"))
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing; the frozen forecast can only be scored with the original file")
    if _sha256(path) != rec["forecast_sha256"]:
        raise ValueError(f"{path} does not match the checksum recorded on {rec['frozen_on']}: it has been changed")
    fc = pd.read_csv(path)
    window = (pd.Timestamp(rec["window_end"]) - pd.Timestamp(rec["window_start"])).days + 1
    start = pd.Timestamp(rec.get("scored_from") or scored_from(rec["frozen_on"], rec["window_start"]))
    end = pd.Timestamp(rec["window_end"])
    dates = breaks["date"].dt.tz_localize(None) if breaks["date"].dt.tz is not None else breaks["date"]
    since = breaks[(dates >= start) & (dates < end + pd.Timedelta(days=1))]
    counts = since["pipe_id"].dropna().astype("int64").value_counts()
    fc["future_breaks"] = fc["pipe_id"].map(counts).fillna(0)
    last = min(dates.max(), end) if len(dates) else start
    elapsed = max((last - start).days + 1, 0) / window  # expected breaks are for the whole window
    rows = [{"ranking": label, "capture_10pct": capture(fc, col, (0.10,))[0.10]} for col, label in RANKINGS.items()]
    status = {"breaks_since": int(fc["future_breaks"].sum()), "breaks_off_list": int(len(since) - fc["future_breaks"].sum()),
              "data_through": last.date().isoformat() if len(dates) else None, "share_of_window": elapsed,
              "scored_from": start.date().isoformat(),
              "expected_so_far": {k: v * elapsed for k, v in rec["expected_breaks"].items()}}
    return pd.DataFrame(rows), status


def report(rec: dict, scores: pd.DataFrame | None = None, status: dict | None = None) -> str:
    lines = [
        "# Frozen forecast: water main breaks, scored on breaks recorded after it",
        "",
        "*Written by `kops freeze` and updated by `kops score-frozen`.*",
        "",
        f"On {rec['frozen_on']}, with breaks known through {rec['breaks_known_through']}, every pipe in service "
        f"({rec['pipes']:,} pipes, {rec['km']:,} km) was given its expected breaks for {rec['window_start']} to "
        f"{rec['window_end']} by the break model and by the readable GLM, next to the two rules a utility might use "
        "without a model. The backtests elsewhere were run on years already published, and some choices (the "
        "readable GLM's inputs among them) were made after seeing them; this forecast was fixed before its breaks "
        "happened, so it is the clean test of both models.",
        "",
        f"The per-pipe forecast is a ranking of the network's weak points, so it is kept in `{rec['forecast_file']}` "
        "and not published. Its SHA-256 is recorded here and in "
        "[frozen-forecast.json](frozen-forecast.json); `kops score-frozen` refuses to score a file that does not match "
        "it, so the forecast cannot be edited after the fact:",
        "",
        f"`{rec['forecast_sha256']}`",
        "",
        f"Expected breaks over the window: {rec['expected_breaks']['gbm_expected']:,.0f} (break model) and "
        f"{rec['expected_breaks']['glm_expected']:,.0f} (readable GLM). "
        f"Only breaks dated from {rec.get('scored_from') or scored_from(rec['frozen_on'], rec['window_start']).date()} "
        "count: the day after the record was committed, so no break that had already happened when the forecast was "
        "frozen can help it.",
        "",
        "## Score so far",
        "",
    ]
    if scores is None or not status or status["breaks_since"] == 0:
        lines += ["No breaks have been published for the window yet. Rerun `kops fetch water_main_breaks --force` "
                  "and `kops score-frozen` as the City adds them.", ""]
        return "\n".join(lines)
    lines += [
        f"Breaks from {status['scored_from']} through {status['data_through']}: {status['breaks_since']:,} on forecast pipes "
        f"({status['share_of_window']:.0%} of the window), against "
        f"{status['expected_so_far']['gbm_expected']:,.0f} expected by the break model and "
        f"{status['expected_so_far']['glm_expected']:,.0f} by the readable GLM for that share. "
        f"{status['breaks_off_list']:,} more were on pipes not in the forecast (laid since, or not matched).",
        "",
        "| ranking | breaks in its riskiest 10% of length |",
        "|---|---:|",
        *[f"| {r.ranking} | {r.capture_10pct:.1%} |" for r in scores.itertuples()],
        "",
        "Early in the window these shares rest on few breaks and move a lot; the backtests caught about half.",
        "",
    ]
    return "\n".join(lines)
