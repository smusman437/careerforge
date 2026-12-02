import { api, byTestId, el, toast } from "./common.js";

const STATUSES = ["saved", "applied", "interviewing", "offer", "rejected"];

async function patch(id, body, msg) {
  try {
    await api(`/api/applications/${id}`, { method: "PATCH", json: body });
    if (msg) toast(msg, "success");
    return true;
  } catch (e) {
    toast(e.message, "error");
    return false;
  }
}

function card(a) {
  const sel = el("select", { testid: "status-select", "aria-label": `Status for ${a.title}`, id: `status-${a.id}` });
  for (const s of STATUSES) sel.append(el("option", { value: s, text: s, selected: s === a.status }));
  sel.addEventListener("change", async () => {
    if (await patch(a.id, { status: sel.value }, `Moved to ${sel.value}`)) load();
  });
  const notes = el("textarea", { testid: "app-notes", "aria-label": `Notes for ${a.title}`, id: `notes-${a.id}` });
  notes.value = a.notes || "";
  notes.addEventListener("change", () => patch(a.id, { notes: notes.value }, "Notes saved"));
  const date = el("input", { type: "date", testid: "followup-date", "aria-label": `Follow-up date for ${a.title}`, id: `date-${a.id}` });
  date.value = a.follow_up_date || "";
  date.addEventListener("change", () => patch(a.id, { follow_up_date: date.value }, "Follow-up date saved"));
  return el("article", { class: "app-card", testid: "app-card", "data-title": a.title, "data-status": a.status }, [
    el("div", { class: "title", text: a.title }),
    el("div", { class: "muted small", text: a.company || "" }),
    a.run_id ? el("a", { href: `/runs/${a.run_id}`, class: "small", text: "Open run" }) : null,
    el("label", { for: `status-${a.id}`, class: "small", text: "Status" }), sel,
    el("label", { for: `notes-${a.id}`, class: "small", text: "Notes" }), notes,
    el("label", { for: `date-${a.id}`, class: "small", text: "Follow-up" }), date,
    el("div", { class: "actions" }, el("button", {
      class: "btn small danger", type: "button", testid: "btn-delete-app", text: "Delete", "aria-label": `Delete ${a.title}`,
      onclick: async () => {
        try {
          await api(`/api/applications/${a.id}`, { method: "DELETE" });
          toast("Application deleted", "success");
          load();
        } catch (e) { toast(e.message, "error"); }
      },
    })),
  ]);
}

async function load() {
  let apps;
  try {
    apps = await api("/api/applications");
  } catch (e) {
    toast(e.message, "error");
    return;
  }
  for (const col of document.querySelectorAll('[data-testid="app-column"]')) {
    const items = apps.filter((a) => a.status === col.dataset.status);
    col.querySelector(".count").textContent = String(items.length);
    const box = col.querySelector(".cards");
    box.replaceChildren(...items.map(card));
    if (!items.length) box.append(el("p", { class: "muted small", text: "Nothing here yet." }));
  }
}

const form = document.getElementById("add-app-form");
byTestId("btn-add-app").addEventListener("click", (ev) => {
  form.hidden = !form.hidden;
  ev.currentTarget.setAttribute("aria-expanded", form.hidden ? "false" : "true");
  if (!form.hidden) document.getElementById("new-app-title").focus();
});
form.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await api("/api/applications", {
      method: "POST",
      json: {
        title: document.getElementById("new-app-title").value,
        company: document.getElementById("new-app-company").value,
        url: document.getElementById("new-app-url").value || null,
      },
    });
    form.reset();
    form.hidden = true;
    toast("Application added", "success");
    load();
  } catch (e) { toast(e.message, "error"); }
});

load();
