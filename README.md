# CareerForge

CareerForge is a local, evidence-grounded job application assistant. You store your real career history once (CV, experience, projects, achievements). For each job post you paste, an agent analyzes the post, finds matching evidence in your history, shows an honest gap analysis, drafts the deliverable you asked for, and then **verifies every factual claim against your evidence** before you see the final text. Anything it cannot back up is revised or removed.

It runs on your machine with **zero API keys** (a deterministic mock model), and can switch to OpenAI with one environment variable.

![Run page](docs/screenshots/run.png)

## Features

- **Career knowledge base:** upload PDF, DOCX, Markdown, or TXT, or paste text. Documents are typed (`cv`, `experience`, `project`, `achievement`, `certificate`, `style_sample`, `note`, `fact`) and chunked by heading.
- **Six modes:** cover letter, Upwork/freelance proposal, recruiter message, tailored CV, interview prep, gap analysis only.
- **Hybrid retrieval:** BM25 and vector search fused with Reciprocal Rank Fusion, diversified with MMR, and boosted by a skills taxonomy (so "LLM APIs" matches "OpenAI API").
- **Honest gap analysis:** per-requirement `strong` / `partial` / `missing`, a transparent 0-100 match score, and a list of missing skills. Missing skills never appear as claims in the draft.
- **Claim verification:** every sentence must cite evidence (`[E3]`). Numbers must appear in the evidence. A judge checks entailment. Unsupported claims trigger up to 2 revisions, then pruning.
- **Gap-closing loop:** if you really have a "missing" skill, add a confirmed fact from the run page and re-run.
- **Live timeline:** Server-Sent Events stream every agent step and the draft tokens. Reloading the page replays persisted events.
- **Prompt-injection defense:** the job post is treated as hostile input. Instructions like "ignore previous instructions" are flagged and neutralized, and a banner tells you.
- **Exports:** DOCX, PDF, Markdown (clean, without citation tags).
- **Application tracker:** saved, applied, interviewing, offer, rejected; notes and follow-up dates.
- **Preferences and feedback:** name, tone, length, years of experience, honest gap sentences; thumbs up/down with style comments.
- **Observability:** a trace page per run (per-node durations, tokens, estimated cost, events).
- **Eval harness:** golden cases with fabrication and injection traps, runnable from the UI or `make eval`.

## Quick start (macOS)

Requires Python 3.11+ (`python3.11` on your PATH).

```bash
make setup     # venv, dependencies, Playwright Chromium, .env from .env.example
make seed      # optional: load the fictional sample candidate (Zain Afridi)
make dev       # http://127.0.0.1:8000
```

Then:

1. Open **Career KB** and upload your own CV and project write-ups (or click "Load sample career data").
2. Open **Settings** and set your name, tone, length, and years of experience.
3. Open **New application**, paste a job post, pick a mode, and click **Run**.
4. Review the match score, missing skills, and verification panel. Toggle citations to see which evidence backs each sentence. Export or save to the tracker.

To start over: `make reset` (deletes `data/runtime/` and `.tmp/`).

## Using OpenAI

Edit `.env`:

```bash
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_CHAT_MODEL=gpt-4o-mini
OPENAI_EMBED_MODEL=text-embedding-3-small
```

Restart `make dev`. The provider badge in the header shows `openai`. Embeddings change when you switch providers, so run `make reset` and re-upload (or re-seed) your KB after switching.

Optional company research uses Tavily (`WEB_RESEARCH=tavily`, `TAVILY_API_KEY=...`). The default `fixture` mode uses offline sample data; `off` disables it.

## Privacy

Everything is stored locally in `data/runtime/` (SQLite and Chroma). In `mock` mode nothing leaves your machine. In `openai` mode, only the job post, the retrieved evidence snippets, and the prompts for that run are sent to OpenAI; your whole KB is never uploaded in one request (embeddings are computed per chunk at ingestion). `.env` is gitignored; never commit keys.

## Architecture

```mermaid
flowchart LR
  UI[Browser UI<br/>vanilla JS + SSE] -->|REST| API[FastAPI]
  API --> Runner[Agent runner]
  Runner --> Graph[LangGraph StateGraph]
  Graph --> LLM[LLMProvider<br/>mock or OpenAI]
  Graph --> KB[KBService<br/>BM25 + vectors + taxonomy]
  KB --> DB[(SQLite)]
  KB --> VS[(Chroma)]
  Graph --> Bus[EventBus]
  Bus --> DB
  Bus -->|SSE| UI
```

The agent graph is `sanitize -> analyze_jd -> plan -> retrieve_evidence -> research_company -> gap_analysis -> draft -> verify -> (revise -> verify)* -> finalize`. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Testing

```bash
make test-unit     # unit, API, and graph tests with coverage
make e2e           # Playwright end-to-end tests (headless)
make e2e-headed    # same, with a visible browser and slow motion
make eval          # golden-set evals; fails below 100% in mock mode
make verify        # lint, typecheck, test-unit, e2e, eval
```

See [docs/TESTING.md](docs/TESTING.md).

## Troubleshooting

- **`python3.11: command not found`:** install Python 3.11 (`brew install python@3.11`) or run `make setup PYTHON=python3.12`.
- **Port 8000 in use:** stop the other process, or run `.venv/bin/python -m uvicorn app.main:app --port 8001`.
- **E2E port 8765 in use:** set `E2E_PORT=8766`.
- **Playwright says the browser executable is missing:** run `.venv/bin/python -m playwright install chromium`.
- **Search results look wrong after switching providers:** `make reset`, then re-seed or re-upload.
- **Startup error "LLM_PROVIDER=openai requires OPENAI_API_KEY":** you set `LLM_PROVIDER=openai` without a key; add it or switch back to `mock`.

## Project layout

```
app/          FastAPI app: api/, agent/ (graph + nodes), kb/, llm/, export/, web_research/, templates/, static/
data/         taxonomy, pricing, fictional samples; runtime/ holds your local DB (gitignored)
evals/        golden.yaml and the eval runner
tests/        unit/, api/, graph/, e2e/ (Playwright)
docs/         architecture, testing, screenshots, final report
```
