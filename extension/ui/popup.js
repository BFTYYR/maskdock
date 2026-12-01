import { redact } from "../engine/redactor.js";

const hasChromeStorage = typeof chrome !== "undefined" && Boolean(chrome.storage?.local);

async function getSettings() {
  const defaults = {
    shieldEnabled: true,
    actionMode: "review",
    tokenMode: "standard",
    theme: "auto",
  };
  if (hasChromeStorage) {
    const res = await chrome.storage.local.get(defaults);
    return res;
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

async function refreshStats() {
  const blockedEl = document.getElementById("stat-blocked");
  const vaultEl = document.getElementById("stat-vault");
  if (typeof chrome !== "undefined" && chrome.runtime?.sendMessage && chrome.tabs?.query) {
    try {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      const tabId = tabs?.[0]?.id;
      chrome.runtime.sendMessage({ type: "GET_STATS", tabId }, (res) => {
        if (res?.ok) {
          blockedEl.textContent = String(res.blockedCount ?? 0);
          vaultEl.textContent = String(res.tokenCount ?? 0);
        }
      });
    } catch {
      // Standalone preview fallback
    }
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const settings = await getSettings();
  applyTheme(settings.theme);

  const chkShield = document.getElementById("chk-shield");
  const selAction = document.getElementById("sel-action-mode");
  const selToken = document.getElementById("sel-token-mode");
  const btnTheme = document.getElementById("btn-theme");
  const btnOptions = document.getElementById("btn-options");
  const btnClearVault = document.getElementById("btn-clear-vault");
  const btnQuickTest = document.getElementById("btn-quick-test");
  const txtQuickTest = document.getElementById("txt-quick-test");
  const outQuickTest = document.getElementById("out-quick-test");

  chkShield.checked = Boolean(settings.shieldEnabled);
  selAction.value = settings.actionMode || "review";
  selToken.value = settings.tokenMode || "standard";

  chkShield.addEventListener("change", () => saveSettings({ shieldEnabled: chkShield.checked }));
  selAction.addEventListener("change", () => saveSettings({ actionMode: selAction.value }));
  selToken.addEventListener("change", () => saveSettings({ tokenMode: selToken.value }));

  btnTheme.addEventListener("click", async () => {
    const cur = document.documentElement.getAttribute("data-theme");
    const next = cur === "dark" ? "light" : "dark";
    applyTheme(next);
    await saveSettings({ theme: next });
  });

  btnOptions.addEventListener("click", () => {
    if (typeof chrome !== "undefined" && chrome.runtime?.openOptionsPage) {
      chrome.runtime.openOptionsPage();
    } else {
      window.open("options.html", "_blank");
    }
  });

  btnClearVault.addEventListener("click", async () => {
    if (typeof chrome !== "undefined" && chrome.runtime?.sendMessage && chrome.tabs?.query) {
      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      const tabId = tabs?.[0]?.id;
      chrome.runtime.sendMessage({ type: "CLEAR_VAULT", tabId }, () => refreshStats());
    } else {
      document.getElementById("stat-blocked").textContent = "0";
      document.getElementById("stat-vault").textContent = "0";
    }
  });

  btnQuickTest.addEventListener("click", () => {
    const input = txtQuickTest.value || "";
    const res = redact(input, { mode: selToken.value });
    outQuickTest.hidden = false;
    outQuickTest.textContent = res.findings.length > 0
      ? `[${res.findings.length} bulgu] ${res.maskedText}`
      : "Temiz: hassas veri saptanmadı.";
  });

  await refreshStats();
});
