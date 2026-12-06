import { redact, rehydrate } from "./engine/redactor.js";
import { processBrowserFile } from "./engine/file_airlock.js";
import { buildPrivacyReceipt } from "./engine/receipt.js";
import { verifyLicenseToken } from "./engine/license_verifier.js";
import { openCanvasRedactor } from "./ui/canvas_redactor.js";
import { getEffectiveTheme, syncThemeIconButton } from "./ui/theme_icon.js";
import { createStudio, drawSampleLeak, loadTerms, saveTerms, clearTerms, addTerm } from "./studio_core.js";

const SAMPLE_TERM = "Acme Holding";
const PRESETS = {
  hero: [
    "Please debug our billing job.",
    "Company: Acme Holding",
    "OPENAI_API_KEY=sk-proj-TestKey1234567890abcdefghij",
    "IBAN: TR330006100519786457841326",
    "Contact: ayse.demir@acme-holding.com",
  ].join("\n"),
  env: [
    "AWS_ACCESS_KEY_ID=AKIA9X7K2M4P8Q1R5T3V",
    "OPENAI_API_KEY=sk-proj-TestKey1234567890abcdefghij",
    "IBAN=TR330006100519786457841326",
    "STRIPE_KEY=sk_live_51TestStripeKey1234567890",
  ].join("\n"),
  finance: [
    "Customer: Acme Holding Inc.",
    "IBAN: TR330006100519786457841326",
    "Card: 4111 1111 1111 1111",
    "ABA routing: 021000021 | VAT: DE123456789",
  ].join("\n"),
  json: JSON.stringify({
    service: "billing-api",
    api_key: "prod_secret_token_987654321",
    db_dsn: "postgresql://admin:Sup3rSecret!@10.20.30.40:5432/prod",
    version: "v2.4.1",
  }, null, 2),
};

const TEXT = {
  en: {
    caught: (n) => `${n} secret${n === 1 ? "" : "s"} caught · 0 bytes sent`,
    waiting: "Waiting for input...", empty: "(empty)", copied: "Copied", copyFail: "Select the text and copy it manually",
    reply: "AI reply (re-hydrated locally):", findings: "findings", download: "Download Clean", summary: "Download Masked .TXT Summary",
    demoTerm: "sample only, not saved", remove: "Remove", noTerms: "No saved names yet.",
    studio: (w, h, n) => `${w}×${h} px · ${n} box${n === 1 ? "" : "es"}`, imageError: "This image could not be opened.",
    installHint: "To install: open the browser menu and choose “Install app” or “Add to Home screen”.", installed: "Installed.",
    swOn: "active — page works offline", swWait: "preparing — reload once", swOff: "not available in this browser",
    files: (a, b) => `${a} / ${b}`,
    licOk: (p) => `Valid ${p.tier} license, ${p.seats} seat(s), until ${new Date(p.exp * 1000).toISOString().slice(0, 10)}. To unlock the extension, paste it in Options → License.`,
    licBad: "This is not a valid offline license token. Polar license keys are activated inside the extension.",
  },
  tr: {
    caught: (n) => `${n} sır yakalandı · 0 bayt gönderildi`,
    waiting: "Girdi bekleniyor...", empty: "(boş)", copied: "Kopyalandı", copyFail: "Metni seçip elle kopyalayın",
    reply: "Yapay zeka yanıtı (yerelde geri açıldı):", findings: "bulgu", download: "Temiz Dosyayı İndir:", summary: "Maskeli .TXT Özetini İndir",
    demoTerm: "yalnız örnek, kaydedilmez", remove: "Sil", noTerms: "Henüz kayıtlı ad yok.",
    studio: (w, h, n) => `${w}×${h} px · ${n} kutu`, imageError: "Bu görsel açılamadı.",
    installHint: "Kurmak için tarayıcı menüsünden “Uygulamayı yükle” veya “Ana ekrana ekle” seçin.", installed: "Kuruldu.",
    swOn: "etkin — sayfa çevrimdışı çalışır", swWait: "hazırlanıyor — bir kez yenileyin", swOff: "bu tarayıcıda yok",
    files: (a, b) => `${a} / ${b}`,
    licOk: (p) => `Geçerli ${p.tier} lisansı, ${p.seats} koltuk, bitiş ${new Date(p.exp * 1000).toISOString().slice(0, 10)}. Eklentide açmak için Ayarlar → Lisans alanına yapıştırın.`,
    licBad: "Geçerli bir çevrimdışı lisans jetonu değil. Polar lisans anahtarları eklentinin içinde etkinleştirilir.",
  },
};

const $ = (id) => document.getElementById(id);
const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); };
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};
const storage = (() => { try { return window.localStorage; } catch { return null; } })();

function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = el("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function copyText(value) {
  try {
    await navigator.clipboard.writeText(value);
    return true;
  } catch {
    return false;
  }
}

function init() {
  let lang = "en";
  let mode = "standard";
  let last = { masked: "", vault: {}, counts: {}, total: 0, ms: 0 };
  let installPrompt = null;
  const t = () => TEXT[lang];
  const txtInput = $("txt-input");
  const txtReply = $("txt-reply");

  const activeTerms = () => {
    const saved = loadTerms(storage);
    return txtInput.value === PRESETS.hero && !saved.includes(SAMPLE_TERM) ? saved.concat(SAMPLE_TERM) : saved;
  };

  function renderHighlights(raw, findings) {
    const box = $("inline-highlights");
    clear(box);
    if (!raw) { box.textContent = t().waiting; return; }
    let cursor = 0;
    for (const f of findings) {
      if (f.start > cursor) box.appendChild(document.createTextNode(raw.slice(cursor, f.start)));
      const mark = el("mark", `md-mark md-mark-${f.category || "api"}`, raw.slice(f.start, f.end));
      mark.title = `${f.tokenType} (${f.category})`;
      box.appendChild(mark);
      cursor = f.end;
    }
    if (cursor < raw.length) box.appendChild(document.createTextNode(raw.slice(cursor)));
  }

  function renderTerms() {
    const list = $("term-list");
    clear(list);
    const saved = loadTerms(storage);
    for (const term of saved) {
      const chip = el("button", "md-btn md-btn-ghost site-chip", `${term}  ×`);
      chip.type = "button";
      chip.setAttribute("aria-label", `${t().remove}: ${term}`);
      chip.addEventListener("click", () => { saveTerms(storage, loadTerms(storage).filter((x) => x !== term)); renderTerms(); runMask(); });
      list.appendChild(chip);
    }
    if (activeTerms().length > saved.length) list.appendChild(el("span", "md-pill", `${SAMPLE_TERM} · ${t().demoTerm}`));
    else if (!saved.length) list.appendChild(el("span", "md-subtitle", t().noTerms));
    $("btn-terms-clear").disabled = saved.length === 0;
  }

  function showRestored() {
    const source = txtReply.value || last.masked;
    if (!source) return;
    $("out-rehydrated").hidden = false;
    $("rehydrate-empty").hidden = true;
    $("out-rehydrated").textContent = `${t().reply}\n${rehydrate(source, last.vault)}`;
  }

  function runMask() {
    const raw = txtInput.value;
    const res = redact(raw, { mode, customTerms: activeTerms() });
    const counts = {};
    for (const f of res.findings) counts[f.category || "api"] = (counts[f.category || "api"] || 0) + 1;
    last = { masked: res.maskedText, vault: res.vaultEntries, counts, total: res.findings.length, ms: res.stats.durationMs };
    renderHighlights(raw, res.findings);
    $("out-masked").textContent = res.maskedText || t().empty;
    $("stat-summary").textContent = t().caught(last.total);
    $("proof-ms").textContent = `${last.ms} ms`;
    const chips = $("cat-summary");
    clear(chips);
    const tone = { api: "crit", finance: "warn", pii: "pro" };
    for (const [cat, n] of Object.entries(counts)) chips.appendChild(el("span", `md-pill ${tone[cat] || ""}`, `${cat.toUpperCase()} · ${n}`));
    chips.hidden = last.total === 0;
    if (!$("out-rehydrated").hidden) showRestored();
    renderTerms();
  }

  const setInput = (value) => {
    txtInput.value = value;
    txtReply.value = "";
    $("out-rehydrated").hidden = true;
    $("rehydrate-empty").hidden = false;
    runMask();
  };

  const studio = createStudio($("studio-canvas"), (state) => {
    $("studio-status").textContent = t().studio(state.width, state.height, state.count);
    $("btn-studio-undo").disabled = state.count === 0;
    $("btn-studio-reset").disabled = state.count === 0;
  });

  async function proof() {
    const external = performance.getEntriesByType("resource").filter((e) => {
      const url = new URL(e.name, location.href);
      return (url.protocol === "https:" || url.protocol === "http:") && url.origin !== location.origin;
    });
    $("proof-external").textContent = String(external.length);
    if (!("serviceWorker" in navigator) || !window.caches) {
      $("proof-sw").textContent = t().swOff;
      $("proof-cache").textContent = "—";
      return;
    }
    $("proof-sw").textContent = navigator.serviceWorker.controller ? t().swOn : t().swWait;
    try {
      const names = (await caches.keys()).filter((n) => n.startsWith("maskdock-"));
      const keys = names.length ? await (await caches.open(names[names.length - 1])).keys() : [];
      const expected = Number(document.documentElement.dataset.precache || 0);
      $("proof-cache").textContent = expected ? t().files(keys.length, expected) : String(keys.length);
    } catch {
      $("proof-cache").textContent = "—";
    }
  }

  function applyLang() {
    document.documentElement.lang = lang;
    $("btn-lang").textContent = lang.toUpperCase();
    for (const node of document.querySelectorAll("[data-tr]")) {
      if (node.dataset.en === undefined) node.dataset.en = node.textContent;
      node.textContent = lang === "tr" ? node.dataset.tr : node.dataset.en;
    }
    for (const node of document.querySelectorAll("[data-tr-ph]")) {
      if (node.dataset.enPh === undefined) node.dataset.enPh = node.placeholder;
      node.placeholder = lang === "tr" ? node.dataset.trPh : node.dataset.enPh;
    }
    syncThemeIconButton($("btn-theme"), lang);
    $("install-hint").hidden = true;
    runMask();
    studio.notify();
    proof();
  }

  $("btn-theme").addEventListener("click", () => {
    const next = getEffectiveTheme() === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    if (storage) storage.setItem("maskdock.theme", next);
    syncThemeIconButton($("btn-theme"), lang);
  });
  $("btn-lang").addEventListener("click", () => { lang = lang === "en" ? "tr" : "en"; applyLang(); });

  const modeButtons = [...document.querySelectorAll("[data-mode]")];
  for (const btn of modeButtons) {
    btn.addEventListener("click", () => {
      mode = btn.dataset.mode;
      for (const b of modeButtons) b.setAttribute("aria-pressed", b === btn ? "true" : "false");
      runMask();
    });
  }
  $("btn-hero-sample").addEventListener("click", () => setInput(PRESETS.hero));
  $("btn-sample").addEventListener("click", () => setInput(PRESETS.env));
  $("preset-finance").addEventListener("click", () => setInput(PRESETS.finance));
  $("preset-json").addEventListener("click", () => setInput(PRESETS.json));
  $("preset-clear").addEventListener("click", () => setInput(""));
  txtInput.addEventListener("input", runMask);
  txtReply.addEventListener("input", showRestored);
  $("btn-mask").addEventListener("click", runMask);
  $("btn-rehydrate").addEventListener("click", showRestored);

  $("btn-copy-masked").addEventListener("click", async () => {
    if (!last.masked) return;
    const ok = await copyText(last.masked);
    $("btn-copy-masked").textContent = ok ? t().copied : t().copyFail;
    setTimeout(() => { const b = $("btn-copy-masked"); b.textContent = lang === "tr" ? b.dataset.tr : b.dataset.en; }, 1600);
  });
  $("btn-receipt").addEventListener("click", () => {
    const receipt = buildPrivacyReceipt({ categoryCounts: last.counts, blockedCount: last.total, tokenCount: Object.keys(last.vault).length, mode });
    saveBlob(new Blob([JSON.stringify(receipt, null, 2)], { type: "application/json" }), "maskdock-privacy-receipt.json");
  });

  $("form-term").addEventListener("submit", (e) => {
    e.preventDefault();
    if (addTerm(storage, $("inp-term").value)) $("inp-term").value = "";
    runMask();
  });
  $("btn-terms-clear").addEventListener("click", () => { clearTerms(storage); runMask(); });

  async function handleFile(file) {
    if (!file) return;
    const res = await processBrowserFile(file, { mode, customTerms: loadTerms(storage) });
    const out = $("out-file");
    const link = $("lnk-download");
    out.hidden = false;
    out.textContent = `[${res.status}] ${res.message} (${res.findings.length} ${t().findings})`;
    const blob = res.safeToUpload && res.cleanFile ? res.cleanFile : res.summaryBytes ? new Blob([res.summaryBytes], { type: "text/plain" }) : null;
    link.hidden = !blob;
    if (!blob) return;
    link.href = URL.createObjectURL(blob);
    link.download = blob === res.cleanFile ? `clean_${file.name}` : `${file.name}_masked_summary.txt`;
    link.textContent = blob === res.cleanFile ? `${t().download} ${file.name}` : t().summary;
  }
  const dropzone = $("dropzone");
  $("inp-file").addEventListener("change", () => handleFile($("inp-file").files?.[0]));
  dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => { e.preventDefault(); dropzone.classList.remove("dragover"); handleFile(e.dataTransfer?.files?.[0]); });

  const shotButtons = [...document.querySelectorAll("[data-shot]")];
  for (const btn of shotButtons) {
    btn.addEventListener("click", () => {
      studio.setMode(btn.dataset.shot);
      for (const b of shotButtons) b.setAttribute("aria-pressed", b === btn ? "true" : "false");
    });
  }
  $("btn-studio-undo").addEventListener("click", () => studio.undo());
  $("btn-studio-reset").addEventListener("click", () => studio.reset());
  $("btn-studio-download").addEventListener("click", async () => saveBlob(await studio.exportPng(), studio.fileName()));
  $("inp-shot-file").addEventListener("change", async () => {
    const file = $("inp-shot-file").files?.[0];
    if (!file) return;
    try {
      await studio.loadFile(file);
    } catch {
      $("studio-status").textContent = t().imageError;
    }
    $("inp-shot-file").value = "";
  });
  $("btn-sample-screenshot").addEventListener("click", async () => {
    const out = await openCanvasRedactor(await drawSampleLeak(), { lang });
    if ((out.action === "apply" || out.action === "original") && out.file) {
      $("out-shot").hidden = false;
      $("out-shot").textContent = `${out.file.name} (${out.file.size} bytes, EXIF stripped)`;
      $("lnk-shot-download").href = URL.createObjectURL(out.file);
      $("lnk-shot-download").download = out.file.name;
      $("lnk-shot-download").hidden = false;
    }
  });

  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installPrompt = e; });
  window.addEventListener("appinstalled", () => { $("install-hint").hidden = false; $("install-hint").textContent = t().installed; });
  $("btn-install-pwa").addEventListener("click", async () => {
    if (installPrompt) {
      const prompt = installPrompt;
      installPrompt = null;
      await prompt.prompt();
      return;
    }
    $("install-hint").hidden = false;
    $("install-hint").textContent = t().installHint;
  });

  for (const dialog of document.querySelectorAll("dialog")) {
    for (const btn of dialog.querySelectorAll("[data-close]")) btn.addEventListener("click", () => dialog.close());
  }
  const openLicense = (soon) => { $("license-soon").hidden = !soon; $("license-result").textContent = ""; $("license-dialog").showModal(); };
  $("btn-license-open").addEventListener("click", () => openLicense(false));
  if ($("cta-pro").tagName === "BUTTON") $("cta-pro").addEventListener("click", () => openLicense(true));
  $("btn-license-verify").addEventListener("click", async () => {
    const res = await verifyLicenseToken($("inp-license").value.trim());
    $("license-result").textContent = res.valid ? t().licOk(res.payload) : t().licBad;
  });
  if ($("cta-team").tagName === "BUTTON") $("cta-team").addEventListener("click", () => { $("team-status").textContent = ""; $("team-dialog").showModal(); });
  $("btn-team-copy").addEventListener("click", async () => { $("team-status").textContent = (await copyText($("txt-team").value)) ? t().copied : t().copyFail; });
  $("lnk-team-mail").addEventListener("click", () => {
    const link = $("lnk-team-mail");
    link.href = `mailto:${link.dataset.email}?subject=${encodeURIComponent("MaskDock Team pilot")}&body=${encodeURIComponent($("txt-team").value)}`;
  });

  $("btn-proof-refresh").addEventListener("click", proof);
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.addEventListener("controllerchange", proof);
    navigator.serviceWorker.register("./sw.js").then(() => navigator.serviceWorker.ready).then(proof).catch(proof);
  }

  txtInput.value = PRESETS.hero;
  studio.loadSample().then(() => studio.notify());
  applyLang();
}

init();
