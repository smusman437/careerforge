"""Create runs and execute the graph in the background."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.deps import RunDeps
from app.agent.graph import NodeFailure, build_graph
from app.models import Feedback, Prefs, Run

if TYPE_CHECKING:
    from app.context import AppContext

log = logging.getLogger(__name__)


def load_prefs(ctx: AppContext) -> dict:
    with ctx.sessions() as s:
        p = s.get(Prefs, 1)
        if p is None:
            p = Prefs(id=1)
            s.add(p)
            s.commit()
        return {
            "name": p.name,
            "tone": p.tone,
            "length": p.length,
            "years_experience": p.years_experience,
            "address_gaps": p.address_gaps,
            "links": p.links or {},
        }


def style_notes(ctx: AppContext, limit: int = 5) -> list[str]:
    with ctx.sessions() as s:
        rows = s.scalars(
            select(Feedback)
            .where(Feedback.comment != "")
            .order_by(Feedback.created_at.desc())
            .limit(limit)
        ).all()
    return [f"({r.rating}) {r.comment}" for r in rows]


def estimate_cost(
    pricing_path: str, provider: str, model: str, tokens_in: int, tokens_out: int
) -> float:
    if provider != "openai":
        return 0.0
    try:
        table = json.loads(Path(pricing_path).read_text(encoding="utf-8")).get("openai", {})
    except (OSError, ValueError):
        return 0.0
    price = table.get(model, {})
    return round(
        tokens_in / 1e6 * float(price.get("input_per_1m", 0.0))
        + tokens_out / 1e6 * float(price.get("output_per_1m", 0.0)),
        6,
    )


class Runner:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self._tasks: set[asyncio.Task] = set()

    def create_run(
        self,
        *,
        job_text: str,
        mode: str,
        company: str | None = None,
        role: str | None = None,
        job_url: str | None = None,
        options: dict | None = None,
    ) -> str:
        options = dict(options or {})
        scenario = options.get("test_scenario") if self.ctx.allow_scenarios else None
        options["test_scenario"] = scenario
        run_id = str(uuid.uuid4())
        with self.ctx.sessions() as s:
            s.add(
                Run(
                    id=run_id,
                    mode=mode,
                    status="queued",
                    job_title=role,
                    company=company,
                    job_text=job_text,
                    job_text_hash=hashlib.sha256(job_text.encode("utf-8")).hexdigest(),
                    job_url=job_url,
                    options=options,
                    provider=self.ctx.provider.name,
                    test_scenario=scenario,
                )
            )
            s.commit()
        return run_id

    def start(self, run_id: str) -> None:
        task = asyncio.create_task(self.execute(run_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def execute(self, run_id: str, deps_out: list | None = None) -> dict | None:
        """Run the graph; returns the final state (None on failure)."""
        ctx = self.ctx
        with ctx.sessions() as s:
            run = s.get(Run, run_id)
            assert run is not None
            run.status = "running"
            s.commit()
            mode, job_text, company, role = run.mode, run.job_text, run.company, run.job_title
            options, scenario = dict(run.options or {}), run.test_scenario
        deps = RunDeps(
            ctx=ctx, run_id=run_id, options=options, scenario=scenario, style_notes=style_notes(ctx)
        )
        if deps_out is not None:
            deps_out.append(deps)
        deps.emit(
            "run_started", None, {"run_id": run_id, "mode": mode, "provider": ctx.provider.name}
        )
        state = {
            "run_id": run_id,
            "mode": mode,
            "prefs": load_prefs(ctx),
            "job_text_raw": job_text,
            "company": company,
            "role": role,
            "revisions": 0,
            "test_scenario": scenario,
        }
        try:
            final = await build_graph(deps).ainvoke(state, config={"recursion_limit": 60})
        except Exception as exc:
            node = exc.node if isinstance(exc, NodeFailure) else None
            message = str(exc) or exc.__class__.__name__
            log.warning("run failed", extra={"data": {"run_id": run_id, "node": node}})
            self._finish(run_id, deps, "failed", error=message)
            deps.emit("run_failed", node, {"error": message, "node": node})
            return None
        self._finish(run_id, deps, "succeeded")
        deps.emit(
            "run_finished",
            None,
            {
                "status": "succeeded",
                "verification_status": final.get("verification_status"),
                "revisions": final.get("revisions", 0),
                "match_score": final.get("match_score"),
            },
        )
        return final

    def _finish(self, run_id: str, deps: RunDeps, status: str, error: str | None = None) -> None:
        s_ = self.ctx.settings
        with self.ctx.sessions() as s:
            run = s.get(Run, run_id)
            assert run is not None
            run.status = status
            run.error = error
            run.tokens_in = deps.usage.tokens_in
            run.tokens_out = deps.usage.tokens_out
            run.cost_usd = estimate_cost(
                s_.pricing_json,
                self.ctx.provider.name,
                s_.openai_chat_model,
                run.tokens_in,
                run.tokens_out,
            )
            run.finished_at = datetime.now(UTC)
            s.commit()

    async def wait_all(self) -> None:
        if self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
