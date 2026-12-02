"""LangGraph run state (spec 9.1).

Decision: structured values (JDAnalysis, Plan, EvidenceItem, RequirementCoverage,
VerificationReport) are stored as their `model_dump()` dicts so state is plain
JSON and can be emitted as events without conversion.
"""

from __future__ import annotations

from typing import Any, TypedDict

NODE_ORDER = [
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


class RunState(TypedDict, total=False):
    run_id: str
    mode: str
    prefs: dict
    job_text_raw: str
    job_text: str
    company: str | None
    role: str | None
    injection_flags: list[str]
    jd: dict[str, Any]  # JDAnalysis
    plan: dict[str, Any]  # Plan
    evidence: list[dict[str, Any]]  # EvidenceItem, ids E1..En
    req_evidence: list[list[str]]
    style_context: list[str]
    coverage: list[dict[str, Any]]  # RequirementCoverage
    match_score: float | None
    company_research: str | None
    draft: str
    verification: dict[str, Any] | None  # VerificationReport
    revisions: int
    final_clean: str
    final_cited: str
    verification_status: str
    test_scenario: str | None
