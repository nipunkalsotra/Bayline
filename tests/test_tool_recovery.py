"""Tool failure recovery, verified against the mock's real state, not just our response."""

import asyncio

import httpx

from tests.conftest import thread

BOOKING = [
    {"text": "Service karwani hai Thursday dopahar, KA05 RY 5217"},
]
NOW = "2027-01-19T09:00:00+05:30"


def booked_count(tools_state, slot_id: str) -> int:
    return tools_state.SLOTS[slot_id]["booked"]


async def test_503_before_commit_is_retried_into_a_single_ticket(agent, transport, tools_state):
    before = booked_count(tools_state, "S0121A")
    transport.force_mock_failure("/create_ticket", attempt=1, mode="before")
    ticket = (await agent.post("/process", json=thread(BOOKING, now=NOW))).json()
    assert ticket["booking"]["status"] == "booked"
    assert ticket["booking"]["ticket_id"] is not None
    assert len(tools_state.TICKETS) == 1
    assert booked_count(tools_state, "S0121A") == before + 1


async def test_503_after_commit_replays_the_key_and_never_double_books(agent, transport, tools_state):
    before = booked_count(tools_state, "S0121A")
    transport.force_mock_failure("/create_ticket", attempt=1, mode="after")
    ticket = (await agent.post("/process", json=thread(BOOKING, now=NOW))).json()
    assert ticket["booking"]["status"] == "booked"
    assert ticket["booking"]["slot_id"] == "S0121A"
    assert len(tools_state.TICKETS) == 1, "the commit must not be repeated"
    assert ticket["booking"]["ticket_id"] == tools_state.TICKETS[0]["ticket_id"]
    assert booked_count(tools_state, "S0121A") == before + 1, "exactly one reservation"


async def test_exhausted_write_never_claims_a_booking(agent, transport, tools_state):
    transport.fail("/create_ticket", times=99)
    ticket = (await agent.post("/process", json=thread(BOOKING, now=NOW))).json()
    assert ticket["booking"]["ticket_id"] is None
    assert ticket["booking"]["status"] != "booked"
    assert ticket["booking"]["slot_id"] is None
    assert ticket["needs_human"] is True
    assert tools_state.TICKETS == []


async def test_exhausted_availability_leaves_the_request_unconfirmed(agent, transport, tools_state):
    transport.fail("/slot_availability", times=99)
    ticket = (await agent.post("/process", json=thread(BOOKING, now=NOW))).json()
    assert ticket["requested_slot"] == {"date": "2027-01-21", "window": "afternoon"}
    assert ticket["booking"]["status"] == "awaiting_customer"
    assert ticket["booking"]["slot_id"] is None
    assert ticket["booking"]["ticket_id"] is not None, "an open ticket is still recorded"
    assert len(tools_state.TICKETS) == 1


async def test_exhausted_lookup_keeps_identity_null_but_still_answers(agent, transport, ticket_schema):
    from jsonschema import Draft202012Validator

    transport.fail("/customer_lookup", times=99)
    ticket = (await agent.post("/process", json=thread(BOOKING, now=NOW))).json()
    assert ticket["customer_id"] is None
    assert list(Draft202012Validator(ticket_schema).iter_errors(ticket)) == []


async def test_definitive_409_falls_back_to_an_open_ticket(agent, transport, tools_state):
    transport.fail("/create_ticket", times=1, status=409, body={"error": "slot_full"})
    ticket = (await agent.post("/process", json=thread(BOOKING, now=NOW))).json()
    assert ticket["booking"]["status"] == "awaiting_customer"
    assert ticket["booking"]["slot_id"] is None
    assert ticket["booking"]["ticket_id"] is not None
    assert len(tools_state.TICKETS) == 1
    assert tools_state.TICKETS[0]["slot_id"] is None
    assert ticket["requested_slot"] == {"date": "2027-01-21", "window": "afternoon"}


async def test_repeat_processing_returns_the_original_receipt(agent, tools_state):
    body = thread(BOOKING, now=NOW)
    first = (await agent.post("/process", json=body)).json()
    second = (await agent.post("/process", json=body)).json()
    assert first["booking"]["ticket_id"] == second["booking"]["ticket_id"]
    assert len(tools_state.TICKETS) == 1


async def test_concurrent_requests_for_one_thread_create_one_ticket(agent, tools_state):
    body = thread(BOOKING, now=NOW)
    before = booked_count(tools_state, "S0121A")
    results = await asyncio.gather(*(agent.post("/process", json=body) for _ in range(4)))
    ids = {r.json()["booking"]["ticket_id"] for r in results}
    assert len(ids) == 1 and None not in ids
    assert len(tools_state.TICKETS) == 1
    assert booked_count(tools_state, "S0121A") == before + 1


async def test_idempotency_key_is_stable_and_thread_scoped():
    from agent.tools import idempotency_key

    assert idempotency_key("D042") == idempotency_key("D042")
    assert idempotency_key("D042") != idempotency_key("D043")


async def test_a_connection_timeout_is_retried_and_never_claims_a_booking(agent, transport, tools_state):
    """A transport-level timeout is as unknown as a 503, so no receipt may be claimed."""

    def timeout(request: httpx.Request, seen: int) -> httpx.Response | None:
        if request.url.path == "/create_ticket":
            raise httpx.ConnectTimeout("timed out", request=request)
        return None

    transport.rules.append(timeout)
    body = thread([{"text": "Seltos service Thursday dopahar kar do"}], now=NOW)
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["booking"]["ticket_id"] is None
    assert ticket["booking"]["slot_id"] is None
    assert ticket["needs_human"] is True, "an unconfirmed write is action-critical uncertainty"
    assert tools_state.TICKETS == []


async def test_a_slot_that_fills_during_the_run_is_not_quietly_replaced(agent, transport, tools_state):
    """The customer asked for one slot; a race may not move them to a different one."""
    body = thread([{"text": "Seltos service Thursday dopahar kar do"}], now=NOW)

    def fill(request: httpx.Request, seen: int) -> httpx.Response | None:
        if request.url.path == "/create_ticket":
            tools_state.SLOTS["S0121A"]["booked"] = tools_state.SLOTS["S0121A"]["capacity"]
        return None

    transport.rules.append(fill)
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["requested_slot"] == {"date": "2027-01-21", "window": "afternoon"}
    assert ticket["booking"]["status"] == "awaiting_customer"
    assert ticket["booking"]["slot_id"] is None
    assert len(tools_state.TICKETS) == 1 and tools_state.TICKETS[0]["slot_id"] is None
