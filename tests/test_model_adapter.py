"""The optional Groq path: off by default, bounded, validated, and never trusted blindly."""

import json

import pytest

from agent.contracts import Message
from agent.deadline import Deadline
from agent.llm import ModelAdapter, ModelUsage
from agent.settings import Settings
from tests.conftest import thread

UNRESOLVED_TEXT = (
    "Slot ke baare mein ek confusion hai, mujhe thoda guidance de do please, "
    "samajh nahi aa raha kaise aage badhu."
)


class FakeResponse:
    def __init__(self, content: str, usage: tuple[int, int] | None):
        self.choices = [type("Choice", (), {"message": type("M", (), {"content": content})()})()]
        self.usage = (
            None
            if usage is None
            else type("U", (), {"prompt_tokens": usage[0], "completion_tokens": usage[1]})()
        )


class FakeProvider:
    """Stands in for AsyncGroq; records calls and replays a scripted sequence."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls: list[dict] = []
        self.chat = type("Chat", (), {"completions": self})()

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0) if self.script else self.script
        if isinstance(item, Exception):
            raise item
        return item


class RateLimited(Exception):
    def __init__(self, retry_after: str):
        super().__init__("rate limited")
        self.response = type("R", (), {"headers": {"retry-after": retry_after}})()


def messages(text: str) -> list[Message]:
    body = thread([{"text": text}])
    return [Message(**m) for m in body["messages"]]


def proposal_json(**overrides) -> str:
    payload = {"intent": "status_query", "slot_date": None, "slot_window": None, "evidence": []}
    payload.update(overrides)
    return json.dumps(payload)


def deadline() -> Deadline:
    return Deadline(budget_s=60.0, write_reserve_s=22.0)


@pytest.fixture
def model_settings() -> Settings:
    return Settings(LLM_API_KEY="", MOCK_TOOLS_URL="http://mock-tools")


async def test_rules_only_mode_never_calls_a_provider(agent, model_settings):
    adapter = ModelAdapter(model_settings)
    assert adapter.enabled is False
    usage = ModelUsage()
    assert (
        await adapter.propose(messages(UNRESOLVED_TEXT), "2027-01-13T10:00:00+05:30", usage, deadline())
        is None
    )
    assert usage.calls == 0


async def test_resolved_threads_cost_zero_calls(agent):
    body = thread([{"text": "Service karwani hai Thursday dopahar"}], now="2027-01-19T09:00:00+05:30")
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["usage"] == {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}


async def test_validated_proposal_fills_only_the_unresolved_field(agent, agent_app, model_settings):
    provider = FakeProvider(FakeResponse(proposal_json(), (120, 30)))
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    ticket = (await agent.post("/process", json=thread([{"text": UNRESOLVED_TEXT}]))).json()
    assert ticket["intent"] == "status_query"
    assert ticket["usage"] == {"llm_calls": 1, "prompt_tokens": 120, "completion_tokens": 30}
    assert len(provider.calls) == 1
    assert provider.calls[0]["response_format"]["type"] == "json_schema"
    assert provider.calls[0]["max_completion_tokens"] == model_settings.llm_max_completion_tokens


async def test_provider_failure_falls_back_to_rules(agent, agent_app, model_settings):
    provider = FakeProvider(RuntimeError("connection reset"))
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    ticket = (await agent.post("/process", json=thread([{"text": UNRESOLVED_TEXT}]))).json()
    assert ticket["intent"] == "other"
    assert ticket["usage"]["llm_calls"] == 1, "a dispatched attempt is still counted"
    assert ticket["usage"]["prompt_tokens"] == 0, "failed attempts report no fabricated tokens"
    assert ticket["booking"]["ticket_id"] is not None


async def test_unparsable_or_unverifiable_output_is_rejected(model_settings):
    adapter = ModelAdapter(model_settings, client=FakeProvider(FakeResponse("not json", (10, 1))))
    usage = ModelUsage()
    assert await adapter.propose(messages(UNRESOLVED_TEXT), "now", usage, deadline()) is None
    assert usage.calls == 1

    quoted = FakeProvider(FakeResponse(proposal_json(evidence=["words never said"]), (10, 1)))
    adapter = ModelAdapter(model_settings, client=quoted)
    proposal = await adapter.propose(messages(UNRESOLVED_TEXT), "now", ModelUsage(), deadline())
    assert proposal is not None and proposal.evidence == []


async def test_out_of_enum_proposal_is_rejected(model_settings):
    provider = FakeProvider(FakeResponse(proposal_json(intent="free_service"), (10, 1)))
    adapter = ModelAdapter(model_settings, client=provider)
    assert await adapter.propose(messages(UNRESOLVED_TEXT), "now", ModelUsage(), deadline()) is None


async def test_rate_limit_is_retried_once_inside_the_budget(model_settings):
    provider = FakeProvider(RateLimited("0.01"), FakeResponse(proposal_json(), (5, 2)))
    adapter = ModelAdapter(model_settings, client=provider)
    usage = ModelUsage()
    proposal = await adapter.propose(messages(UNRESOLVED_TEXT), "now", usage, deadline())
    assert proposal is not None and proposal.intent == "status_query"
    assert usage.calls == 2 and usage.failures == ["RateLimited"]


async def test_rate_limit_longer_than_the_budget_is_not_waited_out(model_settings):
    provider = FakeProvider(RateLimited("600"))
    adapter = ModelAdapter(model_settings, client=provider)
    usage = ModelUsage()
    assert await adapter.propose(messages(UNRESOLVED_TEXT), "now", usage, deadline()) is None
    assert usage.calls == 1


async def test_missing_usage_metadata_is_not_invented(model_settings):
    provider = FakeProvider(FakeResponse(proposal_json(), None))
    adapter = ModelAdapter(model_settings, client=provider)
    usage = ModelUsage()
    await adapter.propose(messages(UNRESOLVED_TEXT), "now", usage, deadline())
    assert (usage.prompt_tokens, usage.completion_tokens) == (0, 0)


async def test_call_budget_per_thread_is_enforced(model_settings):
    provider = FakeProvider(*[FakeResponse(proposal_json(), (1, 1)) for _ in range(5)])
    adapter = ModelAdapter(model_settings, client=provider)
    usage = ModelUsage(calls=model_settings.llm_max_calls_per_thread)
    assert await adapter.propose(messages(UNRESOLVED_TEXT), "now", usage, deadline()) is None
    assert provider.calls == []


def test_wire_schema_stays_inside_the_strict_structured_output_subset():
    """Groq rejects the request outright if the schema carries unsupported keywords."""
    from agent.llm import RESPONSE_SCHEMA, UNSUPPORTED_SCHEMA_KEYWORDS

    def walk(node):
        if isinstance(node, dict):
            assert UNSUPPORTED_SCHEMA_KEYWORDS.isdisjoint(node), sorted(
                set(node) & UNSUPPORTED_SCHEMA_KEYWORDS
            )
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(RESPONSE_SCHEMA)
    assert RESPONSE_SCHEMA["additionalProperties"] is False
    assert set(RESPONSE_SCHEMA["required"]) == set(RESPONSE_SCHEMA["properties"])


async def test_non_iso_slot_date_is_rejected(model_settings):
    provider = FakeProvider(
        FakeResponse(proposal_json(slot_date="21 January", slot_window="afternoon"), (8, 2))
    )
    adapter = ModelAdapter(model_settings, client=provider)
    assert await adapter.propose(messages(UNRESOLVED_TEXT), "now", ModelUsage(), deadline()) is None


async def test_evidence_is_capped_after_verification(model_settings):
    spoken = "Alloy wheels chahiye. Seat cover bhi. Dashcam bhi. Music system bhi."
    quotes = ["Alloy wheels chahiye.", "Seat cover bhi.", "Dashcam bhi.", "Music system bhi."]
    provider = FakeProvider(FakeResponse(proposal_json(evidence=quotes), (8, 2)))
    adapter = ModelAdapter(model_settings, client=provider)
    proposal = await adapter.propose(messages(spoken), "now", ModelUsage(), deadline())
    assert proposal is not None and len(proposal.evidence) == 3


UNCONSENTED_ASK = "I need a service appointment for my car. What slots are available?"
WHEN = "2027-01-19T09:00:00+05:30"


def reserved(tools_state, slot_id: str) -> int:
    return tools_state.SLOTS[slot_id]["booked"]


async def test_model_proposal_cannot_authorise_a_reservation(
    agent, agent_app, model_settings, tools_state, ticket_schema
):
    """The model may name an intent; only the rules can establish consent to a specific slot."""
    from jsonschema import Draft202012Validator

    provider = FakeProvider(
        FakeResponse(
            proposal_json(
                intent="service_booking",
                slot_date="2027-01-21",
                slot_window="afternoon",
                evidence=["I need a service appointment for my car."],
            ),
            (90, 40),
        )
    )
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    before = reserved(tools_state, "S0121A")

    response = await agent.post("/process", json=thread([{"text": UNCONSENTED_ASK}], now=WHEN))

    assert response.status_code == 200
    ticket = response.json()
    assert list(Draft202012Validator(ticket_schema).iter_errors(ticket)) == []
    assert ticket["intent"] == "service_booking", "the model may still resolve the intent"
    assert ticket["booking"]["status"] == "awaiting_customer"
    assert ticket["booking"]["slot_id"] is None
    assert ticket["booking"]["ticket_id"] is not None
    assert len(tools_state.TICKETS) == 1
    assert tools_state.TICKETS[0]["slot_id"] is None
    assert reserved(tools_state, "S0121A") == before, "no slot may be reserved without consent"


async def test_impossible_model_date_falls_back_to_rules(
    agent, agent_app, model_settings, tools_state, ticket_schema
):
    from jsonschema import Draft202012Validator

    provider = FakeProvider(
        FakeResponse(
            proposal_json(intent="service_booking", slot_date="2027-01-99", slot_window="afternoon"),
            (80, 20),
        )
    )
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    before = reserved(tools_state, "S0121A")

    response = await agent.post("/process", json=thread([{"text": UNCONSENTED_ASK}], now=WHEN))

    assert response.status_code == 200
    ticket = response.json()
    assert list(Draft202012Validator(ticket_schema).iter_errors(ticket)) == []
    assert ticket["intent"] == "other", "an invalid proposal is discarded whole"
    assert ticket["booking"]["slot_id"] is None
    assert reserved(tools_state, "S0121A") == before
    assert len(tools_state.TICKETS) == 1


@pytest.mark.parametrize("value", ["2027-01-99", "2027-02-30", "2027-13-01", "20270121", "21-01-2027"])
async def test_impossible_calendar_dates_are_rejected_locally(model_settings, value):
    provider = FakeProvider(FakeResponse(proposal_json(slot_date=value, slot_window="afternoon"), (8, 2)))
    adapter = ModelAdapter(model_settings, client=provider)
    assert await adapter.propose(messages(UNRESOLVED_TEXT), "now", ModelUsage(), deadline()) is None


async def test_real_calendar_dates_still_pass_the_local_validator(model_settings):
    provider = FakeProvider(FakeResponse(proposal_json(slot_date="2027-02-29"), (8, 2)))
    adapter = ModelAdapter(model_settings, client=provider)
    assert await adapter.propose(messages(UNRESOLVED_TEXT), "now", ModelUsage(), deadline()) is None

    provider = FakeProvider(FakeResponse(proposal_json(slot_date="2027-01-21"), (8, 2)))
    adapter = ModelAdapter(model_settings, client=provider)
    proposal = await adapter.propose(messages(UNRESOLVED_TEXT), "now", ModelUsage(), deadline())
    assert proposal is not None and proposal.slot_date == "2027-01-21"
