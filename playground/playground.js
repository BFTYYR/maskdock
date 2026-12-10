import { redact, rehydrate } from "../extension/engine/redactor.js";
import { processBrowserFile } from "../extension/engine/file_airlock.js";
import { buildPrivacyReceipt } from "../extension/engine/receipt.js";
import { openCanvasRedactor } from "../extension/ui/canvas_redactor.js";
import { getEffectiveTheme, syncThemeIconButton } from "../extension/ui/theme_icon.js";

const PRESETS = {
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
    version: "v2.4.1"
  }, null, 2),
};

const UI_TEXT = {
  en: {
    navPg: "Playground", navAirlock: "Screenshot Airlock", navProof: "Zero-Network Proof", navPricing: "Pricing", navPrivacy: "Privacy",
    ctaNav: "Pricing",
    heroBadge: "Zero External Permissions · 100% Local Browser Airlock",
    heroTitle: "Stop Leaking Secrets to AI. Re-hydrate Replies Locally.",
    heroSub: "55+ secret detectors, .docx/.xlsx/.pdf Office Airlock, Screenshot EXIF Redactor, and format-preserving Synthetic tokens — zero bytes ever touch our servers.",
    ctaPrimary: "Chrome Web Store — Coming Soon", ctaSecondary: "Try Live Below ↓",
    pgTitle: "Interactive Zero-Server Workbench", pgSub: "Runs the exact MaskDock ES modules locally in your browser tab.",
    pgLeft: "1. Raw Input & Live Detection", pgRight: "2. What AI Sees & Local Re-hydration",
    lblInline: "Inline Leak Highlights", btnMask: "Mask Locally", btnCopy: "Copy Masked",
    btnRehydrate: "Simulate AI Reply & Re-hydrate", btnReceipt: "Download Privacy Receipt",
    airlockSec: "Office File & Screenshot Canvas Airlock",
    fileTitle: "Native-ZIP File Airlock", fileSub: "Sanitize documents in memory before uploading to any AI chat (Max 5 MB).",
    dropLabel: "Drop a file here or click to browse",
    shotTitle: "Live Screenshot EXIF Redactor", shotSub: "Redact secrets on screenshots and strip 100% of EXIF/GPS metadata via Canvas.",
    btnSampleShot: "Load Sample Leak Screenshot", lblUploadShot: "Upload Image",
    proofTitle: "Verify in 10 Seconds — Zero-Network Proof",
    pricingTitle: "Simple, Offline-First Pricing",
    footerCopy: "0 bytes transmitted · MV3 Local Architecture",
    waiting: "Waiting for input...",
    empty: "(empty)",
    findingsUnit: "findings",
    copied: "Copied",
    rehydratedPrefix: "AI Reply (Locally Re-hydrated):",
  },
  tr: {
    navPg: "Deneme Alanı", navAirlock: "Ekran Görüntüsü Kilidi", navProof: "Sıfır-Ağ Kanıtı", navPricing: "Fiyatlandırma", navPrivacy: "Gizlilik",
    ctaNav: "Fiyatlar",
    heroBadge: "Harici İzin Yok · %100 Yerel Tarayıcı Hava Kilidi",
    heroTitle: "Yapay Zekaya Sır Sızdırmayı Durdurun. Yanıtları Yerel Geri Açın.",
    heroSub: "55+ sır algılayıcı, .docx/.xlsx/.pdf Ofis Kilidi, Ekran Görüntüsü EXIF Sansürü ve sentetik tokenlar — sunucularımıza tek bayt gitmez.",
    ctaPrimary: "Chrome Web Store — Çok Yakında", ctaSecondary: "Aşağıda Canlı Dene ↓",
    pgTitle: "Etkileşimli Sıfır-Sunucu Çalışma Masası", pgSub: "MaskDock ES modüllerini doğrudan tarayıcınızda yerel çalıştırır.",
    pgLeft: "1. Ham Girdi & Canlı Algılama", pgRight: "2. AI'nın Gördüğü & Yerel Geri Açma",
    lblInline: "Satır İçi Sızıntı Vurguları", btnMask: "Yerel Maskele", btnCopy: "Maskeliyi Kopyala",
    btnRehydrate: "AI Yanıtı Simüle Et & Geri Aç", btnReceipt: "Gizlilik Fişi İndir",
    airlockSec: "Ofis Dosyası & Ekran Görüntüsü Hava Kilidi",
    fileTitle: "Yerel-ZIP Dosya Hava Kilidi", fileSub: "Belgeleri yapay zekaya yüklemeden önce bellekte temizleyin (Maks 5 MB).",
    dropLabel: "Dosyayı buraya bırakın veya seçmek için tıklayın",
    shotTitle: "Canlı Ekran Görüntüsü EXIF Sansürü", shotSub: "Ekran görüntülerindeki sırları sansürleyin ve EXIF/GPS verisini %100 silin.",
    btnSampleShot: "Örnek Sızıntılı Ekran Yükle", lblUploadShot: "Görsel Yükle",
    proofTitle: "10 Saniyede Doğrulayın — Sıfır-Ağ Kanıtı",
    pricingTitle: "Basit, Çevrimdışı-Öncelikli Fiyatlandırma",
    footerCopy: "0 bayt iletildi · MV3 Yerel Mimari",
    waiting: "Girdi bekleniyor...",
    empty: "(boş)",
    findingsUnit: "bulgu",
    copied: "Kopyalandı",
    rehydratedPrefix: "AI Yanıtı (Yerel Geri Açılmış):",
  },
};

function renderInlineHighlights(container, rawText, findings, waitingText = "Waiting for input...") {
  while (container.firstChild) container.removeChild(container.firstChild);
  if (!rawText) {
    container.textContent = waitingText;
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

async function createSampleLeakPngFile() {
  const canvas = document.createElement("canvas");
  canvas.width = 560;
  canvas.height = 240;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#0F172A";
  ctx.fillRect(0, 0, 560, 240);
  ctx.fillStyle = "#34D399";
  ctx.font = "bold 18px monospace";
  ctx.fillText("CONFIDENTIAL PROD ENV", 24, 48);
  ctx.fillStyle = "#FCA5A5";
  ctx.font = "16px monospace";
  ctx.fillText("AWS_KEY=AKIA" + "9X7K2M4P8Q1R5T3V", 24, 100);
  ctx.fillText("IBAN=TR330006100519786457841326", 24, 140);
  ctx.fillStyle = "#94A3B8";
  ctx.font = "13px sans-serif";
  ctx.fillText("Drag a box over the red secrets and click Apply.", 24, 196);
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  return new File([blob], "sample_leak_screenshot.png", { type: "image/png" });
}

document.addEventListener("DOMContentLoaded", () => {
  let lang = "en";
  let mode = "standard";
  let lastVault = {};
  let lastMasked = "";
  let lastCategoryCounts = {};
  let lastFindingsCount = 0;

  const btnLang = document.getElementById("btn-lang");
  const btnTheme = document.getElementById("btn-theme");
  const btnSample = document.getElementById("btn-sample");
  const presetFinance = document.getElementById("preset-finance");
  const presetJson = document.getElementById("preset-json");
  const presetClear = document.getElementById("preset-clear");
  const btnMask = document.getElementById("btn-mask");
  const btnCopyMasked = document.getElementById("btn-copy-masked");
  const btnRehydrate = document.getElementById("btn-rehydrate");
  const btnReceipt = document.getElementById("btn-receipt");
  const txtInput = document.getElementById("txt-input");
  const inlineHighlights = document.getElementById("inline-highlights");
  const statSummary = document.getElementById("stat-summary");
  const catSummary = document.getElementById("cat-summary");
  const outMasked = document.getElementById("out-masked");
  const outRehydrated = document.getElementById("out-rehydrated");
  const inpFile = document.getElementById("inp-file");
  const dropzone = document.getElementById("dropzone");
  const outFile = document.getElementById("out-file");
  const lnkDownload = document.getElementById("lnk-download");
  const btnSampleShot = document.getElementById("btn-sample-screenshot");
  const inpShotFile = document.getElementById("inp-shot-file");
  const outShot = document.getElementById("out-shot");
  const lnkShotDownload = document.getElementById("lnk-shot-download");
  const segModeBtns = [
    document.getElementById("seg-mode-standard"),
    document.getElementById("seg-mode-code"),
    document.getElementById("seg-mode-synthetic"),
  ];

  function applyLang() {
    const t = UI_TEXT[lang] || UI_TEXT.en;
    document.documentElement.lang = lang;
    btnLang.textContent = lang.toUpperCase();
    document.getElementById("nav-pg").textContent = t.navPg;
    document.getElementById("nav-airlock").textContent = t.navAirlock;
    document.getElementById("nav-proof").textContent = t.navProof;
    document.getElementById("nav-pricing").textContent = t.navPricing;
    document.getElementById("nav-privacy").textContent = t.navPrivacy;
    document.getElementById("cta-nav-install").textContent = t.ctaNav;
    document.getElementById("hero-badge").textContent = t.heroBadge;
    document.getElementById("hero-title").textContent = t.heroTitle;
    document.getElementById("hero-sub").textContent = t.heroSub;
    document.getElementById("cta-hero-primary").textContent = t.ctaPrimary;
    document.getElementById("cta-hero-secondary").textContent = t.ctaSecondary;
    document.getElementById("pg-title").textContent = t.pgTitle;
    document.getElementById("pg-sub").textContent = t.pgSub;
    document.getElementById("pg-left-title").textContent = t.pgLeft;
    document.getElementById("pg-right-title").textContent = t.pgRight;
    document.getElementById("lbl-inline").textContent = t.lblInline;
    btnMask.textContent = t.btnMask;
    btnCopyMasked.textContent = t.btnCopy;
    btnRehydrate.textContent = t.btnRehydrate;
    btnReceipt.textContent = t.btnReceipt;
    document.getElementById("airlock-sec-title").textContent = t.airlockSec;
    document.getElementById("file-card-title").textContent = t.fileTitle;
    document.getElementById("file-card-sub").textContent = t.fileSub;
    document.getElementById("dropzone-label").textContent = t.dropLabel;
    document.getElementById("shot-card-title").textContent = t.shotTitle;
    document.getElementById("shot-card-sub").textContent = t.shotSub;
    btnSampleShot.textContent = t.btnSampleShot;
    document.getElementById("lbl-upload-shot").textContent = t.lblUploadShot;
    document.getElementById("proof-title").textContent = t.proofTitle;
    document.getElementById("pricing-title").textContent = t.pricingTitle;
    document.getElementById("footer-copy").textContent = t.footerCopy;
    if (!txtInput.value) {
      inlineHighlights.textContent = t.waiting;
    }
    syncThemeIconButton(btnTheme, lang);
  }

  function runMask() {
    const t = UI_TEXT[lang] || UI_TEXT.en;
    const raw = txtInput.value || "";
    const res = redact(raw, { mode });
    lastVault = res.vaultEntries;
    lastMasked = res.maskedText;
    lastFindingsCount = res.findings.length;
    lastCategoryCounts = {};
    for (const f of res.findings) {
      const c = f.category || "api";
      lastCategoryCounts[c] = (lastCategoryCounts[c] || 0) + 1;
    }

    renderInlineHighlights(inlineHighlights, raw, res.findings, t.waiting);
    outMasked.textContent = res.maskedText || t.empty;
    outRehydrated.hidden = true;
    statSummary.textContent = `${res.stats.totalFindings} ${t.findingsUnit} · ${res.stats.durationMs} ms`;
    statSummary.className = res.stats.totalFindings > 0 ? "md-pill warn" : "md-pill";

    while (catSummary.firstChild) catSummary.removeChild(catSummary.firstChild);
    const cats = Object.entries(lastCategoryCounts);
    if (cats.length > 0) {
      catSummary.hidden = false;
      for (const [cat, cnt] of cats) {
        const pill = document.createElement("span");
        pill.className = "md-pill";
        pill.textContent = `${cat.toUpperCase()}: ${cnt}`;
        catSummary.appendChild(pill);
      }
    } else {
      catSummary.hidden = true;
    }
  }

  btnTheme.addEventListener("click", () => {
    const cur = getEffectiveTheme();
    document.documentElement.setAttribute("data-theme", cur === "light" ? "dark" : "light");
    syncThemeIconButton(btnTheme, lang);
  });

  btnLang.addEventListener("click", () => {
    lang = lang === "en" ? "tr" : "en";
    applyLang();
  });

  segModeBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      mode = btn.dataset.mode;
      segModeBtns.forEach((b) => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
      runMask();
    });
  });

  btnSample.addEventListener("click", () => { txtInput.value = PRESETS.env; runMask(); });
  presetFinance.addEventListener("click", () => { txtInput.value = PRESETS.finance; runMask(); });
  presetJson.addEventListener("click", () => { txtInput.value = PRESETS.json; runMask(); });
  presetClear.addEventListener("click", () => { txtInput.value = ""; runMask(); });
  txtInput.addEventListener("input", runMask);
  btnMask.addEventListener("click", runMask);

  btnCopyMasked.addEventListener("click", async () => {
    if (lastMasked && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(lastMasked);
      btnCopyMasked.textContent = (UI_TEXT[lang] || UI_TEXT.en).copied;
      setTimeout(() => applyLang(), 1200);
    }
  });

  btnRehydrate.addEventListener("click", () => {
    if (!lastMasked) return;
    outRehydrated.hidden = false;
    outRehydrated.textContent = `${(UI_TEXT[lang] || UI_TEXT.en).rehydratedPrefix}\n${rehydrate(lastMasked, lastVault)}`;
  });

  btnReceipt.addEventListener("click", () => {
    const receipt = buildPrivacyReceipt({
      categoryCounts: lastCategoryCounts,
      blockedCount: lastFindingsCount,
      tokenCount: Object.keys(lastVault).length,
      mode,
    });
    const blob = new Blob([JSON.stringify(receipt, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "maskdock-privacy-receipt.json";
    a.click();
    URL.revokeObjectURL(url);
  });

  async function handleFile(file) {
    if (!file) return;
    const res = await processBrowserFile(file, { mode });
    outFile.hidden = false;
    outFile.textContent = `[${res.status}] ${res.message} (Findings: ${res.findings.length})`;
    if (res.safeToUpload && res.cleanFile) {
      lnkDownload.href = URL.createObjectURL(res.cleanFile);
      lnkDownload.download = `clean_${file.name}`;
      lnkDownload.textContent = `Download Clean ${file.name}`;
      lnkDownload.hidden = false;
    } else if (res.summaryBytes) {
      const summaryBlob = new Blob([res.summaryBytes], { type: "text/plain" });
      lnkDownload.href = URL.createObjectURL(summaryBlob);
      lnkDownload.download = `${file.name}_masked_summary.txt`;
      lnkDownload.textContent = "Download Masked .TXT Summary";
      lnkDownload.hidden = false;
    } else {
      lnkDownload.hidden = true;
    }
  }

  inpFile.addEventListener("change", () => handleFile(inpFile.files?.[0]));
  dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    const f = e.dataTransfer?.files?.[0];
    if (f) handleFile(f);
  });

  async function runCanvasDemo(file) {
    if (!file) return;
    const out = await openCanvasRedactor(file, { lang });
    if ((out.action === "apply" || out.action === "original") && out.file) {
      outShot.hidden = false;
      outShot.textContent = `Clean PNG ready: ${out.file.name} (${out.file.size} bytes, EXIF stripped)`;
      lnkShotDownload.href = URL.createObjectURL(out.file);
      lnkShotDownload.download = out.file.name;
      lnkShotDownload.hidden = false;
    }
  }

  btnSampleShot.addEventListener("click", async () => {
    const sampleFile = await createSampleLeakPngFile();
    await runCanvasDemo(sampleFile);
  });

  inpShotFile.addEventListener("change", () => runCanvasDemo(inpShotFile.files?.[0]));
  applyLang();
});
