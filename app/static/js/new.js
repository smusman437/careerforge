import { api, byTestId, el, getHealth, toast, withBusy } from "./common.js";

const select = byTestId("sample-jd-select");
const errorBox = byTestId("form-error");

async function loadSamples() {
  try {
    const samples = await api("/api/samples/jds");
    for (const s of samples) select.append(el("option", { value: s.name, text: `${s.name} — ${s.title}` }));
  } catch (e) { toast(`Could not load samples: ${e.message}`, "error"); }
}

byTestId("btn-load-sample-jd").addEventListener("click", async () => {
  if (!select.value) return toast("Choose a sample first.", "error");
  try {
    const s = await api(`/api/samples/jds/${encodeURIComponent(select.value)}`);
    byTestId("jd-input").value = s.text;
    errorBox.hidden = true;
  } catch (e) { toast(e.message, "error"); }
});

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.hidden = false;
}

document.getElementById("new-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const jobText = byTestId("jd-input").value.trim();
  if (!jobText) return showError("Paste a job description first.");
  if (jobText.length > 20000) return showError("The job description is longer than 20,000 characters.");
  errorBox.hidden = true;
  const options = { company_research: byTestId("chk-company-research").checked };
  const scenario = new URLSearchParams(location.search).get("scenario");
  if (scenario) {
    const health = await getHealth();
    if (health.env === "test") options.test_scenario = scenario;
  }
  try {
    const r = await withBusy(byTestId("btn-run"), () => api("/api/runs", {
      method: "POST",
      json: {
        job_text: jobText,
        company: byTestId("company-input").value.trim() || null,
        role: byTestId("role-input").value.trim() || null,
        job_url: document.getElementById("job-url-input").value.trim() || null,
        mode: byTestId("mode-select").value,
        options: {
          ...options,
          extra_instructions: byTestId("extra-instructions").value.trim() || null,
        },
      },
    }));
    location.assign(`/runs/${r.run_id}`);
  } catch (e) {
    showError(e.message);
  }
});

loadSamples();
