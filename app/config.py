"""Application settings loaded from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VERSION = "1.0.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    host: str = "127.0.0.1"
    port: int = 8000

    llm_provider: Literal["mock", "openai"] = "mock"
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embed_model: str = "text-embedding-3-small"

    vector_backend: Literal["chroma", "memory"] = "chroma"
    chroma_path: str = "./data/runtime/chroma"
    database_url: str = "sqlite:///./data/runtime/careerforge.db"

    web_research: Literal["fixture", "tavily", "off"] = "fixture"
    tavily_api_key: str = ""

    mock_stream_delay_ms: int = 8
    max_revisions: int = 2
    max_upload_mb: int = 10
    rate_limit_runs_per_hour: int = 60
    pricing_json: str = "./data/pricing.json"

    samples_dir: str = "./data/samples"
    taxonomy_path: str = "./data/skills_taxonomy.json"

    @model_validator(mode="after")
    def _check_keys(self) -> Settings:
        if self.llm_provider == "openai" and not self.openai_api_key.strip():
            raise ValueError(
                "LLM_PROVIDER=openai requires OPENAI_API_KEY. Set it in .env, "
                "or use LLM_PROVIDER=mock to run without a key."
            )
        return self

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"

    def public_dict(self) -> dict:
        """Settings safe to expose (never includes secrets)."""
        return {
            "env": self.app_env,
            "provider": self.llm_provider,
            "vector_backend": self.vector_backend,
            "web_research": self.web_research,
            "version": VERSION,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
