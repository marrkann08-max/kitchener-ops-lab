"""Every headline figure quoted in prose must match the saved result tables."""
from pathlib import Path

import pytest

from kitchener_ops import headlines

ROOT = Path(__file__).resolve().parents[1]
QUOTED_IN = {
    "breaks fewer than oldest-first": ["README.md", "RESULTS.md", "reports/brief.md", "MODEL_CARDS.md"],
    "breaks, model against oldest-first": ["RESULTS.md", "reports/brief.md"],
    "chance a year misses the target": ["reports/brief.md"],
    "risk rule trade-off": ["RESULTS.md", "reports/brief.md", "MODEL_CARDS.md"],
    "simulated drop in agents": ["reports/brief.md"],
    "simulated shortfall since 2022": ["README.md", "RESULTS.md", "reports/brief.md", "MODEL_CARDS.md"],
    "simulated margin before 2022": ["RESULTS.md"],
    "Erlang C shortfall since 2022": ["README.md", "RESULTS.md", "reports/brief.md"],
    "Erlang C against the simulation": ["reports/brief.md"],
    "simulated drop, exact": ["RESULTS.md", "MODEL_CARDS.md"],
    "energy above peers": ["RESULTS.md"],
    "call forecast error, day and week": ["reports/brief.md"],
    "call forecast weekly error": ["RESULTS.md"],
    "renewal lead across assumptions": ["MODEL_CARDS.md", "RESULTS.md"],
    "renewal lead if half the risk follows age": ["MODEL_CARDS.md", "RESULTS.md", "reports/water-network.md"],
    "cast iron against PVC": ["MODEL_CARDS.md", "RESULTS.md", "reports/model-benchmark.md"],
    "readable GLM capture": ["MODEL_CARDS.md", "RESULTS.md"],
    "tuning effect on demand scores": ["RESULTS.md", "reports/demand-forecast.md"],
}
FIGURES = headlines.compute(ROOT / "reports" / "data")


def test_every_headline_is_checked():
    assert set(FIGURES) == set(QUOTED_IN)


@pytest.mark.parametrize("key,doc", [(k, d) for k, docs in QUOTED_IN.items() for d in docs])
def test_documents_quote_the_current_figure(key, doc):
    assert FIGURES[key] in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} should say {FIGURES[key]!r} ({key})"


def test_readme_lists_every_source():
    from kitchener_ops.data.sources import SOURCES

    text = (ROOT / "README.md").read_text(encoding="utf-8")
    words = {15: "Fifteen", 16: "Sixteen", 17: "Seventeen", 18: "Eighteen", 19: "Nineteen", 20: "Twenty"}
    assert f"{words[len(SOURCES)]} public sources" in text
    after = text.split(f"{words[len(SOURCES)]} public sources", 1)[1].splitlines()
    start = next(i for i, line in enumerate(after) if line.startswith("|"))
    end = next(i for i in range(start, len(after)) if not after[i].startswith("|"))
    assert end - start - 2 == len(SOURCES)
