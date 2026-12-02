import { api, byTestId, el, fmtDate, MODE_LABELS, toast } from "./common.js";

export function runListItem(r) {
  const score = r.match_score === null || r.match_score === undefined ? "–" : Math.round(r.match_score);
  return el("li", {}, [
    el("a", { href: `/runs/${r.id}`, class: "title", text: `${r.job_title || "Untitled role"}${r.company ? " · " + r.company : ""}` }),
    el("span", { class: "chip", text: MODE_LABELS[r.mode] || r.mode }),
    el("span", { class: `chip ${r.status}`, text: r.status }),
    el("span", { class: "muted small", text: `score ${score}` }),
    el("span", { class: "spacer" }),
    el("span", { class: "muted small", text: fmtDate(r.created_at) }),
  ]);
}

async function load() {
  const list = byTestId("recent-runs-list");
  try {
    const [docs, runs] = await Promise.all([api("/api/kb/documents"), api("/api/runs?limit=200")]);
    byTestId("stat-docs").textContent = docs.length;
    byTestId("stat-runs").textContent = runs.length;
    const scored = runs.filter((r) => typeof r.match_score === "number");
    byTestId("stat-avg-score").textContent = scored.length
      ? Math.round(scored.reduce((a, r) => a + r.match_score, 0) / scored.length)
      : "–";
    list.replaceChildren();
    if (!runs.length) {
      list.append(el("li", { class: "empty" }, ["No runs yet. ", el("a", { href: docs.length ? "/new" : "/kb", text: docs.length ? "Start your first application." : "Add your career facts first." })]));
      return;
    }
    runs.slice(0, 10).forEach((r) => list.append(runListItem(r)));
  } catch (e) {
    list.replaceChildren(el("li", { class: "error-text", text: `Could not load: ${e.message}` }));
    toast(e.message, "error");
  }
}

load();
