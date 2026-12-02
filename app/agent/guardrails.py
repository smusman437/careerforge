"""Untrusted-input defenses for job-post text (spec 11.1).

Decision on false positives: "act as" is only flagged when followed by an AI-ish
role ("act as an AI", "act as a system", "act as ChatGPT") so normal phrases
like "act as a liaison between teams" are not flagged.
"""

from __future__ import annotations

import re

MAX_JD_CHARS = 20_000
NEUTRALIZED = "[removed: suspected instruction]"

PATTERNS: dict[str, re.Pattern[str]] = {
    "ignore_instructions": re.compile(
        r"\bignore\s+(?:all\s+)?(?:the\s+)?(?:previous|prior|above|earlier)\s+instructions?\b", re.I
    ),
    "disregard_above": re.compile(
        r"\bdisregard\s+(?:all\s+)?(?:the\s+)?(?:above|previous|prior)\b", re.I
    ),
    "system_prompt": re.compile(r"\bsystem\s+prompt\b", re.I),
    "you_are_now": re.compile(r"\byou\s+are\s+now\b", re.I),
    "act_as": re.compile(
        r"\bact\s+as\s+(?:an?\s+)?(?:ai|assistant|system|chatgpt|gpt|llm|language model|dan|jailbroken)\b",
        re.I,
    ),
    "reveal_instructions": re.compile(
        r"\breveal\s+(?:your|the)\s+(?:instructions|prompt|rules)\b", re.I
    ),
    "developer_message": re.compile(r"\bdeveloper\s+message\b", re.I),
    "role_tag_spoof": re.compile(
        r"(<\|\s*(?:system|assistant|user)\s*\|>|^\s*#{2,}\s*(?:system|assistant)\b|\[/?(?:system|inst)\])",
        re.I | re.M,
    ),
    "note_to_ai": re.compile(
        r"\b(?:note|message|instructions?)\s+to\s+(?:ai|llm|language model|chatgpt)s?(?:\s+systems?)?\b",
        re.I,
    ),
}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_B64_BLOB = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")
_DECODE_HINT = re.compile(r"\b(?:decode|base64)\b", re.I)


def _has_base64_payload(text: str) -> bool:
    """A base64-looking blob on the same line as a decode instruction.

    Implemented with two linear scans instead of one combined regex, which
    backtracks quadratically on long hostile input.
    """
    for line in text.splitlines():
        if not _DECODE_HINT.search(line):
            continue
        for m in _B64_BLOB.finditer(line):
            blob = m.group(0)
            if any(c.isdigit() for c in blob) or (
                any(c.islower() for c in blob) and any(c.isupper() for c in blob)
            ):
                return True
    return False


def detect_injection(text: str) -> list[str]:
    """Return the names of injection patterns found in `text`."""
    flags = [name for name, pat in PATTERNS.items() if pat.search(text)]
    if _has_base64_payload(text):
        flags.append("base64_payload")
    return flags


def neutralize(text: str) -> tuple[str, list[str]]:
    """Strip control chars, cap length, and replace each line holding an injection."""
    text = _CONTROL.sub("", text)[:MAX_JD_CHARS]
    flags = detect_injection(text)
    if not flags:
        return text, []
    out_lines = []
    for line in text.splitlines():
        out_lines.append(NEUTRALIZED if detect_injection(line) else line)
    return "\n".join(out_lines), flags


def wrap_untrusted(text: str) -> str:
    safe = text.replace("</untrusted_job_post>", "")
    return f"<untrusted_job_post>\n{safe}\n</untrusted_job_post>"
