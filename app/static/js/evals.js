import { api, byTestId, el, toast } from "./common.js";

function render(report) {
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
        el("td", {}, el("span", { class: `chip ${c.pass ? "strong" : c.skipped ? "" : "missing"}`, text: result })),
        el("td", { text: c.metrics.match_score ?? "–" }),
        el("td", { text: c.metrics.verification_status ?? "–" }),
        el("td", { class: "small", text: c.failures.join("; ") || (c.metrics.words !== undefined ? `${c.metrics.words} words` : "") }),
      ]),
    );
  }
}

byTestId("btn-run-evals").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  btn.textContent = "Running…";
  try {
    render(await api("/api/evals/run", { method: "POST" }));
    toast("Evals finished", "success");
  } catch (e) { toast(e.message, "error"); }
  btn.disabled = false;
  btn.textContent = "Run evals";
});

api("/api/evals/latest").then(render).catch(() => {});
