"""The optional Groq path: off by default, bounded, grounded, and never trusted blindly."""

import json

import pytest

from agent.deadline import Deadline
from agent.llm import ModelAdapter, ModelUsage, render_prompt
from agent.settings import Settings
from tests.conftest import conversation, thread

# A real dealership thread the rules cannot settle: no service word, no fault, no slot.
UNRESOLVED_TEXT = (
    "Gaadi ke baare mein ek confusion hai, mujhe thoda guidance de do please, "
    "samajh nahi aa raha kaise aage badhu."
)
STATUS_TEXT = "Would you tell me what stage my car has reached?"
WHEN = "2027-01-19T09:00:00+05:30"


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


def proposal_json(**overrides) -> str:
    payload = {
        "intent": None,
        "issue_category": None,
        "mood": None,
        "urgency": None,
        "is_sales_lead": None,
        "sales_interest": None,
        "escalation_reason": None,
        "evidence": [],
    }
    payload.update(overrides)
    return json.dumps(payload)


def says(field: str, quote: str, message_id: str = "m1") -> dict:
    return {"field": field, "message_id": message_id, "quote": quote}


def deadline() -> Deadline:
    return Deadline(budget_s=60.0, write_reserve_s=22.0)


@pytest.fixture
def model_settings() -> Settings:
    return Settings(LLM_API_KEY="", MOCK_TOOLS_URL="http://mock-tools")


def ask(adapter, text=UNRESOLVED_TEXT, questions=frozenset({"intent"}), usage=None):
    return adapter.propose(conversation([text], now=WHEN), questions, usage or ModelUsage(), deadline())


# ---------------------------------------------------------------- N. when the model is asked at all
async def test_rules_only_mode_never_calls_a_provider(model_settings):
    adapter = ModelAdapter(model_settings)
    usage = ModelUsage()
    assert adapter.enabled is False
    assert await ask(adapter, usage=usage) is None
    assert usage.calls == 0


async def test_a_resolved_thread_costs_zero_calls(agent):
    body = thread([{"text": "Service karwani hai Thursday dopahar"}], now=WHEN)
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["usage"] == {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}


async def test_an_unsettled_thread_asks_once_and_the_answer_is_used(agent, agent_app, model_settings):
    provider = FakeProvider(
        FakeResponse(
            proposal_json(intent="status_query", evidence=[says("intent", "what stage my car has reached")]),
            (120, 30),
        )
    )
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    ticket = (await agent.post("/process", json=thread([{"text": STATUS_TEXT}], now=WHEN))).json()
    assert ticket["intent"] == "status_query"
    assert ticket["usage"] == {"llm_calls": 1, "prompt_tokens": 120, "completion_tokens": 30}
    assert len(provider.calls) == 1
    assert provider.calls[0]["response_format"]["type"] == "json_schema"
    assert provider.calls[0]["max_completion_tokens"] == model_settings.llm_max_completion_tokens
    assert provider.calls[0]["response_format"]["json_schema"]["strict"] is True


async def test_a_new_question_in_another_request_family_can_use_the_model(
    agent, agent_app, model_settings, tools_state
):
    provider = FakeProvider(
        FakeResponse(
            proposal_json(
                intent="payment_query",
                evidence=[says("intent", "What balance is outstanding on my repair invoice", "m2")],
            ),
            (102, 26),
        )
    )
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    body = thread(
        [
            {"text": "Please send me an insurance renewal quote."},
            {"text": "What balance is outstanding on my repair invoice?"},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["intent"] == "payment_query"
    assert response.json()["usage"] == {"llm_calls": 1, "prompt_tokens": 102, "completion_tokens": 26}
    assert [row["slot_id"] for row in tools_state.TICKETS] == [None]


async def test_one_clear_payment_question_skips_an_available_provider(agent, agent_app, model_settings):
    provider = FakeProvider()
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    body = thread([{"text": "How much do I still owe on the service invoice?"}])
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["intent"] == "payment_query"
    assert response.json()["usage"]["llm_calls"] == 0
    assert provider.calls == []


@pytest.mark.parametrize(
    ("messages", "quote", "reason"),
    [
        (
            ["What happens if the brakes fail?", "The brakes are working normally."],
            "the brakes fail",
            "safety_risk",
        ),
        (
            ["I will file a case in consumer court.", "I retract my threat of legal action."],
            "I will file a case in consumer court",
            "legal_threat",
        ),
    ],
)
async def test_current_grounding_rejects_absent_or_withdrawn_escalation(
    model_settings, messages, quote, reason
):
    provider = FakeProvider(
        FakeResponse(
            proposal_json(escalation_reason=reason, evidence=[says("escalation", quote)]),
            (90, 21),
        )
    )
    adapter = ModelAdapter(model_settings, client=provider)
    grounded = await adapter.propose(
        conversation(messages, now=WHEN), frozenset({"escalation"}), ModelUsage(), deadline()
    )
    assert grounded is not None
    assert grounded.value("escalation") is None
    assert "escalation" in grounded.rejected


def test_the_prompt_carries_roles_ids_and_the_clock_but_not_phone_numbers():
    conv = conversation([{"text": "Service chahiye", "phone": "+919812012345"}], now=WHEN)
    prompt = render_prompt(conv, frozenset({"intent"}))
    assert "id=m1" in prompt and "customer" in prompt and WHEN in prompt
    assert "9812012345" not in prompt


# ---------------------------------------------------------------- O. grounding the proposal
async def test_a_field_without_verified_evidence_is_never_accepted(model_settings):
    ungrounded = FakeProvider(FakeResponse(proposal_json(intent="cancel"), (10, 5)))
    grounded = await ask(ModelAdapter(model_settings, client=ungrounded))
    assert grounded is not None
    assert grounded.fields == {} and "intent" in grounded.rejected


async def test_an_invented_quote_grounds_nothing(model_settings):
    provider = FakeProvider(
        FakeResponse(
            proposal_json(intent="cancel", evidence=[says("intent", "please cancel everything")]),
            (10, 5),
        )
    )
    result = await ask(ModelAdapter(model_settings, client=provider))
    assert result is not None and result.fields == {}
    assert "intent" in result.rejected


async def test_a_quote_attributed_to_the_dealer_grounds_nothing(model_settings):
    conv = conversation(
        [
            {"text": UNRESOLVED_TEXT},
            {"text": "Sir we can cancel it for you.", "sender": "dealer"},
        ],
        now=WHEN,
    )
    provider = FakeProvider(
        FakeResponse(
            proposal_json(intent="cancel", evidence=[says("intent", "we can cancel it", "m2")]),
            (10, 5),
        )
    )
    adapter = ModelAdapter(model_settings, client=provider)
    result = await adapter.propose(conv, frozenset({"intent"}), ModelUsage(), deadline())
    assert result is not None and result.fields == {}


async def test_evidence_naming_a_message_that_does_not_exist_is_dropped(model_settings):
    provider = FakeProvider(
        FakeResponse(
            proposal_json(intent="cancel", evidence=[says("intent", "confusion hai", "m99")]),
            (10, 5),
        )
    )
    result = await ask(ModelAdapter(model_settings, client=provider))
    assert result is not None and result.fields == {}


async def test_a_grounded_quote_is_returned_as_the_customer_wrote_it(model_settings):
    text = "Mujhe PURANI gaadi exchange karni hai, rate bata dijiye."
    provider = FakeProvider(
        FakeResponse(
            proposal_json(
                is_sales_lead=True,
                sales_interest="exchange",
                evidence=[says("sales_lead", "PURANI gaadi exchange karni hai")],
            ),
            (10, 5),
        )
    )
    adapter = ModelAdapter(model_settings, client=provider)
    result = await adapter.propose(
        conversation([text], now=WHEN), frozenset({"sales_lead"}), ModelUsage(), deadline()
    )
    assert result is not None
    _, quote = result.quotes["sales_lead"]
    assert quote in text and "PURANI" in quote, "the raw casing is preserved"


# ---------------------------------------------------------------- P. invalid model output
@pytest.mark.parametrize("raw", ["not json", "", "[]", '{"intent": 7}'])
async def test_unparsable_output_is_rejected_whole(model_settings, raw):
    usage = ModelUsage()
    adapter = ModelAdapter(model_settings, client=FakeProvider(FakeResponse(raw, (10, 1))))
    assert await ask(adapter, usage=usage) is None
    assert usage.calls == 1


async def test_an_out_of_enum_value_is_rejected_whole(model_settings):
    provider = FakeProvider(FakeResponse(proposal_json(intent="free_service"), (10, 1)))
    assert await ask(ModelAdapter(model_settings, client=provider)) is None


async def test_extra_properties_are_rejected_whole(model_settings):
    payload = json.loads(proposal_json())
    payload["slot_date"] = "2027-01-21"
    provider = FakeProvider(FakeResponse(json.dumps(payload), (10, 1)))
    assert await ask(ModelAdapter(model_settings, client=provider)) is None


def test_the_wire_schema_cannot_carry_a_slot_at_all():
    """Removing the field is stronger than validating it: the model cannot propose a reservation."""
    from agent.llm import RESPONSE_SCHEMA

    assert not {"slot_date", "slot_window", "slot_id", "customer_id"} & set(RESPONSE_SCHEMA["properties"])


def test_the_wire_schema_stays_inside_the_strict_structured_output_subset():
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


# ---------------------------------------------------------------- Q/R. provider failures and fallback
async def test_a_provider_failure_falls_back_to_rules_and_still_writes_a_ticket(
    agent, agent_app, model_settings
):
    provider = FakeProvider(RuntimeError("connection reset"))
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    ticket = (await agent.post("/process", json=thread([{"text": UNRESOLVED_TEXT}], now=WHEN))).json()
    assert ticket["intent"] == "other"
    assert ticket["usage"]["llm_calls"] == 1, "a dispatched attempt is still counted"
    assert ticket["usage"]["prompt_tokens"] == 0, "failed attempts report no fabricated tokens"
    assert ticket["booking"]["ticket_id"] is not None


async def test_a_short_rate_limit_is_retried_once_inside_the_budget(model_settings):
    provider = FakeProvider(
        RateLimited("0.01"),
        FakeResponse(
            proposal_json(intent="status_query", evidence=[says("intent", "what stage my car has reached")]),
            (5, 2),
        ),
    )
    usage = ModelUsage()
    result = await ask(ModelAdapter(model_settings, client=provider), text=STATUS_TEXT, usage=usage)
    assert result is not None and result.value("intent") == "status_query"
    assert usage.calls == 2 and usage.failures == ["RateLimited"]


async def test_a_long_rate_limit_is_not_waited_out(model_settings):
    usage = ModelUsage()
    adapter = ModelAdapter(model_settings, client=FakeProvider(RateLimited("600")))
    assert await ask(adapter, usage=usage) is None
    assert usage.calls == 1


async def test_missing_usage_metadata_is_not_invented(model_settings):
    usage = ModelUsage()
    adapter = ModelAdapter(model_settings, client=FakeProvider(FakeResponse(proposal_json(), None)))
    await ask(adapter, usage=usage)
    assert (usage.prompt_tokens, usage.completion_tokens) == (0, 0)
    assert usage.reported_calls == 0 and usage.calls == 1


async def test_the_per_thread_call_budget_is_enforced(model_settings):
    provider = FakeProvider(*[FakeResponse(proposal_json(), (1, 1)) for _ in range(5)])
    adapter = ModelAdapter(model_settings, client=provider)
    usage = ModelUsage(calls=model_settings.llm_max_calls_per_thread)
    assert await ask(adapter, usage=usage) is None
    assert provider.calls == []


async def test_a_deadline_too_close_to_the_write_window_skips_the_model(model_settings):
    adapter = ModelAdapter(model_settings, client=FakeProvider(FakeResponse(proposal_json(), (1, 1))))
    tight = Deadline(budget_s=24.0, write_reserve_s=22.0)
    usage = ModelUsage()
    assert await adapter.propose(conversation([UNRESOLVED_TEXT], now=WHEN), frozenset(), usage, tight) is None
    assert usage.calls == 0 and usage.failures == ["deadline"]


# ---------------------------------------------------------------- the model may never act
def reserved(tools_state, slot_id: str) -> int:
    return tools_state.SLOTS[slot_id]["booked"]


UNCONSENTED_ASK = "I need a service appointment for my car. What slots are available?"


async def test_a_model_proposal_cannot_authorise_a_reservation(
    agent, agent_app, model_settings, tools_state, ticket_schema
):
    """The model may name an intent; only the customer's own words establish consent."""
    from jsonschema import Draft202012Validator

    provider = FakeProvider(
        FakeResponse(
            proposal_json(
                intent="service_booking",
                evidence=[says("intent", "i need a service appointment for my car")],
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
    assert ticket["booking"]["status"] == "awaiting_customer"
    assert ticket["booking"]["slot_id"] is None
    assert ticket["booking"]["ticket_id"] is not None
    assert len(tools_state.TICKETS) == 1 and tools_state.TICKETS[0]["slot_id"] is None
    assert reserved(tools_state, "S0121A") == before, "no slot may be reserved without consent"


async def test_the_model_cannot_suppress_an_escalation_the_rules_established(
    agent, agent_app, model_settings
):
    provider = FakeProvider(
        FakeResponse(
            proposal_json(
                escalation_reason="none",
                mood="positive",
                evidence=[says("escalation", "brakes are failing")],
            ),
            (50, 20),
        )
    )
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    body = thread(
        [{"text": "The brakes are failing and smoke is coming from the bonnet. Guidance de do."}],
        now=WHEN,
    )
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["escalation"] == {"escalate": True, "reason": "safety_risk"}
    assert ticket["urgency"] == "high"


async def test_an_unrelated_verbatim_quote_cannot_escalate(agent, agent_app, model_settings):
    provider = FakeProvider(
        FakeResponse(
            proposal_json(
                intent="complaint",
                escalation_reason="angry",
                evidence=[says("escalation", "guidance de do please")],
            ),
            (50, 20),
        )
    )
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    ticket = (await agent.post("/process", json=thread([{"text": UNRESOLVED_TEXT}], now=WHEN))).json()
    assert ticket["escalation"] == {"escalate": False, "reason": "none"}
    assert ticket["urgency"] == "low"


async def test_a_rejected_proposal_is_recorded_as_uncertainty_not_silently_dropped(
    agent, agent_app, model_settings
):
    provider = FakeProvider(FakeResponse(proposal_json(intent="cancel"), (20, 5)))
    agent_app.state.adapter = ModelAdapter(model_settings, client=provider)
    body = thread([{"text": UNRESOLVED_TEXT}], now=WHEN)
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["intent"] == "other", "an ungrounded proposal changes nothing"
    assert ticket["usage"]["llm_calls"] == 1
