"""OpenAI-backed provider with retries and structured outputs (spec 7.2)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

from pydantic import BaseModel, ValidationError
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.llm.base import LLMResult, Usage
from app.schemas import EntailmentVerdict

log = logging.getLogger(__name__)

JUDGE_SYSTEM = (
    "You check whether a claim about a job candidate is supported by evidence. "
    "Answer 'supported' only if the evidence states it (numbers must match exactly), "
    "'partial' if it is mostly supported but overstated, otherwise 'unsupported'. "
    "Give a one-sentence reason."
)


def _retryable() -> tuple[type[BaseException], ...]:
    import openai

    return (
        openai.RateLimitError,
        openai.APITimeoutError,
        openai.APIConnectionError,
        openai.InternalServerError,
    )


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, chat_model: str, embed_model: str, client: Any = None):
        if client is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=api_key)
        self.client = client
        self.chat_model = chat_model
        self.embed_model = embed_model
        self.last_usage = Usage()
        self._supports_temperature = True

    async def _call(self, fn, **kwargs):
        if not self._supports_temperature:
            kwargs.pop("temperature", None)
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.5, max=8),
            retry=retry_if_exception_type(_retryable()),
            reraise=True,
        ):
            with attempt:
                try:
                    return await fn(**kwargs)
                except Exception as exc:  # temperature not supported by some models
                    if "temperature" in str(exc) and "temperature" in kwargs:
                        log.warning("model rejected temperature; omitting it from now on")
                        self._supports_temperature = False
                        kwargs.pop("temperature", None)
                        return await fn(**kwargs)
                    raise

    def _record(self, usage: Any) -> Usage:
        u = Usage(
            tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
            tokens_out=getattr(usage, "completion_tokens", 0) or 0,
        )
        self.last_usage = u
        return u

    async def complete(
        self,
        *,
        task: str,
        system: str,
        user: str,
        response_model: type[BaseModel] | None = None,
        temperature: float = 0.2,
        context: dict | None = None,
    ) -> LLMResult:
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        if response_model is None:
            resp = await self._call(
                self.client.chat.completions.create,
                model=self.chat_model,
                messages=messages,
                temperature=temperature,
            )
            return LLMResult(
                text=resp.choices[0].message.content or "", usage=self._record(resp.usage)
            )

        total = Usage()
        last_err: Exception | None = None
        for _ in range(3):  # 1 attempt + 2 repair retries
            resp = await self._call(
                self.client.chat.completions.parse,
                model=self.chat_model,
                messages=messages,
                response_format=response_model,
                temperature=temperature,
            )
            total.add(self._record(resp.usage))
            msg = resp.choices[0].message
            parsed = getattr(msg, "parsed", None)
            if parsed is not None:
                self.last_usage = total
                return LLMResult(parsed=parsed, usage=total)
            try:
                parsed = response_model.model_validate_json(msg.content or "")
                self.last_usage = total
                return LLMResult(parsed=parsed, usage=total)
            except ValidationError as err:
                last_err = err
                messages.append({"role": "assistant", "content": msg.content or ""})
                messages.append(
                    {
                        "role": "user",
                        "content": f"Your output failed validation: {err}. Return valid JSON only.",
                    }
                )
        raise ValueError(f"structured output failed for task {task}: {last_err}")

    async def stream(
        self,
        *,
        task: str,
        system: str,
        user: str,
        temperature: float = 0.3,
        context: dict | None = None,
    ) -> AsyncIterator[str]:
        kwargs: dict[str, Any] = dict(
            model=self.chat_model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            stream=True,
            stream_options={"include_usage": True},
            temperature=temperature,
        )
        stream = await self._call(self.client.chat.completions.create, **kwargs)
        async for chunk in stream:
            if getattr(chunk, "usage", None):
                self._record(chunk.usage)
            if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    async def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 96):
            batch = texts[i : i + 96]
            resp = await self._call(
                self.client.embeddings.create, model=self.embed_model, input=batch
            )
            out.extend(d.embedding for d in resp.data)
        return out

    async def judge_entailment(self, *, claim: str, evidence: str) -> EntailmentVerdict:
        res = await self.complete(
            task="judge",
            system=JUDGE_SYSTEM,
            user=f"<evidence>\n{evidence}\n</evidence>\n<claim>\n{claim}\n</claim>",
            response_model=EntailmentVerdict,
            temperature=0.0,
        )
        assert res.parsed is not None
        return res.parsed  # type: ignore[return-value]
