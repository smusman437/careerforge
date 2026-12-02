from __future__ import annotations

from app.agent.claims import remove_sentences
from app.agent.deps import RunDeps
from app.agent.scoring import ats_keyword_coverage
from app.agent.state import NODE_ORDER, RunState
from app.models import Artifact, Run
from app.render import to_html
from app.textutil import strip_tags


def gap_report(state: RunState) -> str:
    cov = state.get("coverage", [])
    lines = [
        f"## Gap analysis for {state.get('role') or 'this role'} at {state.get('company') or 'the company'}",
        "",
    ]
    lines.append(f"Match score: {state.get('match_score')}")
    for status, label in (("strong", "Strong"), ("partial", "Partial"), ("missing", "Missing")):
        items = [c["requirement"]["text"] for c in cov if c["status"] == status]
        if items:
            lines += ["", f"### {label}", *[f"- {i}" for i in items]]
    return "\n".join(lines) + "\n"


async def finalize(state: RunState, deps: RunDeps) -> dict:
    """Prune unsupported sentences, render outputs, and persist the artifact."""
    mode = state["mode"]
    revisions = state.get("revisions", 0)
    report = state.get("verification")
    if mode == "gap_analysis":
        cited = gap_report(state)
        status = "skipped"
    else:
        cited = state.get("draft", "")
        if report and report["verdict"] == "fail":
            bad = [
                c["sentence"]
                for c in report["claims"]
                if c["status"] in ("unsupported", "untagged")
            ]
            cited = remove_sentences(cited, bad)
            status = "pruned"
        else:
            status = "verified" if revisions == 0 else "verified_after_revision"
    clean = strip_tags(cited) + "\n"
    ats = ats_keyword_coverage((state.get("jd") or {}).get("ats_keywords", []), clean, deps.tax)

    for node in NODE_ORDER[:-1]:
        if node not in deps.executed:
            deps.emit("step_skipped", node, {"node": node})

    with deps.ctx.sessions() as s:
        s.add(
            Artifact(
                run_id=deps.run_id,
                kind=mode,
                content_clean=clean,
                content_cited=cited,
                html_clean=to_html(clean),
                html_cited=to_html(cited, cited=True),
            )
        )
        run = s.get(Run, deps.run_id)
        if run is not None:
            run.match_score = state.get("match_score")
            run.verification_status = status
            run.revisions = revisions
            run.injection_flags = state.get("injection_flags", [])
            run.job_title = state.get("role") or run.job_title
            run.company = state.get("company") or run.company
        s.commit()
    return {
        "final_clean": clean,
        "final_cited": cited,
        "verification_status": status,
        "_summary": f"{status}; ATS keyword coverage {ats:.0%}",
        "_ats": ats,
    }
