from app.agent.claims import is_fact_bearing, remove_sentences, split_sentences
from app.agent.nodes.verify import deterministic_check
from app.kb.taxonomy import load_taxonomy

TAX = load_taxonomy()
ENT = ["Khyber Digital Solutions", "ShopSense"]
EVIDENCE = {
    "E1": {
        "eid": "E1",
        "heading": "Work",
        "text": "Cut the report time from 45 seconds to 6 seconds with PostgreSQL indexes.",
    },
    "E2": {
        "eid": "E2",
        "heading": "ShopSense",
        "text": "Built REST endpoints with Django REST Framework.",
    },
}
KB_TERMS = {"postgresql", "django", "rest api"}


def check(sentence, missing=frozenset()):
    return deterministic_check(
        sentence,
        EVIDENCE,
        set(missing),
        KB_TERMS,
        TAX,
        ENT,
        ["Zarkon Labs", "AI Engineer (LLM Applications)", "Zain Afridi"],
    )


def test_split_keeps_trailing_tags_and_lists():
    text = "Hi team,\n\nI cut time. [E1] I built APIs. [E2][E1]\n\n## Skills\n1. Load files and index them.\n- Q1. What next?\ne.g. this stays together."
    s = split_sentences(text)
    assert "I cut time. [E1]" in s and "I built APIs. [E2][E1]" in s
    assert "1. Load files and index them." in s
    assert not any(x.startswith("##") for x in s)
    assert "e.g. this stays together." in s


def test_is_fact_bearing():
    assert is_fact_bearing("I cut time by 40%.", TAX, ENT)
    assert is_fact_bearing("I used FastAPI.", TAX, ENT)
    assert is_fact_bearing("I worked at Khyber Digital Solutions.", TAX, ENT)
    assert not is_fact_bearing("I would welcome a short call.", TAX, ENT)
    assert not is_fact_bearing("How have you used FastAPI?", TAX, ENT)
    assert not is_fact_bearing(
        "I am applying for the AI Engineer (LLM Applications) role.",
        TAX,
        ENT,
        ["AI Engineer (LLM Applications)"],
    )


def test_number_mismatch_unsupported():
    c = check("I cut the report time from 45 seconds to 3 seconds. [E1]")
    assert c.status == "unsupported" and "3" in c.reason


def test_missing_skill_unsupported():
    c = check("I built REST endpoints with Django and Kubernetes. [E2]", missing={"kubernetes"})
    assert c.status == "unsupported" and "kubernetes" in c.reason


def test_untagged_fact_bearing():
    c = check("I built REST endpoints with Django.")
    assert c.status == "untagged"


def test_gap_without_learning_phrase():
    assert check("I know Kubernetes well. [GAP]").status == "unsupported"
    assert (
        check("I have not used Kubernetes professionally and am learning it. [GAP]").status
        == "supported"
    )


def test_valid_claim_pending_judge():
    c = check("I built REST endpoints with Django REST Framework. [E2]")
    assert c.status == "supported" and c.reason == "pending"


def test_unknown_evidence_id_and_non_claims():
    assert check("I used PostgreSQL. [E9]").status == "unsupported"
    assert check("I would welcome a chat with Zarkon Labs.") is None


def test_skill_not_in_kb():
    assert check("I built REST endpoints with Django and Rust. [E2]").status == "unsupported"


def test_remove_sentences():
    text = "Para one. [E1] Bad claim. [E2]\n\n- only bad. [E1]\n"
    out = remove_sentences(text, ["Bad claim. [E2]", "only bad. [E1]"])
    assert "Bad claim" not in out and "only bad" not in out and "Para one. [E1]" in out
    assert "- \n" not in out
