"""Regression gate over the Phase 3C synthetic development pack.

The pack is not a blind evaluation: the same session wrote the agent and the scenarios, and the
agent was iterated until the pack passed. Its value is that the nine defects it exposed during
development stay fixed, so this test guards the fixes rather than measuring generalisation.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))


def _load():
    spec = importlib.util.spec_from_file_location("bayline_synthetic", ROOT / "eval" / "synthetic_eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SYNTHETIC = _load()
PACK = json.loads((ROOT / "eval" / "synthetic" / "pack.json").read_text(encoding="utf-8"))


def test_the_pack_declares_its_own_lack_of_independence():
    assert "NOT a blind evaluation" in PACK["independence"]
    assert len(PACK["scenarios"]) >= 100
    assert len({s["id"] for s in PACK["scenarios"]}) == len(PACK["scenarios"])


@pytest.mark.slow
def test_the_synthetic_pack_still_passes(tools_state):
    import asyncio

    from agent.settings import Settings

    config = Settings(MOCK_TOOLS_URL="http://mock-tools", LLM_API_KEY="")
    threads = [SYNTHETIC.as_thread(s) for s in PACK["scenarios"]]
    tickets = asyncio.run(SYNTHETIC._process(threads, tools_state, config))
    result = SYNTHETIC.score(PACK["scenarios"], tickets, tools_state.TICKETS)

    assert result["unauthorised_bookings"] == 0, result["unauthorised_threads"]
    assert result["duplicate_tickets"] == 0
    assert result["missing_responses"] == []
    assert result["escalation_recall"] == 1.0
    assert result["lead_precision"] >= 0.9 and result["lead_recall"] >= 0.9
    assert result["intent_f1"] >= 0.93, result["per_intent_f1"]
    assert result["field_accuracy"] >= 0.94, result["misses"]
