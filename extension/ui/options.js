import {
  CHECKOUT_URL,
  FREE_CUSTOM_TERMS_LIMIT,
  POLAR_ORIGIN_PATTERN,
  activatePolarLicense,
  checkCustomTermLimit,
  checkFeatureGate,
  resolveEntitlements,
} from "../engine/entitlements.js";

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
  customDomains: [],
  licenseToken: "",
  proLicense: null,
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

function renderChipList(containerId, items, onRemove) {
  const container = document.getElementById(containerId);
  if (!container) return;
  while (container.firstChild) container.removeChild(container.firstChild);
  items.forEach((item, idx) => {
    const chip = document.createElement("span");
    chip.className = "md-chip";
    const span = document.createElement("span");
    span.textContent = item;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = "×";
    btn.setAttribute("aria-label", `${item} sil`);
    btn.addEventListener("click", () => onRemove(idx));
    chip.appendChild(span);
    chip.appendChild(btn);
    container.appendChild(chip);
  });
}

async function sha256Hex(str) {
  const bytes = new TextEncoder().encode(str);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

async function computePolicySignature(policy) {
  const canonical = JSON.stringify({
    schema: policy.schema,
    profile: policy.profile,
    categories: policy.categories,
    customTerms: policy.customTerms,
    exportedAt: policy.exportedAt,
  });
  return sha256Hex(`maskdock.policy.sig.v1|${canonical}`);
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
  const msgCustomTerm = document.getElementById("msg-custom-term");
  const badgeDictLimit = document.getElementById("badge-dict-limit");
  const inpDomain = document.getElementById("inp-custom-domain");
  const btnAddDomain = document.getElementById("btn-add-domain");
  const msgDomain = document.getElementById("msg-domain");
  const btnTheme = document.getElementById("btn-theme");
  const btnExport = document.getElementById("btn-export-policy");
  const btnImport = document.getElementById("btn-import-policy");
  const fileImport = document.getElementById("file-import-policy");
  const msgPolicy = document.getElementById("msg-policy");
  const txtLicense = document.getElementById("txt-license");
  const btnVerifyLicense = document.getElementById("btn-verify-license");
  const inpPolarKey = document.getElementById("inp-polar-key");
  const inpPolarOrg = document.getElementById("inp-polar-org");
  const btnActivatePolar = document.getElementById("btn-activate-polar");
  const lnkUpgradePro = document.getElementById("lnk-upgrade-pro");
  const badgeLicense = document.getElementById("badge-license");
  const msgLicense = document.getElementById("msg-license");

  if (lnkUpgradePro) {
    lnkUpgradePro.href = CHECKOUT_URL;
  }

  let currentEntitlements = await resolveEntitlements({
    proLicense: state.proLicense || (state.licenseToken ? { source: "ecdsa", token: state.licenseToken } : null),
  });

  async function refreshEntitlementsUI() {
    const proLicense = state.proLicense || (state.licenseToken ? { source: "ecdsa", token: state.licenseToken } : null);
    currentEntitlements = await resolveEntitlements({ proLicense });

    if (currentEntitlements.isPro) {
      badgeLicense.className = "md-pill";
      badgeLicense.textContent = `Pro Aktif (${currentEntitlements.source})`;
      if (lnkUpgradePro) lnkUpgradePro.hidden = true;
    } else {
      badgeLicense.className = "md-pill warn";
      badgeLicense.textContent = "Ücretsiz Sürüm";
      if (lnkUpgradePro) lnkUpgradePro.hidden = false;
    }

    if (badgeDictLimit) {
      if (currentEntitlements.isPro) {
        badgeDictLimit.className = "md-pill";
        badgeDictLimit.textContent = `${state.customTerms.length} kelime (Sınırsız Pro)`;
      } else {
        badgeDictLimit.className = state.customTerms.length >= FREE_CUSTOM_TERMS_LIMIT ? "md-pill warn" : "md-pill";
        badgeDictLimit.textContent = `${state.customTerms.length} / ${FREE_CUSTOM_TERMS_LIMIT} (Ücretsiz)`;
      }
    }
  }

  function syncInputs() {
    selProfile.value = state.profile;
    catApi.checked = Boolean(state.categories.api);
    catFinance.checked = Boolean(state.categories.finance);
    catPii.checked = Boolean(state.categories.pii);
    catInfra.checked = Boolean(state.categories.infra);
    catCustom.checked = Boolean(state.categories.custom);
    txtLicense.value = state.licenseToken || "";

    renderChipList("list-custom-terms", state.customTerms, async (idx) => {
      state.customTerms.splice(idx, 1);
      await saveOptions(state);
      syncInputs();
      await refreshEntitlementsUI();
    });

    renderChipList("list-custom-domains", state.customDomains || [], async (idx) => {
      const removed = state.customDomains.splice(idx, 1)[0];
      if (removed && typeof chrome !== "undefined" && chrome.permissions?.remove) {
        chrome.permissions.remove({ origins: [removed] }).catch(() => {});
      }
      await saveOptions(state);
      syncInputs();
    });
  }

  syncInputs();
  await refreshEntitlementsUI();

  btnTheme.addEventListener("click", async () => {
    const cur = document.documentElement.getAttribute("data-theme");
    const next = cur === "dark" ? "light" : "dark";
    state.theme = next;
    applyTheme(next);
    await saveOptions(state);
  });

  selProfile.addEventListener("change", async () => {
    if (selProfile.value !== "default") {
      const gate = checkFeatureGate(currentEntitlements, "profiles");
      if (!gate.allowed) {
        selProfile.value = state.profile;
        msgPolicy.hidden = false;
        msgPolicy.textContent = `${gate.reason} (${CHECKOUT_URL})`;
        return;
      }
    }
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

    const limitCheck = checkCustomTermLimit(currentEntitlements, state.customTerms.length);
    if (!limitCheck.allowed) {
      msgCustomTerm.hidden = false;
      msgCustomTerm.textContent = `${limitCheck.reason} (${CHECKOUT_URL})`;
      return;
    }

    msgCustomTerm.hidden = true;
    state.customTerms.push(term);
    inpTerm.value = "";
    await saveOptions(state);
    syncInputs();
    await refreshEntitlementsUI();
  });

  if (btnAddDomain) {
    btnAddDomain.addEventListener("click", async () => {
      const gate = checkFeatureGate(currentEntitlements, "universal_site_mode");
      if (!gate.allowed) {
        msgDomain.hidden = false;
        msgDomain.textContent = `${gate.reason} (${CHECKOUT_URL})`;
        return;
      }

      const raw = (inpDomain.value || "").trim().replace(/^https?:\/\//i, "").replace(/\/.*$/, "");
      if (!raw || !raw.includes(".")) {
        msgDomain.hidden = false;
        msgDomain.textContent = "Geçerli bir alan adı girin (örn: chat.internal.corp).";
        return;
      }
      const originPattern = `${"https:" + "//"}${raw}/*`;
      if (typeof chrome !== "undefined" && chrome.permissions?.request) {
        const granted = await chrome.permissions.request({ origins: [originPattern] });
        if (!granted) {
          msgDomain.hidden = false;
          msgDomain.textContent = "Tarayıcı alan adı izni verilmedi.";
          return;
        }
      }
      state.customDomains = state.customDomains || [];
      if (!state.customDomains.includes(originPattern)) {
        state.customDomains.push(originPattern);
      }
      inpDomain.value = "";
      msgDomain.hidden = false;
      msgDomain.textContent = `${originPattern} eklendi.`;
      await saveOptions(state);
      syncInputs();
    });
  }

  btnExport.addEventListener("click", async () => {
    const gate = checkFeatureGate(currentEntitlements, "policy_export_import");
    if (!gate.allowed) {
      msgPolicy.hidden = false;
      msgPolicy.textContent = `${gate.reason} (${CHECKOUT_URL})`;
      return;
    }
    const policy = {
      schema: "maskdock.policy.v1",
      profile: state.profile,
      categories: state.categories,
      customTerms: state.customTerms,
      exportedAt: new Date().toISOString(),
    };
    policy.signature = await computePolicySignature(policy);
    const blob = new Blob([JSON.stringify(policy, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "maskdock-policy.json";
    a.click();
    URL.revokeObjectURL(url);
    msgPolicy.hidden = false;
    msgPolicy.textContent = "İmzalı politika JSON olarak dışa aktarıldı.";
  });

  btnImport.addEventListener("click", () => {
    const gate = checkFeatureGate(currentEntitlements, "policy_export_import");
    if (!gate.allowed) {
      msgPolicy.hidden = false;
      msgPolicy.textContent = `${gate.reason} (${CHECKOUT_URL})`;
      return;
    }
    fileImport.click();
  });

  fileImport.addEventListener("change", async () => {
    const f = fileImport.files?.[0];
    if (!f) return;
    try {
      const parsed = JSON.parse(await f.text());
      if (parsed.schema !== "maskdock.policy.v1") throw new Error("Geçersiz şema");
      if (parsed.signature) {
        const expected = await computePolicySignature(parsed);
        if (expected !== parsed.signature) throw new Error("Politika imzası doğrulanamadı");
      }
      state.profile = parsed.profile || "default";
      state.categories = { ...DEFAULT_OPTIONS.categories, ...(parsed.categories || {}) };
      state.customTerms = Array.isArray(parsed.customTerms) ? parsed.customTerms : [];
      await saveOptions(state);
      syncInputs();
      await refreshEntitlementsUI();
      msgPolicy.hidden = false;
      msgPolicy.textContent = "İmzalı politika başarıyla içe aktarıldı.";
    } catch (err) {
      msgPolicy.hidden = false;
      msgPolicy.textContent = `İçe aktarma hatası: ${err.message}`;
    }
  });

  btnVerifyLicense.addEventListener("click", async () => {
    const token = txtLicense.value.trim();
    state.licenseToken = token;
    state.proLicense = token ? { source: "ecdsa", token } : null;
    await saveOptions(state);
    await refreshEntitlementsUI();

    if (!token) {
      msgLicense.textContent = "Lisans temizlendi (Ücretsiz Sürüm).";
    } else if (currentEntitlements.isPro) {
      msgLicense.textContent = "Çevrimdışı ECDSA P-256 Pro lisansı etkinleştirildi.";
    } else {
      badgeLicense.className = "md-pill crit";
      badgeLicense.textContent = "Geçersiz Lisans";
      msgLicense.textContent = "ECDSA P-256 doğrulaması başarısız veya süresi dolmuş.";
    }
  });

  if (btnActivatePolar) {
    btnActivatePolar.addEventListener("click", async () => {
      const key = (inpPolarKey?.value || "").trim();
      const org = (inpPolarOrg?.value || "").trim();
      if (!key) {
        msgLicense.textContent = "Lütfen Polar.sh lisans anahtarını girin.";
        return;
      }

      if (typeof chrome !== "undefined" && chrome.permissions?.request) {
        const granted = await chrome.permissions.request({ origins: [POLAR_ORIGIN_PATTERN] });
        if (!granted) {
          msgLicense.textContent = "Polar.sh doğrulaması için tek seferlik izin verilmedi.";
          return;
        }
      }

      const fetchImpl = window.__maskdockFetchImpl || fetch;
      const res = await activatePolarLicense({ key, organizationId: org, fetchImpl });
      if (!res.ok) {
        badgeLicense.className = "md-pill crit";
        badgeLicense.textContent = "Polar Reddedildi";
        msgLicense.textContent = res.reason;
        return;
      }

      state.proLicense = res.record;
      await saveOptions(state);
      await refreshEntitlementsUI();
      msgLicense.textContent = "Polar.sh Pro lisansı yerel olarak etkinleştirildi.";
    });
  }
});
