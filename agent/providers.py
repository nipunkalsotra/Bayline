"""Transport adapters for the configured semantic model."""

import json
import re
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

import httpx

from agent.settings import Settings

GROQ_OSS = frozenset({"openai/gpt-oss-20b", "openai/gpt-oss-120b"})
GROQ_QWEN = "qwen/qwen3.8-27b"
# Current GPT-OSS 20B and Qwen endpoints returned 400 for this contract in strict mode.
# Keep schema instructions plus strict local validation for those transports.
GROQ_STRICT = frozenset({"openai/gpt-oss-120b"})
RATE_HEADERS = (
    "retry-after",
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
)


def structured_mode(provider: str, model: str) -> str:
    if provider == "gemini":
        return "native_json_schema"
    return "strict_json_schema" if model in GROQ_STRICT else "json_object"


def _token(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


@dataclass(frozen=True)
class Completion:
    text: str
    finish: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    rate_headers: dict[str, str] | None = None


class GroqProvider:
    def __init__(self, settings: Settings, client: Any = None):
        self.settings = settings
        if client is None:
            from groq import AsyncGroq

            client = AsyncGroq(api_key=settings.llm_api_key, max_retries=0, timeout=settings.llm_timeout_s)
        self.client = client

    async def close(self) -> None:
        await self.client.close()

    async def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> Completion:
        model = self.settings.llm_model
        if model in GROQ_STRICT:
            response_format = {
                "type": "json_schema",
                "json_schema": {"name": "thread_fields", "strict": True, "schema": schema},
            }
        else:
            response_format = {"type": "json_object"}
            system += " Follow this JSON schema: " + json.dumps(schema, ensure_ascii=False)
        extra = {}
        if model in GROQ_OSS:
            extra["reasoning_effort"] = self.settings.llm_reasoning_effort or "low"
        if model == GROQ_QWEN:
            extra["reasoning_effort"] = self.settings.llm_reasoning_effort or "none"
            extra["reasoning_format"] = "hidden"
        request = dict(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            response_format=response_format,
            temperature=0,
            max_completion_tokens=self.settings.llm_max_completion_tokens,
            **extra,
        )
        endpoint = self.client.chat.completions
        rate = None
        if hasattr(endpoint, "with_raw_response"):
            raw = await endpoint.with_raw_response.create(**request)
            response = await raw.parse()
            rate = {key: raw.headers[key] for key in RATE_HEADERS if key in raw.headers}
        else:
            response = await endpoint.create(**request)
        usage = getattr(response, "usage", None)
        details = getattr(usage, "completion_tokens_details", None)
        choice = response.choices[0] if response.choices else None
        return Completion(
            (choice.message.content or "") if choice else "",
            getattr(choice, "finish_reason", "stop") if choice else "empty",
            _token(getattr(usage, "prompt_tokens", None)),
            _token(getattr(usage, "completion_tokens", None)),
            _token(getattr(details, "reasoning_tokens", None)),
            rate,
        )


class GeminiProvider:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self.settings = settings
        self.model = settings.llm_model.removeprefix("models/")
        if not re.fullmatch(r"gemini-[a-z0-9.-]+", self.model):
            raise ValueError("Expected a Gemini model ID")
        self.client = client or httpx.AsyncClient(timeout=settings.llm_timeout_s)

    async def close(self) -> None:
        await self.client.aclose()

    async def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> Completion:
        config = {
            "temperature": 0,
            "maxOutputTokens": self.settings.llm_max_completion_tokens,
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
        }
        if self.model.startswith("gemini-3"):
            config["thinkingConfig"] = {"thinkingLevel": "LOW"}
        response = await self.client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self.settings.llm_api_key},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": config,
            },
        )
        response.raise_for_status()
        body = response.json()
        candidates = body.get("candidates", [])
        candidate = candidates[0] if candidates else {}
        parts = candidate.get("content", {}).get("parts", [])
        usage = body.get("usageMetadata", {})
        visible = _token(usage.get("candidatesTokenCount"))
        reasoning = _token(usage.get("thoughtsTokenCount"))
        prompt_tokens = _token(usage.get("promptTokenCount"))
        total = _token(usage.get("totalTokenCount"))
        completion_tokens = None
        if visible is not None:
            completion_tokens = visible + (reasoning or 0)
        elif total is not None and prompt_tokens is not None and total >= prompt_tokens:
            completion_tokens = total - prompt_tokens
        finish = {"STOP": "stop", "MAX_TOKENS": "length"}.get(candidate.get("finishReason"), "blocked")
        return Completion(
            "".join(part.get("text", "") for part in parts if not part.get("thought")),
            finish,
            prompt_tokens,
            completion_tokens,
            reasoning,
        )


def error_details(exc: Exception) -> tuple[str, int | None, str | None]:
    """Capture categories only. Error bodies can include completions or request data."""
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    body = getattr(exc, "body", None)
    if body is None and isinstance(exc, httpx.HTTPStatusError):
        with suppress(ValueError):
            body = response.json()
    error = body.get("error", body) if isinstance(body, dict) else {}
    code = error.get("status", error.get("code")) if isinstance(error, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z_]{1,50}", code):
        code = None
    if status == 429:
        category = "RateLimitError"
    elif code == "json_validate_failed":
        category = "StructuredGenerationError"
    elif isinstance(exc, (TimeoutError, httpx.TimeoutException)) or type(exc).__name__ == "APITimeoutError":
        category = "TimeoutError"
    else:
        category = type(exc).__name__
    return category, status, code
