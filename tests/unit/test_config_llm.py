import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.llm.factory import make_provider
from app.llm.mock_provider import EMBED_DIM, MockProvider, hash_embed, judge


def test_default_provider_is_mock():
    assert Settings(_env_file=None).llm_provider == "mock"


def test_openai_without_key_fails_fast():
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        Settings(_env_file=None, llm_provider="openai", openai_api_key="")


def test_factory_builds_mock_and_openai():
    assert make_provider(Settings(_env_file=None)).name == "mock"
    s = Settings(_env_file=None, llm_provider="openai", openai_api_key="sk-test-123456789")
    assert make_provider(s).name == "openai"


def test_public_dict_has_no_secrets():
    s = Settings(_env_file=None, llm_provider="openai", openai_api_key="sk-secret-123456789")
    assert "sk-secret" not in str(s.public_dict())


def test_embedding_shape_and_norm():
    v = hash_embed("FastAPI backend with pytest")
    assert len(v) == EMBED_DIM
    assert abs(sum(x * x for x in v) - 1.0) < 1e-6


def test_embedding_deterministic_across_processes():
    code = "from app.llm.mock_provider import hash_embed;print(sum(hash_embed('RAG pipelines with ChromaDB')[:50]))"
    outs = {
        subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        ).stdout.strip()
        for _ in range(2)
    }
    assert len(outs) == 1
    assert float(outs.pop()) == pytest.approx(sum(hash_embed("RAG pipelines with ChromaDB")[:50]))


def test_judge_rules():
    ev = (
        "Cut the daily sales report time from 45 seconds to 6 seconds by adding PostgreSQL indexes."
    )
    assert (
        judge("I cut the daily sales report time from 45 seconds to 6 seconds.", ev).status
        == "supported"
    )
    assert judge("I cut the report time from 45 seconds to 3 seconds.", ev).status == "unsupported"
    assert (
        judge("I have 8 years of Kubernetes experience in production.", ev).status == "unsupported"
    )


async def test_mock_stream_and_usage():
    p = MockProvider(stream_delay_ms=0)
    ctx = {
        "mode": "recruiter_message",
        "prefs": {"name": "Z"},
        "company": "Acme",
        "role": "Dev",
        "evidence": [],
        "coverage": [],
    }
    toks = [t async for t in p.stream(task="draft", system="s", user="u", context=ctx)]
    assert "Acme" in "".join(toks)
    assert p.last_usage.tokens_out > 0
