import { api, byTestId, onSubmit, toast, withBusy } from "./common.js";

const $ = (id) => document.getElementById(id);

async function load() {
  try {
    const p = await api("/api/prefs");
    byTestId("pref-name").value = p.name || "";
    byTestId("pref-years").value = p.years_experience ?? 0;
    byTestId("pref-tone").value = p.tone;
    byTestId("pref-length").value = p.length;
    byTestId("pref-address-gaps").checked = !!p.address_gaps;
    $("pref-github").value = (p.links && p.links.github) || "";
    $("pref-linkedin").value = (p.links && p.links.linkedin) || "";
  } catch (e) { toast(e.message, "error"); }
}

onSubmit("prefs-form", async () => {
  const links = {};
  if ($("pref-github").value) links.github = $("pref-github").value;
  if ($("pref-linkedin").value) links.linkedin = $("pref-linkedin").value;
  await withBusy(byTestId("btn-save-prefs"), () => api("/api/prefs", {
    method: "PUT",
    json: {
      name: byTestId("pref-name").value.trim(),
      years_experience: Number(byTestId("pref-years").value || 0),
      tone: byTestId("pref-tone").value,
      length: byTestId("pref-length").value,
      address_gaps: byTestId("pref-address-gaps").checked,
      links,
    },
  }), "Saving…");
  toast("Preferences saved", "success");
});

load();
