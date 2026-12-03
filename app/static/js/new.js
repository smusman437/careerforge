import { api, byTestId, getHealth, withBusy } from "./common.js";

const errorBox = byTestId("form-error");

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
  const extra = byTestId("extra-instructions").value.trim();
  if (extra) options.extra_instructions = extra;
  try {
    const r = await withBusy(byTestId("btn-run"), () => api("/api/runs", {
      method: "POST",
      json: {
        job_text: jobText,
        company: byTestId("company-input").value.trim() || null,
        role: byTestId("role-input").value.trim() || null,
        job_url: document.getElementById("job-url-input").value.trim() || null,
        mode: byTestId("mode-select").value,
        options,
      },
    }), "Starting…");
    location.assign(`/runs/${r.run_id}`);
  } catch (e) {
    showError(e.message);
  }
});
