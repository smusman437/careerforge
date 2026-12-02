"""Deterministic coverage and match-score computation (spec 9.5)."""

from __future__ import annotations

import re
from typing import Literal

from app.kb.taxonomy import Taxonomy
from app.schemas import EvidenceItem, Requirement, RequirementCoverage

CONCRETE_TYPES = {"experience", "project", "achievement", "fact"}
LISTING_TYPES = {"cv", "certificate", "style_sample", "note"}
STATUS_WEIGHT = {"strong": 1.0, "partial": 0.5, "missing": 0.0}
_YEARS = re.compile(r"(\d+)\s*\+?\s*(?:years?|yrs?)", re.I)


def requirement_status(
    req: Requirement, hits: list[EvidenceItem], tax: Taxonomy, years_experience: int
) -> Literal["strong", "partial", "missing"]:
    if req.kind == "experience":
        m = _YEARS.search(req.text)
        if m:
            need = int(m.group(1))
            if years_experience >= need:
                return "strong"
            if years_experience >= need - 1:
                return "partial"
            return "missing"
    terms = set(req.skill_terms)
    if terms:
        concrete = any(
            terms & tax.extract_terms(h.text) for h in hits if h.doc_type in CONCRETE_TYPES
        )
        if concrete:
            return "strong"
        listed = any(terms & tax.extract_terms(h.text) for h in hits if h.doc_type in LISTING_TYPES)
        return "partial" if listed else "missing"
    best = max((h.score for h in hits), default=0.0)
    return "partial" if best >= 0.55 else "missing"


def match_score(coverage: list[RequirementCoverage]) -> float | None:
    musts = [c for c in coverage if c.requirement.must_have]
    nices = [c for c in coverage if not c.requirement.must_have]
    if not coverage:
        return None

    def cov(items: list[RequirementCoverage]) -> float:
        return sum(STATUS_WEIGHT[c.status] for c in items) / len(items) if items else 0.0

    if not musts:
        return float(round(100 * cov(nices)))
    if not nices:
        return float(round(100 * cov(musts)))
    return float(round(100 * (0.8 * cov(musts) + 0.2 * cov(nices))))


def ats_keyword_coverage(keywords: list[str], text: str, tax: Taxonomy) -> float:
    if not keywords:
        return 0.0
    found = tax.extract_terms(text)
    return round(sum(1 for k in keywords if k in found) / len(keywords), 3)
