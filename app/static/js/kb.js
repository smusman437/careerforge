import { api, byTestId, el, toast } from "./common.js";

async function refresh() {
  const list = byTestId("doc-list");
  try {
    const docs = await api("/api/kb/documents");
    list.replaceChildren();
    if (!docs.length) {
      list.append(el("li", { class: "empty", text: "No documents yet. Upload your CV and projects, or load the sample data." }));
      return;
    }
    for (const d of docs) {
      list.append(
        el("li", { testid: "doc-row", "data-doc-title": d.title, "data-chunks": d.chunk_count }, [
          el("span", { class: "title", text: d.title }),
          el("span", { class: "chip", text: d.doc_type }),
          el("span", { class: "muted small", text: `${d.chunk_count} chunks · ${d.char_count} chars` }),
          el("span", { class: "spacer" }),
          el("button", {
            class: "btn small danger", type: "button", testid: "btn-delete-doc",
            "aria-label": `Delete ${d.title}`, text: "Delete",
            onclick: async () => {
              try {
                await api(`/api/kb/documents/${d.id}`, { method: "DELETE" });
                toast(`Deleted "${d.title}"`, "success");
                refresh();
              } catch (e) { toast(e.message, "error"); }
            },
          }),
        ]),
      );
    }
  } catch (e) {
    list.replaceChildren(el("li", { class: "error-text", text: `Could not load documents: ${e.message}` }));
  }
}

function busy(btn, on) {
  btn.disabled = on;
  btn.setAttribute("aria-busy", on ? "true" : "false");
}

byTestId("btn-load-samples").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  busy(btn, true);
  try {
    const r = await api("/api/kb/seed-samples", { method: "POST" });
    toast(`Samples loaded: ${r.documents} documents, ${r.chunks} chunks`, "success");
    await refresh();
  } catch (e) { toast(e.message, "error"); }
  busy(btn, false);
});

document.getElementById("upload-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const input = byTestId("file-input");
  if (!input.files.length) return toast("Choose a file first.", "error");
  const fd = new FormData();
  fd.append("file", input.files[0]);
  fd.append("doc_type", byTestId("kb-doc-type").value);
  const title = document.getElementById("upload-title").value.trim();
  if (title) fd.append("title", title);
  const btn = byTestId("btn-upload");
  busy(btn, true);
  try {
    const r = await api("/api/kb/documents", { method: "POST", body: fd });
    toast(`Uploaded "${r.title}" (${r.chunk_count} chunks)`, "success");
    ev.target.reset();
    await refresh();
  } catch (e) { toast(`Upload failed: ${e.message}`, "error"); }
  busy(btn, false);
});

document.getElementById("text-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const btn = byTestId("btn-add-text");
  busy(btn, true);
  try {
    const r = await api("/api/kb/text", {
      method: "POST",
      json: { title: byTestId("text-title").value, doc_type: byTestId("text-type").value, text: byTestId("text-body").value },
    });
    toast(`Added "${r.title}"`, "success");
    ev.target.reset();
    await refresh();
  } catch (e) { toast(e.message, "error"); }
  busy(btn, false);
});

document.getElementById("search-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const out = byTestId("kb-search-results");
  const q = byTestId("kb-search-input").value.trim();
  out.replaceChildren(el("li", { class: "muted", text: "Searching…" }));
  try {
    const hits = await api(`/api/kb/search?q=${encodeURIComponent(q)}&k=6`);
    out.replaceChildren();
    if (!hits.length) out.append(el("li", { class: "empty", text: "No results. Add documents or try another query." }));
    for (const h of hits) {
      out.append(
        el("li", { class: "result", testid: "kb-result", "data-doc-title": h.doc_title, "data-score": h.score }, [
          el("div", { class: "row" }, [
            el("span", { class: "title", text: h.doc_title }),
            el("span", { class: "chip", text: h.doc_type }),
            el("span", { class: "muted small", text: `score ${h.score.toFixed(2)} · BM25 #${h.bm25_rank ?? "–"} · vector #${h.vector_rank ?? "–"}` }),
          ]),
          el("p", { text: (h.heading ? h.heading + " — " : "") + h.text.slice(0, 260) }),
        ]),
      );
    }
  } catch (e) {
    out.replaceChildren(el("li", { class: "error-text", text: e.message }));
  }
});

refresh();
