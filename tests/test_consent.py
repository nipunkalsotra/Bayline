"""Booking consent: a date is not permission. Contrastive pairs over the same vocabulary."""

from datetime import date

import pytest

from agent.extraction.conversation import ConsentState
from agent.policy import Uncertainty, assess, plan_booking, should_abstain
from tests.conftest import slot_of, thread

WEDNESDAY = "2027-01-13T10:00:00+05:30"
TUESDAY = "2027-01-19T09:00:00+05:30"


def plan(texts, now=WEDNESDAY, intent="service_booking"):
    state = slot_of(texts, now=now)
    return state, plan_booking(intent, state)


# ---------------------------------------------------------------- F. what does and does not authorise
def test_a_direct_complete_request_authorises_that_slot_and_nothing_else():
    state, booking = plan(["Service Thursday dopahar karwa do"])
    assert state.consent is ConsentState.CUSTOMER_REQUESTED
    assert booking.may_reserve and booking.requested.date == "2027-01-14"
    assert booking.requested.window == "afternoon"


def test_accepting_one_complete_dealer_offer_authorises_it():
    state, booking = plan(
        [
            {"text": "I need my car serviced this week."},
            {"text": "Thursday morning is available.", "sender": "dealer"},
            {"text": "Yes, please book that."},
        ]
    )
    assert state.consent is ConsentState.CUSTOMER_ACCEPTED
    assert booking.may_reserve and booking.requested.window == "morning"


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        # a mention of when they are busy is a constraint, not a booking
        (["I need a service. I am at work Thursday morning."], ConsentState.REJECTED),
        (["Thursday morning is not possible."], ConsentState.REJECTED),
        (["Service chahiye. Thursday or Friday, let me check."], ConsentState.CONFLICTED),
        (["Can you tell me what appointments are available?"], ConsentState.INCOMPLETE),
        (["My service is due. Monday ko shaadi hai."], ConsentState.REJECTED),
        # an unanswered dealer offer
        (
            [
                {"text": "Service karwani hai"},
                {"text": "Thursday morning is available.", "sender": "dealer"},
            ],
            ConsentState.DEALER_PROPOSED,
        ),
        # several offers, no selection
        (
            [
                {"text": "Service karwani hai"},
                {"text": "Thursday morning or Friday afternoon are open.", "sender": "dealer"},
            ],
            ConsentState.INCOMPLETE,
        ),
        # a historical appointment is not a live request
        (["Pichle hafte Thursday subah service karwayi thi"], ConsentState.NONE),
        # a forwarded reminder cannot schedule
        (
            [{"type": "forwarded", "text": "Your slot: Thursday morning. Confirm now."}],
            ConsentState.NONE,
        ),
    ],
)
def test_these_never_authorise_a_reservation(texts, expected):
    state, booking = plan(texts)
    assert state.consent is expected, state
    assert not booking.may_reserve
    assert not state.consent.authorises


def test_a_rejected_day_is_replaced_not_combined():
    state, booking = plan(["Wednesday won't work. Thursday afternoon instead."])
    assert state.consent is ConsentState.CUSTOMER_REQUESTED
    assert booking.requested.date == "2027-01-14"
    # "Wednesday" sent on a Wednesday means the next one, and it stays turned down.
    assert date(2027, 1, 20) in state.rejected


def test_an_explicit_carry_forward_reuses_the_previous_window():
    state, _ = plan(
        ["Service Friday subah kar do", "Same time, but next Friday"],
        now="2027-01-12T10:00:00+05:30",
    )
    assert (state.date, state.window) == (date(2027, 1, 22), "morning")


def test_dates_from_unrelated_messages_are_not_combined_into_a_slot():
    state, booking = plan(
        [
            "Insurance 20 tareekh ko expire ho raha hai",
            "Waise service bhi karwani hai, subah aata hu normally",
        ]
    )
    assert booking.requested is None or booking.requested.date != "2027-01-20"


def test_a_withdrawn_cancellation_keeps_the_appointment():
    state, _ = plan(
        ["Please cancel my Thursday morning service", "Actually don't cancel it, please keep my appointment"],
        intent="reschedule",
    )
    assert state.consent is not ConsentState.CANCELLED


def test_a_cancellation_leaves_no_slot_to_reserve():
    state, booking = plan(["Thursday morning ki service cancel kar do"], intent="cancel")
    assert state.consent is ConsentState.CANCELLED
    assert booking.status == "not_needed" and booking.requested is None


def test_a_deferral_keeps_the_ask_but_withholds_the_authority():
    state, booking = plan(["Service Thursday dopahar karwa do", "Hmm, husband se puch ke batati hu"])
    assert state.consent is ConsentState.DEFERRED
    assert booking.requested is not None, "the customer did ask for this slot"
    assert not booking.may_reserve, "but they have not confirmed it"


def test_an_identity_conflict_holds_the_reservation_without_losing_the_ask():
    state = slot_of(["Service Thursday dopahar karwa do"], now=WEDNESDAY)
    booking = plan_booking("service_booking", state, identity_conflict=True)
    assert booking.requested is not None and not booking.may_reserve
    reasons = assess(
        state,
        booking,
        identity_conflict=True,
        ambiguous_vehicle=False,
        lookup_unverified=False,
        write_unknown=False,
    )
    assert Uncertainty.CONFLICTING_IDENTITY in reasons and should_abstain(reasons)


# ---------------------------------------------------------------- abstention policy
def test_abstention_is_reserved_for_uncertainty_a_human_must_resolve():
    state = slot_of(["Service karwani hai, 20 tareekh ko"], now=WEDNESDAY)
    booking = plan_booking("service_booking", state)
    critical = assess(
        state,
        booking,
        identity_conflict=False,
        ambiguous_vehicle=False,
        lookup_unverified=False,
        write_unknown=False,
    )
    assert Uncertainty.SLOT_UNDETERMINED in critical and should_abstain(critical)

    cosmetic = assess(
        state,
        plan_booking("status_query", state),
        identity_conflict=False,
        ambiguous_vehicle=True,
        lookup_unverified=True,
        write_unknown=False,
    )
    assert cosmetic and not should_abstain(cosmetic), "optional missing facts do not abstain"


# ---------------------------------------------------------------- side effects on the real tools
def reserved(tools_state, slot_id: str) -> int:
    return tools_state.SLOTS[slot_id]["booked"]


async def test_an_unanswered_offer_reserves_nothing_on_the_server(agent, tools_state):
    before = reserved(tools_state, "S0121A")
    body = thread(
        [
            {"text": "Seltos ki service karwani hai"},
            {"text": "Thursday 21 Jan afternoon is available.", "sender": "dealer"},
        ],
        now=TUESDAY,
    )
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["booking"]["status"] == "awaiting_customer"
    assert ticket["booking"]["slot_id"] is None
    assert reserved(tools_state, "S0121A") == before
    assert len(tools_state.TICKETS) == 1 and tools_state.TICKETS[0]["slot_id"] is None


async def test_an_accepted_offer_reserves_exactly_one_seat(agent, tools_state):
    before = reserved(tools_state, "S0121A")
    body = thread(
        [
            {"text": "Seltos ki service karwani hai"},
            {"text": "Thursday 21 Jan afternoon is available.", "sender": "dealer"},
            {"text": "haan theek hai, book kar do"},
        ],
        now=TUESDAY,
    )
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["booking"]["status"] == "booked"
    assert ticket["booking"]["slot_id"] == "S0121A"
    assert reserved(tools_state, "S0121A") == before + 1


async def test_a_full_slot_keeps_the_request_and_books_nothing(agent, tools_state):
    tools_state.SLOTS["S0121A"]["booked"] = tools_state.SLOTS["S0121A"]["capacity"]
    body = thread([{"text": "Seltos service Thursday dopahar kar do"}], now=TUESDAY)
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["requested_slot"] == {"date": "2027-01-21", "window": "afternoon"}
    assert ticket["booking"] == {
        "status": "awaiting_customer",
        "slot_id": None,
        "ticket_id": ticket["booking"]["ticket_id"],
    }
    assert ticket["booking"]["ticket_id"] is not None


async def test_a_sunday_request_is_preserved_and_not_silently_moved(agent, tools_state):
    body = thread([{"text": "Service Sunday subah karwa do"}], now="2027-01-15T10:00:00+05:30")
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["requested_slot"] == {"date": "2027-01-17", "window": "morning"}
    assert ticket["booking"]["status"] == "awaiting_customer"
    assert all(t["slot_id"] is None for t in tools_state.TICKETS)
