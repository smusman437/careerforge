import io
import json
import re

import docx

from tests.conftest import sample_jd


def parse_sse(text: str) -> list[dict]:
    events = []
    for block in text.strip().split("\n\n"):
        ev = {}
        for line in block.splitlines():
            if line.startswith(":"):
                continue
            key, _, val = line.partition(": ")
            ev[key] = val
        if "event" in ev:
            ev["data"] = json.loads(ev["data"])
            events.append(ev)
    return events


async def start(client, jd="zarkon_ai_engineer", mode="cover_letter", scenario=None, **extra):
    await client.post("/api/kb/seed-samples")
    r = await client.post(
        "/api/runs",
        json={
            "job_text": sample_jd(jd),
            "mode": mode,
            "options": {"test_scenario": scenario},
            **extra,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["run_id"]


async def finish(client, ctx, run_id):
    await ctx.runner.wait_all()
    return (await client.get(f"/api/runs/{run_id}")).json()


async def test_run_lifecycle_and_detail(client, ctx):
    rid = await start(client)
    run = await finish(client, ctx, rid)
    assert run["status"] == "succeeded" and run["verification_status"] == "verified"
    assert run["artifact"]["html_cited"].count('class="cite"') >= 3
    assert "[E" not in run["artifact"]["html_clean"]
    assert len(run["evidence"]) >= 3 and run["coverage"] and run["verifications"]
    assert run["company"] == "Zarkon Labs"
    runs = (await client.get("/api/runs")).json()
    assert runs[0]["id"] == rid


async def test_sse_full_stream_and_replay(client, ctx):
    rid = await start(client)
    await ctx.runner.wait_all()
    r = await client.get(f"/api/runs/{rid}/events")
    assert r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    ids = [int(e["id"]) for e in events]
    assert ids == list(range(1, len(ids) + 1))
    assert events[0]["event"] == "run_started" and events[-1]["event"] == "run_finished"
    replay = parse_sse(
        (await client.get(f"/api/runs/{rid}/events", headers={"Last-Event-ID": "5"})).text
    )
    assert int(replay[0]["id"]) == 6 and replay[-1]["event"] == "run_finished"
    replay_q = parse_sse(
        (await client.get(f"/api/runs/{rid}/events", params={"lastEventId": len(ids) - 1})).text
    )
    assert len(replay_q) == 1


async def test_validation_errors(client):
    r = await client.post("/api/runs", json={"job_text": "   ", "mode": "cover_letter"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "empty_job_text"
    r = await client.post("/api/runs", json={"job_text": "x" * 20001, "mode": "cover_letter"})
    assert r.status_code == 422
    r = await client.post("/api/runs", json={"job_text": "hello", "mode": "poem"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert (await client.get("/api/runs/nope")).status_code == 404


async def test_rate_limit(client, ctx):
    ctx.rate_limiter.per_hour = 2
    body = {"job_text": "Requirements\n- Python", "mode": "gap_analysis"}
    assert (await client.post("/api/runs", json=body)).status_code == 201
    assert (await client.post("/api/runs", json=body)).status_code == 201
    r = await client.post("/api/runs", json=body)
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


async def test_failed_run(client, ctx):
    rid = await start(client, scenario="fail_node:draft")
    run = await finish(client, ctx, rid)
    assert run["status"] == "failed" and "draft" in run["error"]
    events = parse_sse((await client.get(f"/api/runs/{rid}/events")).text)
    assert events[-1]["event"] == "run_failed"


async def test_exports(client, ctx):
    rid = await start(client)
    run = await finish(client, ctx, rid)
    first = run["artifact"]["content_clean"].split("\n")[0]
    r = await client.get(f"/api/runs/{rid}/export", params={"format": "docx"})
    assert (
        r.status_code == 200
        and 'filename="careerforge-zarkon-labs-cover-letter.docx"'
        in r.headers["content-disposition"]
    )
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(r.content)).paragraphs)
    assert first in text
    md = await client.get(f"/api/runs/{rid}/export", params={"format": "md"})
    assert "[E" not in md.text and first in md.text
    cited = await client.get(f"/api/runs/{rid}/export", params={"format": "md", "variant": "cited"})
    assert "[E" in cited.text
    pdf = await client.get(f"/api/runs/{rid}/export", params={"format": "pdf"})
    assert pdf.content.startswith(b"%PDF")
    assert (
        await client.get(f"/api/runs/{rid}/export", params={"format": "exe"})
    ).status_code == 422


async def test_trace(client, ctx):
    rid = await start(client)
    await ctx.runner.wait_all()
    t = (await client.get(f"/api/runs/{rid}/trace")).json()
    assert t["provider"] == "mock" and t["cost_usd"] == 0
    nodes = {n["node"]: n for n in t["nodes"]}
    assert nodes["draft"]["state"] == "done" and nodes["revise"]["state"] == "skipped"
    assert t["tokens_in"] > 0 and t["tokens_out"] > 0
    assert all(e["type"] != "token" for e in t["events"])


async def test_rerun_and_feedback(client, ctx):
    rid = await start(client, mode="gap_analysis")
    await ctx.runner.wait_all()
    r = await client.post(f"/api/runs/{rid}/rerun")
    assert r.status_code == 201 and r.json()["run_id"] != rid
    run2 = await finish(client, ctx, r.json()["run_id"])
    assert run2["mode"] == "gap_analysis" and run2["status"] == "succeeded"
    fb = await client.post(
        f"/api/runs/{rid}/feedback", json={"rating": "down", "comment": "More concise please"}
    )
    assert fb.status_code == 201
    assert (
        await client.post(f"/api/runs/{rid}/feedback", json={"rating": "meh"})
    ).status_code == 422


async def test_applications_crud(client, ctx):
    rid = await start(client, mode="gap_analysis")
    await ctx.runner.wait_all()
    a = (
        await client.post(
            "/api/applications",
            json={"title": "AI Engineer", "company": "Zarkon Labs", "run_id": rid},
        )
    ).json()
    assert a["status"] == "saved"
    p = (
        await client.patch(
            f"/api/applications/{a['id']}",
            json={"status": "applied", "notes": "Sent", "follow_up_date": "2026-12-10"},
        )
    ).json()
    assert p["status"] == "applied" and p["notes"] == "Sent" and p["follow_up_date"] == "2026-12-10"
    assert (
        await client.patch(f"/api/applications/{a['id']}", json={"status": "bogus"})
    ).status_code == 422
    assert len((await client.get("/api/applications")).json()) == 1
    assert (await client.delete(f"/api/applications/{a['id']}")).status_code == 200
    assert (await client.get("/api/applications")).json() == []


async def test_prefs(client):
    r = await client.put(
        "/api/prefs",
        json={
            "name": "Ali",
            "tone": "formal",
            "length": "long",
            "years_experience": 5,
            "address_gaps": True,
            "links": {},
        },
    )
    assert r.json()["tone"] == "formal"
    assert (await client.get("/api/prefs")).json()["years_experience"] == 5
    assert (await client.put("/api/prefs", json={"tone": "rude"})).status_code == 422


async def test_reset_only_in_test_env(client, ctx, settings):
    await client.post("/api/kb/seed-samples")
    assert (await client.post("/api/test/reset")).status_code == 200
    assert (await client.get("/api/kb/documents")).json() == []

    from httpx import ASGITransport, AsyncClient

    from app.main import create_app

    dev = settings.model_copy(update={"app_env": "dev"})
    app = create_app(dev, ctx=ctx)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.post("/api/test/reset")).status_code in (404, 405)


async def test_xss_is_sanitized(client, ctx):
    await client.post("/api/kb/seed-samples")
    jd = 'Job Title: Dev <img src=x onerror="alert(1)">\nRequirements\n- Python\n<script>alert(1)</script>'
    r = await client.post(
        "/api/runs", json={"job_text": jd, "company": "<script>x</script>", "mode": "cover_letter"}
    )
    run = await finish(client, ctx, r.json()["run_id"])
    html = run["artifact"]["html_clean"] + run["artifact"]["html_cited"]
    assert "<script" not in html and "<img" not in html
    assert not re.search(r"<[a-z][^>]*\son\w+\s*=", html)
    assert "&lt;script&gt;" in html


async def test_evals_endpoint(client):
    r = await client.post("/api/evals/run")
    assert r.status_code == 200
    assert r.json()["summary"]["pass_rate"] == 1.0
    assert (await client.get("/api/evals/latest")).json()["summary"]["faithfulness"] == 1.0
