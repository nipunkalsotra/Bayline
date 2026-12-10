"""Run imported threads through the grading engine and persist measured results."""

import asyncio
import logging
import sqlite3
import time
from contextvars import Context
from dataclasses import asdict

import httpx

from agent.contracts import Thread
from agent.llm import ModelAdapter
from agent.settings import Settings
from agent.workflow import process_thread
from agent.workspace.evidence import verified_evidence
from agent.workspace.store import WorkspaceStore, milliseconds

log = logging.getLogger("bayline.workspace")


class WorkspaceRunner:
    def __init__(self, settings: Settings, http: httpx.AsyncClient, adapter: ModelAdapter):
        self.settings = settings
        self.http = http
        self.adapter = adapter
        self.store = WorkspaceStore(settings.workspace_db)
        self.initialized = False
        self.tools_ready = False
        self.tasks: set[asyncio.Task] = set()
        self.monitor: asyncio.Task | None = None

    @property
    def ready(self) -> bool:
        return self.initialized and self.tools_ready

    def start(self) -> None:
        try:
            self.store.initialize()
        except (OSError, sqlite3.Error) as exc:
            log.error("workspace database initialization failed: %s", type(exc).__name__)
        else:
            self.initialized = True
            self.monitor = asyncio.create_task(self.watch_tools())

    async def watch_tools(self) -> None:
        url = f"{self.settings.mock_tools_url.rstrip('/')}/health"
        next_cleanup = time.monotonic() + 60
        while True:
            try:
                async with asyncio.timeout(0.75):
                    response = await self.http.get(url, timeout=0.75)
                    self.tools_ready = response.is_success and response.json().get("status") == "ok"
            except (httpx.HTTPError, TimeoutError, ValueError, AttributeError):
                self.tools_ready = False
            if time.monotonic() >= next_cleanup:
                try:
                    self.store.expire_sessions()
                except sqlite3.Error as exc:
                    log.warning("workspace expiry check failed: %s", type(exc).__name__)
                next_cleanup = time.monotonic() + 60
            await asyncio.sleep(1)

    def launch(self, workspace_id: str, run_id: str, thread: Thread) -> None:
        task = asyncio.create_task(self.process(workspace_id, run_id, thread), context=Context())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def stop(self) -> None:
        self.tools_ready = False
        tasks = list(self.tasks)
        if self.monitor is not None:
            tasks.append(self.monitor)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self.initialized:
            try:
                self.store.interrupt_active()
            except sqlite3.Error as exc:
                log.error("workspace shutdown could not retire active runs: %s", type(exc).__name__)

    async def process(self, workspace_id: str, run_id: str, thread: Thread) -> None:
        started = time.monotonic()
        try:
            self.store.start(run_id, started)
            ticket, trace = await process_thread(
                thread,
                self.http,
                self.settings,
                self.adapter,
                workspace_id=workspace_id,
                on_stage=lambda name: self.store.set_stage(run_id, name),
            )
            self.store.set_stage(run_id, "finalizing")
            evidence = verified_evidence(trace.evidence)
            customer_turns = [m for m in thread.messages if m.sender == "customer"]
            receipt = ticket.booking.ticket_id
            summary = {
                "thread_id": ticket.thread_id,
                "customer_name": trace.customer_name,
                "contact": customer_turns[-1].phone if customer_turns else None,
                "vehicle": ticket.vehicle.model_dump(),
                "intent": ticket.intent,
                "urgency": ticket.urgency,
                "escalated": ticket.escalation.escalate,
                "verified_lead": any(item.field == "sales_lead" for item in evidence),
                "needs_review": ticket.escalation.escalate or ticket.needs_human,
                "booking_status": ticket.booking.status,
                "booking_reason": trace.booking_reason,
                "receipt_state": "confirmed"
                if receipt and trace.booking_reason != "write_unconfirmed"
                else "unconfirmed",
                "receipt_id": receipt,
            }
            run = self.store.run(workspace_id, run_id)
            total = milliseconds(time.monotonic() - started)
            self.store.complete(
                run_id,
                summary,
                {
                    "ticket": ticket.model_dump(),
                    "confirmed_slot": trace.confirmed_slot.model_dump() if trace.confirmed_slot else None,
                    "evidence": [asdict(item) for item in evidence],
                    "timings": {
                        "total_ms": total,
                        "queue_ms": run["queue_ms"],
                        "stages_ms": trace.stages_ms,
                        "tool_attempts": [asdict(attempt) for attempt in trace.tools.attempts],
                        "model_usage_available": trace.model_usage_available,
                    },
                },
            )
            log.info(
                "run=%s completed booking=%s calls=%s prompt=%s completion=%s tools=%s ms=%s",
                run_id,
                ticket.booking.status,
                ticket.usage.llm_calls,
                ticket.usage.prompt_tokens,
                ticket.usage.completion_tokens,
                len(trace.tools.attempts),
                total,
            )
        except Exception as exc:
            log.error("run=%s failed error=%s", run_id, type(exc).__name__)
            self.fail(
                run_id,
                "Processing stopped before a result was saved. Review the tool outcome before following up.",
            )

    def fail(self, run_id: str, detail: str) -> None:
        try:
            self.store.fail(run_id, detail)
        except sqlite3.Error as exc:
            log.error("run=%s could not save failure: %s", run_id, type(exc).__name__)
