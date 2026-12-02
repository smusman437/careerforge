# CareerForge build progress

## Phase status

| Phase | Status | Gate result |
|---|---|---|
| 0 Scaffold | done | `make setup` ok; `import fastapi, langgraph, chromadb, playwright` ok |
| 1 Core infrastructure | done | 23 unit/API tests pass (config, mock determinism across processes, taxonomy, health) |
| 2 KB + retrieval | done | parsing/chunking/BM25/RRF/MMR unit tests; `/api/kb/search` returns ShopSense/Second Brain for "FastAPI" |
| 3 Agent graph | done | graph tests: Zarkon 91 verified, Indus 76 honest gaps, fabricate_first_draft -> verified_after_revision, fabricate_always -> pruned |
| 4 API + SSE | done | 110 unit/API/graph tests; SSE replay via `Last-Event-ID`; CSP header; DOCX/PDF/MD export |
| 5 UI core | done | E2E-01..06 pass |
| 6 Tracker/exports/prefs | done | E2E-07..13 pass |
| 7 Trace + evals | done | `make eval` 7/7 (faithfulness 1.0); E2E-14, E2E-17 pass |
| 8 Hardening | done | `make verify` green 3x in a row (126 unit/API/graph, 20 E2E, evals 7/7); coverage agent 96%, kb 94%, llm 95%; headed run 20/20; security tests added |
| 9 Docs + drill | done | README, ARCHITECTURE, TESTING, screenshots, FINAL_REPORT; fresh-clone drill (`make setup && make seed && make verify` in a clean copy) green in 2 min |

## Decisions

1. **Python 3.11** (`/usr/local/bin/python3.11`): system `python3` is 3.10, below the spec minimum. `Makefile` uses `PYTHON ?= python3.11`.
2. **Sync SQLAlchemy** in FastAPI's threadpool; the agent runner does short SQLite writes directly. WAL mode + `busy_timeout` for concurrent SSE readers.
3. **Mock provider reads a structured `context` dict** passed by each node (added as an optional `context` kwarg on `LLMProvider` methods). Real providers ignore it and use the prompt text. This keeps the mock deterministic without parsing prompts.
4. **Graph state stores dicts** (`model_dump()` of the Pydantic schemas) so state can be emitted as JSON events directly.
5. **Chunking:** each heading section is its own chunk (tiny sections merge into the next, long sections are windowed at ~800 chars with 100 overlap). Keeps evidence attributable to one role/project. Chunk `heading` stores the full heading path (`H1 > H2`).
6. **Taxonomy matching** is longest-alias-first with span masking ("LLM APIs" -> `openai api` only; "Django REST Framework" -> `django`).
7. **Mock `analyze_jd`** creates one requirement per taxonomy term found under must/nice headings, plus one `experience` requirement per "N+ years" line. Non-term bullets are ignored in mock mode.
8. **`is_fact_bearing`** first removes the target company, role title, and candidate name, so "I am applying for the AI Engineer (LLM Applications) role" is not a candidate claim. Questions (ending in `?`) are not claims.
9. **Extra deterministic verifier rule:** a tagged claim mentioning a taxonomy skill that appears nowhere in the KB is `unsupported` (stronger anti-fabrication backstop in OpenAI mode).
10. **Runs store raw `job_text`, `job_url`, and `options`** (extra columns) so `POST /runs/{id}/rerun` can replay inputs.
11. **Run page data is event-sourced:** coverage, evidence, and verification reports are read back from persisted `run_events`.
12. **`note` doc type** added to the allowed list (E2E-03 uploads with type `note`).
13. **Guardrails:** `act as` is flagged only when followed by an AI-ish role (`act as an AI/assistant/system/ChatGPT`), so "act as a liaison between teams" is not flagged. Lines containing a match are replaced wholesale.
14. **Evals run in an isolated context** (temporary SQLite + memory vectors + seeded samples), both from `make eval` and `POST /api/evals/run`, so a user's real KB is never touched.

15. **Explicit length beats tone:** `concise` only shortens the default (medium) length; `long` always produces a long letter (mock and OpenAI prompt).
16. **E2E browsers:** inside Cursor's sandbox Playwright detects the wrong CPU arch, so E2E runs outside the sandbox. Normal terminals are unaffected.
17. **Shared UI pieces:** Jinja macros (`page_head`, `stat_card`, `step_card`, `doc_type_select`, `metric`, `nav_item`) and JS helpers (`chip`, `withBusy`, `onSubmit`) so pages do not copy the same markup and fetch/busy/toast boilerplate. Run/trace headers stay custom because they have live-updating ids.
18. **KB document detail** at `/kb/{id}` shows extracted text and retrieval chunks so a real CV can be inspected. Document types accept a custom slug. Each run can store a job URL and free-text extra instructions (style only, never new facts).

## Problems hit

- Unterminated triple-quoted stop-word string in `textutil.py` (typo) - fixed.
- ReDoS: the base64 guardrail regex took ~2 min on 20k chars; replaced with a linear scan.
- KB page "Load samples" button stayed disabled after the first click (`ev.currentTarget` is null after `await`); fixed.
- Tailored CV printed raw alias words ("Containerized", "pull request") as skills; now uses canonical names unless the evidence has a product name like "ChromaDB".
- Mock drafts initially used comma-separated "Tools:" lines and non-first-person CV lines as sentences; added list-line filtering and first-person conversion rules.
- Jinja `TemplateModule` attributes failed mypy; macros are now bound with `getattr`.
- KB type `<select>` was empty because macros registered as globals do not inherit page context; `doc_types` is passed in.
- Browser requested `/favicon.ico` (404); served from `app/static/favicon.svg`.

## Known limitations

- Live OpenAI and Tavily modes were not exercised (no keys available); the OpenAI provider is unit-tested with a stubbed client.
- Mock drafts are stitched from evidence sentences and read stiffly; use OpenAI mode for real applications.
- Mock JD analysis only recognizes taxonomy skills.
- Scanned (image-only) PDFs yield no text.
- No authentication: local single-user app.
- The fresh-clone drill ran in a clean copy rather than deleting this working copy's `.venv` and `data/runtime`.

## Commands run

- `make verify` x3 -> all green
- `make e2e-headed` -> 20 passed
- `make screenshots` -> 5 PNGs in `docs/screenshots/`
- Fresh-clone drill in a temp copy -> `make setup && make seed && make verify` green

- `make setup`
- `.venv/bin/python -m pytest tests/unit tests/api -q` -> 23 passed
- `.venv/bin/python -m evals.runner` -> 7/7, faithfulness 1.0
- Ready check: ruff + mypy clean; 127 unit/API/graph; 20 E2E; evals 7/7 faithfulness 1.0
