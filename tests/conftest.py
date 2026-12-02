"""Shared fixtures for unit, API, and graph tests (all key-free and offline)."""

from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.context import build_context


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        llm_provider="mock",
        vector_backend="memory",
        web_research="fixture",
        mock_stream_delay_ms=0,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        chroma_path=str(tmp_path / "chroma"),
    )


@pytest.fixture
def ctx(settings):
    c = build_context(settings)
    yield c
    c.engine.dispose()


@pytest_asyncio.fixture
async def seeded_ctx(ctx):
    await ctx.kb.seed_samples()
    return ctx


@pytest_asyncio.fixture
async def client(ctx):
    from app.main import create_app

    app = create_app(ctx.settings, ctx=ctx)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await ctx.runner.wait_all()


def sample_jd(name: str) -> str:
    from pathlib import Path

    return (Path("data/samples/jds") / f"{name}.md").read_text(encoding="utf-8")
