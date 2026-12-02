# Testing

All tests run in mock mode with no API keys and no network.

## Layers

| Layer | Location | What it covers | Command |
|---|---|---|---|
| Unit | `tests/unit/` | config, taxonomy, parsing, chunking, retrieval (RRF, MMR), vector stores, guardrails (including ReDoS), scoring, claim splitting, OpenAI provider with a stubbed client | `make test-unit` |
| API | `tests/api/` | every endpoint, SSE stream and replay, exports, rate limit, error format, CSP, pages render without inline scripts, security regressions | `make test-unit` |
| Graph | `tests/graph/` | full runs for each mode, verifier retry, pruning, injection, failures | `make test-unit` |
| E2E | `tests/e2e/` | Playwright against a real uvicorn server (E2E-01 to E2E-20) | `make e2e` |
| Evals | `evals/` | golden cases with fabrication and injection traps | `make eval` |

`make verify` runs lint, typecheck, test-unit, e2e, and eval in that order and stops at the first failure.

## E2E setup

`tests/e2e/conftest.py` starts uvicorn on port 8765 (override with `E2E_PORT`) with:

```
APP_ENV=test LLM_PROVIDER=mock VECTOR_BACKEND=memory WEB_RESEARCH=fixture
MOCK_STREAM_DELAY_MS=1 DATABASE_URL=sqlite:///./.tmp/e2e.db
```

Before every test, an autouse fixture calls `POST /api/test/reset` (that router is mounted only when `APP_ENV=test`). Tests use `data-testid` selectors and Playwright auto-waiting assertions; there are no fixed sleeps.

| ID | Test |
|---|---|
| E2E-01 | Smoke: health and provider badges, nav |
| E2E-02 | Seed samples (idempotent) |
| E2E-03 | Upload, delete, reject `.exe` |
| E2E-04 | KB debug search |
| E2E-05 | Cover letter happy path (timeline order, score, citations, verified) |
| E2E-06 | Honest gaps (missing skills never claimed) |
| E2E-07 / 07b | Verifier retry / pruning |
| E2E-08 | Prompt injection |
| E2E-09 | XSS safety |
| E2E-10 | Gap-closing loop |
| E2E-11 | DOCX, Markdown, PDF export |
| E2E-12 | Tracker |
| E2E-13 | Preferences change length |
| E2E-14 | Trace page |
| E2E-15 | Responsive (390x844) and accessibility |
| E2E-16 | Validation and failed runs |
| E2E-17 | Evals page at 100% |
| E2E-18 | Proposal, recruiter message, tailored CV, interview prep |
| E2E-19 | Screenshots (marker `screenshots`, run with `make screenshots`) |
| E2E-20 | SSE reconnect after reload |

On failure, traces, screenshots, and videos are written to `tests/e2e/artifacts/`. Open a trace with:

```bash
.venv/bin/python -m playwright show-trace tests/e2e/artifacts/<test>/trace.zip
```

Watch the tests run in a real browser:

```bash
make e2e-headed
```

## Test scenarios

When `APP_ENV=test`, a run may carry `options.test_scenario` (the New application page sends `?scenario=` from its URL):

- `fabricate_first_draft`: the first draft contains an unsupported claim; the verifier must catch it and the revision must remove it.
- `fabricate_always`: every draft fabricates; the run ends `pruned` after 2 revisions.
- `slow`: adds delay between nodes (used for SSE reconnect).
- `fail_node:<node>`: raises inside that node; the run ends `failed` with a readable message.

## Evals

`evals/golden.yaml` defines cases with expected score ranges, required missing skills, forbidden claims and text, expected verification status, and word limits. `make eval` writes `evals/report.json` and `evals/report.md`. In mock mode it exits non-zero below a 100% pass rate. Faithfulness is `1 - (unsupported + untagged claims) / factual claims` over all drafted outputs.

## Coverage

`make test-unit` prints coverage for `app/`. The target is at least 80% for `app/agent`, `app/kb`, and `app/llm`.

## Note for Cursor's agent sandbox

Inside Cursor's command sandbox, Playwright can detect the wrong CPU architecture and look for an x64 browser on Apple Silicon. Run E2E commands from a normal terminal (or with the sandbox disabled). This does not affect regular use.
