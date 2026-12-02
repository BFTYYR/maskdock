import { redact, rehydrate } from "../engine/redactor.js";
import { t, resolveLang } from "../engine/i18n.js";

const SAMPLE_TEXT = [
  "AWS_ACCESS_KEY_ID=AKIA9X7K2M4P8Q1R5T3V",
  "IBAN: TR330006100519786457841326",
  "Contact: alice@acme-corp.io",
].join("\n");

function renderInlineHighlights(container, rawText, findings) {
  while (container.firstChild) container.removeChild(container.firstChild);
  if (!rawText) {
    container.textContent = "Waiting for input...";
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

document.addEventListener("DOMContentLoaded", () => {
  let lang = resolveLang("en");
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
    btnLang.textContent = lang.toUpperCase();
    document.getElementById("onb-title").textContent = t("onbTitle", {}, lang);
    document.getElementById("onb-sub").textContent = t("onbSub", {}, lang);
    document.getElementById("onb-step1").textContent = t("onbStep1", {}, lang);
    document.getElementById("onb-step2").textContent = t("onbStep2", {}, lang);
    document.getElementById("onb-step3").textContent = t("onbStep3", {}, lang);
    btnSample.textContent = t("onbBtnSample", {}, lang);
    btnRehydrate.textContent = t("onbBtnRehydrate", {}, lang);
    document.getElementById("lnk-onb-settings").textContent = t("onbOpenSettings", {}, lang);
    document.getElementById("footer-trust").textContent = t("footerTrust", {}, lang);
  }

  function runSandbox() {
    const raw = txtInput.value || "";
    const res = redact(raw, { mode });
    lastVault = res.vaultEntries;
    lastMasked = res.maskedText;
    renderInlineHighlights(highlightsEl, raw, res.findings);
    maskedEl.textContent = res.maskedText || "(empty)";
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

  btnTheme.addEventListener("click", () => {
    const attr = document.documentElement.getAttribute("data-theme");
    const sysLight = typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: light)").matches;
    const cur = attr || (sysLight ? "light" : "dark");
    document.documentElement.setAttribute("data-theme", cur === "light" ? "dark" : "light");
  });

  btnLang.addEventListener("click", () => {
    lang = lang === "en" ? "tr" : "en";
    applyI18n();
  });

  applyI18n();
});
