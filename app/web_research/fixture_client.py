"""Offline company research from JSON fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from app.textutil import slugify


class FixtureResearchClient:
    def __init__(self, fixtures_dir: str):
        self.dir = Path(fixtures_dir)

    async def search(self, company: str) -> list[dict]:
        path = self.dir / f"{slugify(company)}.json"
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return list(data.get("results", []))
