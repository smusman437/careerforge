// Shared helpers: API calls, safe DOM building, toasts, nav, theme, health badge.

export async function api(path, opts = {}) {
  const init = { ...opts, headers: { ...(opts.headers || {}) } };
  if (opts.json !== undefined) {
    init.body = JSON.stringify(opts.json);
    init.headers["Content-Type"] = "application/json";
    delete init.json;
  }
  const res = await fetch(path, init);
  const type = res.headers.get("content-type") || "";
  const body = type.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const msg = body && body.error ? body.error.message : `Request failed (${res.status})`;
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return body;
}

/** Build an element. Text is always set with textContent (never innerHTML). */
export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "text") node.textContent = v;
    else if (k === "class") node.className = v;
    else if (k === "testid") node.dataset.testid = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of [].concat(children)) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

export function byTestId(id, root = document) {
  return root.querySelector(`[data-testid="${id}"]`);
}

export function chip(text, extra = "") {
  return el("span", { class: `chip ${extra}`.trim(), text });
}

export function setBusy(btn, on) {
  if (!btn) return;
  btn.disabled = on;
  btn.setAttribute("aria-busy", on ? "true" : "false");
}

let busyDepth = 0;

function busyLayer() {
  return document.getElementById("app-busy");
}

export function startBusy(message = "Working…") {
  busyDepth += 1;
  const layer = busyLayer();
  const label = document.getElementById("app-busy-label");
  if (label && message) label.textContent = message;
  if (layer) {
    layer.hidden = false;
    layer.setAttribute("aria-hidden", "false");
  }
  document.body.classList.add("is-busy");
  document.body.setAttribute("aria-busy", "true");
  const header = document.querySelector(".site-header");
  const main = document.getElementById("main");
  if (header) header.inert = true;
  if (main) main.inert = true;
}

export function stopBusy() {
  busyDepth = Math.max(0, busyDepth - 1);
  if (busyDepth > 0) return;
  const layer = busyLayer();
  if (layer) {
    layer.hidden = true;
    layer.setAttribute("aria-hidden", "true");
  }
  document.body.classList.remove("is-busy");
  document.body.removeAttribute("aria-busy");
  const header = document.querySelector(".site-header");
  const main = document.getElementById("main");
  if (header) header.inert = false;
  if (main) main.inert = false;
}

export async function withBusy(btn, fn, label) {
  const prev = btn ? btn.textContent : "";
  const message = label || (btn && btn.textContent ? `${btn.textContent.replace(/…$/, "").trim()}…` : "Working…");
  setBusy(btn, true);
  if (btn && label) btn.textContent = label;
  startBusy(message);
  try {
    return await fn();
  } finally {
    stopBusy();
    setBusy(btn, false);
    if (btn && label) btn.textContent = prev;
  }
}

export function syncCustomSelect(select, input) {
  const custom = select.value === "__custom__";
  input.hidden = !custom;
  input.required = custom;
}

export function bindCustomSelect(select, input) {
  const sync = () => syncCustomSelect(select, input);
  select.addEventListener("change", sync);
  sync();
}

export function selectedType(select, input) {
  if (select.value !== "__custom__") return select.value;
  const v = (input.value || "").trim().toLowerCase().replace(/[\s-]+/g, "_");
  if (!/^[a-z][a-z0-9_]{0,39}$/.test(v)) {
    throw new Error("Custom type must start with a letter and use letters, numbers, or underscores.");
  }
  return v;
}

export function onSubmit(id, handler) {
  document.getElementById(id).addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      await handler(ev);
    } catch (e) {
      toast(e.message, "error");
    }
  });
}

export function toast(message, kind = "info") {
  const box = document.getElementById("toasts");
  const t = el("div", { class: `toast ${kind}`, testid: "toast", "data-kind": kind, role: kind === "error" ? "alert" : "status", text: message });
  box.append(t);
  setTimeout(() => t.remove(), 6000);
}

export function fmtDate(iso) {
  if (!iso) return "";
  try { return new Date(iso).toLocaleString(); } catch { return iso; }
}

export const MODE_LABELS = {
  cover_letter: "Cover letter", tailored_cv: "Tailored CV", proposal: "Freelance proposal",
  recruiter_message: "Recruiter message", interview_prep: "Interview prep", gap_analysis: "Gap analysis",
};

export const STATUS_LABELS = {
  saved: "Saved", applied: "Applied", interviewing: "Interviewing", offer: "Offer", rejected: "Rejected",
};

let healthPromise = null;
export function getHealth() {
  if (!healthPromise) healthPromise = api("/api/health");
  return healthPromise;
}

function initTheme() {
  const stored = localStorage.getItem("cf-theme");
  if (stored) document.documentElement.dataset.theme = stored;
  const btn = byTestId("theme-toggle");
  const sync = () => {
    const dark = document.documentElement.dataset.theme === "dark" ||
      (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    btn.setAttribute("aria-pressed", dark ? "true" : "false");
    btn.textContent = dark ? "Light" : "Dark";
  };
  btn.addEventListener("click", () => {
    const next = btn.getAttribute("aria-pressed") === "true" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("cf-theme", next);
    sync();
  });
  sync();
}

function initNav() {
  const btn = byTestId("nav-menu-button");
  const nav = document.getElementById("main-nav");
  btn.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  });
}

async function initHealth() {
  const hb = byTestId("health-badge");
  const pb = byTestId("provider-badge");
  try {
    const h = await getHealth();
    hb.textContent = h.status;
    hb.classList.add("ok");
    pb.textContent = h.provider;
    pb.title = `LLM provider: ${h.provider}; vectors: ${h.vector_backend}`;
  } catch {
    hb.textContent = "down";
    hb.classList.add("bad");
    pb.textContent = "unknown";
  }
}

initTheme();
initNav();
initHealth();
