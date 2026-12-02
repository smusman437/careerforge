# CareerForge final report

## 1. What was built

| ID | Feature | Status | Where |
|---|---|---|---|
| F1 | Career KB (upload PDF/DOCX/MD/TXT, paste text, typed docs, delete, debug search) | done | `/kb`, `app/kb/` |
| F2 | Job intake (JD text, company, role, URL, mode, sample JDs) | done | `/new` |
| F3 | JD analysis (structured requirements, must/nice, skill terms) | done | `analyze_jd` node |
| F4 | Evidence retrieval (hybrid per requirement) | done | `retrieve_evidence` node |
| F5 | Gap analysis (strong/partial/missing, score, missing skills) | done | `gap_analysis` node, run page |
| F6 | Drafting with evidence tags, 6 modes | done | `draft` node, `app/llm/mock_drafter.py` |
| F7 | Claim verification, bounded revise loop, pruning | done | `verify`, `revise`, `finalize` |
| F8 | Live timeline over SSE | done | `/api/runs/{id}/events`, run page |
| F9 | Export DOCX / PDF / Markdown | done | `/api/runs/{id}/export` |
| F10 | Application tracker | done | `/applications` |
| F11 | Preferences and feedback | done | `/settings`, run page |
| A1 | Hybrid retrieval (BM25 + vectors, RRF, MMR, taxonomy) | done | `app/kb/retrieval.py` |
| A2 | Gap-closing loop (confirmed fact, re-run) | done | run page, `/api/kb/facts` |
| A3 | Untrusted-input defense (injection, XSS, uploads, CSP) | done | `guardrails.py`, `render.py`, middleware |
| A4 | Observability (events, durations, tokens, cost) | done | `/runs/{id}/trace` |
| A5 | Eval harness (7 golden cases with traps) | done | `evals/`, `/evals` |
| A6 | Deterministic mock provider with test scenarios | done | `app/llm/mock_*` |
| A7 | Company research (fixture, Tavily, off) | done | `app/web_research/` |
| A8 | SSE replay via `Last-Event-ID` | done | events endpoint, E2E-20 |
| A9 | Provider abstraction (mock, OpenAI) | done | `app/llm/base.py`, `openai_provider.py` |

## 2. Evidence

`make verify`, three consecutive runs, all green:

| Run | Lint | Typecheck | Unit/API/graph | E2E | Evals |
|---|---|---|---|---|---|
| 1 | pass | pass (64 files) | 126 passed | 20 passed | 7/7 (100%) |
| 2 | pass | pass | 126 passed | 20 passed | 7/7 (100%) |
| 3 | pass | pass | 126 passed | 20 passed | 7/7 (100%) |

- E2E: 20 tests covering E2E-01 to E2E-18 and E2E-20 (E2E-07 and 07b are separate tests). E2E-19 (screenshots) runs separately under `make screenshots` and passes.
- Headed run: `make e2e-headed`, 20 passed.
- Coverage: 95% for `app/` overall; `app/agent` 96%, `app/kb` 94%, `app/llm` 95%.
- Evals: pass rate 100%, faithfulness 1.0. The fabrication trap ends `verified_after_revision`, and the injection case is flagged and not obeyed.
- Fresh-clone drill: the project was copied without `.venv`, `data/runtime`, `.tmp`, or `.env`, then `make setup && make seed && make verify` passed (2 min 2 s; seed added 6 documents, 13 chunks).
- Security: no secrets in the repo (scanned for `sk-` and `tvly-` patterns), `.env` gitignored, CSP header on all responses, no inline scripts or styles (asserted by a test on every page).

## 3. How to run (macOS)

```bash
make setup          # venv, deps, Chromium, .env
make seed           # optional sample data
make dev            # http://127.0.0.1:8000

make verify         # lint, typecheck, unit/API/graph, E2E, evals
make e2e-headed     # watch the browser tests
make eval           # golden set only
make screenshots    # regenerate docs/screenshots/
```

To use OpenAI: set `LLM_PROVIDER=openai` and `OPENAI_API_KEY` in `.env`, run `make reset`, and restart.

## 4. Decisions

The full list is in `PROGRESS.md`. The most consequential:

1. **Python 3.11** via `PYTHON ?= python3.11` (system Python was 3.10).
2. **Mock provider reads a structured `context`** from each node instead of parsing prompts, so it stays deterministic.
3. **Event-sourced run page:** coverage, evidence, and verification reports are replayed from `run_events`, which makes reload and reconnect work for free.
4. **Extra verifier rule:** a tagged claim mentioning a skill that appears nowhere in the KB is unsupported (backstop against judge mistakes in OpenAI mode).
5. **Evals run in an isolated temporary context**, so running evals from the UI never touches the user's KB.
6. **Explicit length beats tone:** "concise" shortens only the default length.
7. **Linear base64 detection** instead of a regex, after the regex showed catastrophic backtracking.

## 5. Known limitations and next steps

- Mock drafts are assembled from evidence sentences, so they read more stiffly than a real model. Use OpenAI mode for real applications.
- Mock JD analysis only recognizes skills in the taxonomy (`data/skills_taxonomy.json`); add terms there for your field.
- PDF parsing uses text extraction only; scanned PDFs (images) produce no text.
- Single-user, local app: no authentication. Do not expose it on a public network.
- Switching embedding providers requires `make reset` and re-ingestion.
- Next steps: per-document `private` flag (out of scope in the spec), multi-profile support, a browser extension to capture job posts, and drag-and-drop on the tracker board.

## 6. Not verified

- **Live OpenAI mode was not exercised**, because no `OPENAI_API_KEY` was available. The OpenAI provider is implemented and unit-tested with a stubbed client: structured output parsing, repair retries, dropping an unsupported `temperature`, text streaming, embeddings, and the judge. Once you have a key, run one cover letter end to end to confirm.
- **Live Tavily research was not exercised** (no key); the fixture path is tested.
- **Inside Cursor's agent sandbox, Playwright picks the wrong CPU architecture**, so E2E runs were executed outside the sandbox. A normal terminal is unaffected.
