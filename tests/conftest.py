"""Collects @pytest.mark.scenario(capability, name) results into a traceability
file (paper/data/traceability.json) used by the IEEE paper's Table II."""
import json
from pathlib import Path

import pytest

OUT = Path(__file__).resolve().parents[1] / "paper" / "data" / "traceability.json"
_results: dict[str, dict] = {}


def pytest_configure(config):
    config.addinivalue_line("markers", "scenario(capability, name): OpenSpec scenario covered by this test")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call":
        return
    for m in item.iter_markers("scenario"):
        cap, name = m.args
        key = f"{cap}::{name}"
        entry = _results.setdefault(key, {"capability": cap, "scenario": name, "tests": [], "passed": True})
        entry["tests"].append(item.nodeid)
        entry["passed"] &= rep.passed


def pytest_sessionfinish(session, exitstatus):
    if not _results:
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(_results.values(), key=lambda r: (r["capability"], r["scenario"]))
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
