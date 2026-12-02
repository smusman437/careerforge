import { api, byTestId, el, toast } from "./common.js";

const runId = document.getElementById("trace-root").dataset.runId;

async function load() {
  let t;
  try {
    t = await api(`/api/runs/${runId}/trace`);
  } catch (e) {
    toast(e.message, "error");
    document.getElementById("trace-rows").replaceChildren(el("tr", {}, el("td", { colspan: 7, class: "error-text", text: e.message })));
    return;
  }
  byTestId("trace-provider").textContent = t.provider;
  byTestId("trace-tokens").textContent = `${t.tokens_in} / ${t.tokens_out}`;
  byTestId("trace-cost").textContent = `$${Number(t.cost_usd).toFixed(4)}`;
  document.getElementById("trace-duration").textContent = t.total_duration_ms === null ? "–" : `${t.total_duration_ms} ms`;
  document.getElementById("trace-verification").textContent = `${t.verification_status || t.status} (${t.revisions} revisions)`;
  document.getElementById("trace-flags").textContent = t.injection_flags.length ? t.injection_flags.join(", ") : "none";
  const max = Math.max(1, ...t.nodes.map((n) => n.duration_ms));
  const rows = document.getElementById("trace-rows");
  rows.replaceChildren();
  for (const n of t.nodes) {
    const fill = el("div", { class: "bar-fill" });
    fill.style.width = `${Math.max(2, (n.duration_ms / max) * 100)}%`;
    rows.append(
      el("tr", { testid: "trace-node-row", "data-node": n.node, "data-duration-ms": n.duration_ms }, [
        el("td", { text: n.node }),
        el("td", {}, el("span", { class: "chip", text: n.state })),
        el("td", { text: n.runs }),
        el("td", { text: `${n.duration_ms} ms` }),
        el("td", {}, el("div", { class: "bar-track", "aria-hidden": "true" }, fill)),
        el("td", { text: `${n.tokens_in} / ${n.tokens_out}` }),
        el("td", { class: "small", text: n.summary || "" }),
      ]),
    );
  }
  const evs = document.getElementById("trace-events");
  evs.replaceChildren();
  for (const e of t.events) {
    evs.append(el("li", {}, [
      el("span", { class: "chip", text: `#${e.seq}` }),
      el("strong", { text: e.type }),
      el("span", { class: "muted", text: e.node || "" }),
      el("span", { class: "spacer" }),
      el("span", { class: "muted small", text: new Date(e.ts).toLocaleTimeString() }),
    ]));
  }
  const tokenCount = Object.values(t.token_events).reduce((a, b) => a + b, 0);
  if (tokenCount) evs.append(el("li", { class: "muted", text: `${tokenCount} streamed token events not shown.` }));
}

load();
