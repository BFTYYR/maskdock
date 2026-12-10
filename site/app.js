import { redact, rehydrate } from "./engine/redactor.js";
import { processBrowserFile, processFileBytes } from "./engine/file_airlock.js";
import { writeZip } from "./engine/zip_native.js";
import { resolveEntitlements, FREE_CUSTOM_TERMS_LIMIT } from "./engine/entitlements.js";
import { buildPrivacyReceipt } from "./engine/receipt.js";
import { verifyLicenseToken } from "./engine/license_verifier.js";
import { openCanvasRedactor } from "./ui/canvas_redactor.js";
import { getEffectiveTheme, syncThemeIconButton } from "./ui/theme_icon.js";
import { createStudio, drawSampleLeak, loadTerms, saveTerms, clearTerms, addTerm } from "./studio_core.js";

const SAMPLE_TERM = "Acme Holding";
const LICENSE_KEY = "maskdock.license";
const FREE_ACCEPT = ".env,.txt,.csv,.json,.yaml,.yml,.sql,.md,.xml";
const PRO_ACCEPT = `${FREE_ACCEPT},.docx,.xlsx,.pdf`;
const PRO_FILE = /\.(docx|xlsx|pdf)$/i;
const OFFICE_SAMPLE = "Invoice for the pilot. IBAN TR330006100519786457841326, contact ayse.demir@acme-holding.com";
const PRESETS = {
  hero: [
    "Please debug our billing job.",
    "Company: Acme Holding",
    "OPENAI_API_KEY=sk-" + "proj-TestKey1234567890abcdefghij",
    "IBAN: TR330006100519786457841326",
    "Contact: ayse.demir@acme-holding.com",
  ].join("\n"),
  env: [
    "AWS_ACCESS_KEY_ID=AKIA" + "9X7K2M4P8Q1R5T3V",
    "OPENAI_API_KEY=sk-" + "proj-TestKey1234567890abcdefghij",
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
    licOk: (p) => `Valid ${p.tier} license, ${p.seats} seat(s), until ${new Date(p.exp * 1000).toISOString().slice(0, 10)}. Pro is unlocked in this browser. For the extension, paste it in Options → License.`,
    licRemoved: "License removed from this browser.", quota: (n) => `${n} / ${FREE_CUSTOM_TERMS_LIMIT} free`, unlimited: (n) => `${n} · unlimited`,
    reason: { synthetic: "Synthetic format-preserving mode is part of Pro. Preview on a built-in sample:", receipt: "Downloading the Privacy Receipt is part of Pro. Sample preview:", terms: "Free keeps up to 5 custom terms. Pro removes the limit.", office: "Uploading your own .docx, .xlsx or .pdf file is part of Pro." },
    sample: "Built-in sample.docx (preview only)", before: "Before", after: "After", proFile: "This file type needs Pro. Nothing was read.",
    licBad: "This is not a valid offline license token. Paste a signed P-256 token or activate in Options → License.",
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
    licOk: (p) => `Geçerli ${p.tier} lisansı, ${p.seats} koltuk, bitiş ${new Date(p.exp * 1000).toISOString().slice(0, 10)}. Pro bu tarayıcıda açıldı. Eklenti için Ayarlar → Lisans alanına yapıştırın.`,
    licRemoved: "Lisans bu tarayıcıdan kaldırıldı.", quota: (n) => `${n} / ${FREE_CUSTOM_TERMS_LIMIT} ücretsiz`, unlimited: (n) => `${n} · sınırsız`,
    reason: { synthetic: "Biçimi koruyan Synthetic modu Pro'dadır. Yerleşik örnekte önizleme:", receipt: "Gizlilik Makbuzu indirmek Pro'dadır. Örnek önizleme:", terms: "Ücretsiz sürüm en çok 5 özel terim tutar. Pro sınırı kaldırır.", office: "Kendi .docx, .xlsx veya .pdf dosyanızı yüklemek Pro'dadır." },
    sample: "Yerleşik sample.docx (yalnız önizleme)", before: "Önce", after: "Sonra", proFile: "Bu dosya türü Pro ister. Dosya okunmadı.",
    licBad: "Geçerli bir çevrimdışı lisans jetonu değil. İmzalı P-256 anahtarını yapıştırın veya eklentide Ayarlar → Lisans alanını kullanın.",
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
  let pro = false;
  const t = () => TEXT[lang];
  const txtInput = $("txt-input");
  const txtReply = $("txt-reply");

  const activeTerms = () => {
    const stored = loadTerms(storage);
    const saved = pro ? stored : stored.slice(0, FREE_CUSTOM_TERMS_LIMIT);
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
    $("term-quota").textContent = pro ? t().unlimited(saved.length) : t().quota(saved.length);
    if (activeTerms().includes(SAMPLE_TERM) && !saved.includes(SAMPLE_TERM)) list.appendChild(el("span", "md-pill", `${SAMPLE_TERM} · ${t().demoTerm}`));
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
  const setMode = (value) => {
    mode = value;
    for (const b of modeButtons) b.setAttribute("aria-pressed", b.dataset.mode === value ? "true" : "false");
    runMask();
  };
  for (const btn of modeButtons) {
    btn.addEventListener("click", () => {
      if (btn.dataset.mode === "synthetic" && !pro) openPro("synthetic");
      else setMode(btn.dataset.mode);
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
    if (!pro) { openPro("receipt"); return; }
    const receipt = buildPrivacyReceipt({ categoryCounts: last.counts, blockedCount: last.total, tokenCount: Object.keys(last.vault).length, mode });
    saveBlob(new Blob([JSON.stringify(receipt, null, 2)], { type: "application/json" }), "maskdock-privacy-receipt.json");
  });

  $("form-term").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!pro && $("inp-term").value.trim().length >= 2 && loadTerms(storage).length >= FREE_CUSTOM_TERMS_LIMIT) { openPro("terms"); return; }
    if (addTerm(storage, $("inp-term").value)) $("inp-term").value = "";
    runMask();
  });
  $("btn-terms-clear").addEventListener("click", () => { clearTerms(storage); runMask(); });

  async function handleFile(file) {
    if (!file) return;
    const out = $("out-file");
    const link = $("lnk-download");
    if (!pro && PRO_FILE.test(file.name)) {
      out.hidden = false;
      link.hidden = true;
      out.textContent = t().proFile;
      openPro("office");
      return;
    }
    const res = await processBrowserFile(file, { mode, customTerms: activeTerms() });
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
  // One checkout link exists on the page (#cta-pro). Every other upgrade button goes through it.
  const buy = () => {
    const link = $("cta-pro");
    if (link.tagName === "A") window.open(link.href, "_blank", "noopener,noreferrer");
    else openLicense(true);
  };
  function openPro(kind) {
    $("pro-reason").textContent = t().reason[kind];
    const preview = $("pro-preview");
    preview.hidden = kind !== "synthetic" && kind !== "receipt";
    if (kind === "synthetic") preview.textContent = `${OFFICE_SAMPLE}\n\n${redact(OFFICE_SAMPLE, { mode: "synthetic" }).maskedText}`;
    if (kind === "receipt") preview.textContent = JSON.stringify(buildPrivacyReceipt({ categoryCounts: { finance: 1, pii: 1 }, blockedCount: 2, tokenCount: 2, mode: "standard" }), null, 2);
    $("pro-dialog").showModal();
  }
  async function refreshPlan() {
    const token = storage?.getItem(LICENSE_KEY);
    const entitlements = await resolveEntitlements(token ? { proLicense: { source: "ecdsa", token } } : {});
    pro = entitlements.isPro;
    document.documentElement.dataset.plan = pro ? "pro" : "free";
    $("inp-file").accept = pro ? PRO_ACCEPT : FREE_ACCEPT;
    if (!pro && mode === "synthetic") setMode("standard");
    else runMask();
  }
  $("cta-unlock-file").addEventListener("click", buy);
  $("btn-pro-buy").addEventListener("click", () => { $("pro-dialog").close(); buy(); });
  $("btn-pro-have").addEventListener("click", () => { $("pro-dialog").close(); openLicense(false); });
  $("btn-office-sample").addEventListener("click", async () => {
    const encoder = new TextEncoder();
    const bytes = await writeZip([
      { name: "[Content_Types].xml", data: encoder.encode("<Types></Types>") },
      { name: "word/document.xml", data: encoder.encode(`<w:document><w:body><w:p><w:r><w:t>${OFFICE_SAMPLE}</w:t></w:r></w:p></w:body></w:document>`) },
    ]);
    const res = await processFileBytes(bytes, "sample.docx", { mode: "standard" });
    $("out-file").hidden = false;
    $("lnk-download").hidden = true;
    $("out-file").textContent = `${t().sample}\n[${res.status}] ${res.findings.length} ${t().findings}\n\n${t().before}: ${OFFICE_SAMPLE}\n${t().after}: ${redact(OFFICE_SAMPLE).maskedText}`;
  });
  $("btn-license-open").addEventListener("click", () => openLicense(false));
  if ($("cta-pro").tagName === "BUTTON") $("cta-pro").addEventListener("click", () => openLicense(true));
  $("btn-license-verify").addEventListener("click", async () => {
    const token = $("inp-license").value.trim();
    const res = await verifyLicenseToken(token);
    if (res.valid) {
      storage?.setItem(LICENSE_KEY, token);
      await refreshPlan();
    }
    $("license-result").textContent = res.valid ? t().licOk(res.payload) : t().licBad;
  });
  $("btn-license-remove").addEventListener("click", async () => {
    storage?.removeItem(LICENSE_KEY);
    await refreshPlan();
    $("license-result").textContent = t().licRemoved;
  });
  if ($("cta-team").tagName === "BUTTON") $("cta-team").addEventListener("click", () => { $("team-status").textContent = ""; $("team-dialog").showModal(); });
  const teamEmail = $("lnk-team-mail").dataset.email;
  const updateMail = () => { $("lnk-team-mail").href = `mailto:${teamEmail}?subject=${encodeURIComponent("MaskDock Team pilot")}&body=${encodeURIComponent($("txt-team").value)}`; };
  $("txt-team").addEventListener("input", updateMail);
  updateMail();
  $("btn-team-copy").addEventListener("click", async () => {
    const ok = await copyText(`To: ${teamEmail}\nSubject: MaskDock Team pilot\n\n${$("txt-team").value}`);
    if (!ok) $("txt-team").select();
    $("team-status").textContent = ok ? t().copied : t().copyFail;
  });

  $("btn-proof-refresh").addEventListener("click", proof);
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.addEventListener("controllerchange", proof);
    navigator.serviceWorker.register("./sw.js").then(() => navigator.serviceWorker.ready).then(proof).catch(proof);
  }

  txtInput.value = PRESETS.hero;
  studio.loadSample().then(() => studio.notify());
  applyLang();
  refreshPlan();
}

init();
