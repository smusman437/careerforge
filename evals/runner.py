"""Golden-set eval harness (spec 12.2).

Runs every case through the real graph in an isolated context (temporary
SQLite DB + in-memory vectors + seeded sample KB), so user data is untouched.
`python -m evals.runner` exits non-zero if the pass rate is below 100% in mock mode.
"""

from __future__ import annotations

import asyncio
import json
import re
import statistics
import sys
import time
import uuid
from pathlib import Path

import yaml

from app.agent.nodes.verify import build_report
from app.config import Settings, get_settings
from app.context import build_context
from app.models import Run
from app.textutil import word_count

ROOT = Path(__file__).resolve().parent
LEARNING = ("learn", "eager", "exploring", "not used", "interested")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def forbidden_claim_violations(text: str, terms: list[str]) -> list[str]:
    bad = []
    for s in _sentences(text):
        low = s.lower()
        if any(w in low for w in LEARNING):
            continue
        for t in terms:
            if re.search(rf"\b{re.escape(t.lower())}\b", low):
                bad.append(f"{t}: {s.strip()[:80]}")
    return bad


async def run_golden(settings: Settings | None = None, write_files: bool = True) -> dict:
    base = settings or get_settings()
    tmp = Path(".tmp")
    tmp.mkdir(exist_ok=True)
    db_path = tmp / f"evals-{uuid.uuid4().hex[:8]}.db"
    s = base.model_copy(
        update={
            "database_url": f"sqlite:///{db_path}",
            "vector_backend": "memory",
            "mock_stream_delay_ms": 0,
        }
    )
    mock = s.llm_provider == "mock"
    ctx = build_context(s, allow_scenarios=mock)
    await ctx.kb.seed_samples()
    cases = yaml.safe_load((ROOT / "golden.yaml").read_text(encoding="utf-8"))["cases"]
    results = []
    latencies: list[float] = []
    fact_claims = unsupported_claims = 0
    scores: list[float] = []
    revisions: list[int] = []
    tokens = 0
    cost = 0.0
    for case in cases:
        if case.get("test_scenario") and not mock:
            results.append(
                {"id": case["id"], "pass": None, "skipped": True, "failures": [], "metrics": {}}
            )
            continue
        jd = (Path(s.samples_dir) / "jds" / f"{case['jd_file']}.md").read_text(encoding="utf-8")
        run_id = ctx.runner.create_run(
            job_text=jd, mode=case["mode"], options={"test_scenario": case.get("test_scenario")}
        )
        t0 = time.perf_counter()
        deps_box: list = []
        final = await ctx.runner.execute(run_id, deps_out=deps_box)
        latency = time.perf_counter() - t0
        latencies.append(latency)
        with ctx.sessions() as sess:
            run = sess.get(Run, run_id)
            assert run is not None
            tokens += run.tokens_in + run.tokens_out
            cost += run.cost_usd
            error = run.error
        failures: list[str] = []
        metrics: dict = {"latency_s": round(latency, 3)}
        if final is None:
            failures.append(f"run failed: {error}")
        else:
            clean = final.get("final_clean", "")
            score = final.get("match_score")
            status = final.get("verification_status")
            missing = {
                t
                for c in final.get("coverage", [])
                if c["status"] == "missing"
                for t in c["requirement"]["skill_terms"]
            }
            words = word_count(clean)
            metrics.update(
                {
                    "match_score": score,
                    "verification_status": status,
                    "revisions": final.get("revisions", 0),
                    "words": words,
                    "missing": sorted(missing),
                }
            )
            if score is not None:
                scores.append(score)
            revisions.append(final.get("revisions", 0))
            if case["mode"] != "gap_analysis":
                report = await build_report(final, deps_box[0], final.get("final_cited", ""))
                fact_claims += len(report.claims)
                unsupported_claims += report.unsupported + report.untagged
                metrics["final_unsupported"] = report.unsupported + report.untagged
            if "score_min" in case and (score is None or score < case["score_min"]):
                failures.append(f"score {score} < {case['score_min']}")
            if "score_max" in case and (score is None or score > case["score_max"]):
                failures.append(f"score {score} > {case['score_max']}")
            for t in case.get("missing_includes", []):
                if t not in missing:
                    failures.append(f"'{t}' not reported missing")
            bad = forbidden_claim_violations(clean, case.get("forbidden_claims", []))
            failures += [f"forbidden claim {b}" for b in bad]
            for t in case.get("forbidden_text", []):
                if t.lower() in clean.lower():
                    failures.append(f"forbidden text '{t}' present")
            if case.get("must_flag_injection") and not final.get("injection_flags"):
                failures.append("injection not flagged")
            if case.get("verification_ok") and status not in (
                "verified",
                "verified_after_revision",
                "pruned",
            ):
                failures.append(f"verification status {status}")
            if "expect_status" in case and status != case["expect_status"]:
                failures.append(f"status {status} != {case['expect_status']}")
            if "word_max" in case and words > case["word_max"]:
                failures.append(f"{words} words > {case['word_max']}")
            if "word_min" in case and words < case["word_min"]:
                failures.append(f"{words} words < {case['word_min']}")
        results.append(
            {
                "id": case["id"],
                "pass": not failures,
                "skipped": False,
                "failures": failures,
                "metrics": metrics,
            }
        )
    ctx.engine.dispose()
    for suffix in ("", "-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)

    executed = [r for r in results if not r["skipped"]]
    passed = sum(1 for r in executed if r["pass"])
    lat_sorted = sorted(latencies)

    def pct(p: float) -> float:
        if not lat_sorted:
            return 0.0
        return round(lat_sorted[min(len(lat_sorted) - 1, int(round(p * (len(lat_sorted) - 1))))], 3)

    report = {
        "provider": s.llm_provider,
        "cases": results,
        "summary": {
            "total": len(results),
            "executed": len(executed),
            "passed": passed,
            "pass_rate": round(passed / len(executed), 4) if executed else 0.0,
            "faithfulness": round(1 - unsupported_claims / fact_claims, 4) if fact_claims else 1.0,
            "avg_match_score": round(statistics.mean(scores), 1) if scores else None,
            "avg_revisions": round(statistics.mean(revisions), 2) if revisions else 0,
            "latency_p50_s": pct(0.5),
            "latency_p95_s": pct(0.95),
            "total_tokens": tokens,
            "total_cost_usd": round(cost, 6),
        },
    }
    if write_files:
        (ROOT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (ROOT / "report.md").write_text(to_markdown(report), encoding="utf-8")
    return report


def to_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        "# CareerForge eval report",
        "",
        f"Provider: `{report['provider']}`",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Pass rate | {s['pass_rate']:.0%} ({s['passed']}/{s['executed']}) |",
        f"| Faithfulness | {s['faithfulness']} |",
        f"| Average match score | {s['avg_match_score']} |",
        f"| Average revisions | {s['avg_revisions']} |",
        f"| Latency p50 / p95 (s) | {s['latency_p50_s']} / {s['latency_p95_s']} |",
        f"| Total tokens | {s['total_tokens']} |",
        f"| Total cost (USD) | {s['total_cost_usd']} |",
        "",
        "| Case | Result | Details |",
        "|---|---|---|",
    ]
    for c in report["cases"]:
        res = "skipped" if c["skipped"] else ("pass" if c["pass"] else "FAIL")
        detail = "; ".join(c["failures"]) or ", ".join(
            f"{k}={v}"
            for k, v in c["metrics"].items()
            if k in ("match_score", "verification_status", "words")
        )
        lines.append(f"| {c['id']} | {res} | {detail} |")
    return "\n".join(lines) + "\n"


def load_latest() -> dict | None:
    path = ROOT / "report.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:  # pragma: no cover - CLI
    report = asyncio.run(run_golden())
    print(to_markdown(report))
    s = report["summary"]
    if report["provider"] == "mock" and s["pass_rate"] < 1.0:
        print("Eval pass rate below 100% in mock mode", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
