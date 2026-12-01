const hasChromeStorage = typeof chrome !== "undefined" && Boolean(chrome.storage?.local);

const PROFILE_PRESETS = {
  default: { api: true, finance: true, pii: true, infra: true, custom: true },
  developer: { api: true, finance: false, pii: false, infra: true, custom: true },
  accounting: { api: false, finance: true, pii: true, infra: false, custom: true },
};

const DEFAULT_OPTIONS = {
  theme: "auto",
  profile: "default",
  categories: { ...PROFILE_PRESETS.default },
  customTerms: [],
  licenseToken: "",
};

async function loadOptions() {
  if (hasChromeStorage) {
    const res = await chrome.storage.local.get(DEFAULT_OPTIONS);
    return { ...DEFAULT_OPTIONS, ...res };
  }
  try {
    const raw = localStorage.getItem("maskdock_options");
    return raw ? { ...DEFAULT_OPTIONS, ...JSON.parse(raw) } : { ...DEFAULT_OPTIONS };
  } catch {
    return { ...DEFAULT_OPTIONS };
  }
}

async function saveOptions(opts) {
  if (hasChromeStorage) {
    await chrome.storage.local.set(opts);
    return;
  }
  localStorage.setItem("maskdock_options", JSON.stringify(opts));
}

function applyTheme(theme) {
  if (theme === "dark" || theme === "light") {
    document.documentElement.setAttribute("data-theme", theme);
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
}

function renderCustomTerms(terms, onRemove) {
  const container = document.getElementById("list-custom-terms");
  while (container.firstChild) container.removeChild(container.firstChild);
  terms.forEach((term, idx) => {
    const chip = document.createElement("span");
    chip.className = "md-chip";
    const span = document.createElement("span");
    span.textContent = term;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = "×";
    btn.setAttribute("aria-label", `${term} sil`);
    btn.addEventListener("click", () => onRemove(idx));
    chip.appendChild(span);
    chip.appendChild(btn);
    container.appendChild(chip);
  });
}

async function verifyLicenseUI(token) {
  const badge = document.getElementById("badge-license");
  const msg = document.getElementById("msg-license");
  if (!token || !token.trim()) {
    badge.className = "md-pill warn";
    badge.textContent = "Ücretsiz Sürüm";
    msg.textContent = "";
    return;
  }
  try {
    const mod = await import("../engine/license_verifier.js");
    const res = await mod.verifyLicenseToken(token.trim());
    if (res.valid) {
      badge.className = "md-pill";
      badge.textContent = `Pro Aktif (${res.payload?.tier || "pro"})`;
      msg.textContent = `Geçerli lisans (koltuk: ${res.payload?.seats ?? 1}).`;
    } else {
      badge.className = "md-pill crit";
      badge.textContent = "Geçersiz Lisans";
      msg.textContent = res.reason || "Doğrulama başarısız.";
    }
  } catch {
    badge.className = "md-pill warn";
    badge.textContent = "Doğrulayıcı Hazır Değil";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const state = await loadOptions();
  applyTheme(state.theme);

  const selProfile = document.getElementById("sel-profile");
  const catApi = document.getElementById("cat-api");
  const catFinance = document.getElementById("cat-finance");
  const catPii = document.getElementById("cat-pii");
  const catInfra = document.getElementById("cat-infra");
  const catCustom = document.getElementById("cat-custom");
  const inpTerm = document.getElementById("inp-custom-term");
  const btnAddTerm = document.getElementById("btn-add-term");
  const btnTheme = document.getElementById("btn-theme");
  const btnExport = document.getElementById("btn-export-policy");
  const btnImport = document.getElementById("btn-import-policy");
  const fileImport = document.getElementById("file-import-policy");
  const msgPolicy = document.getElementById("msg-policy");
  const txtLicense = document.getElementById("txt-license");
  const btnVerifyLicense = document.getElementById("btn-verify-license");

  function syncInputs() {
    selProfile.value = state.profile;
    catApi.checked = Boolean(state.categories.api);
    catFinance.checked = Boolean(state.categories.finance);
    catPii.checked = Boolean(state.categories.pii);
    catInfra.checked = Boolean(state.categories.infra);
    catCustom.checked = Boolean(state.categories.custom);
    txtLicense.value = state.licenseToken || "";
    renderCustomTerms(state.customTerms, async (idx) => {
      state.customTerms.splice(idx, 1);
      await saveOptions(state);
      syncInputs();
    });
  }

  syncInputs();
  if (state.licenseToken) await verifyLicenseUI(state.licenseToken);

  btnTheme.addEventListener("click", async () => {
    const cur = document.documentElement.getAttribute("data-theme");
    const next = cur === "dark" ? "light" : "dark";
    state.theme = next;
    applyTheme(next);
    await saveOptions(state);
  });

  selProfile.addEventListener("change", async () => {
    state.profile = selProfile.value;
    if (PROFILE_PRESETS[state.profile]) {
      state.categories = { ...PROFILE_PRESETS[state.profile] };
    }
    await saveOptions(state);
    syncInputs();
  });

  for (const [el, key] of [
    [catApi, "api"],
    [catFinance, "finance"],
    [catPii, "pii"],
    [catInfra, "infra"],
    [catCustom, "custom"],
  ]) {
    el.addEventListener("change", async () => {
      state.categories[key] = el.checked;
      await saveOptions(state);
    });
  }

  btnAddTerm.addEventListener("click", async () => {
    const term = inpTerm.value.trim();
    if (term.length < 2 || state.customTerms.includes(term)) return;
    state.customTerms.push(term);
    inpTerm.value = "";
    await saveOptions(state);
    syncInputs();
  });

  btnExport.addEventListener("click", () => {
    const policy = {
      schema: "maskdock.policy.v1",
      profile: state.profile,
      categories: state.categories,
      customTerms: state.customTerms,
      exportedAt: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(policy, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "maskdock-policy.json";
    a.click();
    URL.revokeObjectURL(url);
    msgPolicy.hidden = false;
    msgPolicy.textContent = "Politika JSON olarak dışa aktarıldı.";
  });

  btnImport.addEventListener("click", () => fileImport.click());
  fileImport.addEventListener("change", async () => {
    const f = fileImport.files?.[0];
    if (!f) return;
    try {
      const parsed = JSON.parse(await f.text());
      if (parsed.schema !== "maskdock.policy.v1") throw new Error("Geçersiz şema");
      state.profile = parsed.profile || "default";
      state.categories = { ...DEFAULT_OPTIONS.categories, ...(parsed.categories || {}) };
      state.customTerms = Array.isArray(parsed.customTerms) ? parsed.customTerms : [];
      await saveOptions(state);
      syncInputs();
      msgPolicy.hidden = false;
      msgPolicy.textContent = "Politika başarıyla içe aktarıldı.";
    } catch (err) {
      msgPolicy.hidden = false;
      msgPolicy.textContent = `İçe aktarma hatası: ${err.message}`;
    }
  });

  btnVerifyLicense.addEventListener("click", async () => {
    state.licenseToken = txtLicense.value.trim();
    await saveOptions(state);
    await verifyLicenseUI(state.licenseToken);
  });
});
