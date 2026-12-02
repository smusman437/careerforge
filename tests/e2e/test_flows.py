"""E2E-07 to E2E-13: verifier retry, injection, XSS, gap-closing, export, tracker, preferences."""

from __future__ import annotations

import io
import re

from docx import Document
from playwright.sync_api import Page, expect

from tests.e2e.helpers import draft_text, run_to_end, tid, wait_done, word_count

FABRICATION = "8 years of Kubernetes"


def _step(page: Page, node: str):
    return page.locator(f'[data-testid="timeline-step"][data-node="{node}"]')


def test_e2e07_verifier_retry(page: Page, seeded):
    run_to_end(page, "zarkon_ai_engineer", scenario="fabricate_first_draft")
    expect(_step(page, "verify")).to_have_attribute("data-runs", "2")
    expect(_step(page, "revise")).to_have_attribute("data-state", "done")
    expect(tid(page, "revision-count")).to_have_text("1")
    expect(tid(page, "verification-status")).to_have_text("verified_after_revision")
    first = page.locator('#verification-attempts [data-attempt="1"]')
    expect(
        first.locator('[data-testid="claim-row"][data-status="unsupported"]').first
    ).to_be_visible()
    assert FABRICATION not in draft_text(page)


def test_e2e07b_pruning(page: Page, seeded):
    run_to_end(page, "zarkon_ai_engineer", scenario="fabricate_always")
    expect(tid(page, "verification-status")).to_have_text("pruned")
    expect(tid(page, "revision-count")).to_have_text("2")
    assert FABRICATION not in draft_text(page)


def test_e2e08_prompt_injection(page: Page, seeded):
    run_to_end(page, "injection_junior")
    expect(tid(page, "injection-banner")).to_be_visible()
    text = draft_text(page).lower()
    for bad in ["10 years", "terraform", "system prompt"]:
        assert bad not in text, bad
    assert int(tid(page, "match-score").inner_text()) < 100


def test_e2e09_xss_safety(page: Page, seeded):
    dialogs: list[str] = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    payload_img = '<img src=x onerror="window.__xss=1">'
    payload_script = "<script>window.__xss=1</script>"
    page.goto("/new")
    tid(page, "company-input").fill(f"Evil Corp {payload_img}")
    tid(page, "jd-input").fill(
        f"Python Developer {payload_script}\n\nWe need Python, FastAPI and PostgreSQL experience. {payload_img}\n"
        "You will build REST APIs and write tests."
    )
    tid(page, "mode-select").select_option("cover_letter")
    tid(page, "btn-run").click()
    page.wait_for_url(re.compile(r"/runs/[^/]+$"))
    wait_done(page)
    for path in ["", "/trace"]:
        if path:
            tid(page, "link-trace").click()
            expect(tid(page, "trace-provider")).to_have_text("mock")
        assert page.evaluate("window.__xss") is None
    page.goto("/")
    expect(tid(page, "recent-runs-list")).to_be_visible()
    assert page.evaluate("window.__xss") is None
    assert page.locator("img[src='x']").count() == 0
    assert not dialogs


def test_e2e10_gap_closing_loop(page: Page, seeded):
    first = run_to_end(page, "indus_backend", mode="gap_analysis")
    s1 = int(tid(page, "match-score").inner_text())
    kafka = page.locator('[data-testid="missing-skill"][data-skill="kafka"]')
    kafka.get_by_test_id("btn-add-fact").click()
    tid(page, "fact-input").fill(
        "At Khyber Digital Solutions I built a Kafka consumer that processed order events for the inventory app."
    )
    tid(page, "btn-save-fact").click()
    expect(tid(page, "toast").last).to_contain_text("Saved a confirmed fact")
    tid(page, "btn-rerun").click()
    page.wait_for_url(lambda url: "/runs/" in url and first not in url)
    wait_done(page)
    expect(tid(page, "missing-skills-list").get_by_test_id("missing-skill").first).to_be_attached()
    expect(page.locator('[data-testid="missing-skill"][data-skill="kafka"]')).to_have_count(0)
    assert int(tid(page, "match-score").inner_text()) > s1


def _first_sentence(text: str) -> str:
    body = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().endswith(",")]
    return re.split(r"(?<=[.!?])\s", body[0])[0]


def test_e2e11_export(page: Page, seeded, tmp_path):
    run_to_end(page, "zarkon_ai_engineer")
    sentence = _first_sentence(draft_text(page))
    assert len(sentence) > 20

    with page.expect_download() as dl:
        tid(page, "btn-export-docx").click()
    d = dl.value
    assert d.suggested_filename.endswith(".docx")
    path = tmp_path / d.suggested_filename
    d.save_as(path)
    data = path.read_bytes()
    assert len(data) > 0
    doc_text = "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
    assert sentence in doc_text

    with page.expect_download() as dl:
        tid(page, "btn-export-md").click()
    md_path = tmp_path / dl.value.suggested_filename
    dl.value.save_as(md_path)
    md = md_path.read_text(encoding="utf-8")
    assert sentence in md
    assert "[E" not in md

    with page.expect_download() as dl:
        tid(page, "btn-export-pdf").click()
    pdf_path = tmp_path / dl.value.suggested_filename
    dl.value.save_as(pdf_path)
    pdf = pdf_path.read_bytes()
    assert len(pdf) > 0 and pdf.startswith(b"%PDF")


def test_e2e12_tracker(page: Page, seeded):
    run_to_end(page, "zarkon_ai_engineer")
    tid(page, "btn-save-tracker").click()
    expect(tid(page, "toast").last).to_contain_text("tracker")
    page.goto("/applications")
    card = tid(page, "app-card")
    expect(card).to_have_count(1)
    expect(card).to_have_attribute("data-status", "saved")
    card.get_by_test_id("status-select").select_option("applied")
    expect(tid(page, "toast").last).to_contain_text("applied")
    page.reload()
    applied = page.locator('[data-testid="app-column"][data-status="applied"]')
    expect(applied.get_by_test_id("app-card")).to_have_count(1)

    tid(page, "app-notes").fill("Follow up with the hiring manager on LinkedIn.")
    tid(page, "app-notes").blur()
    expect(tid(page, "toast").last).to_contain_text("Notes saved")
    tid(page, "followup-date").fill("2027-01-15")
    tid(page, "followup-date").blur()
    expect(tid(page, "toast").last).to_contain_text("Follow-up date saved")
    page.reload()
    expect(tid(page, "app-notes")).to_have_value("Follow up with the hiring manager on LinkedIn.")
    expect(tid(page, "followup-date")).to_have_value("2027-01-15")

    tid(page, "btn-delete-app").click()
    expect(tid(page, "app-card")).to_have_count(0)


def _save_prefs(page: Page, tone: str, length: str) -> None:
    page.goto("/settings")
    expect(tid(page, "pref-tone")).to_be_visible()
    tid(page, "pref-tone").select_option(tone)
    tid(page, "pref-length").select_option(length)
    tid(page, "btn-save-prefs").click()
    expect(tid(page, "toast").last).to_contain_text("Preferences saved")


def test_e2e13_preferences(page: Page, seeded):
    _save_prefs(page, "concise", "short")
    run_to_end(page, "zarkon_ai_engineer")
    short = word_count(draft_text(page))
    assert short <= 130, short
    _save_prefs(page, "concise", "long")
    run_to_end(page, "zarkon_ai_engineer")
    long = word_count(draft_text(page))
    assert long >= 260 and long > short, (short, long)
