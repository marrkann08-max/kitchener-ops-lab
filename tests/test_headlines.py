"""Every headline figure quoted in prose must match the saved result tables."""
from pathlib import Path

import pytest

from kitchener_ops import headlines

ROOT = Path(__file__).resolve().parents[1]
QUOTED_IN = {
    "breaks fewer than oldest-first": ["README.md", "reports/brief.md"],
    "breaks, model against oldest-first": ["README.md", "reports/brief.md"],
    "chance a year misses the target": ["reports/brief.md"],
    "risk rule trade-off": ["README.md", "reports/brief.md"],
    "simulated drop in agents": ["reports/brief.md"],
    "simulated shortfall since 2022": ["README.md", "reports/brief.md"],
    "simulated margin before 2022": ["README.md"],
    "Erlang C shortfall since 2022": ["README.md", "reports/brief.md"],
    "Erlang C against the simulation": ["reports/brief.md"],
    "simulated drop, exact": ["README.md"],
    "energy above peers": ["README.md"],
}
FIGURES = headlines.compute(ROOT / "reports" / "data")


def test_every_headline_is_checked():
    assert set(FIGURES) == set(QUOTED_IN)


@pytest.mark.parametrize("key,doc", [(k, d) for k, docs in QUOTED_IN.items() for d in docs])
def test_documents_quote_the_current_figure(key, doc):
    assert FIGURES[key] in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} should say {FIGURES[key]!r} ({key})"
