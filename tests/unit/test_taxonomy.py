import pytest

from app.kb.taxonomy import extract_terms, load_taxonomy, normalize


@pytest.mark.parametrize(
    "alias,canonical",
    [
        ("k8s", "kubernetes"),
        ("postgres", "postgresql"),
        ("js", "javascript"),
        ("K8S", "kubernetes"),
        ("ChromaDB", "vector database"),
        ("drf", "django"),
    ],
)
def test_aliases(alias, canonical):
    assert normalize(alias) == canonical


def test_unknown_term():
    assert normalize("underwater basket weaving") is None


def test_go_not_matched_inside_words():
    assert "go" not in extract_terms("We are going to Google to have a good time")
    assert "go" in extract_terms("Experience with Golang microservices")


def test_c_plus_plus_and_r():
    assert "c++" in extract_terms("Strong C++ skills")
    assert extract_terms("Rapid prototyping in a team") == set()


def test_longest_alias_wins():
    terms = extract_terms("Hands-on experience with LLM APIs (OpenAI or similar)")
    assert terms == {"openai api"}
    assert extract_terms("Django REST Framework") == {"django"}


def test_word_boundaries():
    assert "aws" not in extract_terms("Follow the laws of the land")
    assert "sql" not in extract_terms("PostgreSQL indexes")
    assert "postgresql" in extract_terms("PostgreSQL indexes")


def test_expand_adds_synonyms():
    expanded = load_taxonomy().expand("k8s")
    assert "kubernetes" in expanded
