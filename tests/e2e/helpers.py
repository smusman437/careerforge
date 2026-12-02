from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Page, expect

from app.textutil import word_count as _word_count

ROOT = Path(__file__).resolve().parents[2]

NODES = [
    "sanitize",
    "analyze_jd",
    "plan",
    "retrieve_evidence",
    "research_company",
    "gap_analysis",
    "draft",
    "verify",
    "revise",
    "finalize",
]


def tid(page: Page, name: str):
    return page.get_by_test_id(name)


def start_run(page: Page, jd: str, mode: str = "cover_letter", scenario: str | None = None) -> str:
    page.goto("/new" + (f"?scenario={scenario}" if scenario else ""))
    text = (ROOT / "data" / "samples" / "jds" / f"{jd}.md").read_text(encoding="utf-8")
    tid(page, "jd-input").fill(text)
    expect(tid(page, "jd-input")).not_to_have_value("")
    tid(page, "mode-select").select_option(mode)
    tid(page, "btn-run").click()
    page.wait_for_url(re.compile(r"/runs/[^/]+$"))
    return page.url.rsplit("/", 1)[1]


def wait_done(page: Page, status: str = "succeeded") -> None:
    expect(tid(page, "run-status")).to_have_attribute(
        "data-status", re.compile("succeeded|failed"), timeout=45_000
    )
    expect(tid(page, "run-status")).to_have_text(status)
    if status == "succeeded":
        expect(tid(page, "draft-output")).to_have_attribute("aria-busy", "false")


def run_to_end(page: Page, jd: str, mode: str = "cover_letter", scenario: str | None = None) -> str:
    run_id = start_run(page, jd, mode, scenario)
    wait_done(page)
    return run_id


def draft_text(page: Page) -> str:
    return tid(page, "draft-output").inner_text()


def word_count(text: str) -> int:
    return _word_count(text)
