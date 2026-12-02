"""Per-run dependencies passed to graph nodes, with usage tracking around LLM calls."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from app.llm.base import Usage
from app.schemas import EntailmentVerdict

if TYPE_CHECKING:
    from app.context import AppContext


@dataclass
class RunDeps:
    ctx: AppContext
    run_id: str
    options: dict
    scenario: str | None
    style_notes: list[str] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    node_usage: Usage = field(default_factory=Usage)
    executed: list[str] = field(default_factory=list)

    @property
    def provider(self):
        return self.ctx.provider

    @property
    def settings(self):
        return self.ctx.settings

    @property
    def tax(self):
        return self.ctx.tax

    def emit(self, type_: str, node: str | None = None, payload: dict | None = None) -> dict:
        return self.ctx.bus.emit(self.run_id, type_, node, payload)

    def _track(self) -> None:
        u = self.provider.last_usage
        self.usage.add(u)
        self.node_usage.add(u)
        self.provider.last_usage = Usage()

    async def complete(self, **kwargs: Any):
        self.provider.last_usage = Usage()
        res = await self.provider.complete(**kwargs)
        self._track()
        return res

    async def stream(self, **kwargs: Any) -> AsyncIterator[str]:
        self.provider.last_usage = Usage()
        async for tok in self.provider.stream(**kwargs):
            yield tok
        self._track()

    async def judge(self, claim: str, evidence: str) -> EntailmentVerdict:
        self.provider.last_usage = Usage()
        verdict = await self.provider.judge_entailment(claim=claim, evidence=evidence)
        self._track()
        return verdict
