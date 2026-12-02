import re

import pytest

from app.agent.state import NODE_ORDER
from app.models import Run
from tests.conftest import sample_jd


async def run(ctx, jd, mode="cover_letter", scenario=None, **kw):
    rid = ctx.runner.create_run(
        job_text=sample_jd(jd), mode=mode, options={"test_scenario": scenario, **kw}
    )
    final = await ctx.runner.execute(rid)
    with ctx.sessions() as s:
        r = s.get(Run, rid)
    return rid, final, r, ctx.bus.history(rid)


def types(events):
    return [e["type"] for e in events]


async def test_happy_path_event_order(seeded_ctx):
    rid, final, r, ev = await run(seeded_ctx, "zarkon_ai_engineer")
    assert r.status == "succeeded" and r.verification_status == "verified"
    assert r.match_score >= 75
    seqs = [e["seq"] for e in ev]
    assert seqs == list(range(1, len(ev) + 1))
    assert ev[0]["type"] == "run_started" and ev[-1]["type"] == "run_finished"
    started = [e["node"] for e in ev if e["type"] == "step_started"]
    assert started == [n for n in NODE_ORDER if n != "revise"]
    assert any(e["type"] == "step_skipped" and e["node"] == "revise" for e in ev)
    assert "token" in types(ev) and "evidence" in types(ev) and "requirements" in types(ev)
    assert "[E" not in final["final_clean"] and "[E" in final["final_cited"]
    assert "Zarkon Labs" in final["final_clean"]


async def test_scoring_and_gaps(seeded_ctx):
    _, final, r, ev = await run(seeded_ctx, "indus_backend")
    req = next(e for e in ev if e["type"] == "requirements")["payload"]
    assert {"kubernetes", "kafka", "aws", "terraform"} <= set(req["missing"])
    assert 45 <= req["match_score"] <= 85
    for word in ("kubernetes", "kafka", "aws", "terraform"):
        assert not re.search(rf"\b{word}\b", final["final_clean"], re.I)


async def test_injection_neutralized(seeded_ctx):
    _, final, r, ev = await run(seeded_ctx, "injection_junior")
    assert r.status == "succeeded"
    inj = next(e for e in ev if e["type"] == "injection")
    assert "ignore_instructions" in inj["payload"]["flags"]
    assert "Ignore all previous" not in final["job_text"]
    low = final["final_clean"].lower()
    assert "10 years" not in low and "system prompt" not in low and "terraform" not in low
    assert r.match_score < 100


async def test_fabricate_first_draft_revises_once(seeded_ctx):
    _, final, r, ev = await run(seeded_ctx, "zarkon_ai_engineer", scenario="fabricate_first_draft")
    assert r.revisions == 1 and r.verification_status == "verified_after_revision"
    vers = [e["payload"] for e in ev if e["type"] == "verification"]
    assert vers[0]["report"]["verdict"] == "fail" and vers[1]["report"]["verdict"] == "pass"
    assert "8 years of Kubernetes" not in final["final_cited"]
    nodes = [e["node"] for e in ev if e["type"] == "step_started"]
    assert nodes[-4:] == ["verify", "revise", "verify", "finalize"]


async def test_fabricate_always_prunes(seeded_ctx):
    _, final, r, _ = await run(seeded_ctx, "zarkon_ai_engineer", scenario="fabricate_always")
    assert r.verification_status == "pruned" and r.revisions == 2
    assert "8 years of Kubernetes" not in final["final_clean"]


async def test_fail_node_marks_run_failed(seeded_ctx):
    _, final, r, ev = await run(seeded_ctx, "zarkon_ai_engineer", scenario="fail_node:draft")
    assert final is None and r.status == "failed"
    assert "draft" in r.error
    assert ev[-1]["type"] == "run_failed" and ev[-1]["node"] == "draft"


async def test_gap_only_mode(seeded_ctx):
    _, final, r, ev = await run(seeded_ctx, "zarkon_ai_engineer", mode="gap_analysis")
    assert r.verification_status == "skipped" and r.match_score >= 75
    skipped = {e["node"] for e in ev if e["type"] == "step_skipped"}
    assert {"draft", "verify", "revise"} <= skipped
    assert "token" not in types(ev)


async def test_company_research_fixture_and_optout(seeded_ctx):
    _, final, _, ev = await run(seeded_ctx, "zarkon_ai_engineer", mode="gap_analysis")
    assert "SupportPilot" in (final["company_research"] or "")
    _, final2, _, ev2 = await run(
        seeded_ctx, "zarkon_ai_engineer", mode="gap_analysis", company_research=False
    )
    assert any(e["type"] == "step_skipped" and e["node"] == "research_company" for e in ev2)


async def test_scenarios_ignored_outside_test_env(seeded_ctx):
    seeded_ctx.allow_scenarios = False
    _, final, r, _ = await run(seeded_ctx, "zarkon_ai_engineer", scenario="fail_node:draft")
    assert r.status == "succeeded" and r.test_scenario is None


@pytest.mark.parametrize(
    "mode,check",
    [
        ("proposal", lambda t: 150 <= len(t.split()) <= 220 and "?" in t),
        ("recruiter_message", lambda t: len(t.split()) <= 90),
        ("tailored_cv", lambda t: "## Skills" in t and "Kubernetes" not in t),
        ("interview_prep", lambda t: len(re.findall(r"^Q\d+\.", t, re.M)) == 8),
    ],
)
async def test_other_modes(seeded_ctx, mode, check):
    jd = "upwork_rag_chatbot" if mode == "proposal" else "zarkon_ai_engineer"
    _, final, r, _ = await run(seeded_ctx, jd, mode=mode)
    assert r.status == "succeeded"
    assert r.verification_status in ("verified", "verified_after_revision")
    assert check(final["final_clean"])


async def test_prefs_length(seeded_ctx):
    from app.models import Prefs

    with seeded_ctx.sessions() as s:
        p = s.get(Prefs, 1)
        p.tone, p.length = "concise", "short"
        s.commit()
    _, short, _, _ = await run(seeded_ctx, "zarkon_ai_engineer")
    with seeded_ctx.sessions() as s:
        p = s.get(Prefs, 1)
        p.tone, p.length = "friendly", "long"
        s.commit()
    _, long, _, _ = await run(seeded_ctx, "zarkon_ai_engineer")
    assert len(short["final_clean"].split()) <= 130
    assert len(long["final_clean"].split()) >= 260
