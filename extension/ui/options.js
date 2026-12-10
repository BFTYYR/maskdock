import {
  CHECKOUT_URL,
  FREE_CUSTOM_TERMS_LIMIT,
  POLAR_ORIGIN_PATTERN,
  activatePolarLicense,
  checkCustomTermLimit,
  checkFeatureGate,
  resolveEntitlements,
} from "../engine/entitlements.js";
import { t, resolveLang } from "../engine/i18n.js";
import { buildPrivacyReceipt, renderPrivacyReceiptHtml } from "../engine/receipt.js";
import { getEffectiveTheme, syncThemeIconButton } from "./theme_icon.js";

const hasChromeStorage = typeof chrome !== "undefined" && Boolean(chrome.storage?.local);

const PROFILE_PRESETS = {
  default: { api: true, finance: true, pii: true, infra: true, crypto: true, custom: true },
  developer: { api: true, finance: false, pii: false, infra: true, crypto: true, custom: true },
  accounting: { api: false, finance: true, pii: true, infra: false, crypto: false, custom: true },
};

const DEFAULT_OPTIONS = {
  theme: "auto",
  lang: resolveLang(),
  profile: "default",
  autoRehydrate: false,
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

function renderChipList(containerId, items, onRemove, lang = "en") {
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
    btn.setAttribute("aria-label", t("ariaRemoveItem", { item }, lang));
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

function downloadBlob(content, mimeType, fileName) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  a.click();
  URL.revokeObjectURL(url);
}

document.addEventListener("DOMContentLoaded", async () => {
  const state = await loadOptions();
  let lang = resolveLang(state.lang);
  applyTheme(state.theme || "auto");

  const navTabs = Array.from(document.querySelectorAll(".md-sidebar .md-nav-link[data-tab]"));
  const tabPanels = Array.from(document.querySelectorAll(".md-cockpit [role='tabpanel'][data-tab]"));

  function activateTab(tabName) {
    const valid = navTabs.some((btn) => btn.dataset.tab === tabName) ? tabName : "rules";
    for (const btn of navTabs) {
      const isSelected = btn.dataset.tab === valid;
      btn.setAttribute("aria-selected", isSelected ? "true" : "false");
      btn.classList.toggle("active", isSelected);
    }
    for (const panel of tabPanels) {
      panel.hidden = panel.dataset.tab !== valid;
    }
  }

  navTabs.forEach((btn) => {
    btn.addEventListener("click", () => activateTab(btn.dataset.tab));
  });

  const initialHash = (window.location.hash || "").replace(/^#(?:sec-)?/, "");
  activateTab(initialHash || "rules");

  const catSwitches = {
    api: document.getElementById("sw-cat-api"),
    finance: document.getElementById("sw-cat-finance"),
    pii: document.getElementById("sw-cat-pii"),
    infra: document.getElementById("sw-cat-infra"),
    crypto: document.getElementById("sw-cat-crypto"),
    custom: document.getElementById("sw-cat-custom"),
  };

  const profBtns = [
    document.getElementById("prof-default"),
    document.getElementById("prof-developer"),
    document.getElementById("prof-accounting"),
  ];

  const inpTerm = document.getElementById("inp-custom-term");
  const btnAddTerm = document.getElementById("btn-add-term");
  const msgCustomTerm = document.getElementById("msg-custom-term");
  const msgProfile = document.getElementById("msg-profile");
  const badgeDictLimit = document.getElementById("badge-dict-limit");
  const badgeOptionalPerm = document.getElementById("badge-optional-perm");
  const inpDomain = document.getElementById("inp-custom-domain");
  const btnAddDomain = document.getElementById("btn-add-domain");
  const msgDomain = document.getElementById("msg-domain");
  const swAutoRehydrate = document.getElementById("sw-auto-rehydrate");
  const msgRules = document.getElementById("msg-rules");
  const btnLang = document.getElementById("btn-lang");
  const btnTheme = document.getElementById("btn-theme");
  const btnExport = document.getElementById("btn-export-policy");
  const btnImport = document.getElementById("btn-import-policy");
  const fileImport = document.getElementById("file-import-policy");
  const msgPolicy = document.getElementById("msg-policy");
  const btnReceiptJson = document.getElementById("btn-receipt-json");
  const btnReceiptHtml = document.getElementById("btn-receipt-html");
  const msgReceipt = document.getElementById("msg-receipt");
  const txtLicense = document.getElementById("txt-license");
  const btnVerifyLicense = document.getElementById("btn-verify-license");
  const inpPolarKey = document.getElementById("inp-polar-key");
  const inpPolarOrg = document.getElementById("inp-polar-org");
  const btnActivatePolar = document.getElementById("btn-activate-polar");
  const lnkUpgradePro = document.getElementById("lnk-upgrade-pro");
  const badgeLicense = document.getElementById("badge-license");
  const msgLicense = document.getElementById("msg-license");

  if (lnkUpgradePro) lnkUpgradePro.href = CHECKOUT_URL;

  let currentEntitlements = await resolveEntitlements({
    proLicense: state.proLicense || (state.licenseToken ? { source: "ecdsa", token: state.licenseToken } : null),
  });

  function applyI18n() {
    document.documentElement.lang = lang;
    document.title = `MaskDock — ${t("ariaSettings", {}, lang)}`;
    btnLang.textContent = lang.toUpperCase();
    btnLang.setAttribute("aria-label", t("ariaSwitchLang", {}, lang));
    btnLang.setAttribute("title", t("ariaSwitchLang", {}, lang));

    document.getElementById("opt-title").textContent = t("optTitle", {}, lang);
    document.getElementById("opt-subtitle").textContent = t("optSubtitle", {}, lang);

    document.getElementById("nav-rules").textContent = t("navRules", {}, lang);
    document.getElementById("nav-profiles").textContent = t("navProfiles", {}, lang);
    document.getElementById("nav-sites").textContent = t("navSites", {}, lang);
    document.getElementById("nav-advanced").textContent = t("navAdvanced", {}, lang);
    document.getElementById("nav-license").textContent = t("navLicense", {}, lang);

    document.getElementById("sec-rules-title").textContent = t("secRulesTitle", {}, lang);
    document.getElementById("sec-rules-desc").textContent = t("secRulesDesc", {}, lang);
    document.getElementById("lbl-rule-api").textContent = t("ruleApi", {}, lang);
    document.getElementById("desc-rule-api").textContent = t("ruleApiDesc", {}, lang);
    document.getElementById("lbl-rule-finance").textContent = t("ruleFinance", {}, lang);
    document.getElementById("desc-rule-finance").textContent = t("ruleFinanceDesc", {}, lang);
    document.getElementById("lbl-rule-pii").textContent = t("rulePii", {}, lang);
    document.getElementById("desc-rule-pii").textContent = t("rulePiiDesc", {}, lang);
    document.getElementById("lbl-rule-infra").textContent = t("ruleInfra", {}, lang);
    document.getElementById("desc-rule-infra").textContent = t("ruleInfraDesc", {}, lang);
    document.getElementById("lbl-rule-custom").textContent = t("ruleCustom", {}, lang);
    document.getElementById("desc-rule-custom").textContent = t("ruleCustomDesc", {}, lang);

    document.getElementById("sec-profiles-title").textContent = t("secProfilesTitle", {}, lang);
    document.getElementById("sec-profiles-desc").textContent = t("secProfilesDesc", {}, lang);
    renderProfileSummary();
    document.getElementById("prof-default").textContent = t("profDefault", {}, lang);
    document.getElementById("prof-developer").textContent = t("profDeveloper", {}, lang);
    document.getElementById("prof-accounting").textContent = t("profAccounting", {}, lang);

    document.getElementById("sec-dict-title").textContent = t("secDictTitle", {}, lang);
    document.getElementById("sec-dict-desc").textContent = t("secDictDesc", {}, lang);
    inpTerm.placeholder = t("phCustomTerm", {}, lang);
    btnAddTerm.textContent = t("btnAdd", {}, lang);

    document.getElementById("sec-sites-title").textContent = t("secSitesTitle", {}, lang);
    if (badgeOptionalPerm) badgeOptionalPerm.textContent = t("badgeOptionalPerm", {}, lang);
    document.getElementById("sec-sites-desc").textContent = t("secSitesDesc", {}, lang);
    inpDomain.placeholder = t("phCustomDomain", {}, lang);
    btnAddDomain.textContent = t("btnAddDomain", {}, lang);

    document.getElementById("sec-advanced-title").textContent = t("secAdvancedTitle", {}, lang);
    document.getElementById("sec-advanced-desc").textContent = t("secAdvancedDesc", {}, lang);
    document.getElementById("sec-veritas-title").textContent = t("secVeritasTitle", {}, lang);
    document.getElementById("sec-veritas-desc").textContent = t("secVeritasDesc", {}, lang);
    document.getElementById("sec-veritas-note").textContent = t("secVeritasNote", {}, lang);
    document.getElementById("sec-receipt-title").textContent = t("secReceiptTitle", {}, lang);
    document.getElementById("sec-receipt-desc").textContent = t("secReceiptDesc", {}, lang);
    btnReceiptJson.textContent = t("btnReceiptJson", {}, lang);
    btnReceiptHtml.textContent = t("btnReceiptHtml", {}, lang);
    document.getElementById("sec-policy-title").textContent = t("secPolicyTitle", {}, lang);
    document.getElementById("sec-policy-desc").textContent = t("secPolicyDesc", {}, lang);
    btnExport.textContent = t("btnExportPolicy", {}, lang);
    btnImport.textContent = t("btnImportPolicy", {}, lang);
    document.getElementById("lbl-rule-crypto").textContent = t("ruleCrypto", {}, lang);
    document.getElementById("desc-rule-crypto").textContent = t("ruleCryptoDesc", {}, lang);
    document.getElementById("lbl-auto-rehydrate").textContent = t("ruleAutoRehydrate", {}, lang);
    document.getElementById("desc-auto-rehydrate").textContent = t("ruleAutoRehydrateDesc", {}, lang);

    document.getElementById("sec-license-title").textContent = t("secLicenseTitle", {}, lang);
    document.getElementById("sec-license-desc").textContent = t("secLicenseDesc", {}, lang);
    inpPolarKey.placeholder = t("phPolarKey", {}, lang);
    inpPolarOrg.placeholder = t("phPolarOrg", {}, lang);
    btnActivatePolar.textContent = t("btnActivatePolar", {}, lang);
    txtLicense.placeholder = t("phEcdsaToken", {}, lang);
    btnVerifyLicense.textContent = t("btnVerifyEcdsa", {}, lang);
    lnkUpgradePro.textContent = t("btnUpgradePro", {}, lang);
    document.getElementById("footer-trust").textContent = t("footerTrust", {}, lang);
    syncThemeIconButton(btnTheme, lang);
  }

  async function refreshEntitlementsUI() {
    const proLicense = state.proLicense || (state.licenseToken ? { source: "ecdsa", token: state.licenseToken } : null);
    currentEntitlements = await resolveEntitlements({ proLicense });

    if (currentEntitlements.isPro) {
      badgeLicense.className = "md-pill";
      badgeLicense.textContent = t("badgeProActive", { source: currentEntitlements.source }, lang);
      if (lnkUpgradePro) lnkUpgradePro.hidden = true;
    } else {
      badgeLicense.className = "md-pill warn";
      badgeLicense.textContent = t("badgeFree", {}, lang);
      if (lnkUpgradePro) lnkUpgradePro.hidden = false;
    }

    if (badgeDictLimit) {
      if (currentEntitlements.isPro) {
        badgeDictLimit.className = "md-pill";
        badgeDictLimit.textContent = t("dictLimitPro", { count: state.customTerms.length }, lang);
      } else {
        badgeDictLimit.className = state.customTerms.length >= FREE_CUSTOM_TERMS_LIMIT ? "md-pill warn" : "md-pill";
        badgeDictLimit.textContent = t("dictLimitFree", {
          count: state.customTerms.length,
          max: FREE_CUSTOM_TERMS_LIMIT,
        }, lang);
      }
    }
  }

  function renderProfileSummary() {
    const preset = PROFILE_PRESETS[state.profile] || PROFILE_PRESETS.default;
    const names = Object.keys(preset).filter((key) => preset[key]).map((key) => t(`cat_${key}`, {}, lang));
    document.getElementById("profile-summary").textContent = t("profSummary", { list: names.join(", ") }, lang);
    const empty = document.getElementById("dict-empty");
    empty.textContent = t("dictEmpty", {}, lang);
    empty.hidden = state.customTerms.length > 0;
  }

  function syncInputs() {
    renderProfileSummary();
    for (const [key, sw] of Object.entries(catSwitches)) {
      if (sw) sw.setAttribute("aria-checked", state.categories[key] ? "true" : "false");
    }
    if (swAutoRehydrate) {
      swAutoRehydrate.setAttribute("aria-checked", state.autoRehydrate ? "true" : "false");
    }
    for (const b of profBtns) {
      b.setAttribute("aria-pressed", b.dataset.profile === state.profile ? "true" : "false");
    }
    txtLicense.value = state.licenseToken || "";

    renderChipList("list-custom-terms", state.customTerms, async (idx) => {
      state.customTerms.splice(idx, 1);
      await saveOptions(state);
      syncInputs();
      await refreshEntitlementsUI();
    }, lang);

    renderChipList("list-custom-domains", state.customDomains || [], async (idx) => {
      const removed = state.customDomains.splice(idx, 1)[0];
      if (removed && typeof chrome !== "undefined" && chrome.permissions?.remove) {
        chrome.permissions.remove({ origins: [removed] }).catch(() => {});
      }
      await saveOptions(state);
      syncInputs();
    }, lang);
  }

  applyI18n();
  syncInputs();
  await refreshEntitlementsUI();

  btnLang.addEventListener("click", async () => {
    lang = lang === "en" ? "tr" : "en";
    state.lang = lang;
    await saveOptions(state);
    applyI18n();
    syncInputs();
    await refreshEntitlementsUI();
  });

  btnTheme.addEventListener("click", async () => {
    const cur = getEffectiveTheme();
    const next = cur === "light" ? "dark" : "light";
    state.theme = next;
    applyTheme(next);
    syncThemeIconButton(btnTheme, lang);
    await saveOptions(state);
  });

  if (swAutoRehydrate) {
    swAutoRehydrate.addEventListener("click", async () => {
      const gate = checkFeatureGate(currentEntitlements, "auto_rehydrate", lang);
      if (!gate.allowed) {
        if (msgRules) {
          msgRules.hidden = false;
          msgRules.textContent = `${gate.reason} (${CHECKOUT_URL})`;
        }
        return;
      }
      if (msgRules) msgRules.hidden = true;
      state.autoRehydrate = !state.autoRehydrate;
      await saveOptions(state);
      syncInputs();
    });
  }

  for (const [key, sw] of Object.entries(catSwitches)) {
    sw?.addEventListener("click", async () => {
      state.categories[key] = !state.categories[key];
      await saveOptions(state);
      syncInputs();
    });
  }

  profBtns.forEach((btn) => {
    btn.addEventListener("click", async () => {
      const nextProf = btn.dataset.profile;
      if (nextProf !== "default") {
        const gate = checkFeatureGate(currentEntitlements, "profiles", lang);
        if (!gate.allowed) {
          if (msgProfile) {
            msgProfile.hidden = false;
            msgProfile.textContent = `${gate.reason} (${CHECKOUT_URL})`;
          }
          return;
        }
      }
      state.profile = nextProf;
      if (PROFILE_PRESETS[state.profile]) {
        state.categories = { ...PROFILE_PRESETS[state.profile] };
      }
      if (msgProfile) msgProfile.hidden = true;
      await saveOptions(state);
      syncInputs();
    });
  });

  btnAddTerm.addEventListener("click", async () => {
    const term = inpTerm.value.trim();
    if (term.length < 2 || state.customTerms.includes(term)) return;

    const limitCheck = checkCustomTermLimit(currentEntitlements, state.customTerms.length, lang);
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

  btnAddDomain.addEventListener("click", async () => {
    const gate = checkFeatureGate(currentEntitlements, "universal_site_mode", lang);
    if (!gate.allowed) {
      msgDomain.hidden = false;
      msgDomain.textContent = `${gate.reason} (${CHECKOUT_URL})`;
      return;
    }

    const raw = (inpDomain.value || "").trim().replace(/^https?:\/\//i, "").replace(/\/.*$/, "");
    if (!raw || !raw.includes(".")) {
      msgDomain.hidden = false;
      msgDomain.textContent = t("msgDomainInvalid", {}, lang);
      return;
    }
    const originPattern = `${"https:" + "//"}${raw}/*`;
    if (typeof chrome !== "undefined" && chrome.permissions?.request) {
      const granted = await chrome.permissions.request({ origins: [originPattern] });
      if (!granted) {
        msgDomain.hidden = false;
        msgDomain.textContent = t("msgDomainDenied", {}, lang);
        return;
      }
    }
    state.customDomains = state.customDomains || [];
    if (!state.customDomains.includes(originPattern)) {
      state.customDomains.push(originPattern);
    }
    inpDomain.value = "";
    msgDomain.hidden = false;
    msgDomain.textContent = t("msgDomainAdded", { origin: originPattern }, lang);
    await saveOptions(state);
    syncInputs();
  });

  btnExport.addEventListener("click", async () => {
    const gate = checkFeatureGate(currentEntitlements, "policy_export_import", lang);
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
    downloadBlob(JSON.stringify(policy, null, 2), "application/json", "maskdock-policy.json");
    msgPolicy.hidden = false;
    msgPolicy.textContent = t("msgPolicyExported", {}, lang);
  });

  btnImport.addEventListener("click", () => {
    const gate = checkFeatureGate(currentEntitlements, "policy_export_import", lang);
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
      if (parsed.schema !== "maskdock.policy.v1") throw new Error("Invalid schema");
      if (parsed.signature) {
        const expected = await computePolicySignature(parsed);
        if (expected !== parsed.signature) throw new Error("Signature verification failed");
      }
      state.profile = parsed.profile || "default";
      state.categories = { ...DEFAULT_OPTIONS.categories, ...(parsed.categories || {}) };
      state.customTerms = Array.isArray(parsed.customTerms) ? parsed.customTerms : [];
      await saveOptions(state);
      syncInputs();
      await refreshEntitlementsUI();
      msgPolicy.hidden = false;
      msgPolicy.textContent = t("msgPolicyImported", {}, lang);
    } catch (err) {
      msgPolicy.hidden = false;
      msgPolicy.textContent = t("msgPolicyImportError", { err: err.message }, lang);
    }
  });

  async function buildCurrentReceipt() {
    let data = { categoryCounts: {}, blockedCount: 0, tokenCount: 0 };
    if (typeof chrome !== "undefined" && chrome.runtime?.sendMessage) {
      const res = await new Promise((resolve) => {
        chrome.runtime.sendMessage({ type: "GET_RECEIPT_DATA" }, (r) => resolve(r));
      });
      if (res?.ok) data = res;
    }
    return buildPrivacyReceipt({ ...data, lang });
  }

  btnReceiptJson.addEventListener("click", async () => {
    const receipt = await buildCurrentReceipt();
    downloadBlob(JSON.stringify(receipt, null, 2), "application/json", "maskdock-privacy-receipt.json");
    msgReceipt.hidden = false;
    msgReceipt.textContent = t("msgReceiptJsonExported", {}, lang);
  });

  btnReceiptHtml.addEventListener("click", async () => {
    const receipt = await buildCurrentReceipt();
    downloadBlob(renderPrivacyReceiptHtml(receipt, lang), "text/html", "maskdock-privacy-receipt.html");
    msgReceipt.hidden = false;
    msgReceipt.textContent = t("msgReceiptHtmlExported", {}, lang);
  });

  btnVerifyLicense.addEventListener("click", async () => {
    const token = txtLicense.value.trim();
    state.licenseToken = token;
    state.proLicense = token ? { source: "ecdsa", token } : null;
    await saveOptions(state);
    await refreshEntitlementsUI();

    if (!token) {
      msgLicense.textContent = t("msgLicenseCleared", {}, lang);
    } else if (currentEntitlements.isPro) {
      msgLicense.textContent = t("msgLicenseEcdsaOk", {}, lang);
    } else {
      badgeLicense.className = "md-pill crit";
      badgeLicense.textContent = t("badgeInvalidLicense", {}, lang);
      msgLicense.textContent = t("msgLicenseEcdsaFail", {}, lang);
    }
  });

  btnActivatePolar.addEventListener("click", async () => {
    const key = (inpPolarKey?.value || "").trim();
    const org = (inpPolarOrg?.value || "").trim();
    if (!key) {
      msgLicense.textContent = t("msgPolarEmpty", {}, lang);
      return;
    }

    if (typeof chrome !== "undefined" && chrome.permissions?.request) {
      const granted = await chrome.permissions.request({ origins: [POLAR_ORIGIN_PATTERN] });
      if (!granted) {
        msgLicense.textContent = t("msgPolarDenied", {}, lang);
        return;
      }
    }

    const fetchImpl = window.__maskdockFetchImpl || fetch;
    const res = await activatePolarLicense({ key, organizationId: org, fetchImpl, lang });
    if (!res.ok) {
      badgeLicense.className = "md-pill crit";
      badgeLicense.textContent = t("badgePolarRejected", {}, lang);
      msgLicense.textContent = res.reason;
      return;
    }

    state.proLicense = res.record;
    await saveOptions(state);
    await refreshEntitlementsUI();
    msgLicense.textContent = t("msgPolarOk", {}, lang);
  });
});
