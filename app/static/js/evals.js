import { api, byTestId, chip, el, fmtDate, MODE_LABELS, toast, withBusy } from "./common.js";

function renderLive(runs) {
  const done = runs.filter((r) => r.status === "succeeded");
  const scored = done.filter((r) => typeof r.match_score === "number");
  const verified = done.filter((r) => r.verification_status && String(r.verification_status).startsWith("verified"));
  document.getElementById("live-run-count").textContent = String(runs.length);
  document.getElementById("live-avg-score").textContent = scored.length
    ? String(Math.round(scored.reduce((a, r) => a + r.match_score, 0) / scored.length))
    : "–";
  document.getElementById("live-verified").textContent = done.length ? `${verified.length} / ${done.length}` : "–";
  document.getElementById("live-avg-rev").textContent = done.length
    ? String((done.reduce((a, r) => a + (r.revisions || 0), 0) / done.length).toFixed(2))
    : "–";
  const tokens = runs.reduce((a, r) => a + (r.tokens_in || 0) + (r.tokens_out || 0), 0);
  const cost = runs.reduce((a, r) => a + Number(r.cost_usd || 0), 0);
  document.getElementById("live-tokens").textContent = String(tokens);
  document.getElementById("live-cost").textContent = `$${cost.toFixed(4)}`;
  const rows = document.getElementById("live-run-rows");
  rows.replaceChildren();
  if (!runs.length) {
    rows.append(el("tr", {}, el("td", { colspan: 6, class: "empty", text: "No applications yet. Run one from a real job post, then scores will show here." })));
    return;
  }
  for (const r of runs.slice(0, 25)) {
    const title = `${r.job_title || "Untitled"}${r.company ? " · " + r.company : ""}`;
    rows.append(
      el("tr", { testid: "eval-live-row", "data-run-id": r.id }, [
        el("td", {}, el("a", { href: `/runs/${r.id}`, text: title })),
        el("td", {}, chip(MODE_LABELS[r.mode] || r.mode)),
        el("td", {}, chip(r.status, r.status)),
        el("td", { text: typeof r.match_score === "number" ? String(Math.round(r.match_score)) : "–" }),
        el("td", { text: r.verification_status || "–" }),
        el("td", { class: "muted small", text: fmtDate(r.created_at) }),
      ]),
    );
  }
}

function renderSuite(report) {
  const s = report.summary;
  byTestId("eval-pass-rate").textContent = `${Math.round(s.pass_rate * 100)}%`;
  document.getElementById("eval-faithfulness").textContent = String(s.faithfulness);
  document.getElementById("eval-avg-score").textContent = s.avg_match_score ?? "–";
  document.getElementById("eval-avg-rev").textContent = String(s.avg_revisions);
  document.getElementById("eval-latency").textContent = `${s.latency_p50_s}s / ${s.latency_p95_s}s`;
  document.getElementById("eval-cost").textContent = `${s.total_tokens} / $${Number(s.total_cost_usd).toFixed(4)}`;
  const rows = document.getElementById("eval-rows");
  rows.replaceChildren();
  for (const c of report.cases) {
    const result = c.skipped ? "skipped" : c.pass ? "pass" : "fail";
    rows.append(
      el("tr", { testid: "eval-case-row", "data-case": c.id, "data-pass": c.skipped ? "skipped" : String(c.pass) }, [
        el("td", { text: c.id }),
        el("td", {}, chip(result, c.pass ? "strong" : c.skipped ? "" : "missing")),
        el("td", { text: c.metrics.match_score ?? "–" }),
        el("td", { text: c.metrics.verification_status ?? "–" }),
        el("td", { class: "small", text: c.failures.join("; ") || (c.metrics.words !== undefined ? `${c.metrics.words} words` : "") }),
      ]),
    );
  }
}

byTestId("btn-run-evals").addEventListener("click", async (ev) => {
  try {
    renderSuite(await withBusy(ev.currentTarget, () => api("/api/evals/run", { method: "POST" }), "Running…"));
    toast("Quality suite finished", "success");
  } catch (e) {
    toast(e.message, "error");
  }
});

api("/api/runs?limit=200").then(renderLive).catch(() => {
  document.getElementById("live-run-rows").replaceChildren(
    el("tr", {}, el("td", { colspan: 6, class: "error-text", text: "Could not load your runs." })),
  );
});
api("/api/evals/latest").then(renderSuite).catch(() => {});
