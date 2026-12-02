"""LangGraph topology (spec 9.2) with a wrapper that emits step events."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

from langgraph.graph import END, START, StateGraph

from app.agent.deps import RunDeps
from app.agent.nodes.analyze_jd import analyze_jd
from app.agent.nodes.draft import draft
from app.agent.nodes.finalize import finalize
from app.agent.nodes.gap import gap_analysis
from app.agent.nodes.plan import plan
from app.agent.nodes.research import Skip, research_company
from app.agent.nodes.retrieve import retrieve_evidence
from app.agent.nodes.revise import revise
from app.agent.nodes.sanitize import sanitize
from app.agent.nodes.verify import verify
from app.agent.state import RunState
from app.llm.base import Usage

NodeFn = Callable[[RunState, RunDeps], Awaitable[dict]]


class NodeFailure(RuntimeError):
    def __init__(self, node: str, message: str):
        super().__init__(message)
        self.node = node


def _wrap(name: str, fn: NodeFn, deps: RunDeps):
    async def run(state: RunState) -> dict:
        scenario = deps.scenario or ""
        deps.emit("step_started", name, {"node": name})
        deps.node_usage = Usage()
        start = time.perf_counter()
        try:
            if scenario == "slow":
                await asyncio.sleep(0.3)
            if scenario == f"fail_node:{name}":
                raise RuntimeError(f"Simulated failure in node '{name}' (test scenario)")
            out = await fn(state, deps)
        except Skip as skip:
            deps.emit("step_skipped", name, {"node": name, "summary": str(skip)})
            deps.executed.append(name)
            return {}
        except Exception as exc:
            raise NodeFailure(name, str(exc) or exc.__class__.__name__) from exc
        duration = int((time.perf_counter() - start) * 1000)
        summary = out.pop("_summary", "")
        out.pop("_ats", None)
        deps.executed.append(name)
        deps.emit(
            "step_finished",
            name,
            {
                "node": name,
                "duration_ms": duration,
                "summary": summary,
                "tokens_in": deps.node_usage.tokens_in,
                "tokens_out": deps.node_usage.tokens_out,
            },
        )
        return out

    return run


def build_graph(deps: RunDeps):
    g = StateGraph(RunState)
    nodes: dict[str, NodeFn] = {
        "sanitize": sanitize,
        "analyze_jd": analyze_jd,
        "plan": plan,
        "retrieve_evidence": retrieve_evidence,
        "research_company": research_company,
        "gap_analysis": gap_analysis,
        "draft": draft,
        "verify": verify,
        "revise": revise,
        "finalize": finalize,
    }
    for name, fn in nodes.items():
        g.add_node(name, _wrap(name, fn, deps))
    g.add_edge(START, "sanitize")
    g.add_edge("sanitize", "analyze_jd")
    g.add_edge("analyze_jd", "plan")
    g.add_edge("plan", "retrieve_evidence")
    g.add_edge("retrieve_evidence", "research_company")
    g.add_edge("research_company", "gap_analysis")
    g.add_conditional_edges(
        "gap_analysis",
        lambda s: "finalize" if s["mode"] == "gap_analysis" else "draft",
        ["draft", "finalize"],
    )
    g.add_edge("draft", "verify")
    max_rev = deps.settings.max_revisions

    def after_verify(s: RunState) -> str:
        report = s.get("verification") or {}
        if report.get("verdict") == "pass" or s.get("revisions", 0) >= max_rev:
            return "finalize"
        return "revise"

    g.add_conditional_edges("verify", after_verify, ["revise", "finalize"])
    g.add_edge("revise", "verify")
    g.add_edge("finalize", END)
    return g.compile()
