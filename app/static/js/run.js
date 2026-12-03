// Run page: driven by SSE events, then a final GET /api/runs/{id}.
import { api, byTestId, chip, el, MODE_LABELS, toast, withBusy } from "./common.js";

const root = document.getElementById("run-root");
const runId = root.dataset.runId;
const draftBox = byTestId("draft-output");
const CIRC = 2 * Math.PI * 52;
let run = null;
let artifact = null;
let currentTarget = null;
let factSkill = null;
let rating = null;

function step(node) {
  return document.querySelector(`[data-testid="timeline-step"][data-node="${node}"]`);
}

function setStep(node, state) {
  const li = step(node);
  if (!li) return;
  if (state === "skipped" && li.dataset.state === "done") return;
  li.dataset.state = state;
  li.querySelector(".state").textContent = state;
  if (state === "done") li.dataset.runs = String(Number(li.dataset.runs) + 1);
}

function setStatus(status) {
  const pill = byTestId("run-status");
  pill.textContent = status;
  pill.dataset.status = status;
}

function setScore(score) {
  const v = byTestId("match-score");
  if (score === null || score === undefined) { v.textContent = "–"; return; }
  v.textContent = String(Math.round(score));
  document.getElementById("score-bar").style.strokeDashoffset = String(CIRC * (1 - Math.max(0, Math.min(100, score)) / 100));
}

function renderRequirements(coverage, missing) {
  const tbody = byTestId("requirements-table").querySelector("tbody");
  tbody.replaceChildren();
  if (!coverage.length) tbody.append(el("tr", {}, el("td", { colspan: 4, class: "muted", text: "No requirements detected." })));
  for (const c of coverage) {
    const r = c.requirement;
    tbody.append(
      el("tr", { testid: "req-row", "data-status": c.status, "data-must": r.must_have ? "true" : "false" }, [
        el("td", { text: r.text }),
        el("td", { text: r.must_have ? "Must-have" : "Nice-to-have" }),
        el("td", {}, chip(c.status, c.status)),
        el("td", { class: "small", text: c.evidence_ids.join(", ") || "–" }),
      ]),
    );
  }
  const list = byTestId("missing-skills-list");
  list.replaceChildren();
  if (!missing.length) list.append(el("li", { class: "muted", text: "No missing skills. Nice." }));
  for (const skill of missing) {
    list.append(
      el("li", { testid: "missing-skill", "data-skill": skill }, [
        chip(skill, "missing"),
        el("span", { class: "spacer" }),
        el("button", {
          class: "btn small", type: "button", testid: "btn-add-fact", "data-skill": skill, text: "I have this",
          "aria-label": `Add a confirmed fact for ${skill}`,
          onclick: () => openFactForm(skill),
        }),
      ]),
    );
  }
}

function openFactForm(skill) {
  factSkill = skill;
  document.getElementById("fact-label").textContent = `What have you actually done with ${skill}?`;
  document.getElementById("fact-form").hidden = false;
  byTestId("fact-input").focus();
}

function renderEvidence(items) {
  const box = byTestId("evidence-list");
  box.replaceChildren();
  if (!items.length) box.append(el("p", { class: "empty", text: "No evidence found. Add documents to your KB." }));
  for (const e of items) {
    box.append(
      el("div", { class: "evidence-item", testid: "evidence-item", "data-eid": e.eid, id: `ev-${e.eid}`, tabindex: "-1" }, [
        el("div", { class: "row" }, [
          el("span", { class: "cite", text: e.eid }),
          el("strong", { text: e.doc_title }),
          chip(e.doc_type),
          el("span", { class: "muted small", text: `score ${Number(e.score).toFixed(2)}` }),
        ]),
        e.heading ? el("div", { class: "muted small", text: e.heading }) : null,
        el("pre", { text: e.text }),
      ]),
    );
  }
}

function renderVerification(attempt, report) {
  const box = document.getElementById("verification-attempts");
  if (attempt === 1) box.replaceChildren();
  const section = el("div", { class: "attempt", "data-attempt": attempt }, [
    el("h3", { text: `Attempt ${attempt}: ${report.verdict} (${report.unsupported} unsupported, ${report.untagged} untagged, ${report.partial} partial)` }),
  ]);
  if (!report.claims.length) section.append(el("p", { class: "muted", text: "No factual claims found." }));
  for (const c of report.claims) {
    section.append(
      el("div", { class: "claim-row", testid: "claim-row", "data-status": c.status }, [
        chip(c.status, c.status),
        el("div", {}, [el("div", { text: c.sentence }), c.reason ? el("div", { class: "reason", text: c.reason }) : null]),
      ]),
    );
  }
  box.append(section);
}

function renderOutput() {
  if (!artifact) return;
  const cited = byTestId("toggle-citations").checked;
  draftBox.classList.remove("streaming");
  // Server-sanitized HTML (markdown-it with HTML disabled + nh3 allow-list).
  draftBox.innerHTML = cited ? artifact.html_cited : artifact.html_clean;
  draftBox.setAttribute("aria-busy", "false");
}

draftBox.addEventListener("click", (ev) => {
  const chip = ev.target.closest(".cite");
  if (!chip) return;
  const target = document.getElementById(`ev-${chip.dataset.eid}`);
  if (!target) return;
  document.querySelectorAll(".evidence-item.highlight").forEach((n) => n.classList.remove("highlight"));
  target.classList.add("highlight");
  target.scrollIntoView({ behavior: "smooth", block: "center" });
  target.focus({ preventScroll: true });
});

byTestId("toggle-citations").addEventListener("change", renderOutput);

function enableActions() {
  for (const fmt of ["docx", "pdf", "md"]) {
    const a = byTestId(`btn-export-${fmt}`);
    a.href = `/api/runs/${runId}/export?format=${fmt}&variant=clean`;
    a.removeAttribute("aria-disabled");
  }
  byTestId("btn-save-tracker").disabled = false;
  byTestId("toggle-citations").disabled = false;
}

async function finalize(failedMessage) {
  try {
    run = await api(`/api/runs/${runId}`);
  } catch (e) {
    toast(e.message, "error");
    return;
  }
  setStatus(run.status);
  header(run);
  byTestId("revision-count").textContent = String(run.revisions || 0);
  byTestId("verification-status").textContent = run.verification_status || (run.status === "failed" ? "failed" : "pending");
  setScore(run.match_score);
  byTestId("btn-rerun").disabled = false;
  if (run.status === "failed") {
    const banner = document.getElementById("error-banner");
    banner.textContent = `This run failed: ${failedMessage || run.error || "unknown error"}. You can re-run it or start a new application.`;
    banner.hidden = false;
    draftBox.setAttribute("aria-busy", "false");
    return;
  }
  artifact = run.artifact;
  renderOutput();
  enableActions();
}

function header(data) {
  document.getElementById("run-title").textContent = data.job_title || "Application run";
  document.getElementById("run-subtitle").textContent =
    `${MODE_LABELS[data.mode] || data.mode}${data.company ? " for " + data.company : ""} · provider ${data.provider}`;
}

function connect() {
  const es = new EventSource(`/api/runs/${runId}/events`);
  const on = (type, fn) => es.addEventListener(type, (ev) => fn(JSON.parse(ev.data)));
  on("run_started", () => setStatus("running"));
  on("step_started", (d) => {
    setStep(d.node, "running");
    if (d.node === "draft" || d.node === "revise") {
      currentTarget = d.node;
      draftBox.classList.add("streaming");
      draftBox.textContent = "";
    }
  });
  on("step_finished", (d) => setStep(d.node, "done"));
  on("step_skipped", (d) => setStep(d.node, "skipped"));
  on("injection", () => { byTestId("injection-banner").hidden = false; });
  on("requirements", (d) => { renderRequirements(d.coverage, d.missing); setScore(d.match_score); });
  on("evidence", (d) => renderEvidence(d.items));
  on("token", (d) => {
    if (d.target !== currentTarget) { currentTarget = d.target; draftBox.textContent = ""; }
    draftBox.append(document.createTextNode(d.text));
  });
  on("verification", (d) => {
    renderVerification(d.attempt, d.report);
    byTestId("revision-count").textContent = String(d.attempt - 1);
  });
  on("run_finished", () => { es.close(); finalize(); });
  on("run_failed", (d) => {
    es.close();
    if (d.node) setStep(d.node, "failed");
    finalize(d.error);
  });
  es.onerror = () => {
    if (es.readyState === EventSource.CLOSED) toast("Lost connection to the live stream. Reload to resume.", "error");
  };
}

byTestId("btn-save-fact").addEventListener("click", async () => {
  const text = byTestId("fact-input").value.trim();
  if (!factSkill || text.length < 5) return toast("Write the fact first (at least a few words).", "error");
  try {
    await withBusy(byTestId("btn-save-fact"), () => api("/api/kb/facts", { method: "POST", json: { skill: factSkill, text } }), "Saving…");
    toast(`Saved a confirmed fact for ${factSkill}. Re-run to see the new score.`, "success");
    document.getElementById("fact-form").hidden = true;
    byTestId("fact-input").value = "";
    byTestId("btn-rerun").disabled = false;
    byTestId("btn-rerun").classList.add("primary");
  } catch (e) { toast(e.message, "error"); }
});

document.getElementById("btn-cancel-fact").addEventListener("click", () => {
  document.getElementById("fact-form").hidden = true;
});

byTestId("btn-rerun").addEventListener("click", async () => {
  try {
    const r = await withBusy(byTestId("btn-rerun"), () => api(`/api/runs/${runId}/rerun`, { method: "POST" }), "Re-running…");
    location.assign(`/runs/${r.run_id}`);
  } catch (e) { toast(e.message, "error"); }
});

byTestId("btn-save-tracker").addEventListener("click", async () => {
  try {
    await withBusy(byTestId("btn-save-tracker"), () => api("/api/applications", {
      method: "POST",
      json: { title: (run && run.job_title) || "Application", company: (run && run.company) || "", run_id: runId },
    }), "Saving…");
    toast("Saved to your application tracker.", "success");
  } catch (e) { toast(e.message, "error"); }
});

for (const r of ["up", "down"]) {
  byTestId(`feedback-${r}`).addEventListener("click", () => {
    rating = r;
    byTestId("feedback-up").setAttribute("aria-pressed", r === "up" ? "true" : "false");
    byTestId("feedback-down").setAttribute("aria-pressed", r === "down" ? "true" : "false");
  });
}

byTestId("btn-send-feedback").addEventListener("click", async () => {
  if (!rating) return toast("Choose up or down first.", "error");
  try {
    await withBusy(byTestId("btn-send-feedback"), () => api(`/api/runs/${runId}/feedback`, { method: "POST", json: { rating, comment: byTestId("feedback-comment").value } }), "Sending…");
    toast("Thanks. Your feedback will shape the style of future drafts.", "success");
  } catch (e) { toast(e.message, "error"); }
});

(async () => {
  try {
    header(await api(`/api/runs/${runId}`));
  } catch (e) {
    document.getElementById("run-subtitle").textContent = e.message;
    setStatus("not found");
    return;
  }
  connect();
})();
