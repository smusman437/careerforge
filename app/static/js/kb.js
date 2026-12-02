import { api, bindCustomSelect, byTestId, chip, el, onSubmit, selectedType, syncCustomSelect, toast, withBusy } from "./common.js";

const detailRoot = document.getElementById("kb-detail-root");
if (detailRoot) {
  loadDetail(detailRoot.dataset.docId);
} else {
  initList();
}

function initList() {
  bindCustomSelect(byTestId("kb-doc-type"), document.getElementById("kb-doc-type-custom"));
  bindCustomSelect(byTestId("text-type"), document.getElementById("text-type-custom"));

  byTestId("btn-load-samples").addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    try {
      const r = await withBusy(btn, () => api("/api/kb/seed-samples", { method: "POST" }));
      toast(`Samples loaded: ${r.documents} documents, ${r.chunks} chunks`, "success");
      await refresh();
    } catch (e) {
      toast(e.message, "error");
    }
  });

  onSubmit("upload-form", async (ev) => {
    const input = byTestId("file-input");
    if (!input.files.length) throw new Error("Choose a file first.");
    const fd = new FormData();
    fd.append("file", input.files[0]);
    fd.append("doc_type", selectedType(byTestId("kb-doc-type"), document.getElementById("kb-doc-type-custom")));
    const title = document.getElementById("upload-title").value.trim();
    if (title) fd.append("title", title);
    const r = await withBusy(byTestId("btn-upload"), () => api("/api/kb/documents", { method: "POST", body: fd }));
    toast(`Uploaded "${r.title}" (${r.chunk_count} chunks)`, "success");
    ev.target.reset();
    syncCustomSelect(byTestId("kb-doc-type"), document.getElementById("kb-doc-type-custom"));
    await refresh();
  });

  onSubmit("text-form", async (ev) => {
    const r = await withBusy(byTestId("btn-add-text"), () => api("/api/kb/text", {
      method: "POST",
      json: {
        title: byTestId("text-title").value,
        doc_type: selectedType(byTestId("text-type"), document.getElementById("text-type-custom")),
        text: byTestId("text-body").value,
      },
    }));
    toast(`Added "${r.title}"`, "success");
    ev.target.reset();
    syncCustomSelect(byTestId("text-type"), document.getElementById("text-type-custom"));
    await refresh();
  });

  onSubmit("search-form", async () => {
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
              el("a", { href: `/kb/${h.document_id || ""}`, class: "title", text: h.doc_title }),
              chip(h.doc_type),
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
}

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
        el("li", { testid: "doc-row", "data-doc-title": d.title, "data-chunks": d.chunk_count, "data-doc-id": d.id }, [
          el("a", { href: `/kb/${d.id}`, class: "title", testid: "doc-link", text: d.title }),
          chip(d.doc_type),
          el("span", { class: "muted small", text: `${d.chunk_count} chunks · ${d.char_count} chars` }),
          el("span", { class: "spacer" }),
          el("a", { href: `/kb/${d.id}`, class: "btn small", testid: "btn-view-doc", text: "Open" }),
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

async function loadDetail(id) {
  const err = document.getElementById("kb-detail-error");
  try {
    const d = await api(`/api/kb/documents/${id}`);
    document.getElementById("kb-doc-title").textContent = d.title;
    document.getElementById("kb-doc-type").textContent = d.doc_type;
    document.getElementById("kb-doc-meta").textContent =
      `${d.chunk_count} chunks · ${d.char_count} characters${d.filename ? " · " + d.filename : ""}`;
    byTestId("kb-doc-text").textContent = d.text || "(No extractable text. Scanned PDFs need a text layer.)";
    const box = document.getElementById("kb-chunks");
    box.replaceChildren();
    for (const c of d.chunks) {
      box.append(
        el("article", { class: "kb-chunk", testid: "kb-chunk", "data-chunk-id": c.id }, [
          el("div", { class: "muted small", text: c.heading || `Chunk ${c.ord + 1}` }),
          el("pre", { text: c.text }),
        ]),
      );
    }
  } catch (e) {
    err.hidden = false;
    err.textContent = e.message;
    document.getElementById("kb-doc-title").textContent = "Document not found";
  }
}
