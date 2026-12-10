"""FastAPI entry point for the grader and optional local advisor workspace."""

import logging
import sqlite3
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from agent.contracts import Thread, Ticket
from agent.llm import ModelAdapter
from agent.settings import Settings, settings
from agent.workflow import process_thread
from agent.workspace.runner import WorkspaceRunner
from agent.workspace.store import WorkspaceError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("bayline")
router = APIRouter()
grading_router = APIRouter()


def config_for(app: FastAPI) -> Settings:
    return app.state.config or settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = config_for(app)
    app.state.http = httpx.AsyncClient(
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
        transport=app.state.tool_transport,
    )
    app.state.adapter = ModelAdapter(config)
    app.state.workspace = None
    if config.app_profile == "web":
        app.state.workspace = WorkspaceRunner(config, app.state.http, app.state.adapter)
        app.state.workspace.start()
    log.info(
        "bayline started profile=%s mode=%s",
        config.app_profile,
        config.provider if config.llm_enabled else "rules-only",
    )
    try:
        yield
    finally:
        if app.state.workspace is not None:
            await app.state.workspace.stop()
        await app.state.adapter.aclose()
        await app.state.http.aclose()


@router.get("/healthz")
async def healthz(request: Request) -> JSONResponse:
    config = config_for(request.app)
    mode = config.provider if config.llm_enabled else "rules-only"
    headers = {"Cache-Control": "no-store"}
    if config.app_profile == "web":
        workspace = request.app.state.workspace
        body = {
            "status": "ok" if workspace.ready else "starting",
            "mode": mode,
            "workspace": workspace.initialized,
            "mock_tools": workspace.tools_ready,
        }
        if not workspace.initialized:
            body["detail"] = "Workspace storage is unavailable. Check the API service."
        elif not workspace.tools_ready:
            body["detail"] = "Waiting for the dealership tools. Retry when the cockpit shows Ready."
        return JSONResponse(
            body,
            status_code=200 if workspace.ready else 503,
            headers=headers,
        )
    return JSONResponse({"status": "ok", "mode": mode}, headers=headers)


@grading_router.post("/process", response_model=Ticket, response_model_exclude_none=False)
async def process(thread: Thread, request: Request) -> Ticket:
    ticket, trace = await process_thread(
        thread, request.app.state.http, config_for(request.app), request.app.state.adapter
    )
    log.info(
        "process completed intent=%s booking=%s llm_calls=%s prompt=%s completion=%s tools=%s ms=%s",
        ticket.intent,
        ticket.booking.status,
        ticket.usage.llm_calls,
        ticket.usage.prompt_tokens,
        ticket.usage.completion_tokens,
        len(trace.tools.attempts),
        trace.elapsed_ms,
    )
    return ticket


def create_app(
    config: Settings | None = None, *, tool_transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    web = (config or settings).app_profile == "web"
    application = FastAPI(
        title="Bayline service desk agent",
        version="0.1.0",
        lifespan=lifespan,
        openapi_url=None if web else "/openapi.json",
    )
    application.state.config = config
    application.state.tool_transport = tool_transport
    application.include_router(router)
    if web:
        from agent.workspace.api import router as workspace_router

        application.include_router(workspace_router)
    else:
        application.include_router(grading_router)

    @application.exception_handler(WorkspaceError)
    async def workspace_error(_request: Request, exc: WorkspaceError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status, headers=exc.headers)

    @application.exception_handler(sqlite3.Error)
    async def database_error(_request: Request, exc: sqlite3.Error) -> JSONResponse:
        log.warning("workspace storage request failed: %s", type(exc).__name__)
        return JSONResponse(
            {"detail": "Workspace storage is busy or unavailable. Wait briefly and retry."},
            status_code=503,
            headers={"Retry-After": "2"},
        )

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        detail = "Choose manager or sales as the handoff destination."
        if request.url.path == "/process":
            detail = "The body must be one valid starter thread."
        return JSONResponse({"detail": detail}, status_code=422)

    @application.middleware("http")
    async def request_boundary(request: Request, call_next):
        try:
            response = await call_next(request)
        except Exception as exc:
            log.error("unhandled request failure: %s", type(exc).__name__)
            response = JSONResponse(
                {"detail": "The service could not complete the request."}, status_code=500
            )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    return application


app = create_app()
