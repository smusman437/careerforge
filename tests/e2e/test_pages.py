"""E2E-14 to E2E-20: trace, a11y/responsive, failures, evals, other modes, screenshots, SSE reconnect."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from playwright.sync_api import Page, expect

from app.kb.taxonomy import load_taxonomy
from tests.e2e.helpers import draft_text, run_to_end, start_run, tid, wait_done, word_count

ROOT = Path(__file__).resolve().parents[2]
PAGES = ["/", "/kb", "/new", "/applications", "/settings", "/evals"]


def test_e2e14_trace(page: Page, seeded):
    run_to_end(page, "zarkon_ai_engineer")
    executed = [
        page.locator('[data-testid="timeline-step"]').nth(i).get_attribute("data-node")
        for i in range(10)
        if page.locator('[data-testid="timeline-step"]').nth(i).get_attribute("data-state")
        == "done"
    ]
    tid(page, "link-trace").click()
    page.wait_for_url(re.compile(r"/trace$"))
    expect(tid(page, "trace-provider")).to_have_text("mock")
    expect(tid(page, "trace-tokens")).to_be_visible()
    expect(tid(page, "trace-cost")).to_be_visible()
    rows = tid(page, "trace-node-row")
    expect(rows.first).to_be_visible()
    for node in executed:
        row = page.locator(f'[data-testid="trace-node-row"][data-node="{node}"]')
        expect(row).to_have_count(1)
        assert int(row.get_attribute("data-duration-ms")) >= 0


def test_e2e15_responsive_and_a11y(page: Page, seeded):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/")
    expect(tid(page, "nav-menu-button")).to_be_visible()
    expect(tid(page, "nav-kb")).to_be_hidden()
    tid(page, "nav-menu-button").click()
    expect(tid(page, "nav-kb")).to_be_visible()

    for path in PAGES:
        page.goto(path)
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), path
        unnamed = page.evaluate(
            """() => [...document.querySelectorAll('input, select, textarea, button')]
                 .filter(e => e.type !== 'hidden' && !e.closest('[hidden]'))
                 .filter(e => {
                   const labelled = (e.labels && e.labels.length) || e.getAttribute('aria-label')
                     || e.getAttribute('aria-labelledby') || (e.tagName === 'BUTTON' && e.textContent.trim());
                   return !labelled;
                 })
                 .map(e => e.outerHTML.slice(0, 80))"""
        )
        assert not unnamed, (path, unnamed)

    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto("/new")
    for _ in range(40):
        page.keyboard.press("Tab")
        if (
            page.evaluate("document.activeElement && document.activeElement.dataset.testid")
            == "btn-run"
        ):
            break
    else:
        pytest.fail("Tab never reached btn-run")

    run_to_end(page, "zarkon_ai_engineer")
    expect(tid(page, "timeline")).to_have_attribute("aria-live", "polite")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_e2e16_validation_and_failures(page: Page, seeded, api):
    page.goto("/new")
    tid(page, "btn-run").click()
    expect(tid(page, "form-error")).to_be_visible()
    assert page.url.endswith("/new")
    assert api.get("/api/runs").json() == []

    start_run(page, "zarkon_ai_engineer", scenario="fail_node:draft")
    wait_done(page, "failed")
    expect(page.locator("#error-banner")).to_be_visible()
    expect(page.locator("#error-banner")).to_contain_text("failed")

    run_to_end(page, "zarkon_ai_engineer")
    expect(tid(page, "verification-status")).to_have_text("verified")


def test_e2e17_evals_page(page: Page):
    cases = yaml.safe_load((ROOT / "evals" / "golden.yaml").read_text(encoding="utf-8"))["cases"]
    page.goto("/evals")
    tid(page, "btn-run-evals").click()
    expect(tid(page, "eval-pass-rate")).to_have_text("100%", timeout=120_000)
    rows = tid(page, "eval-case-row")
    expect(rows).to_have_count(len(cases))
    for c in cases:
        expect(
            page.locator(f'[data-testid="eval-case-row"][data-case="{c["id"]}"]')
        ).to_have_attribute("data-pass", "true")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def test_e2e18_other_modes(page: Page, seeded, api):
    run_to_end(page, "upwork_rag_chatbot", mode="proposal")
    text = draft_text(page)
    assert 150 <= word_count(text) <= 220, word_count(text)
    assert any(s.rstrip().endswith("?") for s in _sentences(text)[-3:])

    run_to_end(page, "upwork_rag_chatbot", mode="recruiter_message")
    assert word_count(draft_text(page)) <= 90

    run_to_end(page, "zarkon_ai_engineer", mode="tailored_cv")
    cv = draft_text(page)
    m = re.search(r"^Skills[^\n]*\n(.+)$", cv, re.S | re.M)
    assert m, cv
    skills = [s.strip() for s in m.group(1).splitlines() if s.strip()]
    assert skills
    tax = load_taxonomy()
    for skill in skills:
        term = tax.normalize(skill)
        assert term, skill
        hits = api.get("/api/kb/search", params={"q": skill, "k": 8}).json()
        assert any(term in tax.extract_terms(h["text"]) for h in hits), skill

    run_to_end(page, "zarkon_ai_engineer", mode="interview_prep")
    numbered = re.findall(r"^\s*(?:Q)?(\d+)[.)]", draft_text(page), re.M)
    assert len(set(numbered)) >= 8, numbered


@pytest.mark.screenshots
def test_e2e19_screenshots(page: Page, seeded, api):
    out = ROOT / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    page.set_viewport_size({"width": 1280, "height": 800})
    run_id = run_to_end(page, "zarkon_ai_engineer")
    tid(page, "toggle-citations").check()
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(out / "run.png"), full_page=False)
    tid(page, "btn-save-tracker").click()
    expect(tid(page, "toast").last).to_contain_text("tracker")
    page.goto(f"/runs/{run_id}/trace")
    expect(tid(page, "trace-node-row").first).to_be_visible()
    page.screenshot(path=str(out / "trace.png"))
    page.goto("/")
    expect(tid(page, "recent-runs-list").locator("li").first).to_be_visible()
    page.screenshot(path=str(out / "dashboard.png"))
    page.goto("/kb")
    expect(tid(page, "doc-row").first).to_be_visible()
    page.screenshot(path=str(out / "kb.png"))
    page.goto("/applications")
    expect(tid(page, "app-card").first).to_be_visible()
    page.screenshot(path=str(out / "tracker.png"))
    for name in ["run", "trace", "dashboard", "kb", "tracker"]:
        assert (out / f"{name}.png").stat().st_size > 10_000


def test_e2e20_sse_reconnect(page: Page, seeded):
    start_run(page, "zarkon_ai_engineer", scenario="slow")
    expect(page.locator('[data-testid="timeline-step"][data-state="done"]').first).to_be_visible()
    page.reload()
    expect(page.locator('[data-testid="timeline-step"][data-node="sanitize"]')).to_have_attribute(
        "data-state", "done"
    )
    wait_done(page)
    expect(page.locator('[data-testid="timeline-step"][data-node="finalize"]')).to_have_attribute(
        "data-state", "done"
    )
    expect(tid(page, "verification-status")).to_have_text("verified")
