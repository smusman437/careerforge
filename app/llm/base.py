"""LLM provider protocol and shared result types (spec 7.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

from app.schemas import EntailmentVerdict

T = TypeVar("T", bound=BaseModel)


class Usage(BaseModel):
    tokens_in: int = 0
    tokens_out: int = 0

    def add(self, other: Usage) -> None:
        self.tokens_in += other.tokens_in
        self.tokens_out += other.tokens_out


class LLMResult(BaseModel, Generic[T]):
    parsed: T | None = None
    text: str | None = None
    usage: Usage = Usage()


class LLMProvider(Protocol):
    name: str
    last_usage: Usage

    async def complete(
        self,
        *,
        task: str,
        system: str,
        user: str,
        response_model: type[T] | None = None,
        temperature: float = 0.2,
        context: dict | None = None,
    ) -> LLMResult[T]: ...

    def stream(
        self,
        *,
        task: str,
        system: str,
        user: str,
        temperature: float = 0.3,
        context: dict | None = None,
    ) -> AsyncIterator[str]: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...

    async def judge_entailment(self, *, claim: str, evidence: str) -> EntailmentVerdict: ...


def approx_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token) used by the mock provider."""
    return max(1, len(text) // 4)
