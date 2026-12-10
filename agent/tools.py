"""Typed client for the dealership mock tools: bounded retries and one idempotent write."""

import asyncio
import random
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx

from agent.deadline import Deadline
from agent.settings import Settings

IDEMPOTENCY_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://bayline.dev/trackaroo/ticket")
TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})
MIN_ATTEMPT_S = 0.75


class ToolUnavailable(Exception):
    """Every allowed attempt failed; the outcome of the call is unknown."""


@dataclass
class ToolAttempt:
    name: str
    attempt: int
    outcome: str
    duration_ms: int
    replay: bool = False


@dataclass
class ToolTrace:
    """Sanitised record of what we called; never carries provider bodies or credentials."""

    attempts: list[ToolAttempt] = field(default_factory=list)

    def add(self, name: str, attempt: int, outcome: str, duration_ms: int, replay: bool = False) -> None:
        self.attempts.append(ToolAttempt(name, attempt, outcome, duration_ms, replay))


def idempotency_key(thread_id: str) -> str:
    """Stable per thread, so a replayed write returns the original receipt."""
    return str(uuid.uuid5(IDEMPOTENCY_NAMESPACE, thread_id))


class ToolClient:
    def __init__(self, client: httpx.AsyncClient, settings: Settings, deadline: Deadline, trace: ToolTrace):
        self._client = client
        self._settings = settings
        self._deadline = deadline
        self._trace = trace
        self._base = settings.mock_tools_url.rstrip("/")

    async def _request(self, method: str, path: str, *, reserve_write: bool, **kwargs) -> httpx.Response:
        attempts = self._settings.tool_max_attempts
        last: Exception | None = None
        for attempt in range(1, attempts + 1):
            budget = self._deadline.remaining_before_write() if reserve_write else self._deadline.remaining()
            timeout = min(self._settings.tool_attempt_timeout_s, budget)
            if timeout < MIN_ATTEMPT_S:
                raise ToolUnavailable(f"{path}: no time left for an attempt")
            started = asyncio.get_running_loop().time()
            try:
                async with asyncio.timeout(timeout):
                    response = await self._client.request(
                        method, f"{self._base}{path}", timeout=timeout, **kwargs
                    )
            except (httpx.HTTPError, TimeoutError) as exc:
                last = exc
                outcome = type(exc).__name__
            else:
                elapsed = round((asyncio.get_running_loop().time() - started) * 1000)
                if response.status_code not in TRANSIENT_STATUSES:
                    self._trace.add(path, attempt, str(response.status_code), elapsed)
                    return response
                last = ToolUnavailable(f"{path}: HTTP {response.status_code}")
                outcome = str(response.status_code)
            elapsed = round((asyncio.get_running_loop().time() - started) * 1000)
            self._trace.add(path, attempt, outcome, elapsed)
            if attempt < attempts:
                await self._backoff(attempt, reserve_write)
        raise ToolUnavailable(str(last) if last else f"{path}: exhausted")

    async def _backoff(self, attempt: int, reserve_write: bool) -> None:
        budget = self._deadline.remaining_before_write() if reserve_write else self._deadline.remaining()
        delay = min(0.25 * (2 ** (attempt - 1)) + random.uniform(0, 0.25), max(budget - MIN_ATTEMPT_S, 0))
        if delay > 0:
            await asyncio.sleep(delay)

    async def customer_lookup(self, **params: str) -> dict[str, Any] | None:
        """A valid 404 means no such customer, which is an answer rather than a failure."""
        response = await self._request("GET", "/customer_lookup", reserve_write=True, params=params)
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise ToolUnavailable(f"/customer_lookup: HTTP {response.status_code}")
        return response.json()

    async def slot_availability(self, date: str, window: str) -> dict[str, Any] | None:
        response = await self._request(
            "GET", "/slot_availability", reserve_write=True, params={"date": date, "window": window}
        )
        if response.status_code == 404:
            return None  # closed Sunday or outside the published slot range
        if response.status_code >= 400:
            raise ToolUnavailable(f"/slot_availability: HTTP {response.status_code}")
        return response.json()

    async def create_ticket(self, payload: dict[str, Any], key: str) -> dict[str, Any]:
        """The receipt is the only proof of a booking; 409 means the slot was definitively rejected."""
        response = await self._request(
            "POST", "/create_ticket", reserve_write=False, json=payload, headers={"Idempotency-Key": key}
        )
        if response.status_code == 409:
            raise SlotFull(payload.get("slot_id"))
        if response.status_code >= 400:
            raise ToolUnavailable(f"/create_ticket: HTTP {response.status_code}")
        receipt = response.json()
        if receipt.get("idempotent_replay"):
            self._trace.attempts[-1].replay = True
        return receipt

    async def stored_escalation(self, ticket_id: str, key: str) -> bool | None:
        """A replay receipt lacks the stored flag. Check the ledger using both identifiers."""
        # Preserve a known write receipt if this optional, read-only check is slow.
        timeout = min(1.0, self._deadline.remaining() - 0.1)
        if timeout <= 0:
            return None
        try:
            async with asyncio.timeout(timeout):
                response = await self._client.get(f"{self._base}/admin/tickets", timeout=timeout)
            document = response.json() if response.status_code == 200 else None
        except (httpx.HTTPError, TimeoutError, ValueError):
            return None
        rows = document.get("tickets") if isinstance(document, dict) else None
        if not isinstance(rows, list):
            return None
        flags = [
            row.get("escalate")
            for row in rows
            if isinstance(row, dict)
            and row.get("ticket_id") == ticket_id
            and row.get("idempotency_key") == key
        ]
        return flags[0] if len(flags) == 1 and isinstance(flags[0], bool) else None


class SlotFull(Exception):
    """create_ticket rejected the reservation: the slot filled up before our write."""

    def __init__(self, slot_id: str | None):
        super().__init__(f"slot_full: {slot_id}")
        self.slot_id = slot_id
