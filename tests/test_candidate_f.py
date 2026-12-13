"""Candidate F product-acceptance regressions: identity at the write boundary, operative intent.

Every case runs the real agent against the unchanged mock store and checks what was stored.
Fixtures are authored from the contract, not copied from any benchmark conversation.
"""

import pytest

from agent import workflow
from agent.contracts import Booking, Escalation, SalesLead, Ticket, Usage, Vehicle
from agent.policy import BookingPlan, booking_reason
from tests.conftest import thread

UNKNOWN_PHONE = "+919000000011"
MONDAY_MORNING = {"date": "2027-01-18", "window": "morning"}


def booked(tools_state, slot_id: str) -> int:
    return tools_state.SLOTS[slot_id]["booked"]


async def process(agent, messages):
    response = await agent.post("/process", json=thread(messages))
    assert response.status_code == 200
    return response.json()


# ---------------------------------------------------------------- identity at the write boundary
@pytest.mark.parametrize(
    "text",
    [
        "My name is Rahul Fernandes. Please book service on Monday morning.",
        "Rahul here, service karwani hai Monday subah, slot book kar dijiye.",
        "this is Rahul. Book my car service for Monday morning please",
    ],
)
async def test_a_name_shared_by_several_customers_never_reserves(agent, tools_state, text):
    before = booked(tools_state, "S0118M")
    ticket = await process(agent, [{"text": text, "phone": UNKNOWN_PHONE}])
    assert ticket["customer_id"] is None
    assert ticket["requested_slot"] == MONDAY_MORNING, "the ask is kept for the advisor"
    assert ticket["booking"]["status"] == "awaiting_customer" and ticket["booking"]["slot_id"] is None
    assert ticket["needs_human"] is True
    assert [row["slot_id"] for row in tools_state.TICKETS] == [None], "one open ticket, no reservation"
    assert booked(tools_state, "S0118M") == before


@pytest.mark.parametrize(
    ("messages", "customer"),
    [
        # A stated name nobody on file has: a new customer, as the contract allows.
        (
            [
                {
                    "text": "My name is Zubin Wadia. Please book service on Monday morning.",
                    "phone": UNKNOWN_PHONE,
                }
            ],
            None,
        ),
        # Phone unknown, but the plate settles the customer uniquely.
        (
            [{"text": "Rahul here. Book service for KA05RY5217 on Monday morning.", "phone": UNKNOWN_PHONE}],
            "C0001",
        ),
        # A later message clarifies an identity the first one left ambiguous.
        (
            [
                {
                    "text": "My name is Rahul Fernandes, please book service Monday morning.",
                    "phone": UNKNOWN_PHONE,
                },
                {"text": "Sorry, the car is KA51ET6254.", "phone": UNKNOWN_PHONE},
            ],
            "C0007",
        ),
        # Phone on file: the name is never needed.
        ([{"text": "This is Rahul. Please book service Monday morning."}], "C0001"),
    ],
)
async def test_settled_identity_still_books_the_requested_slot(agent, tools_state, messages, customer):
    ticket = await process(agent, messages)
    assert ticket["customer_id"] == customer
    assert ticket["booking"] == {
        "status": "booked",
        "slot_id": "S0118M",
        "ticket_id": ticket["booking"]["ticket_id"],
    }
    assert [(row["customer_id"], row["slot_id"]) for row in tools_state.TICKETS] == [(customer, "S0118M")]


async def test_conflicting_plate_and_phone_hold_the_reservation(agent, tools_state):
    ticket = await process(agent, [{"text": "Book service for KA51ET6254 on Monday morning please."}])
    assert ticket["booking"]["slot_id"] is None and ticket["needs_human"] is True
    assert [row["slot_id"] for row in tools_state.TICKETS] == [None]


async def test_an_unanswered_lookup_never_reserves(agent, tools_state, transport):
    transport.fail("/customer_lookup", times=99)
    ticket = await process(agent, [{"text": "Please book service on Monday morning."}])
    assert ticket["booking"]["slot_id"] is None and ticket["needs_human"] is True
    assert ticket["requested_slot"] == MONDAY_MORNING
    assert [row["slot_id"] for row in tools_state.TICKETS] == [None]


async def test_the_write_boundary_holds_even_if_the_planner_authorises(agent, tools_state, monkeypatch):
    """Simulate a planner defect: the final invariant must still keep inventory untouched."""
    real = workflow.plan_booking

    def permissive(intent, slot, *, identity_conflict=False, **kwargs):
        return real(intent, slot, identity_conflict=False, **kwargs)

    monkeypatch.setattr(workflow, "plan_booking", permissive)
    before = booked(tools_state, "S0118M")
    ticket = await process(
        agent,
        [{"text": "My name is Rahul Fernandes. Please book service Monday morning.", "phone": UNKNOWN_PHONE}],
    )
    assert ticket["booking"]["slot_id"] is None and ticket["needs_human"] is True
    assert [row["slot_id"] for row in tools_state.TICKETS] == [None]
    assert booked(tools_state, "S0118M") == before


# ---------------------------------------------------------------- operative intent
@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Is my car ready? Please tell me the current repair status.", "status_query"),
        ("Has the service been completed? Please update me.", "status_query"),
        ("Gaadi ki repair ka status bata dijiye please.", "status_query"),
        ("मेरी गाड़ी मरम्मत के बाद तैयार है या नहीं?", "status_query"),
        ("Is the car ready or not?", "status_query"),
        (
            "The advisor made me wait for an hour yesterday. "
            "I am disappointed with the service; please look into it.",
            "complaint",
        ),
        # Controls: the same vocabulary inside a real request still books.
        ("Please book a service for Monday morning.", "service_booking"),
        ("Bahut pareshan hoon, AC kaam nahi kar raha, service karwani hai Monday subah.", "service_booking"),
        ("I am coming Monday morning for the service.", "service_booking"),
    ],
)
async def test_service_words_inside_a_question_or_grievance_are_its_topic(agent, tools_state, text, intent):
    ticket = await process(agent, [{"text": text}])
    assert ticket["intent"] == intent
    reserved = [row["slot_id"] for row in tools_state.TICKETS]
    assert reserved == (["S0118M"] if intent == "service_booking" else [None])


async def test_smoke_coming_from_the_engine_is_a_safety_report_not_a_visit(agent, tools_state):
    ticket = await process(
        agent, [{"text": "There is smoke coming from the engine and the car is unsafe to drive."}]
    )
    assert ticket["escalation"] == {"escalate": True, "reason": "safety_risk"}
    assert ticket["intent"] == "complaint" and ticket["booking"]["status"] == "not_needed"


@pytest.mark.parametrize(
    ("last", "intent", "slot"),
    [
        ("Main Monday subah aaungi gaadi lene.", "status_query", None),
        ("Monday subah gaadi lene aaunga.", "status_query", None),
        # Second person: asking us to come and fetch the car is a pickup request.
        ("Monday subah gaadi lene aa jaiye please.", "pickup_drop", "S0118M"),
    ],
)
async def test_collecting_a_finished_car_is_not_a_new_booking(agent, tools_state, last, intent, slot):
    ticket = await process(agent, [{"text": "Meri gaadi ka kaam ho gaya kya? Status batao."}, {"text": last}])
    assert ticket["intent"] == intent
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


def test_a_question_tag_keeps_its_negation_for_everything_but_the_status_question():
    from agent.extraction.conversation import resolve_slot
    from agent.extraction.fields import resolve_escalation, resolve_intent
    from tests.conftest import conversation

    conv = conversation(["Service nahi karwani hai.", "Gaadi taiyaar hai ya nahi?"])
    first, second = conv.customer_clauses
    assert first.negators and second.negators, "the tag is not stripped from the clause"
    slot = resolve_slot(conv)
    assert resolve_intent(conv, slot, resolve_escalation(conv)[0])[0] == "status_query"


@pytest.mark.parametrize(
    "messages",
    [
        ["The brakes failed on the highway yesterday.", "Now it is fixed or not, I need you to check."],
        ["Smoke is coming from the bonnet.", "Ab theek ho gaya ya nahi"],
        [
            "The brakes failed on the highway yesterday.",
            "Whether it is fixed or not, please check it Monday morning.",
        ],
    ],
)
async def test_a_question_tag_never_resolves_a_safety_report(agent, tools_state, messages):
    ticket = await process(agent, [{"text": text} for text in messages])
    assert ticket["escalation"] == {"escalate": True, "reason": "safety_risk"}


# ---------------------------------------------------------------- one truthful next step
@pytest.mark.parametrize(
    ("status", "slot_id", "ticket_id", "plan", "unknown", "notes", "reason"),
    [
        ("booked", "S0118M", "T1", BookingPlan(None, True, "booked", ""), False, [], "reserved"),
        ("not_needed", None, "T1", BookingPlan(None, False, "not_needed", ""), False, [], "open_ticket"),
        (
            "awaiting_customer",
            None,
            None,
            BookingPlan(None, True, "booked", ""),
            True,
            [],
            "write_unconfirmed",
        ),
        (
            "awaiting_customer",
            None,
            "T1",
            BookingPlan(None, True, "booked", ""),
            False,
            [],
            "slot_unavailable",
        ),
        (
            "awaiting_customer",
            None,
            "T1",
            BookingPlan(None, True, "booked", ""),
            False,
            ["availability unverified"],
            "availability_unverified",
        ),
        (
            "awaiting_customer",
            None,
            "T1",
            BookingPlan(None, False, "awaiting_customer", "customer identity is not verified"),
            False,
            [],
            "identity_unverified",
        ),
        (
            "awaiting_customer",
            None,
            "T1",
            BookingPlan(None, False, "awaiting_customer", "x"),
            False,
            [],
            "time_missing",
        ),
    ],
)
def test_booking_reason_names_one_next_step(status, slot_id, ticket_id, plan, unknown, notes, reason):
    ticket = Ticket(
        thread_id="T",
        customer_id=None,
        intent="service_booking",
        vehicle=Vehicle(),
        issue_category="periodic_service",
        urgency="low",
        mood="neutral",
        requested_slot=None,
        booking=Booking(status=status, slot_id=slot_id, ticket_id=ticket_id),
        escalation=Escalation(),
        sales_lead=SalesLead(),
        usage=Usage(llm_calls=0, prompt_tokens=0, completion_tokens=0),
    )
    assert booking_reason(ticket, plan, unknown, notes) == reason


# ---------------------------------------------------------------- moving a stated appointment
@pytest.mark.parametrize(
    ("messages", "intent"),
    [
        (
            ["My service is booked for Thursday morning.", "Please make it Monday morning instead."],
            "reschedule",
        ),
        (
            ["Seltos ka service Thursday subah book hai.", "Aaj nahi ho payega, Monday subah kar dijiye."],
            "reschedule",
        ),
        (["मेरी गाड़ी का service गुरुवार सुबह बुक है।", "उसे सोमवार सुबह कर दीजिए।"], "reschedule"),
        (["Kal shaam ka tha mera slot.", "Monday subah rakh dijiye please."], "reschedule"),
        # Controls: a wish, a different car, or no stated appointment stays a new booking.
        (["Mujhe sirf service ka slot chahiye tha.", "Monday subah book kar dijiye."], "service_booking"),
        (["Please book a service for Monday morning."], "service_booking"),
    ],
)
async def test_a_request_after_a_stated_appointment_moves_it(agent, tools_state, messages, intent):
    ticket = await process(agent, [{"text": text} for text in messages])
    assert ticket["intent"] == intent
    assert ticket["booking"]["slot_id"] == "S0118M"


async def test_a_request_about_a_different_car_is_never_a_move(agent, tools_state):
    # Known limitation (Candidate F): a bare "book my <model>" without service wording is not yet
    # read as a booking request; this control names the service so it isolates the subject rule.
    ticket = await process(
        agent,
        [
            {"text": "My Creta is already booked for Thursday."},
            {"text": "Also please book my Nexon service Monday morning."},
        ],
    )
    assert ticket["intent"] == "service_booking"


# ---------------------------------------------------------------- an availability question is not consent
@pytest.mark.parametrize(
    ("messages", "slot"),
    [
        (
            [
                "My Creta is booked for Thursday morning. Is Monday morning free instead? "
                "I am only asking, do not change anything yet.",
                "Thanks, just the information for now.",
            ],
            None,
        ),
        (["Is Monday morning free for a service?"], None),
        # Controls: an explicit request still books, and an unrelated "do not" does not revoke it.
        (["Please book a service for Monday morning, do not change anything else."], "S0118M"),
        pytest.param(
            ["Is Monday morning free? Please book my service then."],
            "S0118M",
            marks=pytest.mark.xfail(
                strict=True,
                reason="Known limitation: an enquiry's time is not yet carried to a later anaphoric "
                "request ('then'); Hinglish 'free hai? book kar dijiye' already behaved this way.",
            ),
        ),
    ],
)
async def test_asking_whether_a_time_is_free_does_not_reserve_it(agent, tools_state, messages, slot):
    ticket = await process(agent, [{"text": text} for text in messages])
    assert ticket["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


# ---------------------------------------------------------------- validation-cycle mechanisms
@pytest.mark.parametrize(
    ("text", "intent", "reason"),
    [
        ("The pedal sank to the floor on the flyover and the car hardly slowed.", None, "safety_risk"),
        ("Brake pedal sunk all the way down this morning, gaadi ruk nahi rahi.", None, "safety_risk"),
        ("The accelerator pedal squeaks a little, please check at the next service.", None, "none"),
        ("Please pick up my car from my home on Monday morning.", "pickup_drop", "none"),
        ("Gaadi ka kaam kahaan tak pahuncha?", "status_query", "none"),
        ("How far has the service on my car got?", "status_query", "none"),
        ("I want to have the annual service done on Monday morning.", "service_booking", "none"),
        (
            "Please log a complaint about the seat cover you fitted, it is peeling already.",
            "complaint",
            "none",
        ),
        ("कृपया शिकायत दर्ज कर लीजिए, सर्विस के बाद गाड़ी पर खरोंच है।", "complaint", "none"),
        ("I have no complaint at all, please book a service on Monday morning.", "service_booking", "none"),
        ("How much do I still owe for the last repair?", "payment_query", "none"),
        ("After the service please drop the car at my office.", "pickup_drop", "none"),
        ("I will drop the car at your workshop on Monday morning for a service.", "service_booking", "none"),
        ("Please book my appointment for Monday morning.", "service_booking", "none"),
        ("My appointment is on Friday. Please move it to Monday morning.", "reschedule", "none"),
    ],
)
async def test_validation_cycle_mechanisms(agent, tools_state, text, intent, reason):
    ticket = await process(agent, [{"text": text}])
    if intent is not None:
        assert ticket["intent"] == intent
    assert ticket["escalation"]["reason"] == reason


async def test_collecting_ones_own_car_in_the_past_is_not_a_pickup_request(agent, tools_state):
    ticket = await process(
        agent, [{"text": "I picked up my car from you yesterday and the AC is not cooling again."}]
    )
    assert ticket["intent"] != "pickup_drop"


# ---------------------------------------------------------------- independent review regressions
@pytest.mark.parametrize(
    ("messages", "transport_fail"),
    [
        # A full page of name matches may hide the matching customer.
        (
            [
                {
                    "text": "Rahul here. Please book service for my Kia Sonet on Monday morning.",
                    "phone": UNKNOWN_PHONE,
                }
            ],
            None,
        ),
        (
            [
                {
                    "text": "my name is rahul fernandes, please book service monday morning",
                    "phone": UNKNOWN_PHONE,
                }
            ],
            None,
        ),
        ([{"text": "I’m Rahul. Please book service Monday morning.", "phone": UNKNOWN_PHONE}], None),
        # The unanswered phone lookup could have revealed a different customer for this plate.
        ([{"text": "Book service Monday morning for my car KA51ET6254."}], "phone"),
    ],
)
async def test_independent_review_identity_holds(agent, tools_state, transport, messages, transport_fail):
    if transport_fail == "phone":

        def phone_down(request, _seen):
            if request.url.path == "/customer_lookup" and "phone" in request.url.params:
                import httpx

                return httpx.Response(503, json={"error": "service_unavailable"}, request=request)
            return None

        transport.rules.append(phone_down)
    ticket = await process(agent, messages)
    assert ticket["booking"]["slot_id"] is None and ticket["needs_human"] is True
    assert [row["slot_id"] for row in tools_state.TICKETS] == [None]


@pytest.mark.parametrize(
    ("messages", "intent", "slot"),
    [
        (["My schedule is free on Monday morning. Please book the service."], "service_booking", "S0118M"),
        (["Please book a service for Monday morning.", "Don't change it."], "service_booking", "S0118M"),
        (
            ["Pichli baar slot Saturday ka tha. Is baar Monday subah service book kar dijiye."],
            "service_booking",
            "S0118M",
        ),
        (
            ["The AC was fixed last month but it is not cooling again. Please book Monday morning."],
            "service_booking",
            "S0118M",
        ),
        (
            ["I'll drop it on my way to office, please book a service for Monday morning."],
            "service_booking",
            "S0118M",
        ),
        (
            ["Please note my complaint about the delay. Also book a service for Monday morning."],
            "service_booking",
            "S0118M",
        ),
        (["Mujhe service nahi karwani, Monday subah ya nahi?"], None, None),
    ],
)
async def test_independent_review_over_broad_rules(agent, tools_state, messages, intent, slot):
    ticket = await process(agent, [{"text": text} for text in messages])
    if intent is not None:
        assert ticket["intent"] == intent
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


async def test_narrative_after_a_complaint_filing_stays_part_of_the_complaint(agent, tools_state):
    ticket = await process(
        agent,
        [
            {
                "text": "Please register a complaint about the wiper you replaced. It streaks again, "
                "and I'm tired of having to bring the car back for it."
            }
        ],
    )
    assert ticket["intent"] == "complaint"


async def test_an_ordinary_word_after_i_am_is_not_a_name(agent, tools_state):
    ticket = await process(
        agent,
        [
            {
                "text": "I am sure about it, please book a service for KA03ZZ1234 on Monday morning.",
                "phone": UNKNOWN_PHONE,
            }
        ],
    )
    assert ticket["booking"]["slot_id"] == "S0118M" and ticket["needs_human"] is False
