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
_LIST_HEADING = re.compile(
    r"\b(skills?|skill set|technologies|tech stack|tools|competenc(?:e|ies)|"
    r"education|certificates?|certifications?|languages|interests|hobbies)\b",
    re.I,
)
_EXP_HEADING = re.compile(
    r"\b(experience|employment|work history|professional experience|"
    r"career history|positions?|work experience)\b",
    re.I,
)
_PROJ_HEADING = re.compile(
    r"\b(projects?|selected projects|portfolio|personal projects|open source)\b",
    re.I,
)
_ACH_HEADING = re.compile(
    r"\b(achievements?|awards?|accomplishments?|honou?rs)\b",
    re.I,
)
_USAGE = re.compile(
    r"\b("
    r"architected|developed|developing|implemented|implementing|"
    r"built|building|shipped|launched|deployed|deploying|"
    r"designed|designing|maintained|maintaining|owned|delivered|"
    r"migrated|optimized|reduced|increased|improved|mentored|"
    r"engineered|integrated|scaled|led|leading|produced"
    r")\b",
    re.I,
)
_ROLE_OR_DATE = re.compile(
    r"\b(engineer|developer|intern|consultant|architect|manager|"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)\b|"
    r"\b(?:20\d{2}|19\d{2})\s*[–\-—]",
    re.I,
)


def _is_skill_list(text: str) -> bool:
    stripped = text.strip()
    if re.match(r"(?i)skills?\b", stripped) and not _ROLE_OR_DATE.search(stripped):
        return True
    commas = stripped.count(",")
    return commas >= 4 and not _USAGE.search(stripped) and not _ROLE_OR_DATE.search(stripped)


def usage_doc_type(doc_type: str, heading: str | None, text: str) -> str:
    """Classify a chunk for scoring: work inside a CV counts as concrete evidence.

    Bare skill lists on a CV stay `cv` (partial). Job/project/achievement
    sections — including heading-less resume blobs — map to concrete types.
    """
    if doc_type in CONCRETE_TYPES:
        return doc_type
    if doc_type not in LISTING_TYPES:
        return doc_type
    head = heading or ""
    if _LIST_HEADING.search(head) and not _EXP_HEADING.search(head) and not _PROJ_HEADING.search(head):
        return "certificate" if doc_type == "certificate" else "cv"
    if _ACH_HEADING.search(head):
        return "achievement"
    if _PROJ_HEADING.search(head):
        return "project"
    if _EXP_HEADING.search(head):
        return "experience"
    if _is_skill_list(text):
        return "cv"
    if _USAGE.search(text) or _ROLE_OR_DATE.search(text):
        if re.search(r"\bprojects?\b", f"{head} {text}", re.I) and not _EXP_HEADING.search(head):
            return "project"
        return "experience"
    return doc_type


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
            terms & tax.extract_terms(h.text)
            for h in hits
            if usage_doc_type(h.doc_type, h.heading, h.text) in CONCRETE_TYPES
        )
        if concrete:
            return "strong"
        listed = any(
            terms & tax.extract_terms(h.text)
            for h in hits
            if usage_doc_type(h.doc_type, h.heading, h.text) in LISTING_TYPES
        )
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
