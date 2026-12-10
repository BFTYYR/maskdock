import { redact, rehydrate } from "../engine/redactor.js";
import { t, resolveLang } from "../engine/i18n.js";
import { getEffectiveTheme, syncThemeIconButton } from "./theme_icon.js";

const SAMPLE_TEXT = [
  "AWS_ACCESS_KEY_ID=AKIA" + "9X7K2M4P8Q1R5T3V",
  "IBAN: TR330006100519786457841326",
  "Contact: alice@acme-corp.io",
].join("\n");

function renderInlineHighlights(container, rawText, findings, lang = "en") {
  while (container.firstChild) container.removeChild(container.firstChild);
  if (!rawText) {
    container.textContent = t("onbWaiting", {}, lang);
    return;
  }
  let cursor = 0;
  for (const f of findings) {
    if (f.start > cursor) {
      container.appendChild(document.createTextNode(rawText.slice(cursor, f.start)));
    }
    const mark = document.createElement("mark");
    mark.className = `md-mark md-mark-${f.category || "api"}`;
    mark.textContent = rawText.slice(f.start, f.end);
    mark.title = `${f.tokenType} (${f.category})`;
    container.appendChild(mark);
    cursor = f.end;
  }
  if (cursor < rawText.length) {
    container.appendChild(document.createTextNode(rawText.slice(cursor)));
  }
}

const hasChromeStorage = typeof chrome !== "undefined" && Boolean(chrome.storage?.local);

async function loadPrefs() {
  const defaults = { lang: resolveLang(), theme: "auto" };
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

async function savePrefs(patch) {
  if (hasChromeStorage) {
    await chrome.storage.local.set(patch);
    return;
  }
  const cur = await loadPrefs();
  localStorage.setItem("maskdock_settings", JSON.stringify({ ...cur, ...patch }));
}

function applyTheme(theme) {
  if (theme === "dark" || theme === "light") {
    document.documentElement.setAttribute("data-theme", theme);
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const prefs = await loadPrefs();
  let lang = resolveLang(prefs.lang);
  applyTheme(prefs.theme || "auto");
  let mode = "standard";
  let lastVault = {};
  let lastMasked = "";

  const btnLang = document.getElementById("btn-lang");
  const btnTheme = document.getElementById("btn-theme");
  const btnSample = document.getElementById("btn-onb-sample");
  const btnRehydrate = document.getElementById("btn-onb-rehydrate");
  const txtInput = document.getElementById("txt-onb-input");
  const highlightsEl = document.getElementById("onb-highlights");
  const maskedEl = document.getElementById("onb-masked");
  const rehydratedEl = document.getElementById("onb-rehydrated");
  const segBtns = [
    document.getElementById("seg-onb-standard"),
    document.getElementById("seg-onb-synthetic"),
  ];

  function applyI18n() {
    document.documentElement.lang = lang;
    document.title = t("onbTitle", {}, lang);
    btnLang.textContent = lang.toUpperCase();
    btnLang.setAttribute("aria-label", t("ariaSwitchLang", {}, lang));
    document.getElementById("onb-title").textContent = t("onbTitle", {}, lang);
    document.getElementById("onb-sub").textContent = t("onbSub", {}, lang);
    document.getElementById("onb-step1").textContent = t("onbStep1", {}, lang);
    document.getElementById("onb-step2").textContent = t("onbStep2", {}, lang);
    document.getElementById("onb-step3").textContent = t("onbStep3", {}, lang);
    txtInput.placeholder = t("onbPlaceholder", {}, lang);
    document.getElementById("seg-onb-standard").textContent = t("tokBracket", {}, lang);
    document.getElementById("seg-onb-synthetic").textContent = t("tokSynthetic", {}, lang);
    btnSample.textContent = t("onbBtnSample", {}, lang);
    btnRehydrate.textContent = t("onbBtnRehydrate", {}, lang);
    document.getElementById("lnk-onb-chatgpt").textContent = t("onbOpenChatGPT", {}, lang);
    document.getElementById("lnk-onb-claude").textContent = t("onbOpenClaude", {}, lang);
    document.getElementById("lnk-onb-settings").textContent = t("onbOpenSettings", {}, lang);
    document.getElementById("footer-trust").textContent = t("footerTrust", {}, lang);
    if (!txtInput.value) {
      highlightsEl.textContent = t("onbWaiting", {}, lang);
      maskedEl.textContent = t("onbNoMasked", {}, lang);
    }
    syncThemeIconButton(btnTheme, lang);
  }

  function runSandbox() {
    const raw = txtInput.value || "";
    const res = redact(raw, { mode });
    lastVault = res.vaultEntries;
    lastMasked = res.maskedText;
    renderInlineHighlights(highlightsEl, raw, res.findings, lang);
    maskedEl.textContent = res.maskedText || t("onbEmpty", {}, lang);
    rehydratedEl.hidden = true;
  }

  btnSample.addEventListener("click", () => {
    txtInput.value = SAMPLE_TEXT;
    runSandbox();
  });

  txtInput.addEventListener("input", runSandbox);

  segBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      mode = btn.dataset.mode;
      segBtns.forEach((b) => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
      runSandbox();
    });
  });

  btnRehydrate.addEventListener("click", () => {
    if (!lastMasked) return;
    rehydratedEl.hidden = false;
    rehydratedEl.textContent = rehydrate(lastMasked, lastVault);
  });

  btnTheme.addEventListener("click", async () => {
    const cur = getEffectiveTheme();
    const next = cur === "light" ? "dark" : "light";
    applyTheme(next);
    syncThemeIconButton(btnTheme, lang);
    await savePrefs({ theme: next });
  });

  btnLang.addEventListener("click", async () => {
    lang = lang === "en" ? "tr" : "en";
    applyI18n();
    await savePrefs({ lang });
  });

  applyI18n();
});
