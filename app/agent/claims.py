"""Pure helpers for splitting drafts into claims and classifying them (spec 9.6)."""

from __future__ import annotations

import re

from app.kb.taxonomy import Taxonomy
from app.textutil import EID_RE, TAG_RE

_TAG = r"\[(?:E\d+|GAP)\]"
_SPLIT_RE = re.compile(rf"(?<=[.!?])((?:\s*{_TAG})*)\s+(?=\S)(?!{_TAG})")
_LIST_PREFIX = re.compile(r"^\s*(?:[-*•]|\d+[.)]|Q\d+\.)\s+")
_MARKER_ONLY = re.compile(r"^(?:[-*•]|\d+[.)]|Q\d+\.)$")
_ABBREV = ("e.g.", "i.e.", "etc.", "vs.", "Mr.", "Ms.", "Dr.", "approx.")
LEARNING_PHRASES = ("learning", "exploring", "have not used", "eager to")


def split_sentences(text: str) -> list[str]:
    """Split a draft into sentences, keeping trailing evidence tags attached.

    Markdown headings and blank lines are skipped; list markers are kept in the
    returned text (callers use `claim_body` to strip them).
    """
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = _SPLIT_RE.split(line)
        pieces: list[str] = []
        for i in range(0, len(parts), 2):
            seg = parts[i] + (parts[i + 1] if i + 1 < len(parts) and parts[i + 1] else "")
            seg = seg.strip()
            if not seg:
                continue
            if pieces and (pieces[-1].endswith(_ABBREV) or _MARKER_ONLY.match(pieces[-1])):
                pieces[-1] = pieces[-1] + " " + seg
            else:
                pieces.append(seg)
        out.extend(pieces)
    return out


def claim_body(sentence: str) -> str:
    """Sentence text without list markers and evidence tags."""
    s = _LIST_PREFIX.sub("", sentence)
    return TAG_RE.sub("", s).strip()


def evidence_ids(sentence: str) -> list[str]:
    return EID_RE.findall(sentence)


def has_gap_tag(sentence: str) -> bool:
    return "[GAP]" in sentence


def _remove_phrases(text: str, phrases: list[str]) -> str:
    for p in sorted((p for p in phrases if p), key=len, reverse=True):
        text = re.sub(re.escape(p), " ", text, flags=re.I)
    return text


def is_fact_bearing(
    sentence: str, tax: Taxonomy, entities: list[str], ignore: list[str] | None = None
) -> bool:
    """True if the sentence states something checkable about the candidate.

    A sentence is fact-bearing if it contains a digit, a taxonomy term, or a KB
    entity (employer/project name). Questions are not claims. Phrases in
    `ignore` (target company, role title, candidate name) are removed first so
    that "I am applying for the AI Engineer (LLM Applications) role" is not
    treated as a candidate claim.
    """
    body = claim_body(sentence)
    if body.endswith("?"):
        return False
    body = _remove_phrases(body, ignore or [])
    if re.search(r"\d", body):
        return True
    if tax.extract_terms(body):
        return True
    return any(e and re.search(rf"\b{re.escape(e)}\b", body) for e in entities)


def mentions_terms(
    sentence: str, terms: set[str], tax: Taxonomy, ignore: list[str] | None = None
) -> set[str]:
    body = _remove_phrases(claim_body(sentence), ignore or [])
    return tax.extract_terms(body) & terms


def has_learning_phrase(sentence: str) -> bool:
    low = sentence.lower()
    return any(p in low for p in LEARNING_PHRASES)


def remove_sentences(text: str, sentences: list[str]) -> str:
    """Remove exact sentence strings from a draft and tidy the result."""
    out = text
    for s in sentences:
        if not s:
            continue
        out = out.replace(s, "")
    lines = []
    for line in out.splitlines():
        stripped = re.sub(r"[ \t]{2,}", " ", line).rstrip()
        if re.fullmatch(r"\s*(?:[-*•]|\d+[.)])\s*", stripped):
            continue
        lines.append(stripped)
    tidy = "\n".join(lines)
    tidy = re.sub(r"\n{3,}", "\n\n", tidy)
    return tidy.strip() + "\n"
