"""The grader contract: exact schema out, 422 in, no extra keys."""

import pytest
from jsonschema import Draft202012Validator

from tests.conftest import thread


async def test_valid_thread_returns_schema_valid_ticket(agent, ticket_schema, dev_thread):
    payload = dev_thread("D001")
    response = await agent.post("/process", json=payload)
    assert response.status_code == 200
    ticket = response.json()
    assert list(Draft202012Validator(ticket_schema).iter_errors(ticket)) == []
    assert ticket["thread_id"] == payload["thread_id"]
    assert set(ticket) == set(ticket_schema["required"])


async def test_ticket_keeps_nulls_and_enum_values(agent, ticket_schema):
    body = thread([{"text": "CONGRATULATIONS!! You have WON Rs 25,00,000 in the lucky draw."}])
    ticket = (await agent.post("/process", json=body)).json()
    assert list(Draft202012Validator(ticket_schema).iter_errors(ticket)) == []
    assert ticket["intent"] == "other"
    assert ticket["requested_slot"] is None
    assert ticket["booking"] == {
        "status": "not_needed",
        "slot_id": None,
        "ticket_id": ticket["booking"]["ticket_id"],
    }
    assert ticket["sales_lead"]["evidence"] == []
    assert ticket["usage"] == {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}


@pytest.mark.parametrize(
    "body",
    [
        {"thread_id": "X"},
        {"thread_id": "X", "dealership": "d", "now": "2027-01-13T10:00:00+05:30", "messages": []},
        {
            "thread_id": "X",
            "dealership": "d",
            "now": "not-a-time",
            "messages": [
                {
                    "id": "m1",
                    "channel": "whatsapp",
                    "sender": "customer",
                    "phone": "+91",
                    "ts": "2027-01-13T10:00:00+05:30",
                    "type": "text",
                    "text": "hi",
                }
            ],
        },
        {
            "thread_id": "X",
            "dealership": "d",
            "now": "2027-01-13T10:00:00+05:30",
            "surprise": 1,
            "messages": [
                {
                    "id": "m1",
                    "channel": "telegram",
                    "sender": "customer",
                    "phone": "+91",
                    "ts": "2027-01-13T10:00:00+05:30",
                    "type": "text",
                    "text": "hi",
                }
            ],
        },
    ],
)
async def test_malformed_input_is_rejected(agent, body):
    assert (await agent.post("/process", json=body)).status_code == 422


async def test_healthz(agent):
    response = await agent.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
