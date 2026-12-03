import pytest

from app.agent.scoring import (
    ats_keyword_coverage,
    match_score,
    requirement_status,
    usage_doc_type,
)
from app.kb.taxonomy import load_taxonomy
from app.schemas import EvidenceItem, Requirement, RequirementCoverage

TAX = load_taxonomy()


def ev(text, doc_type, score=0.5, heading=None):
    return EvidenceItem(
        eid="E1",
        chunk_id="1:0",
        doc_title="t",
        doc_type=doc_type,
        heading=heading,
        text=text,
        score=score,
    )


def skill(term, must=True):
    return Requirement(text=term, kind="skill", must_have=must, skill_terms=[term])


@pytest.mark.parametrize(
    "req,hits,years,expected",
    [
        (skill("fastapi"), [ev("Built APIs with FastAPI", "project")], 0, "strong"),
        (skill("fastapi"), [ev("Skills: FastAPI, Django", "cv")], 0, "partial"),
        (
            skill("fastapi"),
            [ev("Senior Engineer at Caremerge. Built APIs with FastAPI (2022–2024).", "cv")],
            0,
            "strong",
        ),
        (
            skill("react"),
            [ev("Led feature delivery using React and TypeScript.", "cv", heading="Work Experience")],
            0,
            "strong",
        ),
        (
            skill("fastapi"),
            [ev("OrderPulse — implemented FastAPI microservices in production.", "cv", heading="Projects")],
            0,
            "strong",
        ),
        (
            skill("fastapi"),
            [ev("FastAPI, Django, Redis, PostgreSQL, Docker", "cv", heading="Skills")],
            0,
            "partial",
        ),
        (skill("kubernetes"), [ev("Built APIs with FastAPI", "project")], 0, "missing"),
        (skill("kafka"), [ev("I built a Kafka consumer", "fact")], 0, "strong"),
        (
            Requirement(text="3+ years of Python", kind="experience", must_have=True),
            [],
            3,
            "strong",
        ),
        (
            Requirement(text="3+ years of Python", kind="experience", must_have=True),
            [],
            2,
            "partial",
        ),
        (
            Requirement(text="3+ years of Python", kind="experience", must_have=True),
            [],
            1,
            "missing",
        ),
        (
            Requirement(text="Good communication", kind="soft", must_have=True),
            [ev("x", "project", 0.6)],
            0,
            "partial",
        ),
        (
            Requirement(text="Good communication", kind="soft", must_have=True),
            [ev("x", "project", 0.4)],
            0,
            "missing",
        ),
    ],
)
def test_requirement_status(req, hits, years, expected):
    assert requirement_status(req, hits, TAX, years) == expected


def cov(status, must=True):
    return RequirementCoverage(requirement=skill("python", must), status=status, evidence_ids=[])


def test_weight_formula():
    c = [cov("strong"), cov("partial"), cov("strong", False), cov("missing", False)]
    # must = 0.75, nice = 0.5 -> 100 * (0.6 + 0.1) = 70
    assert match_score(c) == 70


def test_no_nice_to_haves():
    assert match_score([cov("strong"), cov("missing")]) == 50


def test_empty_coverage():
    assert match_score([]) is None


def test_ats_coverage():
    assert ats_keyword_coverage(["python", "docker"], "I use Python daily", TAX) == 0.5


def test_usage_doc_type_keeps_skill_lists_as_cv():
    assert usage_doc_type("cv", "Skills", "FastAPI, Django, Redis, PostgreSQL, Docker") == "cv"
    assert usage_doc_type("cv", None, "Skills: FastAPI, Django") == "cv"


def test_usage_doc_type_promotes_cv_work_sections():
    assert usage_doc_type("cv", "Work Experience", "Senior engineer. Built APIs with FastAPI.") == "experience"
    assert usage_doc_type("cv", "Projects", "OrderPulse — implemented NestJS services.") == "project"
    assert usage_doc_type(
        "cv",
        None,
        "Senior Full Stack Engineer at Icon (2022–present). Mentored engineers and shipped React features.",
    ) == "experience"
