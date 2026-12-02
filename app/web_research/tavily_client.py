"""Tavily-backed company research (optional; requires TAVILY_API_KEY)."""

from __future__ import annotations

import asyncio


class TavilyResearchClient:
    def __init__(self, api_key: str):
        from tavily import TavilyClient

        self.client = TavilyClient(api_key=api_key)

    async def search(self, company: str) -> list[dict]:
        resp = await asyncio.to_thread(
            self.client.search, f"{company} company overview products engineering", max_results=3
        )
        return [
            {"title": r.get("title", ""), "url": r.get("url", ""), "content": r.get("content", "")}
            for r in resp.get("results", [])
        ]
