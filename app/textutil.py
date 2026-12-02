"""Small text helpers shared by the mock provider, verifier, and evals."""

from __future__ import annotations

import re

STOPWORDS = frozenset(
    """a an and are as at be been but by can could did do does for from had has have he her his
    how i if in into is it its me my of on or our over she so than that the their them then there
    these they this those to too up us was we were what when where which while who why will with
    would you your yours about also am any all just more most not no very via per each both only
    such own same other some again further once here out off under until after before above below
    between through during because being having doing should now""".split()
)

TAG_RE = re.compile(r"\[(?:E\d+|GAP)\]")
EID_RE = re.compile(r"\[(E\d+)\]")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#.\-]*")


def stem(word: str) -> str:
    """Very light stemmer: enough to match built/build-style variants loosely."""
    w = word.lower().strip(".-")
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def content_words(text: str) -> set[str]:
    text = TAG_RE.sub(" ", text)
    out = set()
    for w in WORD_RE.findall(text):
        lw = w.lower().strip(".-")
        if lw and lw not in STOPWORDS and len(lw) > 1:
            out.add(stem(lw))
    return out


def numbers(text: str) -> set[str]:
    text = TAG_RE.sub(" ", text)
    return {n.replace(",", "").rstrip(".") for n in NUMBER_RE.findall(text)}


def strip_tags(text: str) -> str:
    """Remove evidence tags and tidy whitespace before punctuation."""
    out = TAG_RE.sub("", text)
    out = re.sub(r"[ \t]+([.,;:!?])", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return "\n".join(line.rstrip() for line in out.splitlines()).strip()


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'’/-]+\b", strip_tags(text)))


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "item"
