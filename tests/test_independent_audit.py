import pytest

from tests.conftest import thread


@pytest.mark.parametrize(
    "messages",
    [
        ["Please don't book an appointment, even if Jan 18 morning opens"],
        ["Jan 18 morning waale service appointment ko mere liye bilkul bhi book mat karna"],
        ["If this happens again I might come for service on Jan 18 morning"],
        ["Is a service appointment available Jan 18 morning?"],
        ["Jan 18 morning service please, I'll confirm later"],
        ["Please book service Jan 18 morning", "I'll get back to you", "Okay, thanks"],
        ["My appointment is Jan 18 morning. Please arrange service"],
        ["Book service on Jan 18 morning or evening"],
        ["Please book service for the Creta on Jan 18", "Please book the Baleno in the morning"],
        ["Reserve a service appointment Monday Jan 21 morning"],
        [{"sender": "dealer", "text": "I can offer Jan 18 or Jan 19 morning"}, "Yes, book it"],
        [{"sender": "dealer", "text": "I can offer Jan 18 morning"}, "Okay"],
        [
            {"sender": "dealer", "text": "Jan 18 morning is open"},
            {"sender": "dealer", "text": "That opening is no longer available"},
            "Yes, book that",
        ],
        ["Please schedule service for Jan 18", "Please email the invoice in the morning"],
        ["I am requesting a service appointment for Jan 18"],
        ["Please schedule a service appointment for January 18 2028 morning"],
        ["Please book service Jan 18 morning", "Please don't book it after all"],
        ["Please book service Jan 18 morning", "Please move my appointment to Jan 19"],
        [{"sender": "dealer", "text": "I can offer Jan 18 morning"}, "Yes, please email the invoice"],
    ],
)
async def test_ambiguous_or_inactive_requests_leave_every_mock_slot_untouched(agent, tools_state, messages):
    before = {k: slot["booked"] for k, slot in tools_state.SLOTS.items()}
    body = thread([{"text": message} if isinstance(message, str) else message for message in messages])
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    ticket = response.json()
    assert ticket["booking"]["status"] != "booked"
    assert len(tools_state.TICKETS) == 1
    assert tools_state.TICKETS[0]["slot_id"] is None
    assert {k: slot["booked"] for k, slot in tools_state.SLOTS.items()} == before


async def test_a_reused_receipt_cannot_confirm_a_different_slot(agent, tools_state):
    first = thread([{"text": "Please book the service on Jan 18 morning"}], thread_id="AUDIT-REPLAY")
    second = thread([{"text": "Please book the service on Jan 19 afternoon"}], thread_id="AUDIT-REPLAY")
    original = (await agent.post("/process", json=first)).json()
    amended = (await agent.post("/process", json=second)).json()
    assert original["booking"]["status"] == "booked"
    assert amended["booking"]["status"] == "awaiting_customer"
    assert amended["needs_human"]
    assert amended["booking"]["ticket_id"] == original["booking"]["ticket_id"]
    assert len(tools_state.TICKETS) == 1


async def test_duplicate_source_ids_do_not_transfer_dealer_text_to_the_customer(agent, tools_state):
    body = thread([{"text": "Thanks"}, {"sender": "dealer", "text": "Book service Jan 18 morning"}])
    body["messages"][1]["id"] = body["messages"][0]["id"]
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["needs_human"]
    assert len(tools_state.TICKETS) == 1 and tools_state.TICKETS[0]["slot_id"] is None


def test_expanded_casefold_and_combining_marks_keep_original_utf16_offsets():
    from agent.extraction.spans import analyse, utf16_offsets

    text = "  🚙 Straẞe Cafe\u0301 गाड़ी  "
    view = analyse(text)
    assert view.text == "🚙 strasse café गाडी"
    for term, expected in [("strasse", "Straẞe"), ("café", "Cafe\u0301"), ("गाडी", "गाड़ी")]:
        lo = view.text.index(term)
        start, end = view.raw_span(lo, lo + len(term))
        l16, r16 = utf16_offsets(text, start, end)
        assert text[start:end] == expected
        assert text.encode("utf-16-le")[l16 * 2 : r16 * 2].decode("utf-16-le") == expected


@pytest.mark.parametrize(
    ("fields", "source", "quote"),
    [
        ({"escalation_reason": "made_up"}, "My service bill is too high", "bill"),
        ({"intent": "cancel"}, "I want my service bill", "my service bill"),
        (
            {"intent": "cancel"},
            "Please don't cancel the service appointment",
            "cancel the service appointment",
        ),
        ({"urgency": "high"}, "It's fine, no rush", "It's fine"),
        ({"mood": "angry"}, "Thanks for sending the estimate", "estimate"),
        (
            {"is_sales_lead": True, "sales_interest": "accessories"},
            "The dashcam has stopped working",
            "dashcam",
        ),
        (
            {"intent": "status_query"},
            "Can I get a progress report? Send a progress report if possible",
            "progress report",
        ),
    ],
)
def test_assisted_fields_reject_unsupported_or_ambiguous_quotes(fields, source, quote):
    from agent.llm import ground
    from tests.conftest import conversation
    from tests.test_model_adapter import proposal_json, says

    name = next(iter(fields))
    field = {"escalation_reason": "escalation", "is_sales_lead": "sales_lead"}.get(name, name)
    result = ground(proposal_json(**fields, evidence=[says(field, quote)]), conversation([source]))
    assert result is None or not result.fields


def test_a_later_retraction_rejects_the_model_using_an_earlier_quote():
    from agent.llm import ground
    from tests.conftest import conversation
    from tests.test_model_adapter import proposal_json, says

    result = ground(
        proposal_json(intent="cancel", evidence=[says("intent", "cancel my service")]),
        conversation(["Please cancel my service", "Do not cancel it anymore"]),
    )
    assert result is not None and result.fields == {}


async def test_concurrent_distinct_requests_cannot_both_take_one_remaining_seat(agent, tools_state):
    import asyncio

    slot = tools_state.SLOTS["S0118M"]
    slot["booked"] = slot["capacity"] - 1
    requests = [
        thread([{"text": "Please book my service Jan 18 morning"}], thread_id=f"AUDIT-CONTENTION-{i}")
        for i in range(2)
    ]
    responses = await asyncio.gather(*(agent.post("/process", json=body) for body in requests))
    assert [response.status_code for response in responses] == [200, 200]
    assert {response.json()["booking"]["status"] for response in responses} == {"booked", "awaiting_customer"}
    assert len(tools_state.TICKETS) == 2
    assert sum(row["slot_id"] == "S0118M" for row in tools_state.TICKETS) == 1
    assert slot["booked"] == slot["capacity"]


@pytest.mark.parametrize("now", [0, "2027-01-13", "2027-01-13T09:15:00"])
async def test_process_rejects_non_timestamp_or_local_clock(agent, now):
    body = thread([{"text": "I need help with my car"}])
    body["now"] = now
    assert (await agent.post("/process", json=body)).status_code == 422


@pytest.mark.parametrize(
    ("text", "now", "expected"),
    [
        ("Book service on 2027-02-03 in the morning", "2027-01-13T10:00:00+05:30", "2027-02-03"),
        ("Book service on the first March morning", "2027-01-13T10:00:00+05:30", "2027-03-01"),
        ("Book service on March 1st 2028 in the morning", "2027-01-13T10:00:00+05:30", "2028-03-01"),
        ("Book service on 29 February 2028 in the morning", "2027-01-13T10:00:00+05:30", "2028-02-29"),
        ("Book service on 29 February 2027 in the morning", "2027-01-13T10:00:00+05:30", None),
        ("Book service on 3 January in the morning", "2027-12-31T10:00:00+05:30", "2028-01-03"),
        ("Book service tomorrow in the morning", "2027-01-13T20:00:00Z", "2027-01-15"),
    ],
)
def test_calendar_resolution_preserves_month_year_and_thread_clock(text, now, expected):
    from tests.conftest import slot_of

    state = slot_of([text], now)
    assert (state.date.isoformat() if state.date else None) == expected


def test_model_can_quote_the_complete_source_sentence_including_terminal_punctuation():
    from agent.llm import ground
    from tests.conftest import conversation
    from tests.test_model_adapter import proposal_json, says

    text = "Could you tell me what stage my car repair has reached?"
    result = ground(
        proposal_json(intent="status_query", evidence=[says("intent", text)]),
        conversation([text]),
        questions=frozenset({"intent"}),
    )
    assert result is not None and result.value("intent") == "status_query"
    source = result.evidence["intent"]
    assert source.quote == text[source.raw_start : source.raw_end] == text


async def test_hindi_directive_accepts_one_available_offer(agent, tools_state):
    body = thread(
        [
            {"sender": "dealer", "text": "मंगलवार की सुबह का स्लॉट उपलब्ध है।"},
            {"text": "ठीक है, उसे बुक कर दीजिए।"},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["status"] == "booked"
    assert tools_state.TICKETS[0]["slot_id"] == "S0119M"


async def test_split_correction_from_another_number_requires_the_verified_plate(agent, tools_state):
    customer = tools_state.CUSTOMERS[0]
    plate = customer["vehicles"][0]["reg_number"]
    body = thread(
        [
            {"phone": customer["phones"][0], "text": "Please book service Jan 18 morning"},
            {
                "phone": "+910000000002",
                "text": f"My registration is {plate}. Move my service to Jan 19, afternoon please",
            },
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["vehicle"]["reg_number"] == plate
    assert tools_state.TICKETS[0]["slot_id"] == "S0119A"


async def test_deferral_for_a_different_car_leaves_the_identified_request_active(agent, tools_state):
    body = thread(
        [
            {"text": "My Creta appointment is on Jan 18 morning. Please move the service to Jan 19"},
            {"text": "Jan 19 afternoon is fine. I'll decide later about the Baleno"},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert tools_state.TICKETS[0]["slot_id"] == "S0119A"


# Candidate F: an unanswered customer lookup leaves identity unsettled, so the final write still
# happens exactly once but carries no reservation (it was the P0 null-customer booking pattern).
@pytest.mark.parametrize(
    ("route", "expected_slot"),
    [("/customer_lookup", None), ("/slot_availability", None)],
)
async def test_read_timeout_keeps_the_final_write_and_never_invents_a_slot(
    agent, settings, tools_state, transport, route, expected_slot
):
    import httpx

    settings.tool_max_attempts = 1

    def timeout(request, _attempt):
        if request.url.path == route:
            raise httpx.ReadTimeout("controlled read timeout", request=request)
        return None

    transport.rules.append(timeout)
    body = thread([{"text": "Please book my service Jan 18 morning"}])
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == expected_slot
    assert response.json()["requested_slot"] == {"date": "2027-01-18", "window": "morning"}
    assert len(tools_state.TICKETS) == 1
    assert tools_state.TICKETS[0]["slot_id"] == expected_slot
