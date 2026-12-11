"""Runtime configuration. Credentials come from the environment only."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    mock_tools_url: str = Field(default="http://localhost:8081", alias="MOCK_TOOLS_URL")
    app_profile: str = Field(default="grading", alias="APP_PROFILE")
    workspace_db: str = Field(default=".runtime/workspace.sqlite3", alias="WORKSPACE_DB")

    llm_provider: str = Field(default="groq", alias="LLM_PROVIDER")
    llm_model: str = Field(default="qwen/qwen3.8-27b", alias="LLM_MODEL")
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")

    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.6-flash", alias="GEMINI_MODEL")

    # One absolute budget per request; the write window is carved out of it.
    request_budget_s: float = Field(default=95.0, alias="REQUEST_BUDGET_S")
    write_reserve_s: float = Field(default=22.0, alias="WRITE_RESERVE_S")
    tool_attempt_timeout_s: float = Field(default=4.0, alias="TOOL_ATTEMPT_TIMEOUT_S")
    tool_max_attempts: int = Field(default=4, alias="TOOL_MAX_ATTEMPTS")

    llm_timeout_s: float = Field(default=12.0, alias="LLM_TIMEOUT_S")
    llm_max_calls_per_thread: int = Field(default=2, alias="LLM_MAX_CALLS_PER_THREAD")
    llm_max_completion_tokens: int = Field(default=600, alias="LLM_MAX_COMPLETION_TOKENS")
    llm_max_concurrency: int = Field(default=4, alias="LLM_MAX_CONCURRENCY")
    # An empty override uses the transport's model-specific default.
    llm_reasoning_effort: str = Field(default="", alias="LLM_REASONING_EFFORT")
    llm_routing: str = Field(default="contextual", alias="LLM_ROUTING")

    @property
    def provider(self) -> str:
        return self.llm_provider.strip().lower()

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key) and self.provider in {"groq", "gemini"}


settings = Settings()
