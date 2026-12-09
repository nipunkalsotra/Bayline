"""Authenticated HTTP endpoints for the local advisor cockpit."""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel, ConfigDict
from starlette.requests import ClientDisconnect

from agent.contracts import Thread
from agent.workspace.runner import WorkspaceRunner
from agent.workspace.store import WorkspaceError, digest

MAX_IMPORT_BYTES = 128 * 1024
THREAD_SCHEMA = Path(__file__).resolve().parents[2] / "schema" / "thread.schema.json"
DATE_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?"
    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
    re.IGNORECASE,
)
formats = FormatChecker()


@formats.checks("date-time", raises=ValueError)
def valid_date_time(value: object) -> bool:
    if not isinstance(value, str):
        return True
    if DATE_TIME.fullmatch(value) is None:
        return False
    datetime.fromisoformat(value.upper())
    return True


validator = Draft202012Validator(
    json.loads(THREAD_SCHEMA.read_text(encoding="utf-8")), format_checker=formats
)
router = APIRouter(prefix="/api")
bearer = HTTPBearer(auto_error=False)


def get_runner(request: Request) -> WorkspaceRunner:
    runner = request.app.state.workspace
    if not runner.initialized:
        raise WorkspaceError(
            503, "Workspace storage is unavailable. Check the API service and retry.", retry_after=2
        )
    return runner


Runner = Annotated[WorkspaceRunner, Depends(get_runner)]


def authorize(runner: Runner, auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if auth is None or len(auth.credentials) != 43 or not auth.credentials.isascii():
        raise WorkspaceError(401, "Workspace session expired or invalid. Open a new workspace.")
    return runner.store.authorize(auth.credentials)


Workspace = Annotated[str, Depends(authorize)]


class HandoffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination: Literal["manager", "sales"]


@router.post("/workspaces", status_code=201)
async def create_workspace(runner: Runner) -> dict:
    return runner.store.create_workspace()


@router.post("/threads", status_code=202)
async def import_thread(request: Request, runner: Runner, workspace: Workspace) -> JSONResponse:
    thread, source = await read_thread(request)
    run, created = runner.store.admit(workspace, thread.thread_id, digest(source), source, ready=runner.ready)
    if created:
        runner.launch(workspace, run["id"], thread)
    if run["state"] in ("queued", "processing"):
        return JSONResponse(run, status_code=202)
    if run["ticket_id"] is not None:
        run["result"] = runner.store.ticket(workspace, run["ticket_id"])
    return JSONResponse(run)


@router.get("/runs/{run_id}")
async def run_state(run_id: str, runner: Runner, workspace: Workspace) -> dict:
    return runner.store.run(workspace, run_id)


@router.get("/tickets")
async def tickets(runner: Runner, workspace: Workspace) -> dict:
    return {"tickets": runner.store.tickets(workspace)}


@router.get("/tickets/{ticket_id}")
async def ticket(ticket_id: str, runner: Runner, workspace: Workspace) -> dict:
    return runner.store.ticket(workspace, ticket_id)


@router.post("/tickets/{ticket_id}/handoffs")
async def handoff(ticket_id: str, body: HandoffRequest, runner: Runner, workspace: Workspace) -> dict:
    return runner.store.ticket(workspace, ticket_id, handoff=body.destination)


def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


async def read_thread(request: Request) -> tuple[Thread, str]:
    too_large = WorkspaceError(413, "The file exceeds 128 KiB. Choose a smaller thread JSON.")
    content_length = request.headers.get("content-length", "")
    if content_length.isdecimal() and int(content_length) > MAX_IMPORT_BYTES:
        raise too_large
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_IMPORT_BYTES:
                raise too_large
            body.extend(chunk)
    except ClientDisconnect as exc:
        raise WorkspaceError(422, "The upload was interrupted. Choose the same file and retry.") from exc

    try:
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
        error = next(validator.iter_errors(payload), None)
        if error:
            path = ".".join(map(str, error.absolute_path)) or "thread"
            raise WorkspaceError(
                422, f"Invalid {path}. Choose one JSON object matching the starter thread schema."
            )
        source = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        source.encode("utf-8")
        return Thread.model_validate(payload), source
    except (ValueError, RecursionError) as exc:
        raise WorkspaceError(
            422, "Choose one valid UTF-8 JSON file matching the starter thread schema."
        ) from exc
