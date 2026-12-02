import { redact } from "../engine/redactor.js";
import { t, resolveLang } from "../engine/i18n.js";
import { resolveEntitlements } from "../engine/entitlements.js";
import { buildPrivacyReceipt } from "../engine/receipt.js";
import { getEffectiveTheme, syncThemeIconButton } from "./theme_icon.js";

const hasChromeStorage = typeof chrome !== "undefined" && Boolean(chrome.storage?.local);

async function getSettings() {
  const defaults = {
    shieldEnabled: true,
    actionMode: "review",
    tokenMode: "standard",
    theme: "auto",
    lang: "en",
    proLicense: null,
    licenseToken: "",
  };
  if (hasChromeStorage) {
    return await chrome.storage.local.get(defaults);
  }
  try {
    const raw = localStorage.getItem("maskdock_settings");
    return raw ? { ...defaults, ...JSON.parse(raw) } : defaults;
  } catch {
    return defaults;
  }
}

async function saveSettings(patch) {
  if (hasChromeStorage) {
    await chrome.storage.local.set(patch);
    return;
  }
  const current = await getSettings();
  localStorage.setItem("maskdock_settings", JSON.stringify({ ...current, ...patch }));
}

function applyTheme(theme) {
  if (theme === "dark" || theme === "light") {
    document.documentElement.setAttribute("data-theme", theme);
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
}

async function getActiveTabInfo() {
  if (typeof chrome !== "undefined" && chrome.tabs?.query) {
    try {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      return tabs?.[0] || null;
    } catch {
      return null;
    }
  }
  return null;
}

function sendRuntimeMessage(payload) {
  return new Promise((resolve) => {
    if (typeof chrome === "undefined" || !chrome.runtime?.sendMessage) {
      resolve(null);
      return;
    }
    chrome.runtime.sendMessage(payload, (res) => {
      if (chrome.runtime.lastError) resolve(null);
      else resolve(res);
    });
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  const settings = await getSettings();
  let lang = resolveLang(settings.lang || "en");
  applyTheme(settings.theme || "auto");

  const ent = await resolveEntitlements({
    proLicense: settings.proLicense || (settings.licenseToken ? { source: "ecdsa", token: settings.licenseToken } : null),
  });

  const badgePlan = document.getElementById("badge-plan");
  if (badgePlan) {
    badgePlan.textContent = ent.isPro ? "PRO" : "FREE";
    badgePlan.className = ent.isPro ? "md-pill pro" : "md-pill";
  }

  const btnLang = document.getElementById("btn-lang");
  const btnTheme = document.getElementById("btn-theme");
  const btnOptions = document.getElementById("btn-options");
  const btnSwitch = document.getElementById("btn-shield-switch");
  const pulseDot = document.getElementById("pulse-dot");
  const statusSite = document.getElementById("status-site");

  const tabBtns = [
    document.getElementById("tab-btn-shield"),
    document.getElementById("tab-btn-vault"),
    document.getElementById("tab-btn-quick"),
  ];
  const tabPanels = [
    document.getElementById("panel-shield"),
    document.getElementById("panel-vault"),
    document.getElementById("panel-quick"),
  ];

  const segActionBtns = [
    document.getElementById("seg-action-review"),
    document.getElementById("seg-action-auto"),
  ];
  const segTokBtns = [
    document.getElementById("seg-tok-auto"),
    document.getElementById("seg-tok-standard"),
    document.getElementById("seg-tok-code"),
    document.getElementById("seg-tok-synthetic"),
  ];

  const statBlocked = document.getElementById("stat-blocked");
  const statVault = document.getElementById("stat-vault");
  const vaultList = document.getElementById("vault-list");
  const vaultEmpty = document.getElementById("vault-empty");
  const btnExportReceipt = document.getElementById("btn-export-receipt");
  const btnClearVault = document.getElementById("btn-clear-vault");
  const txtQuickTest = document.getElementById("txt-quick-test");
  const btnQuickTest = document.getElementById("btn-quick-test");
  const btnCopyMasked = document.getElementById("btn-copy-masked");
  const quickBadges = document.getElementById("quick-badges");
  const outQuickTest = document.getElementById("out-quick-test");

  let activeTab = await getActiveTabInfo();
  let lastMaskedOutput = "";
  let localPreviewVault = [];

  function applyI18n() {
    document.documentElement.lang = lang;
    btnLang.textContent = lang.toUpperCase();
    document.getElementById("tab-btn-shield").textContent = t("tabShield", {}, lang);
    document.getElementById("tab-btn-vault").textContent = t("tabVault", {}, lang);
    document.getElementById("tab-btn-quick").textContent = t("tabQuickScan", {}, lang);
    document.getElementById("lbl-action-mode").textContent = t("lblActionMode", {}, lang);
    document.getElementById("seg-action-review").textContent = t("modeReview", {}, lang);
    document.getElementById("seg-action-auto").textContent = t("modeAuto", {}, lang);
    document.getElementById("lbl-token-mode").textContent = t("lblTokenMode", {}, lang);
    document.getElementById("seg-tok-auto").textContent = t("tokAuto", {}, lang);
    document.getElementById("seg-tok-standard").textContent = t("tokBracket", {}, lang);
    document.getElementById("seg-tok-code").textContent = t("tokCode", {}, lang);
    document.getElementById("seg-tok-synthetic").textContent = t("tokSynthetic", {}, lang);
    document.getElementById("lbl-stat-blocked").textContent = t("statBlocked", {}, lang);
    document.getElementById("lbl-stat-vault").textContent = t("statVault", {}, lang);
    document.getElementById("lbl-layers-summary").textContent = t("layersSummary", {}, lang);
    vaultEmpty.textContent = t("vaultEmpty", {}, lang);
    btnExportReceipt.textContent = t("btnExportReceipt", {}, lang);
    btnClearVault.textContent = t("btnWipeVault", {}, lang);
    txtQuickTest.placeholder = t("quickPlaceholder", {}, lang);
    btnQuickTest.textContent = t("btnScanMask", {}, lang);
    btnCopyMasked.textContent = t("btnCopyMasked", {}, lang);
    document.getElementById("footer-trust").textContent = t("footerTrust", {}, lang);
    syncThemeIconButton(btnTheme, lang);
    syncShieldStatusUI();
  }

  function syncShieldStatusUI() {
    const enabled = Boolean(settings.shieldEnabled);
    btnSwitch.setAttribute("aria-checked", enabled ? "true" : "false");
    pulseDot.className = enabled ? "md-pulse-dot" : "md-pulse-dot paused";
    if (!enabled) {
      statusSite.textContent = t("statusPaused", {}, lang);
    } else if (activeTab?.url) {
      try {
        const host = new URL(activeTab.url).hostname;
        statusSite.textContent = host
          ? t("statusSiteCurrent", { site: host }, lang)
          : t("statusSitesActive", {}, lang);
      } catch {
        statusSite.textContent = t("statusSitesActive", {}, lang);
      }
    } else {
      statusSite.textContent = t("statusSitesActive", {}, lang);
    }
  }

  function syncSegmented(buttons, attr, activeVal) {
    for (const b of buttons) {
      const match = b.dataset[attr] === activeVal;
      b.setAttribute("aria-pressed", match ? "true" : "false");
    }
  }

  function renderVaultTokens(tokens) {
    while (vaultList.firstChild) vaultList.removeChild(vaultList.firstChild);
    if (!tokens || tokens.length === 0) {
      vaultEmpty.hidden = false;
      return;
    }
    vaultEmpty.hidden = true;

    for (const item of tokens) {
      const row = document.createElement("div");
      row.className = "md-vault-item";

      const meta = document.createElement("div");
      meta.className = "md-vault-meta";
      const tokEl = document.createElement("div");
      tokEl.className = "md-vault-token";
      tokEl.textContent = item.token;
      const prevEl = document.createElement("div");
      prevEl.className = "md-vault-preview";
      prevEl.textContent = `${item.tokenType || item.category} · ${item.preview}`;
      meta.appendChild(tokEl);
      meta.appendChild(prevEl);

      const actions = document.createElement("div");
      actions.className = "md-row-tight";

      const btnReveal = document.createElement("button");
      btnReveal.type = "button";
      btnReveal.className = "md-btn md-btn-ghost md-btn-sm";
      btnReveal.textContent = t("btnReveal5s", {}, lang);
      let hideTimer = null;

      btnReveal.addEventListener("click", async () => {
        if (hideTimer) {
          clearTimeout(hideTimer);
          hideTimer = null;
          prevEl.textContent = `${item.tokenType || item.category} · ${item.preview}`;
          btnReveal.textContent = t("btnReveal5s", {}, lang);
          return;
        }
        let revealed = item._rawValue || null;
        if (!revealed && activeTab?.id !== undefined) {
          const r = await sendRuntimeMessage({ type: "REVEAL_SINGLE_TOKEN", tabId: activeTab.id, token: item.token });
          if (r?.ok) revealed = r.value;
        }
        if (revealed) {
          prevEl.textContent = revealed;
          btnReveal.textContent = t("btnHide", {}, lang);
          hideTimer = setTimeout(() => {
            prevEl.textContent = `${item.tokenType || item.category} · ${item.preview}`;
            btnReveal.textContent = t("btnReveal5s", {}, lang);
            hideTimer = null;
          }, 5000);
        }
      });

      const btnCopy = document.createElement("button");
      btnCopy.type = "button";
      btnCopy.className = "md-btn md-btn-ghost md-btn-sm";
      btnCopy.textContent = t("btnCopy", {}, lang);
      btnCopy.addEventListener("click", async () => {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(item.token);
          btnCopy.textContent = t("btnCopied", {}, lang);
          setTimeout(() => { btnCopy.textContent = t("btnCopy", {}, lang); }, 1200);
        }
      });

      actions.appendChild(btnReveal);
      actions.appendChild(btnCopy);
      row.appendChild(meta);
      row.appendChild(actions);
      vaultList.appendChild(row);
    }
  }

  async function refreshStatsAndVault() {
    if (activeTab?.id !== undefined) {
      const listRes = await sendRuntimeMessage({ type: "LIST_VAULT_TOKENS", tabId: activeTab.id });
      if (listRes?.ok) {
        statBlocked.textContent = String(listRes.blockedCount ?? 0);
        statVault.textContent = String(listRes.tokenCount ?? 0);
        renderVaultTokens(listRes.tokens || []);
        return;
      }
    }
    statBlocked.textContent = String(localPreviewVault.length);
    statVault.textContent = String(localPreviewVault.length);
    renderVaultTokens(localPreviewVault);
  }

  // Tab switching
  tabBtns.forEach((btn, idx) => {
    btn.addEventListener("click", async () => {
      tabBtns.forEach((b, i) => b.setAttribute("aria-selected", i === idx ? "true" : "false"));
      tabPanels.forEach((p, i) => { p.hidden = i !== idx; });
      if (idx === 1) await refreshStatsAndVault();
    });
  });

  btnSwitch.addEventListener("click", async () => {
    settings.shieldEnabled = !settings.shieldEnabled;
    await saveSettings({ shieldEnabled: settings.shieldEnabled });
    syncShieldStatusUI();
  });

  segActionBtns.forEach((btn) => {
    btn.addEventListener("click", async () => {
      settings.actionMode = btn.dataset.actionMode;
      syncSegmented(segActionBtns, "actionMode", settings.actionMode);
      await saveSettings({ actionMode: settings.actionMode });
    });
  });

  segTokBtns.forEach((btn) => {
    btn.addEventListener("click", async () => {
      settings.tokenMode = btn.dataset.tokenMode;
      syncSegmented(segTokBtns, "tokenMode", settings.tokenMode);
      await saveSettings({ tokenMode: settings.tokenMode });
    });
  });

  btnTheme.addEventListener("click", async () => {
    const cur = getEffectiveTheme();
    const next = cur === "light" ? "dark" : "light";
    settings.theme = next;
    applyTheme(next);
    syncThemeIconButton(btnTheme, lang);
    await saveSettings({ theme: next });
  });

  btnLang.addEventListener("click", async () => {
    lang = lang === "en" ? "tr" : "en";
    settings.lang = lang;
    await saveSettings({ lang });
    applyI18n();
    await refreshStatsAndVault();
  });

  btnOptions.addEventListener("click", () => {
    if (typeof chrome !== "undefined" && chrome.runtime?.openOptionsPage) {
      chrome.runtime.openOptionsPage();
    } else {
      window.open("options.html", "_blank");
    }
  });

  btnClearVault.addEventListener("click", async () => {
    if (activeTab?.id !== undefined) {
      await sendRuntimeMessage({ type: "CLEAR_VAULT", tabId: activeTab.id });
    }
    localPreviewVault = [];
    await refreshStatsAndVault();
  });

  btnExportReceipt.addEventListener("click", async () => {
    let data = { categoryCounts: {}, blockedCount: Number(statBlocked.textContent || 0), tokenCount: Number(statVault.textContent || 0) };
    if (activeTab?.id !== undefined) {
      const res = await sendRuntimeMessage({ type: "GET_RECEIPT_DATA", tabId: activeTab.id });
      if (res?.ok) data = res;
    }
    const receipt = buildPrivacyReceipt({
      categoryCounts: data.categoryCounts,
      blockedCount: data.blockedCount,
      tokenCount: data.tokenCount,
      mode: settings.tokenMode || "standard",
    });
    const blob = new Blob([JSON.stringify(receipt, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "maskdock-privacy-receipt.json";
    a.click();
    URL.revokeObjectURL(url);
  });

  btnQuickTest.addEventListener("click", () => {
    const input = txtQuickTest.value || "";
    const res = redact(input, { mode: settings.tokenMode || "standard" });
    lastMaskedOutput = res.maskedText;
    outQuickTest.hidden = false;

    while (quickBadges.firstChild) quickBadges.removeChild(quickBadges.firstChild);
    if (res.findings.length > 0) {
      quickBadges.hidden = false;
      btnCopyMasked.hidden = false;
      const cats = [...new Set(res.findings.map((f) => f.category || f.tokenType))];
      for (const c of cats) {
        const chip = document.createElement("span");
        chip.className = "md-pill warn";
        chip.textContent = c.toUpperCase();
        quickBadges.appendChild(chip);
      }
      outQuickTest.textContent = `[${t("quickFindings", { count: res.findings.length }, lang)}] ${res.maskedText}`;
      // Also populate localPreviewVault for standalone preview convenience
      localPreviewVault = Object.entries(res.vaultEntries).map(([token, val]) => ({
        token,
        category: "quick",
        tokenType: "PREVIEW",
        preview: val.length > 6 ? `${val.slice(0, 4)}••••${val.slice(-2)}` : "••••",
        _rawValue: val,
      }));
    } else {
      quickBadges.hidden = true;
      btnCopyMasked.hidden = true;
      outQuickTest.textContent = t("quickClean", {}, lang);
    }
  });

  btnCopyMasked.addEventListener("click", async () => {
    if (lastMaskedOutput && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(lastMaskedOutput);
      btnCopyMasked.textContent = t("btnCopied", {}, lang);
      setTimeout(() => { btnCopyMasked.textContent = t("btnCopyMasked", {}, lang); }, 1200);
    }
  });

  syncSegmented(segActionBtns, "actionMode", settings.actionMode || "review");
  syncSegmented(segTokBtns, "tokenMode", settings.tokenMode || "standard");
  applyI18n();
  await refreshStatsAndVault();
});
