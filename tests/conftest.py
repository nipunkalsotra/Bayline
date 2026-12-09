"""In-process harness: the real agent app talking to the supplied mock tools over ASGI."""

import importlib.util
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import main as agent_main  # noqa: E402
from agent.llm import ModelAdapter  # noqa: E402
from agent.settings import Settings  # noqa: E402


def _load_mock_tools():
    """Import the supplied mock service unchanged, with faults off unless a test asks for them."""
    os.environ.update(FAILURE_RATE="0", MIN_DELAY_MS="0", MAX_DELAY_MS="0")
    spec = importlib.util.spec_from_file_location("trackaroo_mock", ROOT / "mock-tools" / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MOCK = _load_mock_tools()


class FaultTransport(httpx.AsyncBaseTransport):
    """Wraps the mock app so a test can fail or rewrite a specific attempt deterministically."""

    def __init__(self, app):
        self._inner = httpx.ASGITransport(app=app)
        self.rules: list[Callable[[httpx.Request, int], httpx.Response | None]] = []
        self.header_rules: list[Callable[[httpx.Request, int], str | None]] = []
        self.counts: dict[str, int] = {}

    def fail(self, path: str, times: int, status: int = 503, body: dict | None = None):
        payload = body if body is not None else {"error": "service_unavailable"}

        def rule(request: httpx.Request, seen: int) -> httpx.Response | None:
            if request.url.path == path and seen <= times:
                return httpx.Response(status, json=payload, request=request)
            return None

        self.rules.append(rule)

    def force_mock_failure(self, path: str, attempt: int, mode: str):
        """Use the mock's own test hook so a commit really happens before the response fails."""

        def rule(request: httpx.Request, seen: int) -> str | None:
            return mode if request.url.path == path and seen == attempt else None

        self.header_rules.append(rule)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        key = request.url.path
        self.counts[key] = self.counts.get(key, 0) + 1
        seen = self.counts[key]
        for rule in self.rules:
            response = rule(request, seen)
            if response is not None:
                return response
        for header_rule in self.header_rules:
            mode = header_rule(request, seen)
            if mode:
                request.headers["x-test-force-fail"] = mode
        return await self._inner.handle_async_request(request)


@pytest.fixture
def tools_state():
    MOCK.load_state()
    return MOCK


@pytest.fixture
def transport(tools_state) -> FaultTransport:
    return FaultTransport(tools_state.app)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        MOCK_TOOLS_URL="http://mock-tools",
        LLM_API_KEY="",
        REQUEST_BUDGET_S=20.0,
        WRITE_RESERVE_S=6.0,
        TOOL_ATTEMPT_TIMEOUT_S=4.0,
    )


@pytest.fixture
def agent_app(transport, settings, monkeypatch):
    """The real FastAPI app with its tool traffic pointed at the in-process mock."""
    monkeypatch.setattr(agent_main, "settings", settings)
    agent_main.app.state.http = httpx.AsyncClient(transport=transport, base_url="http://mock-tools")
    agent_main.app.state.adapter = ModelAdapter(settings)
    return agent_main.app


@pytest.fixture
async def agent(agent_app, transport, settings, monkeypatch):
    """An httpx client bound to the agent app, with its tool traffic pointed at the mock."""
    app = agent_app
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://agent") as client:
        yield client
    await app.state.http.aclose()


@pytest.fixture
def ticket_schema() -> dict:
    return json.loads((ROOT / "schema" / "ticket.schema.json").read_text(encoding="utf-8"))


@pytest.fixture
def dev_thread() -> Callable[[str], dict]:
    def load(thread_id: str) -> dict:
        for folder in ("labelled", "unlabelled"):
            path = ROOT / "dev" / folder / "threads" / f"{thread_id}.json"
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
        raise FileNotFoundError(thread_id)

    return load


def conversation(texts: list[str] | list[dict], now: str = "2027-01-13T10:00:00+05:30"):
    """Build the agent's own Conversation view from purpose-built turns, with no network."""
    from agent.contracts import Thread
    from agent.extraction.evidence import build

    turns = [{"text": t} if isinstance(t, str) else t for t in texts]
    body = thread(turns, now=now)
    parsed = Thread.model_validate(body)
    return build(parsed.thread_id, parsed.now, parsed.messages)


def slot_of(texts, now: str = "2027-01-13T10:00:00+05:30"):
    from agent.extraction.conversation import resolve_slot

    return resolve_slot(conversation(texts, now=now))


def thread(messages: list[dict], now: str = "2027-01-13T10:00:00+05:30", thread_id: str = "T-TEST") -> dict:
    """Purpose-built fixture thread; tests never key on dev ids or sample wording."""
    return {
        "thread_id": thread_id,
        "dealership": "Sharma Motors Service, Bengaluru",
        "now": now,
        "messages": [
            {
                "id": f"m{index + 1}",
                "channel": message.get("channel", "whatsapp"),
                "sender": message.get("sender", "customer"),
                "phone": message.get("phone", "+917232425978"),
                "ts": message.get("ts", now),
                "type": message.get("type", "text"),
                "text": message["text"],
            }
            for index, message in enumerate(messages)
        ],
    }


def ticket_fields(conv, slot=None):
    """Resolve every rule-side field for one conversation, as the workflow does."""
    from agent.extraction import fields as rules
    from agent.extraction.conversation import resolve_slot

    slot = resolve_slot(conv) if slot is None else slot
    escalation, _ = rules.resolve_escalation(conv)
    intent, _, doubt = rules.resolve_intent(conv, slot, escalation)
    lead = rules.resolve_sales_lead(conv)
    deadline = slot.candidate_date if intent in rules.BOOKING_INTENTS else rules.resolve_deadline(conv)
    if intent in ("cancel", "other"):
        deadline = None
    return {
        "slot": slot,
        "intent": intent,
        "issue_category": rules.resolve_issue_category(conv, intent),
        "mood": rules.resolve_mood(conv, escalation),
        "urgency": rules.resolve_urgency(conv, escalation, deadline),
        "escalation": escalation,
        "lead": lead.lead,
        "uncertainty": doubt | lead.uncertainty,
    }
