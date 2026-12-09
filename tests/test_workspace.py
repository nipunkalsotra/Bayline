"""The web API runs the same engine against the original mock tools."""

import asyncio
import json
import time

import httpx
import pytest
from jsonschema import Draft202012Validator

from agent.contracts import Thread
from agent.llm import ModelAdapter
from agent.main import create_app
from agent.workspace.api import MAX_IMPORT_BYTES
from agent.workspace.runner import WorkspaceRunner
from agent.workspace.store import digest
from tests.conftest import thread
from tests.test_model_adapter import UNRESOLVED_TEXT, FakeProvider, FakeResponse, proposal_json

BOOKING = "Tuesday nahi, Thursday dopahar kar do."
LEAD = "Purani gaadi exchange mein kitna milega?"


@pytest.fixture
def booking_thread():
    return thread(
        [
            {"text": "Tuesday subah service mil jayegi?", "ts": "2027-01-19T09:00:00+05:30"},
            {
                "text": "Tuesday morning is available.",
                "sender": "dealer",
                "channel": "sms",
                "ts": "2027-01-19T09:01:00+05:30",
            },
            {"text": BOOKING, "ts": "2027-01-19T09:02:00+05:30"},
            {"text": LEAD, "type": "voice_note_transcript", "ts": "2027-01-19T09:03:00+05:30"},
        ],
        now="2027-01-19T09:04:00+05:30",
    )


@pytest.fixture
async def workspace(transport, settings, tmp_path):
    config = settings.model_copy(
        update={"app_profile": "web", "workspace_db": str(tmp_path / "workspace.sqlite3")}
    )
    app = create_app(config, tool_transport=transport)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://agent") as client,
    ):
        async with asyncio.timeout(3):
            while not (await client.get("/healthz")).is_success:
                await asyncio.sleep(0.01)
        yield client, app.state.workspace


async def open_workspace(client):
    response = await client.post("/api/workspaces")
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["token"]
    return {"Authorization": f"Bearer {token}"}


async def wait_for_run(client, auth, run_id):
    async with asyncio.timeout(15):
        while True:
            response = await client.get(f"/api/runs/{run_id}", headers=auth)
            assert response.status_code == 200
            result = response.json()
            if result["state"] in ("completed", "failed"):
                return result
            await asyncio.sleep(0.01)


def hold_tool(monkeypatch, transport, path):
    release = asyncio.Event()
    original = transport.handle_async_request

    async def delayed(request):
        if request.url.path == path:
            await release.wait()
        return await original(request)

    monkeypatch.setattr(transport, "handle_async_request", delayed)
    return release


async def test_empty_session_and_expiration(workspace):
    client, runner = workspace
    ready = await client.get("/healthz")
    assert ready.json() == {"status": "ok", "mode": "rules-only", "workspace": True, "mock_tools": True}
    assert ready.headers["cache-control"] == "no-store"
    assert (await client.get("/api/tickets")).status_code == 401
    assert (await client.get("/api/tickets", headers={"Authorization": "Bearer invalid"})).status_code == 401
    auth = await open_workspace(client)
    token = auth["Authorization"].removeprefix("Bearer ")
    assert (await client.get("/api/tickets", headers=auth)).json() == {"tickets": []}
    with runner.store.connect() as db:
        row = db.execute("SELECT * FROM workspaces").fetchone()
        assert row["id"] != token
        assert row["token_hash"] == digest(token)
        assert row["expires_at"] - row["created_at"] == 7200
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        db.execute("UPDATE workspaces SET expires_at = ?", (time.time() - 1,))
    assert (await client.get("/api/tickets", headers=auth)).status_code == 401
    assert (await client.get("/api/tickets", headers=await open_workspace(client))).json() == {"tickets": []}


async def test_web_profile_keeps_grading_and_mock_routes_private(workspace):
    client, _ = workspace
    assert (await client.post("/process", json={})).status_code == 404
    assert (await client.post("/admin/reset")).status_code == 404
    for path in (
        "/health",
        "/admin/tickets",
        "/customer_lookup",
        "/slot_availability",
        "/docs",
        "/openapi.json",
    ):
        assert (await client.get(path)).status_code == 404


@pytest.mark.parametrize(
    "edit",
    [
        lambda data: [],
        lambda data: {**data, "extra": True},
        lambda data: {**data, "messages": []},
        lambda data: {**data, "now": "2027-01-19T09:00:00"},
        lambda data: {**data, "now": "2027-02-30T09:00:00+05:30"},
        lambda data: {**data, "messages": [{**data["messages"][0], "ts": 1234}]},
    ],
)
async def test_import_rejects_non_contract_json(workspace, booking_thread, edit, tools_state):
    client, _ = workspace
    auth = await open_workspace(client)
    response = await client.post("/api/threads", headers=auth, json=edit(booking_thread))
    assert response.status_code == 422
    assert "starter thread" in response.json()["detail"]
    assert not tools_state.TICKETS


async def test_import_enforces_limit_with_length_or_stream(workspace, tools_state):
    client, _ = workspace
    auth = await open_workspace(client)

    async def chunks():
        yield b" " * MAX_IMPORT_BYTES
        yield b"x"

    assert (await client.post("/api/threads", headers=auth, content=chunks())).status_code == 413
    assert (
        await client.post("/api/threads", headers=auth, content=b" " * (MAX_IMPORT_BYTES + 1))
    ).status_code == 413
    assert (await client.post("/api/threads", headers=auth, content=b'{"bad":1,"bad":2}')).status_code == 422
    assert not tools_state.TICKETS


async def test_actual_booking_evidence_replay_and_idempotent_handoffs(
    workspace, booking_thread, transport, tools_state, ticket_schema, monkeypatch
):
    client, _ = workspace
    auth = await open_workspace(client)
    transport.force_mock_failure("/create_ticket", attempt=1, mode="after")
    release = hold_tool(monkeypatch, transport, "/create_ticket")
    booked_before = tools_state.SLOTS["S0121A"]["booked"]
    response = await client.post("/api/threads", headers=auth, json=booking_thread)
    assert response.status_code == 202
    assert response.json()["state"] == "queued"
    run_id = response.json()["id"]
    joined = await client.post("/api/threads", headers=auth, json=booking_thread)
    assert joined.status_code == 202
    assert joined.json()["id"] == run_id
    release.set()
    run = await wait_for_run(client, auth, run_id)
    assert run["state"] == "completed"
    assert run["elapsed_ms"] > 0
    path = f"/api/tickets/{run['ticket_id']}"
    case = (await client.get(path, headers=auth)).json()
    ticket = case["ticket"]
    Draft202012Validator(ticket_schema).validate(ticket)
    assert ticket["thread_id"] == booking_thread["thread_id"]
    assert ticket["booking"]["slot_id"] == "S0121A"
    assert case["confirmed_slot"] == {"date": "2027-01-21", "window": "afternoon"}
    assert case["source"] == booking_thread
    assert case["verified_lead"]
    assert [(e["field"], e["message_id"], e["quote"]) for e in case["evidence"]] == [
        ("requested_slot", "m3", "Thursday dopahar kar do"),
        ("sales_lead", "m4", LEAD),
    ]
    assert case["receipt_state"] == "confirmed"
    assert case["timings"]["model_usage_available"]
    assert ticket["usage"] == {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
    assert "model" not in case["timings"]["stages_ms"]
    writes = [a for a in case["timings"]["tool_attempts"] if a["name"] == "/create_ticket"]
    assert [(a["attempt"], a["outcome"], a["replay"]) for a in writes] == [
        (1, "503", False),
        (2, "200", True),
    ]

    same = await client.post(
        "/api/threads", headers=auth, content=json.dumps(booking_thread, sort_keys=True, indent=2)
    )
    assert same.status_code == 200
    assert same.json()["id"] == run_id
    assert same.json()["result"]["timings"] == case["timings"]
    changed = await client.post(
        "/api/threads", headers=auth, json={**booking_thread, "dealership": "changed"}
    )
    assert changed.status_code == 409
    for destination in ("manager", "sales"):
        first, second = await asyncio.gather(
            *[
                client.post(f"{path}/handoffs", headers=auth, json={"destination": destination})
                for _ in range(2)
            ]
        )
        assert first.status_code == second.status_code == 200
        assert first.json()["handoffs"] == second.json()["handoffs"]
    final = (await client.get(path, headers=auth)).json()
    assert final["ticket"] == ticket
    assert [event["destination"] for event in final["handoffs"]] == ["manager", "sales"]
    queue = (await client.get("/api/tickets", headers=auth)).json()["tickets"]
    assert len(queue) == 1 and queue[0]["manager_handoff"] and queue[0]["sales_handoff"]
    assert len(tools_state.TICKETS) == 1
    assert tools_state.SLOTS["S0121A"]["booked"] == booked_before + 1
    assert tools_state.TICKETS[0]["ticket_id"] == ticket["booking"]["ticket_id"]
    assert tools_state.TICKETS[0]["thread_id"] != ticket["thread_id"]


async def test_other_workspace_cannot_read_or_modify_and_gets_distinct_receipt(
    workspace, booking_thread, tools_state
):
    client, _ = workspace
    first = await open_workspace(client)
    second = await open_workspace(client)
    accepted = await client.post("/api/threads", headers=first, json=booking_thread)
    run = await wait_for_run(client, first, accepted.json()["id"])
    other = await client.post("/api/threads", headers=second, json=booking_thread)
    other_run = await wait_for_run(client, second, other.json()["id"])
    assert run["id"] != other_run["id"] and run["ticket_id"] != other_run["ticket_id"]
    path = f"/api/tickets/{run['ticket_id']}"
    assert (await client.get(f"/api/runs/{run['id']}", headers=second)).status_code == 404
    assert (await client.get(path, headers=second)).status_code == 404
    assert (
        await client.post(f"{path}/handoffs", headers=second, json={"destination": "manager"})
    ).status_code == 404
    assert len(tools_state.TICKETS) == 2
    assert (
        len({t["thread_id"] for t in tools_state.TICKETS})
        == len({t["idempotency_key"] for t in tools_state.TICKETS})
        == 2
    )
    for auth, current in ((first, run), (second, other_run)):
        own = (await client.get(f"/api/tickets/{current['ticket_id']}", headers=auth)).json()
        assert own["ticket"]["thread_id"] == booking_thread["thread_id"]
        assert own["ticket"]["booking"]["slot_id"] == "S0121A"
        assert own["receipt_id"]
    assert tools_state.TICKETS[0]["ticket_id"] != tools_state.TICKETS[1]["ticket_id"]


async def test_atomic_admission_limits_per_workspace_and_globally(
    workspace, monkeypatch, tools_state, transport
):
    client, _ = workspace
    release = hold_tool(monkeypatch, transport, "/customer_lookup")
    a, b, c = [await open_workspace(client) for _ in range(3)]
    payloads = [thread([{"text": "How much is my pending payment?"}], thread_id=f"PAY-{i}") for i in range(3)]

    async def send(auth, payload):
        return await client.post("/api/threads", headers=auth, json=payload)

    pair = await asyncio.gather(send(a, payloads[0]), send(a, payloads[1]))
    assert sorted(r.status_code for r in pair) == [202, 429]
    assert all(r.headers["retry-after"] == "2" for r in pair if r.status_code == 429)
    run = next(r.json()["id"] for r in pair if r.status_code == 202)
    rest = await asyncio.gather(send(b, payloads[1]), send(c, payloads[2]))
    assert sorted(r.status_code for r in rest) == [202, 429]
    assert (await client.get(f"/api/runs/{run}", headers=a)).json()["stage"] in (
        "customer_lookup",
        "create_ticket",
    )
    release.set()
    win = next((auth, r.json()["id"]) for auth, r in zip((b, c), rest, strict=True) if r.status_code == 202)
    assert all(
        r["state"] == "completed"
        for r in await asyncio.gather(
            wait_for_run(client, a, run),
            wait_for_run(client, *win),
        )
    )
    assert len(tools_state.TICKETS) == 2
    blocked_index = next(i for i, r in enumerate(rest) if r.status_code == 429)
    auth = (b, c)[blocked_index]
    retry = await send(auth, payloads[blocked_index + 1])
    assert retry.status_code == 202
    assert (await wait_for_run(client, auth, retry.json()["id"]))["state"] == "completed"
    assert len(tools_state.TICKETS) == 3


async def test_escalation_no_unsupported_sales_handoff_and_invalid_requested_date(workspace, tools_state):
    client, _ = workspace
    auth = await open_workspace(client)
    urgent = thread([{"text": "The brakes failed, it is unsafe to drive."}], thread_id="urgent")
    first = await client.post("/api/threads", headers=auth, json=urgent)
    run = await wait_for_run(client, auth, first.json()["id"])
    path = f"/api/tickets/{run['ticket_id']}"
    case = (await client.get(path, headers=auth)).json()
    assert case["escalated"]
    assert case["evidence"][0]["quote"] == urgent["messages"][0]["text"]
    assert (
        await client.post(f"{path}/handoffs", headers=auth, json={"destination": "sales"})
    ).status_code == 422
    assert (await client.get(path, headers=auth)).json()["handoffs"] == []
    assert tools_state.TICKETS[0]["escalate"]
    invalid = thread([{"text": "Please book service on 2027-01-99 morning."}], thread_id="bad-date")
    accepted = await client.post("/api/threads", headers=auth, json=invalid)
    second = await wait_for_run(client, auth, accepted.json()["id"])
    case = (await client.get(f"/api/tickets/{second['ticket_id']}", headers=auth)).json()
    assert case["ticket"]["requested_slot"] is None
    assert case["booking_status"] == "awaiting_customer"
    assert tools_state.TICKETS[1]["slot_id"] is None
    queue = (await client.get("/api/tickets", headers=auth)).json()["tickets"]
    assert [item["thread_id"] for item in queue] == ["urgent", "bad-date"]


async def test_unavailable_model_usage_and_tools_readiness(workspace, transport):
    client, runner = workspace
    auth = await open_workspace(client)
    transport.fail("/health", times=999)
    async with asyncio.timeout(5):
        while runner.tools_ready:
            await asyncio.sleep(0.01)
    assert (await client.get("/healthz")).status_code == 503
    data = thread([{"text": UNRESOLVED_TEXT}])
    assert (await client.post("/api/threads", headers=auth, json=data)).status_code == 503
    transport.rules.clear()
    async with asyncio.timeout(5):
        while not runner.tools_ready:
            await asyncio.sleep(0.01)
    model = FakeProvider(FakeResponse(proposal_json(), None))
    runner.adapter = ModelAdapter(runner.settings, client=model)
    created = await client.post("/api/threads", headers=auth, json=data)
    run = await wait_for_run(client, auth, created.json()["id"])
    case = (await client.get(f"/api/tickets/{run['ticket_id']}", headers=auth)).json()
    assert len(model.calls) == case["ticket"]["usage"]["llm_calls"] == 1
    assert not case["timings"]["model_usage_available"]
    assert "model" in case["timings"]["stages_ms"]


async def test_workspace_creation_is_bounded(workspace, monkeypatch):
    client, _ = workspace
    monkeypatch.setattr("agent.workspace.store.CREATIONS_PER_MINUTE", 2)
    replies = await asyncio.gather(*(client.post("/api/workspaces") for _ in range(3)))
    assert sorted(r.status_code for r in replies) == [201, 201, 429]
    assert next(r for r in replies if not r.is_success).headers["retry-after"] == "60"


async def test_shutdown_retires_an_active_run_and_duplicate_does_not_restart_it(
    settings, tmp_path, booking_thread, transport, tools_state, monkeypatch
):
    config = settings.model_copy(update={"workspace_db": str(tmp_path / "shutdown.sqlite3")})
    hold_tool(monkeypatch, transport, "/create_ticket")
    async with httpx.AsyncClient(transport=transport) as http:
        runner = WorkspaceRunner(config, http, ModelAdapter(config))
        runner.start()
        try:
            store = runner.store
            session = store.create_workspace()
            workspace_id = store.authorize(session["token"])
            source = json.dumps(booking_thread)
            args = (workspace_id, booking_thread["thread_id"], digest(source), source)
            admitted, created = store.admit(*args, ready=True)
            assert created
            runner.launch(workspace_id, admitted["id"], Thread.model_validate(booking_thread))
            async with asyncio.timeout(3):
                while store.run(workspace_id, admitted["id"])["stage"] != "create_ticket":
                    await asyncio.sleep(0.01)
        finally:
            async with asyncio.timeout(5):
                await runner.stop()
        run = store.run(workspace_id, admitted["id"])
        assert run["state"] == "failed"
        assert "shutdown" in run["error"]
        duplicate, created = store.admit(*args, ready=False)
        assert not created
        assert duplicate == run
    assert not tools_state.TICKETS
