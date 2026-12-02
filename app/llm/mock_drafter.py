"""Template-based drafting for the mock provider (spec 7.3).

Every candidate fact is copied from an evidence chunk and tagged with its [E#]
id, so a correct pipeline verifies these drafts on the first attempt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.agent.claims import remove_sentences
from app.kb.taxonomy import Taxonomy
from app.textutil import word_count

FABRICATED = "I have 8 years of Kubernetes experience in production. [E1]"

VERBS = {
    "built",
    "wrote",
    "won",
    "cut",
    "led",
    "trained",
    "collected",
    "designed",
    "added",
    "exposed",
    "organized",
    "contributed",
    "worked",
    "mentored",
    "documented",
    "automated",
    "containerized",
    "created",
    "developed",
    "implemented",
    "reduced",
    "improved",
    "shipped",
    "launched",
    "managed",
    "maintained",
    "migrated",
    "deployed",
    "integrated",
    "optimized",
}
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_LIST_LINE = re.compile(r"^\s*[A-Za-z ()/]{2,30}:\s")
FILLER = [
    "I like to start with a small working version, measure it, and improve it step by step.",
    "I write clear documentation so that teammates can run and change my work without help.",
    "I value honest estimates, short feedback loops, and code that is easy to review.",
    "I am comfortable owning a feature from the first sketch to the final release.",
]


@dataclass
class Cand:
    text: str
    eid: str
    relevance: int
    order: int
    terms: frozenset[str] = frozenset()


def _context_prefix(item: dict) -> str:
    heading = item.get("heading") or ""
    parts = [p.strip() for p in heading.split(" > ") if p.strip()]
    if item.get("doc_type") == "experience":
        for p in reversed(parts):
            bits = [b.strip() for b in re.sub(r"\s*\(.*?\)", "", p).split(",")]
            if len(bits) >= 2:
                return f"At {bits[1]}, "
    if item.get("doc_type") == "project" and parts:
        name = re.sub(r"\s*\(.*?\)", "", parts[0]).strip()
        if name:
            return f"For {name}, "
    return ""


def _first_person(sentence: str, prefix: str, tax: Taxonomy) -> str | None:
    words = sentence.split()
    if len(words) < 6 or sentence.count(",") / len(words) > 0.25:
        return None  # too short, or a comma-separated list such as a tools line
    first = words[0].strip(",").lower()
    if first in VERBS:
        return f"{prefix}I {first} {' '.join(words[1:])}"
    if first in ("a", "an") and prefix:
        return f"{prefix}I developed {sentence[0].lower()}{sentence[1:]}"
    if first == "i":
        return sentence
    if not prefix:
        return None
    w0 = words[0]
    keep_case = bool(tax.extract_terms(w0)) or any(ch.isupper() for ch in w0[1:])
    return prefix + (sentence if keep_case else sentence[0].lower() + sentence[1:])


def candidate_sentences(
    evidence: list[dict], tax: Taxonomy, jd_terms: list[str], missing: set[str]
) -> list[Cand]:
    cands: list[Cand] = []
    seen: set[str] = set()
    order = 0
    for item in evidence:
        if item.get("doc_type") == "style_sample":
            continue
        prefix = _context_prefix(item)
        for raw in item["text"].splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            line = _BULLET.sub("", line)
            if _LIST_LINE.match(line):
                continue
            for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line):
                sent = sent.strip()
                if not sent:
                    continue
                fp = _first_person(sent, prefix, tax)
                if not fp:
                    continue
                if not fp.endswith((".", "!", "?")):
                    fp += "."
                if fp.endswith("?"):
                    continue
                terms = tax.extract_terms(fp)
                if terms & missing:
                    continue
                key = fp.lower()
                if key in seen:
                    continue
                seen.add(key)
                rel = sum(1 for t in jd_terms if t in terms)
                cands.append(Cand(fp, item["eid"], rel, order, frozenset(terms)))
                order += 1
    cands.sort(key=lambda c: (-c.relevance, c.order))
    return cands


def tag(c: Cand) -> str:
    return f"{c.text} [{c.eid}]"


def _greeting(tone: str, company: str) -> str:
    return {
        "formal": f"Dear {company} Hiring Team,",
        "concise": f"Hello {company} team,",
    }.get(tone, f"Hi {company} team,")


def _intro(tone: str, role: str, company: str) -> str:
    return {
        "formal": f"I am writing to apply for the {role} position at {company}.",
        "concise": f"I am applying for the {role} role at {company}.",
    }.get(tone, f"I am excited to apply for the {role} role at {company}.")


def _signoff(tone: str, name: str) -> str:
    word = {"formal": "Sincerely,", "concise": "Thanks,"}.get(tone, "Kind regards,")
    return f"{word}\n{name}" if name else word


def _fill(cands: list[Cand], budget_max: int, target: int, base_words: int) -> list[Cand]:
    chosen: list[Cand] = []
    total = base_words
    for c in cands:
        w = word_count(c.text)
        if total + w > budget_max:
            continue
        chosen.append(c)
        total += w
        if total >= target:
            break
    return chosen


def compose(ctx: dict, tax: Taxonomy) -> str:
    mode = ctx.get("mode", "cover_letter")
    prefs = ctx.get("prefs") or {}
    tone = prefs.get("tone", "friendly")
    length = prefs.get("length", "medium")
    name = prefs.get("name") or ""
    company = ctx.get("company") or "your company"
    role = ctx.get("role") or "open"
    coverage = ctx.get("coverage") or []
    missing = {
        t for c in coverage if c["status"] == "missing" for t in c["requirement"]["skill_terms"]
    }
    jd_terms = [
        t for c in coverage if c["status"] != "missing" for t in c["requirement"]["skill_terms"]
    ]
    cands = candidate_sentences(ctx.get("evidence") or [], tax, jd_terms, missing)
    gap_lines: list[str] = []
    if prefs.get("address_gaps"):
        for t in sorted(missing)[:2]:
            gap_lines.append(
                f"I have not used {Taxonomy.display(t)} professionally yet, and I am learning it now. [GAP]"
            )

    if mode == "recruiter_message":
        text = _recruiter(cands, role, company, name)
    elif mode == "proposal":
        text = _proposal(cands, company, name)
    elif mode == "tailored_cv":
        text = _tailored_cv(cands, ctx, tax)
    elif mode == "interview_prep":
        text = _interview(cands, coverage, missing)
    else:
        text = _cover_letter(cands, tone, length, role, company, name, gap_lines)
    if ctx.get("scenario") in ("fabricate_first_draft", "fabricate_always"):
        text = _inject_fabrication(text)
    return text


def _inject_fabrication(text: str) -> str:
    paras = text.split("\n\n")
    idx = 2 if len(paras) > 2 else len(paras) - 1
    paras[idx] = paras[idx].rstrip() + " " + FABRICATED
    return "\n\n".join(paras)


def _cover_letter(cands, tone, length, role, company, name, gap_lines) -> str:
    greet = _greeting(tone, company)
    intro = _intro(tone, role, company)
    close = f"I would welcome a short conversation about how I can help {company}."
    sign = _signoff(tone, name)
    base = word_count(" ".join([greet, intro, close, sign, *gap_lines]))
    if length == "long":
        cap, target = 460, 330
    elif length == "short" or tone == "concise":
        cap, target = 118, 105
    else:
        cap, target = 260, 190
    chosen = _fill(cands, cap, target, base)
    body = [tag(c) for c in chosen]
    total = base + sum(word_count(c.text) for c in chosen)
    fillers = []
    if length == "long":
        for f in FILLER:
            if total >= target:
                break
            fillers.append(f)
            total += word_count(f)
    half = max(1, (len(body) + 1) // 2)
    p2 = " ".join(body[:half]) or "My background is summarized below."
    p3_items = body[half:] + gap_lines
    paras = [greet, intro, p2]
    if p3_items:
        paras.append(" ".join(p3_items))
    if fillers:
        paras.append(" ".join(fillers))
    paras += [close, sign]
    return "\n\n".join(paras) + "\n"


def _recruiter(cands, role, company, name) -> str:
    greet = "Hi,"
    intro = f"I saw the {role} opening at {company} and would like to be considered."
    ask = "Would you be open to a short call this week?"
    sign = name or "Thanks"
    base = word_count(" ".join([greet, intro, ask, sign]))
    chosen = _fill(sorted(cands[:6], key=lambda c: word_count(c.text)), 88, 80, base)[:2]
    body = " ".join(tag(c) for c in chosen)
    return "\n\n".join([greet, intro + (" " + body if body else ""), ask, sign]) + "\n"


def _proposal(cands, company, name) -> str:
    greet = f"Hi {company}," if company != "your company" else "Hi,"
    need = (
        "You need a reliable assistant that answers customer questions from your own documents "
        "and clearly says when it does not know the answer."
    )
    approach = [
        "My approach:",
        "1. Load your policy files, split them into small passages, and index them for search.",
        "2. Answer only from the retrieved passages and reply that it does not know when nothing matches.",
        "3. Test it with real customer questions, fix weak answers, and hand over a simple chat page.",
    ]
    cta = "I can share a short plan and start as soon as you are ready."
    question = "Could you share the policy files and the questions customers ask most often?"
    sign = name or ""
    fixed = [greet, need, *approach, cta, question, sign]
    base = word_count(" ".join(fixed)) + 2
    chosen = _fill(cands, 214, 175, base)
    proof = "Relevant proof: " + " ".join(tag(c) for c in chosen) if chosen else ""
    parts = [greet, need, proof, "\n".join(approach), cta + " " + question]
    if sign:
        parts.append(sign)
    return "\n\n".join(p for p in parts if p) + "\n"


def _tailored_cv(cands, ctx: dict, tax: Taxonomy) -> str:
    coverage = ctx.get("coverage") or []
    evidence = ctx.get("evidence") or []
    summary = cands[:2]
    bullets = cands[2:7]
    lines = ["## Summary", " ".join(tag(c) for c in summary) or "Summary not available.", ""]
    lines.append("## Key achievements")
    lines += [f"- {tag(c)}" for c in bullets]
    lines += ["", "## Skills (ordered by the job post)"]
    for cov in coverage:
        if cov["status"] == "missing":
            continue
        for t in cov["requirement"]["skill_terms"]:
            matches = [e for e in evidence if t in tax.extract_terms(e["text"])][:2]
            if matches:
                lines.append(
                    f"- {_skill_label(t, matches[0]['text'], tax)} "
                    + "".join(f"[{e['eid']}]" for e in matches)
                )
    return "\n".join(lines) + "\n"


def _skill_label(term: str, text: str, tax: Taxonomy) -> str:
    """Use a product name found in the evidence (e.g. 'ChromaDB' for vector database)."""
    for name, s, e in tax.find_spans(text):
        if name == term:
            found = text[s:e]
            if found.lower() != term and any(ch.isupper() for ch in found[1:]):
                return found
            return Taxonomy.display(term)
    return Taxonomy.display(term)


def _interview(cands, coverage, missing) -> str:
    topics = [
        t for c in coverage if c["status"] != "missing" for t in c["requirement"]["skill_terms"]
    ]
    generic = [
        "Tell me about a project you are proud of and why?",
        "How do you make sure your code works before it ships?",
        "Describe a time you made something faster or simpler?",
        "How do you handle feedback in a code review?",
        "What would you do in your first month on this team?",
        "Tell me about a time you helped a teammate learn something?",
        "How do you decide what to build first when time is short?",
        "Describe a problem you solved that had no clear answer?",
    ]
    questions: list[tuple[str, str | None]] = [
        (f"How have you used {Taxonomy.display(t)} in your work?", t) for t in topics[:5]
    ]
    for g in generic:
        if len(questions) >= 8:
            break
        questions.append((g, None))
    used: set[int] = set()
    lines = ["## Likely questions"]
    for i, (q, topic) in enumerate(questions[:8], start=1):
        lines.append(f"Q{i}. {q}")
        pick = next(
            (j for j, c in enumerate(cands) if topic and topic in c.terms and j not in used), None
        )
        if pick is None:
            pick = next((j for j in range(len(cands)) if j not in used), None)
        if pick is None and cands:
            pick = (i - 1) % len(cands)
        if pick is not None:
            used.add(pick)
            lines.append(f"- STAR outline: {tag(cands[pick])}")
        lines.append("")
    lines.append("## Questions to ask")
    lines += [
        "- What does success look like in this role after the first few months?",
        "- How does the team review and ship changes?",
        "- What is the biggest challenge the team is facing right now?",
        "",
        "## Honest strategies for gaps",
    ]
    if missing:
        for t in sorted(missing):
            lines.append(
                f"- {Taxonomy.display(t)}: I have not used it professionally yet and I am learning it, so I will say that clearly and explain related work. [GAP]"
            )
    else:
        lines.append("- No major gaps were found for this job post.")
    return "\n".join(lines) + "\n"


def revise(ctx: dict) -> str:
    draft: str = ctx.get("draft", "")
    report = ctx.get("report") or {}
    bad = [
        c["sentence"]
        for c in report.get("claims", [])
        if c["status"] in ("unsupported", "untagged")
    ]
    text = remove_sentences(draft, bad)
    if ctx.get("scenario") == "fabricate_always":
        text = _inject_fabrication(text.rstrip("\n")) + "\n"
    return text
