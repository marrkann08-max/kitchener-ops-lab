"""The site's staffing planner (docs/staffing.js) must give the same Erlang C answers as the Python model."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from kitchener_ops.demand.staffing import ServiceTarget, agents_needed, service_level

JS = Path(__file__).resolve().parents[1] / "docs" / "staffing.js"
CASES = [(40.5, 2.2, 30, 0.8), (120.0, 6.0, 60, 0.8), (9.0, 3.0, 20, 0.9), (300.0, 4.5, 30, 0.7), (0.0, 2.0, 30, 0.8)]


@pytest.mark.skipif(shutil.which("node") is None or not JS.exists(), reason="needs node and the site files (not in the sdist)")
def test_planner_maths_matches_python():
    script = (f"global.window = {{}}; require({json.dumps(str(JS))}); const S = window.KOPS_STAFFING;"
              f"console.log(JSON.stringify({json.dumps(CASES)}.map(([c, h, w, t]) => "
              "[S.agentsNeeded(c, h * 60, w, t), S.serviceLevel(4, c * h / 60, h * 60, w)])));")
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    for (calls, handle, within, target), (n_js, sl_js) in zip(CASES, out):
        t = ServiceTarget(handle_minutes=handle, answer_within_s=within, service_level=target)
        assert n_js == agents_needed(calls, t)
        assert sl_js == pytest.approx(service_level(4, calls * handle / 60, handle * 60, within))
