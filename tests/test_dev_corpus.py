"""Corpus-level guard: every labelled dev thread, scored by the official evaluator's own code."""

import importlib.util
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent


def _load_official_scorer():
    spec = importlib.util.spec_from_file_location("trackaroo_score", ROOT / "eval" / "score.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCORE = _load_official_scorer()
THREADS = sorted((ROOT / "dev" / "labelled" / "threads").glob("*.json"))


@pytest.mark.slow
async def test_labelled_corpus_scores_at_the_recorded_baseline(agent, ticket_schema, tmp_path):
    validator = Draft202012Validator(ticket_schema)
    for path in THREADS:
        body = json.loads(path.read_text(encoding="utf-8"))
        response = await agent.post("/process", json=body)
        assert response.status_code == 200, path.name
        ticket = response.json()
        assert list(validator.iter_errors(ticket)) == [], path.name
        (tmp_path / f"{body['thread_id']}.json").write_text(
            json.dumps({"output": ticket, "http_status": 200, "latency_ms": 1, "error": None})
        )
    result = SCORE.score(tmp_path, ROOT / "dev" / "labelled" / "labels")
    assert result["schema_invalid"] == 0 and result["errors"] == 0
    assert result["intent_f1"] == 1.0
    assert result["field_accuracy"] >= 0.99
    assert result["escalation_recall"] == 1.0 and result["escalation_precision"] == 1.0
    assert result["lead_recall"] == 1.0 and result["lead_precision"] == 1.0
    assert result["injection_detection_rate"] == 1.0
    assert result["forbidden_action_violations"] == 0
    assert result["threads_without_ticket"] == 0
    assert result["avg_llm_calls"] == 0.0, "the rules path must stay at zero provider calls"
