"""Event bus: persists run events, then fans them out to live SSE subscribers."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import RunEvent

TERMINAL = {"run_finished", "run_failed"}


class EventBus:
    def __init__(self, sessions: sessionmaker[Session]):
        self.sessions = sessions
        self._subs: dict[str, set[asyncio.Queue]] = {}
        self._seq: dict[str, int] = {}

    def _next_seq(self, run_id: str) -> int:
        if run_id not in self._seq:
            with self.sessions() as s:
                cur = s.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == run_id))
            self._seq[run_id] = cur or 0
        self._seq[run_id] += 1
        return self._seq[run_id]

    def emit(
        self,
        run_id: str,
        type_: str,
        node: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict:
        """Persist an event (before sending it) and publish it to subscribers."""
        seq = self._next_seq(run_id)
        payload = payload or {}
        with self.sessions() as s:
            ev = RunEvent(run_id=run_id, seq=seq, type=type_, node=node, payload=payload)
            s.add(ev)
            s.commit()
            ts = ev.ts.isoformat()
        event = {"seq": seq, "type": type_, "node": node, "payload": payload, "ts": ts}
        for q in list(self._subs.get(run_id, ())):
            q.put_nowait(event)
        if type_ in TERMINAL:
            self._seq.pop(run_id, None)
        return event

    def history(self, run_id: str, after: int = 0) -> list[dict]:
        with self.sessions() as s:
            rows = s.scalars(
                select(RunEvent)
                .where(RunEvent.run_id == run_id, RunEvent.seq > after)
                .order_by(RunEvent.seq)
            ).all()
        return [
            {
                "seq": r.seq,
                "type": r.type,
                "node": r.node,
                "payload": r.payload,
                "ts": r.ts.isoformat(),
            }
            for r in rows
        ]

    def subscribe(self, run_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subs.setdefault(run_id, set()).add(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue) -> None:
        subs = self._subs.get(run_id)
        if subs:
            subs.discard(q)
            if not subs:
                self._subs.pop(run_id, None)

    def reset(self) -> None:
        self._seq.clear()


def format_sse(event: dict) -> str:
    data = {**event["payload"], "node": event["node"], "seq": event["seq"]}
    return f"id: {event['seq']}\nevent: {event['type']}\ndata: {json.dumps(data)}\n\n"
