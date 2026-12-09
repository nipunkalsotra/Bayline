"""FastAPI entry point: POST /process in, one schema-valid ticket out."""

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from agent.contracts import Thread, Ticket
from agent.llm import ModelAdapter
from agent.settings import settings
from agent.workflow import process_thread

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("bayline")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(limits=httpx.Limits(max_connections=32, max_keepalive_connections=16))
    app.state.adapter = ModelAdapter(settings)
    log.info(
        "bayline ready: tools=%s model=%s mode=%s",
        settings.mock_tools_url,
        settings.llm_model,
        "groq" if settings.llm_enabled else "rules-only",
    )
    try:
        yield
    finally:
        await app.state.http.aclose()


app = FastAPI(title="Bayline service desk agent", version="0.1.0", lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "mode": "groq" if settings.llm_enabled else "rules-only"}


@app.post("/process", response_model=Ticket, response_model_exclude_none=False)
async def process(thread: Thread, request: Request) -> Ticket:
    ticket, trace = await process_thread(thread, request.app.state.http, settings, request.app.state.adapter)
    log.info(
        "thread=%s intent=%s booking=%s ticket=%s llm_calls=%s tools=%s ms=%s",
        ticket.thread_id,
        ticket.intent,
        ticket.booking.status,
        ticket.booking.ticket_id,
        ticket.usage.llm_calls,
        len(trace.tools.attempts),
        trace.elapsed_ms,
    )
    return ticket


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "internal error"}, status_code=500)
