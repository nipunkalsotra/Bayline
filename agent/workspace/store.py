"""Workspace sessions, run admission and case history in SQLite."""

import hashlib
import json
import secrets
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

SESSION_SECONDS = 2 * 60 * 60
MAX_WORKSPACES = 100
CREATIONS_PER_MINUTE = 30
MAX_ACTIVE_RUNS = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    thread_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    source TEXT NOT NULL,
    state TEXT NOT NULL,
    stage TEXT NOT NULL,
    admitted_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL,
    error TEXT,
    UNIQUE (workspace_id, thread_id)
);
CREATE INDEX IF NOT EXISTS active_runs ON runs(state) WHERE state IN ('queued', 'processing');
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    summary TEXT NOT NULL,
    result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (
    id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    destination TEXT NOT NULL,
    created_at REAL NOT NULL,
    UNIQUE (ticket_id, destination)
);
"""


class WorkspaceError(Exception):
    def __init__(self, status: int, detail: str, *, retry_after: int | None = None):
        super().__init__(detail)
        self.status = status
        self.headers = {"Retry-After": str(retry_after)} if retry_after else {}
        if status == 401:
            self.headers["WWW-Authenticate"] = "Bearer"


def timestamp(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def milliseconds(seconds: float) -> int:
    return max(0, round(seconds * 1000))


class WorkspaceStore:
    def __init__(self, path: str):
        self.path = Path(path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=0.25)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)
            # An interrupted run can have written to the tools already.
            db.execute(
                """UPDATE runs SET state = 'failed', error = ?
                WHERE state IN ('queued', 'processing')""",
                ("The service stopped during processing. Review the tool outcome before following up.",),
            )
            self.prune_expired(db, time.time())

    @staticmethod
    def prune_expired(db: sqlite3.Connection, now: float) -> None:
        db.execute(
            """DELETE FROM workspaces WHERE expires_at <= ? AND NOT EXISTS (
                SELECT 1 FROM runs WHERE workspace_id = workspaces.id AND state IN ('queued', 'processing')
            )""",
            (now,),
        )

    def expire_sessions(self) -> None:
        with self.connect() as db:
            self.prune_expired(db, time.time())

    def create_workspace(self) -> dict:
        token = secrets.token_urlsafe(32)
        now = time.time()
        expires = now + SESSION_SECONDS
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.prune_expired(db, now)
            active, recent = db.execute(
                """SELECT COUNT(*), COUNT(CASE WHEN created_at > ? THEN 1 END)
                FROM workspaces WHERE expires_at > ?""",
                (now - 60, now),
            ).fetchone()
            if recent >= CREATIONS_PER_MINUTE:
                raise WorkspaceError(429, "Too many new workspaces. Wait a minute and retry.", retry_after=60)
            if active >= MAX_WORKSPACES:
                raise WorkspaceError(
                    429, "All workspace sessions are in use. Try again shortly.", retry_after=60
                )
            db.execute(
                "INSERT INTO workspaces VALUES (?, ?, ?, ?)", (uuid4().hex, digest(token), now, expires)
            )
        return {"token": token, "expires_at": timestamp(expires)}

    def authorize(self, token: str) -> str:
        with self.connect() as db:
            row = db.execute(
                "SELECT id FROM workspaces WHERE token_hash = ? AND expires_at > ?",
                (digest(token), time.time()),
            ).fetchone()
        if row is None:
            raise WorkspaceError(401, "Workspace session expired or invalid. Open a new workspace.")
        return row["id"]

    def admit(
        self, workspace: str, thread_id: str, fingerprint: str, source: str, *, ready: bool
    ) -> tuple[dict, bool]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            session = db.execute("SELECT expires_at FROM workspaces WHERE id = ?", (workspace,)).fetchone()
            if session is None or session["expires_at"] <= time.time():
                raise WorkspaceError(401, "Workspace session expired or invalid. Open a new workspace.")
            existing = db.execute(
                """SELECT runs.*, tickets.id AS ticket_id
                FROM runs LEFT JOIN tickets ON tickets.run_id = runs.id
                WHERE workspace_id = ? AND thread_id = ?""",
                (workspace, thread_id),
            ).fetchone()
            if existing is not None:
                if existing["fingerprint"] != fingerprint:
                    raise WorkspaceError(
                        409, "This thread ID already has different content in your workspace."
                    )
                return self.run_view(existing), False
            if not ready:
                raise WorkspaceError(
                    503, "Dealership tools are starting. Wait for Ready and retry.", retry_after=2
                )
            total, own = db.execute(
                """SELECT COUNT(*), COUNT(CASE WHEN workspace_id = ? THEN 1 END)
                FROM runs WHERE state IN ('queued', 'processing')""",
                (workspace,),
            ).fetchone()
            if own or total >= MAX_ACTIVE_RUNS:
                raise WorkspaceError(
                    429, "Processing is busy. Wait for a run to finish and retry.", retry_after=2
                )
            run_id = uuid4().hex
            inserted = db.execute(
                """INSERT INTO runs
                (id, workspace_id, thread_id, fingerprint, source, state, stage, admitted_at)
                VALUES (?, ?, ?, ?, ?, 'queued', 'queued', ?)
                RETURNING *, NULL AS ticket_id""",
                (run_id, workspace, thread_id, fingerprint, source, time.monotonic()),
            ).fetchone()
            return self.run_view(inserted), True

    def run(self, workspace: str, run_id: str) -> dict:
        with self.connect() as db:
            row = db.execute(
                """SELECT runs.*, tickets.id AS ticket_id
                FROM runs LEFT JOIN tickets ON tickets.run_id = runs.id
                WHERE workspace_id = ? AND runs.id = ?""",
                (workspace, run_id),
            ).fetchone()
        if row is None:
            raise WorkspaceError(404, "Run not found in this workspace.")
        return self.run_view(row)

    @staticmethod
    def run_view(row: sqlite3.Row) -> dict:
        started = row["started_at"]
        end = row["finished_at"]
        if end is None and row["state"] in ("queued", "processing"):
            end = time.monotonic()
        return {
            "id": row["id"],
            "state": row["state"],
            "stage": row["stage"],
            "elapsed_ms": milliseconds(end - started) if end is not None and started is not None else 0,
            "queue_ms": milliseconds((started or end) - row["admitted_at"]) if started or end else None,
            "ticket_id": row["ticket_id"],
            "error": row["error"],
        }

    def start(self, run_id: str, started: float) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET state = 'processing', stage = 'extraction', started_at = ? WHERE id = ?",
                (started, run_id),
            )

    def set_stage(self, run_id: str, stage: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE runs SET stage = ? WHERE id = ?", (stage, run_id))

    def complete(self, run_id: str, summary: dict, result: dict) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO tickets VALUES (?, ?, ?, ?, ?)",
                (uuid4().hex, run_id, time.time(), json.dumps(summary), json.dumps(result)),
            )
            db.execute(
                "UPDATE runs SET state = 'completed', stage = 'completed', finished_at = ? WHERE id = ?",
                (time.monotonic(), run_id),
            )

    def fail(self, run_id: str, detail: str) -> None:
        with self.connect() as db:
            db.execute(
                """UPDATE runs SET state = 'failed', finished_at = ?, error = ?
                WHERE id = ? AND state IN ('queued', 'processing')""",
                (time.monotonic(), detail, run_id),
            )

    def interrupt_active(self) -> None:
        with self.connect() as db:
            db.execute(
                """UPDATE runs SET state = 'failed', finished_at = ?, error = ?
                WHERE state IN ('queued', 'processing')""",
                (
                    time.monotonic(),
                    "Processing stopped during shutdown. Review the tool outcome before following up.",
                ),
            )

    def tickets(self, workspace: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT tickets.id, tickets.created_at, summary,
                    EXISTS(SELECT 1 FROM handoffs WHERE ticket_id = tickets.id AND destination = 'manager')
                        AS manager_handoff,
                    EXISTS(SELECT 1 FROM handoffs WHERE ticket_id = tickets.id AND destination = 'sales')
                        AS sales_handoff
                FROM tickets JOIN runs ON run_id = runs.id WHERE workspace_id = ?
                ORDER BY tickets.created_at DESC, tickets.id""",
                (workspace,),
            ).fetchall()
        summaries = [
            self.ticket_summary(row, manager=bool(row["manager_handoff"]), sales=bool(row["sales_handoff"]))
            for row in rows
        ]
        return sorted(summaries, key=lambda row: not (row["needs_review"] and row["urgency"] == "high"))

    @staticmethod
    def ticket_summary(row: sqlite3.Row, *, manager: bool, sales: bool) -> dict:
        summary = json.loads(row["summary"])
        return {
            **summary,
            "id": row["id"],
            "created_at": timestamp(row["created_at"]),
            "needs_review": summary["needs_review"] or manager,
            "manager_handoff": manager,
            "sales_handoff": sales,
        }

    def ticket(self, workspace: str, ticket_id: str, *, handoff: str | None = None) -> dict:
        with self.connect() as db:
            db.execute("BEGIN" if handoff is None else "BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT tickets.*, runs.source FROM tickets JOIN runs ON run_id = runs.id
                WHERE workspace_id = ? AND tickets.id = ?""",
                (workspace, ticket_id),
            ).fetchone()
            if row is None:
                raise WorkspaceError(404, "Ticket not found in this workspace.")
            if handoff == "sales" and not json.loads(row["summary"])["verified_lead"]:
                raise WorkspaceError(422, "Sales handoff requires a verified customer lead.")
            if handoff is not None:
                db.execute(
                    """INSERT INTO handoffs VALUES (?, ?, ?, ?)
                    ON CONFLICT(ticket_id, destination) DO NOTHING""",
                    (uuid4().hex, ticket_id, handoff, time.time()),
                )
            events = db.execute(
                "SELECT * FROM handoffs WHERE ticket_id = ? ORDER BY created_at, id", (ticket_id,)
            ).fetchall()
        destinations = {event["destination"] for event in events}
        return {
            **self.ticket_summary(row, manager="manager" in destinations, sales="sales" in destinations),
            **json.loads(row["result"]),
            "source": json.loads(row["source"]),
            "handoffs": [
                {"id": e["id"], "destination": e["destination"], "created_at": timestamp(e["created_at"])}
                for e in events
            ],
        }
