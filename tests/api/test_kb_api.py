from app.models import Chunk


async def test_seed_idempotent(client):
    r1 = (await client.post("/api/kb/seed-samples")).json()
    assert r1["documents"] == 6 and r1["added"] == 6 and r1["chunks"] > 6
    r2 = (await client.post("/api/kb/seed-samples")).json()
    assert r2["documents"] == 6 and r2["added"] == 0
    prefs = (await client.get("/api/prefs")).json()
    assert prefs["name"] == "Zain Afridi" and prefs["years_experience"] == 3


async def test_upload_md_and_delete_cascade(client, ctx):
    files = {
        "file": (
            "notes.md",
            b"# Notes\n\nI built a FastAPI service for invoices with pytest tests.",
            "text/markdown",
        )
    }
    r = await client.post("/api/kb/documents", files=files, data={"doc_type": "note"})
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    assert r.json()["chunk_count"] >= 1
    with ctx.sessions() as s:
        assert s.query(Chunk).filter_by(document_id=doc_id).count() >= 1
    assert (await client.delete(f"/api/kb/documents/{doc_id}")).status_code == 200
    with ctx.sessions() as s:
        assert s.query(Chunk).filter_by(document_id=doc_id).count() == 0
    assert ctx.kb.chunk_count() == 0
    assert (await client.get("/api/kb/search", params={"q": "invoices"})).json() == []
    assert (await client.delete(f"/api/kb/documents/{doc_id}")).status_code == 404


async def test_upload_errors(client, ctx):
    r = await client.post(
        "/api/kb/documents",
        files={"file": ("x.exe", b"MZ\x00", "application/octet-stream")},
        data={"doc_type": "note"},
    )
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_type"
    ctx.settings.max_upload_mb = 1
    big = b"a" * (1024 * 1024 + 10)
    r = await client.post(
        "/api/kb/documents",
        files={"file": ("big.txt", big, "text/plain")},
        data={"doc_type": "note"},
    )
    assert r.status_code == 413
    r = await client.post(
        "/api/kb/documents",
        files={"file": ("empty.txt", b"   ", "text/plain")},
        data={"doc_type": "note"},
    )
    assert r.status_code == 422 and "No text" in r.json()["error"]["message"]
    r = await client.post(
        "/api/kb/documents",
        files={"file": ("a.md", b"hello there", "text/markdown")},
        data={"doc_type": "???"},
    )
    assert r.status_code == 422
    ok = await client.post(
        "/api/kb/documents",
        files={"file": ("cv.md", b"# CV\n\nI led a FastAPI billing service.", "text/markdown")},
        data={"doc_type": "publication"},
    )
    assert ok.status_code == 201 and ok.json()["doc_type"] == "publication"
    detail = await client.get(f"/api/kb/documents/{ok.json()['id']}")
    assert detail.status_code == 200
    assert "FastAPI billing" in detail.json()["text"]
    assert detail.json()["chunks"]


async def test_paste_text_fact_and_search(client):
    r = await client.post(
        "/api/kb/text",
        json={
            "title": "Side project",
            "doc_type": "project",
            "text": "Built a Flask app for a bakery.",
        },
    )
    assert r.status_code == 201
    r = await client.post(
        "/api/kb/facts",
        json={"skill": "kafka", "text": "I built a Kafka consumer for order events."},
    )
    assert r.status_code == 201 and r.json()["title"] == "Confirmed fact: kafka"
    hits = (await client.get("/api/kb/search", params={"q": "kafka"})).json()
    assert hits[0]["doc_type"] == "fact"
    assert {"bm25_rank", "vector_rank", "score"} <= set(hits[0])
    docs = (await client.get("/api/kb/documents")).json()
    assert len(docs) == 2


async def test_samples_endpoints(client):
    lst = (await client.get("/api/samples/jds")).json()
    names = {x["name"] for x in lst}
    assert {
        "zarkon_ai_engineer",
        "indus_backend",
        "upwork_rag_chatbot",
        "injection_junior",
    } <= names
    one = (await client.get("/api/samples/jds/zarkon_ai_engineer")).json()
    assert "Zarkon Labs" in one["text"]
    assert (await client.get("/api/samples/jds/..%2Fsecret")).status_code == 404
