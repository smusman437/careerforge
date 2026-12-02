# Architecture

## Components

| Layer | Module | Responsibility |
|---|---|---|
| Web | `app/main.py`, `app/api/*`, `app/ui/pages.py` | FastAPI app factory, REST + SSE endpoints, Jinja pages, CSP and error middleware |
| Agent | `app/agent/graph.py`, `app/agent/nodes/*` | LangGraph `StateGraph` with 10 nodes and two conditional edges |
| Runner | `app/agent/runner.py` | Creates runs, executes the graph as a background task, records tokens and cost |
| Events | `app/agent/events.py` | `EventBus`: persist each event to `run_events`, then publish to SSE subscribers |
| Knowledge base | `app/kb/*` | Parsing, chunking, taxonomy, BM25, vector store (Chroma or in-memory), hybrid retrieval |
| LLM | `app/llm/*` | `LLMProvider` protocol, deterministic mock, OpenAI implementation |
| Safety | `app/agent/guardrails.py`, `app/render.py` | Prompt-injection neutralization, sanitized Markdown rendering |
| Exports | `app/export/*` | DOCX, PDF, Markdown |
| Evals | `evals/runner.py` | Golden-set runner in an isolated temporary context |

## Agent graph

```mermaid
flowchart TD
  S([start]) --> sanitize
  sanitize --> analyze_jd
  analyze_jd --> plan
  plan --> retrieve_evidence
  retrieve_evidence --> research_company
  research_company --> gap_analysis
  gap_analysis -->|mode = gap_analysis| finalize
  gap_analysis -->|other modes| draft
  draft --> verify
  verify -->|pass| finalize
  verify -->|fail and revisions < MAX_REVISIONS| revise
  verify -->|fail and revisions = MAX_REVISIONS| finalize
  revise --> verify
  finalize --> E([end])
```

- **sanitize:** strips control characters, caps length, flags and neutralizes injection patterns, wraps the job post in `<untrusted_job_post>` tags.
- **analyze_jd:** structured extraction (role, company, seniority, must/nice requirements with taxonomy skill terms).
- **plan:** builds one retrieval query per requirement, expanded with taxonomy aliases.
- **retrieve_evidence:** hybrid search per requirement; deduplicated evidence gets stable ids `E1..En`.
- **research_company:** optional; fixture, Tavily, or skipped. Research text is context only, never evidence.
- **gap_analysis:** deterministic coverage and score (`app/agent/scoring.py`).
- **draft:** streams tokens; every factual sentence must end with evidence tags.
- **verify:** deterministic checks (untagged sentences, numbers not in evidence, missing skills claimed, skills absent from the KB), then the entailment judge.
- **revise:** rewrites only the failing sentences using the verifier's reasons.
- **finalize:** prunes anything still unsupported, renders clean and cited HTML (sanitized), stores the artifact, emits `step_skipped` for nodes that never ran.

Verification status is one of `verified`, `verified_after_revision`, `pruned`, or `skipped` (gap-analysis mode).

## Sequence of a run

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI
  participant R as Runner
  participant G as Graph
  participant E as EventBus
  participant D as SQLite
  B->>A: POST /api/runs
  A->>R: create_run + start (background task)
  A-->>B: 201 {run_id}
  B->>A: GET /api/runs/{id}/events (SSE)
  A->>E: subscribe + replay history
  R->>G: ainvoke(state)
  loop each node
    G->>E: step_started / token / requirements / evidence / verification / step_finished
    E->>D: insert run_events row
    E-->>A: publish
    A-->>B: SSE event (id = seq)
  end
  R->>D: update run (status, score, tokens, cost)
  R->>E: run_finished
  A-->>B: run_finished, stream closes
  B->>A: GET /api/runs/{id}
  A-->>B: run + sanitized html_clean / html_cited
```

If the browser disconnects, it reconnects with `Last-Event-ID` (or `?lastEventId=`) and the server replays persisted events after that sequence number.

## Data flow and storage

- `documents`, `chunks`: KB text and metadata. Vectors live in Chroma (`data/runtime/chroma`) or, with `VECTOR_BACKEND=memory`, in numpy arrays persisted to SQLite.
- `runs`: inputs (`job_text`, `mode`, `options`), outputs (score, verification status, revisions), usage (tokens, cost).
- `run_events`: ordered event log; the run page and trace page are rebuilt from it.
- `artifacts`: clean and cited text plus sanitized HTML.
- `applications`, `prefs`, `feedback`.

## Retrieval

1. Query is expanded with taxonomy aliases.
2. BM25 (rank-bm25) over chunk text and vector search (cosine) each return candidates.
3. Reciprocal Rank Fusion (k = 60) merges the lists.
4. MMR (lambda = 0.7) diversifies the top results.
5. Scores are normalized to (0, 1].

## Safety

- Job text is never trusted: injection patterns are flagged and replaced, and prompts tell the model the wrapped text is data, not instructions.
- Rendering uses markdown-it with HTML disabled, then nh3 with a small tag allow-list (no links, images, or event attributes). Only server-sanitized HTML is ever assigned to `innerHTML`.
- CSP: `default-src 'self'; script-src 'self'; frame-ancestors 'none'`. No inline scripts or styles.
- Uploads: filename sanitized to a basename, MIME and extension checked, size capped (`MAX_UPLOAD_MB`).
- Run creation is rate limited per IP (`RATE_LIMIT_RUNS_PER_HOUR`).

## Mock provider

The mock provider is deterministic and needs no network. It receives a structured `context` argument from each node (evidence, coverage, prefs, mode), composes drafts only from evidence sentences, and uses hashing-trick embeddings (blake2b). Test scenarios (only honored when `APP_ENV=test`) force behavior: `fabricate_first_draft`, `fabricate_always`, `slow`, `fail_node:<node>`.
