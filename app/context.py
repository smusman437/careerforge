"""Application container: wires settings, DB, provider, KB, events, and runner."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.agent.events import EventBus
from app.agent.runner import Runner
from app.config import Settings
from app.db import create_all, make_engine, make_session_factory
from app.kb.service import KBService
from app.kb.taxonomy import Taxonomy, load_taxonomy
from app.kb.vector_store import ChromaStore, MemoryStore, VectorStore
from app.llm.base import LLMProvider
from app.llm.factory import make_provider
from app.models import Prefs


class RateLimiter:
    """Simple in-memory sliding-window limiter keyed by client IP."""

    def __init__(self, per_hour: int):
        self.per_hour = per_hour
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= self.per_hour:
            return False
        q.append(now)
        return True

    def reset(self) -> None:
        self.hits.clear()


@dataclass
class AppContext:
    settings: Settings
    engine: Engine
    sessions: sessionmaker[Session]
    provider: LLMProvider
    tax: Taxonomy
    store: VectorStore
    kb: KBService
    bus: EventBus
    research_client: Any
    allow_scenarios: bool
    rate_limiter: RateLimiter
    runner: Runner = field(init=False)
    latest_eval: dict | None = None

    def __post_init__(self) -> None:
        self.runner = Runner(self)


def make_research_client(settings: Settings) -> Any:
    if settings.web_research == "off":
        return None
    if settings.web_research == "tavily" and settings.tavily_api_key:
        from app.web_research.tavily_client import TavilyResearchClient

        return TavilyResearchClient(settings.tavily_api_key)
    from app.web_research.fixture_client import FixtureResearchClient

    return FixtureResearchClient(str(Path(settings.samples_dir) / "web_fixtures"))


def ensure_prefs(sessions: sessionmaker[Session]) -> None:
    with sessions() as s:
        if s.get(Prefs, 1) is None:
            s.add(Prefs(id=1))
            s.commit()


def build_context(
    settings: Settings, provider: LLMProvider | None = None, allow_scenarios: bool | None = None
) -> AppContext:
    engine = make_engine(settings.database_url)
    create_all(engine)
    sessions = make_session_factory(engine)
    ensure_prefs(sessions)
    provider = provider or make_provider(settings)
    tax = load_taxonomy(settings.taxonomy_path)
    store: VectorStore
    if settings.vector_backend == "chroma":
        store = ChromaStore(settings.chroma_path)
    else:
        store = MemoryStore(engine)
    kb = KBService(sessions, store, provider, tax, settings.samples_dir)
    return AppContext(
        settings=settings,
        engine=engine,
        sessions=sessions,
        provider=provider,
        tax=tax,
        store=store,
        kb=kb,
        bus=EventBus(sessions),
        research_client=make_research_client(settings),
        allow_scenarios=settings.is_test if allow_scenarios is None else allow_scenarios,
        rate_limiter=RateLimiter(settings.rate_limit_runs_per_hour),
    )
