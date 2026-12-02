"""E2E-01 to E2E-06: smoke, KB, and the core cover-letter flows."""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect

from tests.e2e.helpers import NODES, draft_text, run_to_end, tid


def test_e2e01_smoke(page: Page):
    page.goto("/")
    expect(tid(page, "health-badge")).to_contain_text("ok")
    expect(tid(page, "provider-badge")).to_contain_text("mock")
    for nav, path in [
        ("nav-kb", "/kb"),
        ("nav-new", "/new"),
        ("nav-applications", "/applications"),
        ("nav-settings", "/settings"),
        ("nav-evals", "/evals"),
        ("nav-dashboard", "/"),
    ]:
        tid(page, nav).click()
        page.wait_for_url(re.compile(re.escape(path) + "$"))
        expect(page.get_by_role("heading", level=1)).to_be_visible()


def test_e2e02_seed_samples(page: Page, api):
    page.goto("/kb")
    rows = tid(page, "doc-list").get_by_test_id("doc-row")
    expect(tid(page, "doc-list")).to_be_visible()
    r1 = api.post("/api/kb/seed-samples")
    assert r1.status_code == 200 and r1.json()["documents"] == 6
    page.reload()
    expect(rows).to_have_count(6)
    for i in range(6):
        assert int(rows.nth(i).get_attribute("data-chunks")) > 0
    r2 = api.post("/api/kb/seed-samples")
    assert r2.status_code == 200 and r2.json()["added"] == 0
    page.reload()
    expect(rows).to_have_count(6)


def test_e2e03_upload_and_delete(page: Page):
    page.goto("/kb")
    rows = tid(page, "doc-row")
    expect(tid(page, "doc-list")).to_be_visible()
    tid(page, "kb-doc-type").select_option("note")
    tid(page, "file-input").set_input_files(
        files=[
            {
                "name": "e2e-note.md",
                "mimeType": "text/markdown",
                "buffer": b"# E2E note\n\nI wrote a FastAPI service with Postgres for a clinic booking system.",
            }
        ]
    )
    tid(page, "btn-upload").click()
    expect(rows).to_have_count(1)
    expect(rows.first).to_have_attribute("data-doc-title", re.compile("E2E note|e2e-note", re.I))
    rows.first.get_by_test_id("doc-link").click()
    page.wait_for_url(re.compile(r"/kb/\d+$"))
    expect(tid(page, "kb-doc-text")).to_contain_text("FastAPI")
    tid(page, "btn-back-kb").click()
    expect(rows).to_have_count(1)
    rows.first.get_by_test_id("btn-delete-doc").click()
    expect(rows).to_have_count(0)
    tid(page, "file-input").set_input_files(
        files=[
            {
                "name": "virus.exe",
                "mimeType": "application/octet-stream",
                "buffer": b"MZ\x90\x00binary",
            }
        ]
    )
    tid(page, "btn-upload").click()
    expect(tid(page, "toast").last).to_be_visible()
    expect(tid(page, "toast").last).to_have_attribute("data-kind", "error")
    expect(rows).to_have_count(0)


def test_e2e04_kb_search(page: Page, seeded):
    page.goto("/kb")
    tid(page, "kb-search-input").fill("FastAPI")
    tid(page, "btn-kb-search").click()
    results = tid(page, "kb-result")
    expect(results.first).to_be_visible()
    titles = [
        results.nth(i).get_attribute("data-doc-title") for i in range(min(3, results.count()))
    ]
    assert any("Second Brain" in t or "ShopSense" in t for t in titles), titles
    for i in range(results.count()):
        score = float(results.nth(i).get_attribute("data-score"))
        assert 0 < score <= 1


def test_e2e05_cover_letter_happy_path(page: Page, seeded):
    run_to_end(page, "zarkon_ai_engineer")
    steps = tid(page, "timeline-step")
    assert [steps.nth(i).get_attribute("data-node") for i in range(steps.count())] == NODES
    for node in NODES:
        expected = "skipped" if node == "revise" else "done"
        expect(
            page.locator(f'[data-testid="timeline-step"][data-node="{node}"]')
        ).to_have_attribute("data-state", expected)
    assert int(tid(page, "match-score").inner_text()) >= 75
    text = draft_text(page)
    assert "Zarkon Labs" in text
    assert "[E" not in text
    tid(page, "toggle-citations").check()
    expect(tid(page, "draft-output").locator(".cite").nth(2)).to_be_visible()
    assert tid(page, "evidence-item").count() >= 3
    expect(tid(page, "verification-status")).to_have_text("verified")


def test_e2e06_honest_gaps(page: Page, seeded):
    run_to_end(page, "indus_backend")
    missing = tid(page, "missing-skills-list")
    for skill in ["kubernetes", "kafka", "aws", "terraform"]:
        expect(
            missing.locator(f'[data-testid="missing-skill"][data-skill="{skill}"]')
        ).to_be_visible()
    score = int(tid(page, "match-score").inner_text())
    assert 45 <= score <= 85
    text = draft_text(page)
    for word in ["Kubernetes", "Kafka", "Terraform", "AWS"]:
        assert not re.search(rf"\b{word}\b", text, re.I), word
    expect(page.locator('[data-testid="req-row"][data-status="missing"]').first).to_be_visible()
    expect(page.locator('[data-testid="req-row"][data-status="strong"]').first).to_be_visible()
