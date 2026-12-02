"""Rule-based job-description analysis used by the mock provider (spec 7.3)."""

from __future__ import annotations

import re

from app.kb.taxonomy import Taxonomy
from app.schemas import JDAnalysis, Requirement

MUST_HINTS = ("require", "must", "you have", "what you bring", "qualification")
NICE_HINTS = ("nice", "bonus", "plus", "preferred")
RED_FLAGS = ("unpaid trial", "no contract", "work for exposure", "unpaid test", "commission only")
YEARS_RE = re.compile(r"(\d+)\s*\+?\s*(?:years?|yrs?)", re.I)
META_RE = re.compile(r"^\s*([A-Za-z ]{2,20}):\s*(.+)$")
BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


def is_heading(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if s.startswith("#"):
        return True
    if BULLET_RE.match(s) or META_RE.match(s) or s.endswith((".", ",", ";")):
        return False
    return len(s.split()) <= 6 and s[0].isupper()


def _section_kind(heading: str) -> str:
    h = heading.lower()
    if any(k in h for k in NICE_HINTS):
        return "nice"
    if any(k in h for k in MUST_HINTS):
        return "must"
    return "other"


def analyze(
    text: str, tax: Taxonomy, company_hint: str | None, role_hint: str | None
) -> JDAnalysis:
    lines = text.splitlines()
    meta: dict[str, str] = {}
    for line in lines[:12]:
        m = META_RE.match(line)
        if m:
            meta[m.group(1).strip().lower()] = m.group(2).strip()

    has_headings = any(is_heading(line) for line in lines)
    nonempty = [line for line in lines if line.strip()]
    half = len(nonempty) // 2

    requirements: list[Requirement] = []
    seen_terms: set[str] = set()
    ats: list[str] = []
    responsibilities: list[str] = []
    section = "other" if has_headings else "must"
    current_heading = ""
    idx = 0
    for line in lines:
        if not line.strip():
            continue
        idx += 1
        if is_heading(line):
            current_heading = line.strip("# ").strip()
            section = _section_kind(current_heading)
            continue
        if not has_headings:
            section = "must" if idx <= max(half, 1) else "nice"
        if META_RE.match(line) and idx <= 6:
            continue
        clean = BULLET_RE.sub("", line).strip()
        terms = tax.ordered_terms(clean)
        for t in terms:
            if t not in ats:
                ats.append(t)
        if "responsib" in current_heading.lower() and clean:
            responsibilities.append(clean)
        if section not in ("must", "nice"):
            continue
        must = section == "must"
        ym = YEARS_RE.search(clean)
        if ym:
            requirements.append(
                Requirement(text=clean, kind="experience", must_have=must, skill_terms=[])
            )
        for t in terms:
            if t in seen_terms:
                continue
            seen_terms.add(t)
            requirements.append(
                Requirement(text=Taxonomy.display(t), kind="skill", must_have=must, skill_terms=[t])
            )

    role = role_hint or meta.get("job title") or meta.get("role") or meta.get("title")
    if not role:
        role = nonempty[0].strip("# ").strip()[:120] if nonempty else "Unknown role"
    company = company_hint or meta.get("company") or meta.get("client")
    low = text.lower()
    seniority = "unknown"
    for key in ("intern", "junior", "senior", "lead"):
        if re.search(rf"\b{key}\b", (role or "").lower()) or re.search(rf"\b{key}\b", low[:400]):
            seniority = key
            break
    location = meta.get("location")
    remote = "unknown"
    loc = (location or "").lower() + " " + low[:300]
    if "remote" in loc:
        remote = "remote"
    elif "hybrid" in loc:
        remote = "hybrid"
    elif "onsite" in loc or "on-site" in loc:
        remote = "onsite"
    flags = [f for f in RED_FLAGS if f in low]
    salary = meta.get("budget") or meta.get("salary")
    n_must = sum(1 for r in requirements if r.must_have)
    summary = f"{role} at {company or 'the company'}: {n_must} must-have and {len(requirements) - n_must} nice-to-have requirements."
    return JDAnalysis(
        role_title=role,
        company=company,
        seniority=seniority,  # type: ignore[arg-type]
        location=location,
        remote=remote,  # type: ignore[arg-type]
        requirements=requirements,
        responsibilities=responsibilities,
        ats_keywords=ats,
        red_flags=flags,
        salary_mentioned=salary,
        summary=summary,
    )
