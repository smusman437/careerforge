"""Pydantic schemas for the API and for LLM structured outputs (spec 9.7)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

DocType = Literal[
    "cv", "experience", "project", "achievement", "certificate", "style_sample", "fact", "note"
]
Mode = Literal[
    "gap_analysis", "cover_letter", "tailored_cv", "proposal", "recruiter_message", "interview_prep"
]
MODES: tuple[str, ...] = (
    "gap_analysis",
    "cover_letter",
    "tailored_cv",
    "proposal",
    "recruiter_message",
    "interview_prep",
)
MODE_LABELS: dict[str, str] = {
    "cover_letter": "Cover letter",
    "tailored_cv": "Tailored CV",
    "proposal": "Freelance proposal",
    "recruiter_message": "Recruiter message",
    "interview_prep": "Interview prep",
    "gap_analysis": "Gap analysis only",
}
UI_MODE_ORDER: tuple[str, ...] = (
    "cover_letter",
    "tailored_cv",
    "proposal",
    "recruiter_message",
    "interview_prep",
    "gap_analysis",
)
APP_STATUSES: tuple[tuple[str, str], ...] = (
    ("saved", "Saved"),
    ("applied", "Applied"),
    ("interviewing", "Interviewing"),
    ("offer", "Offer"),
    ("rejected", "Rejected"),
)
NAV_ITEMS: tuple[tuple[str, str, str, str], ...] = (
    ("/", "nav-dashboard", "dashboard", "Dashboard"),
    ("/kb", "nav-kb", "kb", "Career KB"),
    ("/new", "nav-new", "new", "New application"),
    ("/applications", "nav-applications", "applications", "Tracker"),
    ("/settings", "nav-settings", "settings", "Settings"),
    ("/evals", "nav-evals", "evals", "Evals"),
)
DOC_TYPES: tuple[str, ...] = (
    "cv",
    "experience",
    "project",
    "achievement",
    "certificate",
    "style_sample",
    "fact",
    "note",
)
DOC_TYPE_LABELS: dict[str, str] = {
    "cv": "CV / resume",
    "experience": "Work experience",
    "project": "Project",
    "achievement": "Achievement",
    "certificate": "Certificate",
    "style_sample": "Writing sample (voice only)",
    "fact": "Confirmed fact",
    "note": "Note",
}
DOC_TYPE_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def normalize_doc_type(value: str) -> str:
    raw = re.sub(r"[\s\-]+", "_", (value or "").strip().lower())
    if not DOC_TYPE_RE.match(raw):
        raise ValueError(
            "Document type must start with a letter and use only letters, numbers, or underscores."
        )
    return raw


# ---- LLM structured outputs ----
class Requirement(BaseModel):
    text: str
    kind: Literal["skill", "experience", "education", "soft", "other"]
    must_have: bool
    skill_terms: list[str] = []


class JDAnalysis(BaseModel):
    role_title: str
    company: str | None = None
    seniority: Literal["intern", "junior", "mid", "senior", "lead", "unknown"] = "unknown"
    location: str | None = None
    remote: Literal["remote", "hybrid", "onsite", "unknown"] = "unknown"
    requirements: list[Requirement]
    responsibilities: list[str] = []
    ats_keywords: list[str] = []
    red_flags: list[str] = []
    salary_mentioned: str | None = None
    summary: str = ""


class Plan(BaseModel):
    queries: list[str]
    needs_company_research: bool = False
    outline: list[str] = []


class EvidenceItem(BaseModel):
    eid: str
    chunk_id: str
    doc_title: str
    doc_type: str
    heading: str | None
    text: str
    score: float


class RequirementCoverage(BaseModel):
    requirement: Requirement
    status: Literal["strong", "partial", "missing"]
    evidence_ids: list[str]


class ClaimCheck(BaseModel):
    sentence: str
    evidence_ids: list[str]
    status: Literal["supported", "partial", "unsupported", "untagged"]
    reason: str = ""


class VerificationReport(BaseModel):
    verdict: Literal["pass", "fail"]
    claims: list[ClaimCheck]
    unsupported: int
    untagged: int
    partial: int


class EntailmentVerdict(BaseModel):
    status: Literal["supported", "partial", "unsupported"]
    reason: str = ""


# ---- API ----
class TextDocIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    doc_type: str
    text: str = Field(min_length=1)

    @field_validator("doc_type")
    @classmethod
    def _doc_type(cls, v: str) -> str:
        return normalize_doc_type(v)


class FactIn(BaseModel):
    skill: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=5, max_length=5000)


class RunOptions(BaseModel):
    company_research: bool = True
    test_scenario: str | None = None
    extra_instructions: str | None = Field(default=None, max_length=2000)


class RunIn(BaseModel):
    job_text: str
    company: str | None = None
    role: str | None = None
    job_url: str | None = None
    mode: Mode = "cover_letter"
    options: RunOptions = RunOptions()


class FeedbackIn(BaseModel):
    rating: Literal["up", "down"]
    comment: str | None = None


ApplicationStatus = Literal["saved", "applied", "interviewing", "offer", "rejected"]


class ApplicationIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    company: str = ""
    run_id: str | None = None
    url: str | None = None
    notes: str | None = None


class ApplicationPatch(BaseModel):
    title: str | None = None
    company: str | None = None
    status: ApplicationStatus | None = None
    url: str | None = None
    notes: str | None = None
    follow_up_date: str | None = None


class PrefsIn(BaseModel):
    name: str = ""
    tone: Literal["formal", "friendly", "concise"] = "friendly"
    length: Literal["short", "medium", "long"] = "medium"
    years_experience: int = Field(default=0, ge=0, le=60)
    address_gaps: bool = False
    links: dict[str, str] = {}
