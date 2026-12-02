"""OpenAI provider tested with a stubbed client (no network, no key)."""

from types import SimpleNamespace

import pytest

from app.llm.openai_provider import OpenAIProvider
from app.schemas import EntailmentVerdict, Plan


def usage(i=10, o=5):
    return SimpleNamespace(prompt_tokens=i, completion_tokens=o)


class FakeCompletions:
    def __init__(self, parse_results, reject_temperature=False):
        self.parse_results = list(parse_results)
        self.reject_temperature = reject_temperature
        self.calls = []

    async def parse(self, **kw):
        self.calls.append(kw)
        if self.reject_temperature and "temperature" in kw:
            raise ValueError("Unsupported parameter: 'temperature'")
        parsed, content = self.parse_results.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed, content=content))],
            usage=usage(),
        )

    async def create(self, **kw):
        self.calls.append(kw)
        if kw.get("stream"):

            async def gen():
                for t in ["Hello ", "world"]:
                    yield SimpleNamespace(
                        choices=[SimpleNamespace(delta=SimpleNamespace(content=t))], usage=None
                    )
                yield SimpleNamespace(choices=[], usage=usage(3, 2))

            return gen()
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="plain"))], usage=usage()
        )


class FakeEmbeddings:
    async def create(self, model, input):
        return SimpleNamespace(data=[SimpleNamespace(embedding=[0.1, 0.2]) for _ in input])


def make(parse_results=(), reject_temperature=False):
    comp = FakeCompletions(parse_results, reject_temperature)
    client = SimpleNamespace(chat=SimpleNamespace(completions=comp), embeddings=FakeEmbeddings())
    return OpenAIProvider("sk-x", "gpt-test", "emb-test", client=client), comp


async def test_structured_output():
    p, _ = make([(Plan(queries=["a"]), None)])
    res = await p.complete(task="plan", system="s", user="u", response_model=Plan)
    assert res.parsed.queries == ["a"] and res.usage.tokens_in == 10


async def test_repair_retry_then_fail():
    p, comp = make([(None, "not json"), (None, '{"queries": ["x"]}')])
    res = await p.complete(task="plan", system="s", user="u", response_model=Plan)
    assert res.parsed.queries == ["x"] and len(comp.calls) == 2
    p2, _ = make([(None, "bad"), (None, "bad"), (None, "bad")])
    with pytest.raises(ValueError, match="structured output failed"):
        await p2.complete(task="plan", system="s", user="u", response_model=Plan)


async def test_temperature_rejected_is_dropped():
    p, comp = make(
        [(Plan(queries=["a"]), None), (Plan(queries=["b"]), None)], reject_temperature=True
    )
    await p.complete(task="plan", system="s", user="u", response_model=Plan)
    assert "temperature" not in comp.calls[-1]
    await p.complete(task="plan", system="s", user="u", response_model=Plan)
    assert "temperature" not in comp.calls[-1]


async def test_text_stream_embed_judge():
    p, _ = make([(EntailmentVerdict(status="supported", reason="ok"), None)])
    assert (await p.complete(task="x", system="s", user="u")).text == "plain"
    assert "".join([t async for t in p.stream(task="draft", system="s", user="u")]) == "Hello world"
    assert p.last_usage.tokens_out == 2
    assert await p.embed(["a", "b"]) == [[0.1, 0.2], [0.1, 0.2]]
    assert (await p.judge_entailment(claim="c", evidence="e")).status == "supported"
