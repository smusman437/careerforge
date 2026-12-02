"""Deterministic, rule-based mock LLM provider (spec 7.3).

The mock reads structured `context` passed by each node instead of parsing the
prompt text, which keeps it simple and fully deterministic.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from collections.abc import AsyncIterator

from app.kb.taxonomy import Taxonomy, load_taxonomy
from app.llm import mock_drafter
from app.llm.base import LLMResult, Usage, approx_tokens
from app.llm.mock_jd import analyze
from app.schemas import EntailmentVerdict, Plan
from app.textutil import content_words, numbers

EMBED_DIM = 512
_TOKEN_RE = re.compile(r"[a-z0-9+#]+")


def hash_embed(text: str, dim: int = EMBED_DIM) -> list[float]:
    """Hashing-trick embedding from unigrams + bigrams using blake2b (process-stable)."""
    toks = _TOKEN_RE.findall(text.lower())
    feats = toks + [f"{a} {b}" for a, b in zip(toks, toks[1:], strict=False)]
    vec = [0.0] * dim
    for f in feats:
        h = hashlib.blake2b(f.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if h[4] & 1 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def judge(claim: str, evidence: str) -> EntailmentVerdict:
    cw = content_words(claim)
    ew = content_words(evidence)
    if not cw:
        return EntailmentVerdict(status="supported", reason="no content words")
    missing_nums = numbers(claim) - numbers(evidence)
    ratio = len(cw & ew) / len(cw)
    if missing_nums:
        return EntailmentVerdict(
            status="unsupported",
            reason=f"numbers not in evidence: {', '.join(sorted(missing_nums))}",
        )
    if ratio >= 0.5:
        return EntailmentVerdict(status="supported", reason=f"overlap {ratio:.0%}")
    if ratio >= 0.3:
        return EntailmentVerdict(status="partial", reason=f"overlap {ratio:.0%}")
    return EntailmentVerdict(status="unsupported", reason=f"overlap {ratio:.0%}")


class MockProvider:
    name = "mock"

    def __init__(self, stream_delay_ms: int = 8, taxonomy: Taxonomy | None = None):
        self.stream_delay_ms = stream_delay_ms
        self.tax = taxonomy or load_taxonomy()
        self.last_usage = Usage()

    def _usage(self, system: str, user: str, out: str) -> Usage:
        u = Usage(tokens_in=approx_tokens(system + user), tokens_out=approx_tokens(out))
        self.last_usage = u
        return u

    async def complete(
        self,
        *,
        task: str,
        system: str,
        user: str,
        response_model=None,
        temperature: float = 0.2,
        context: dict | None = None,
    ) -> LLMResult:
        ctx = context or {}
        if task == "analyze_jd":
            parsed = analyze(
                ctx.get("job_text", user), self.tax, ctx.get("company"), ctx.get("role")
            )
            return LLMResult(
                parsed=parsed, usage=self._usage(system, user, parsed.model_dump_json())
            )
        if task == "plan":
            reqs = ctx.get("requirements", [])
            queries = [r["text"] for r in reqs if r.get("must_have")] or [r["text"] for r in reqs]
            plan = Plan(
                queries=queries,
                needs_company_research=bool(ctx.get("company")),
                outline=["opening", "evidence", "closing"],
            )
            return LLMResult(parsed=plan, usage=self._usage(system, user, plan.model_dump_json()))
        if task == "research_summary":
            words = " ".join(r.get("content", "") for r in ctx.get("results", [])).split()
            text = " ".join(words[:120])
            return LLMResult(text=text, usage=self._usage(system, user, text))
        if task in ("draft", "revise"):
            text = self._draft_text(task, ctx)
            return LLMResult(text=text, usage=self._usage(system, user, text))
        text = ""
        return LLMResult(text=text, usage=self._usage(system, user, text))

    def _draft_text(self, task: str, ctx: dict) -> str:
        if task == "revise":
            return mock_drafter.revise(ctx)
        return mock_drafter.compose(ctx, self.tax)

    async def stream(
        self,
        *,
        task: str,
        system: str,
        user: str,
        temperature: float = 0.3,
        context: dict | None = None,
    ) -> AsyncIterator[str]:
        text = self._draft_text(task, context or {})
        self._usage(system, user, text)
        delay = self.stream_delay_ms / 1000
        for tok in re.findall(r"\S+\s*|\s+", text):
            if delay:
                await asyncio.sleep(delay)
            yield tok

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [hash_embed(t) for t in texts]

    async def judge_entailment(self, *, claim: str, evidence: str) -> EntailmentVerdict:
        return judge(claim, evidence)
