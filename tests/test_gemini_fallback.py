"""Fallback uses the same contract, deadline and two-call budget."""
import httpx
import pytest

from agent.deadline import Deadline
from agent.llm import ModelAdapter, ModelUsage
from agent.providers import Completion
from agent.settings import Settings


class FakeProvider:
    def __init__(self, response):
        self.response = response

    async def complete(self, *args):
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


VALID = Completion(
    '{"intent":null,"issue_category":null,"mood":null,"urgency":null,'
    '"is_sales_lead":null,"sales_interest":null,"escalation_reason":null,"evidence":[]}',
    "stop", 100, 30,
)


@pytest.mark.parametrize("status", [429, 503])
async def test_fallback_on_transient_error(monkeypatch, status):
    adapter = ModelAdapter(Settings(LLM_API_KEY="fake", GEMINI_API_KEY="fake"))
    request = httpx.Request("POST", "https://example.invalid")
    error = httpx.HTTPStatusError("failure", request=request, response=httpx.Response(status, request=request))
    monkeypatch.setattr(adapter, "_ensure_provider", lambda: FakeProvider(error))
    monkeypatch.setattr(adapter, "_ensure_fallback", lambda: FakeProvider(VALID))
    usage = ModelUsage()
    assert await adapter.infer("test", usage, Deadline(95, 22)) is not None
    assert usage.calls == 2
    assert usage.reported_calls == 1
    assert usage.prompt_tokens == 100
    assert usage.completion_tokens == 30
    assert [a.provider for a in usage.attempts] == ["groq", "gemini"]


async def test_primary_success_never_uses_fallback(monkeypatch):
    adapter = ModelAdapter(Settings(LLM_API_KEY="fake", GEMINI_API_KEY="fake"))
    monkeypatch.setattr(adapter, "_ensure_provider", lambda: FakeProvider(VALID))
    def forbidden():
        pytest.fail("fallback must not run")
    monkeypatch.setattr(adapter, "_ensure_fallback", forbidden)
    usage = ModelUsage()
    assert await adapter.infer("test", usage, Deadline(95, 22)) is not None
    assert usage.calls == 1


async def test_invalid_primary_counts_both_completions(monkeypatch):
    adapter = ModelAdapter(Settings(LLM_API_KEY="fake", GEMINI_API_KEY="fake"))
    monkeypatch.setattr(adapter, "_ensure_provider", lambda: FakeProvider(Completion("{}", "stop", 20, 5)))
    monkeypatch.setattr(adapter, "_ensure_fallback", lambda: FakeProvider(VALID))
    usage = ModelUsage()
    assert await adapter.infer("test", usage, Deadline(95, 22)) is not None
    assert (usage.calls, usage.reported_calls, usage.prompt_tokens, usage.completion_tokens) == (2, 2, 120, 35)


async def test_fallback_respects_call_budget(monkeypatch):
    adapter = ModelAdapter(Settings(LLM_API_KEY="fake", GEMINI_API_KEY="fake", LLM_MAX_CALLS_PER_THREAD=1))
    monkeypatch.setattr(adapter, "_ensure_provider", lambda: FakeProvider(Completion("{}", "stop", 20, 5)))
    usage = ModelUsage()
    assert await adapter.infer("test", usage, Deadline(95, 22)) is None
    assert usage.calls == 1
