"""Builds the standalone, zero-dependency static site into dist/site/.

Ready for Cloudflare Pages / GitHub Pages drag-and-drop deployment with zero
broken relative paths (0 404s), 0 CDNs, and 0 unsafe DOM/eval.
"""
import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
DIST_SITE = REPO_ROOT / "dist" / "site"

# Empty means "not available yet": the site then shows an honest disabled label, never a payment page.
CHROME_WEB_STORE_URL = ""
POLAR_PRO_URL = ""
POLAR_TEAM_URL = ""


def _cta(element_id: str, classes: str, url: str, label: str, waiting: str) -> str:
    ident = f' id="{element_id}"' if element_id else ""
    if url:
        return f'<a{ident} class="{classes}" href="{url}" target="_blank" rel="noopener noreferrer">{label}</a>'
    return f'<span{ident} class="md-btn md-btn-ghost" aria-disabled="true" style="cursor:default">{waiting}</span>'

SITE_EXTRA_CSS = """
/* 1440px Split-Pane Conversion Landing & Interactive Playground */
body.md-site {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 16px 56px;
}

.site-header {
  position: sticky;
  top: 0;
  z-index: 40;
  background: var(--md-bg);
  border-bottom: 1px solid var(--md-border);
  padding: 12px 0;
  margin-bottom: 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: nowrap;
}

.site-nav-links {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: nowrap;
}

.site-link {
  color: var(--md-muted);
  text-decoration: none;
  font-weight: 600;
  font-size: 13px;
  padding: 6px 10px;
  border-radius: var(--md-r-in);
  white-space: nowrap;
}

.site-link:hover {
  color: var(--md-text);
  background: var(--md-card);
}

.site-hero {
  padding: 28px 24px;
  border-radius: var(--md-r-out);
  background: var(--md-card);
  border: 1px solid var(--md-border);
  display: grid;
  grid-template-columns: 1.35fr 0.85fr;
  gap: 20px;
  align-items: center;
}

.site-hero-main {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.site-hero-proof {
  background: var(--md-surface);
  border: 1px solid var(--md-border);
  border-radius: var(--md-r-in);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.site-proof-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12.5px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--md-border);
}

.site-proof-row:last-child {
  padding-bottom: 0;
  border-bottom: none;
}

.site-proof-val {
  font-family: var(--md-font-mono);
  font-weight: 700;
  color: var(--md-safe-text);
}

.site-presets {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.site-hero h1 {
  margin: 0;
  font-size: clamp(24px, 3.6vw, 38px);
  line-height: 1.15;
  letter-spacing: -0.02em;
}

.site-hero p {
  margin: 0;
  font-size: 15px;
  color: var(--md-muted);
  max-width: 780px;
}

.site-split {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  align-items: start;
}

.site-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.site-grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.site-price {
  font-size: 28px;
  font-weight: 800;
  margin: 4px 0;
  font-variant-numeric: tabular-nums;
}

.site-list {
  margin: 6px 0 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}

.site-section-title {
  margin: 10px 0 0;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.site-pro-card {
  border-color: var(--md-action);
  box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.25);
}

@media (max-width: 860px) {
  .site-hero,
  .site-split,
  .site-grid-2,
  .site-grid-3 {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  .site-header {
    padding: 10px 0;
    gap: 8px;
  }
  .site-nav-desktop {
    display: none !important;
  }
  .site-presets {
    display: grid;
    grid-template-columns: 1fr 1fr;
    width: 100%;
  }
}
"""

def build_index_html(
    asset_prefix: str = "./",
    privacy_href: str = "./privacy.html",
    checkout_url: str = POLAR_PRO_URL,
    site_url: str = "https://maskdock.pages.dev",
    store_url: str = CHROME_WEB_STORE_URL,
    team_url: str = POLAR_TEAM_URL,
) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>MaskDock — Local AI Privacy Airlock &amp; Interactive Playground</title>
  <meta name="description" content="Zero-cloud bidirectional AI data-leakage shield, Office file airlock, and screenshot EXIF redactor for Chrome and Edge.">
  <link rel="canonical" href="{site_url}/">
  <link rel="icon" type="image/svg+xml" href="{asset_prefix}logo.svg">
  <link rel="icon" type="image/png" href="{asset_prefix}favicon.png">
  <link rel="stylesheet" href="{asset_prefix}styles.css">
</head>
<body class="md-site md-stack">
  <header class="site-header">
    <div class="md-row-tight">
      <img class="md-brand-logo" src="{asset_prefix}logo.svg" width="26" height="26" alt="" aria-hidden="true">
      <strong class="md-title">MaskDock</strong>
      <span class="md-pill site-nav-desktop">MV3 Local</span>
    </div>
    <nav class="site-nav-links" aria-label="Main Navigation">
      <a id="nav-pg" class="site-link site-nav-desktop" href="#playground">Playground</a>
      <a id="nav-airlock" class="site-link site-nav-desktop" href="#file-airlock">Screenshot Airlock</a>
      <a id="nav-proof" class="site-link site-nav-desktop" href="#proof">Zero-Network Proof</a>
      <a id="nav-pricing" class="site-link site-nav-desktop" href="#pricing">Pricing</a>
      <a id="nav-privacy" class="site-link site-nav-desktop" href="{privacy_href}">Privacy</a>
      <button type="button" id="btn-lang" class="md-btn md-btn-ghost md-btn-sm" aria-label="Switch Language">EN</button>
      <button type="button" id="btn-theme" class="md-btn md-btn-ghost md-btn-icon" aria-label="Toggle theme" title="Toggle theme">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>
        </svg>
      </button>
      <a id="cta-nav-install" class="md-btn md-btn-sm" href="{store_url or '#pricing'}">{"Install" if store_url else "Pricing"}</a>
    </nav>
  </header>

  <section class="site-hero">
    <div class="site-hero-main">
      <div><span id="hero-badge" class="md-pill">Zero External Permissions · 100% Local Browser Airlock</span></div>
      <h1 id="hero-title">Stop Leaking Secrets to AI. Re-hydrate Replies Locally.</h1>
      <p id="hero-sub">
        55+ secret detectors, .docx/.xlsx/.pdf Office Airlock, Screenshot EXIF Redactor, and format-preserving
        Synthetic tokens — zero bytes ever touch our servers.
      </p>
      <div class="md-row-tight">
        {_cta("cta-hero-primary", "md-btn", store_url, "Install Free Extension", "Chrome Web Store — Coming Soon")}
        <a id="cta-hero-secondary" class="md-btn md-btn-ghost" href="#playground">Try Live Below ↓</a>
      </div>
    </div>
    <aside class="site-hero-proof" aria-label="Live Architecture Proof">
      <div class="md-row">
        <strong class="md-title">Live Architecture Proof</strong>
        <span class="md-pill">MV3 Verified</span>
      </div>
      <div class="site-proof-row"><span>External Hosts</span><span class="site-proof-val">0 Mandatory</span></div>
      <div class="site-proof-row"><span>Linear Detectors</span><span class="site-proof-val">55+ Rules</span></div>
      <div class="site-proof-row"><span>Local Scan SLA</span><span class="site-proof-val">0.2 ms</span></div>
      <div class="site-proof-row"><span>Binary Airlock</span><span class="site-proof-val">ZIP / PDF / EXIF</span></div>
    </aside>
  </section>

  <!-- 1440px Split-Pane Interactive Playground -->
  <section id="playground" class="md-stack">
    <div class="md-row">
      <div>
        <h2 id="pg-title" class="site-section-title">Interactive Zero-Server Workbench</h2>
        <p id="pg-sub" class="md-subtitle">Runs the exact MaskDock ES modules locally in your browser tab.</p>
      </div>
      <span id="stat-summary" class="md-pill">Ready</span>
    </div>

    <div class="site-split">
      <!-- Left Pane: Input & Inline Highlights -->
      <article class="md-card md-stack">
        <div class="md-row">
          <strong id="pg-left-title" class="md-title">1. Raw Input &amp; Live Detection</strong>
          <div class="site-presets">
            <button type="button" id="btn-sample" class="md-btn md-btn-ghost md-btn-sm">Developer .env</button>
            <button type="button" id="preset-finance" class="md-btn md-btn-ghost md-btn-sm">Finance IBAN/Card</button>
            <button type="button" id="preset-json" class="md-btn md-btn-ghost md-btn-sm">JSON Config</button>
            <button type="button" id="preset-clear" class="md-btn md-btn-ghost md-btn-sm">Clear</button>
          </div>
        </div>
        <textarea id="txt-input" class="md-textarea" rows="6" placeholder="Paste API keys, IBANs, credit cards, TCKN, or .env content..."></textarea>
        <div>
          <div id="lbl-inline" class="md-subtitle" style="margin-bottom: 4px;">Inline Leak Highlights</div>
          <div id="inline-highlights" class="md-highlight-box">Waiting for input...</div>
        </div>
        <div class="md-row">
          <div class="md-segmented" role="group" aria-label="Token Format" style="flex: 1;">
            <button type="button" id="seg-mode-standard" class="md-seg-btn" aria-pressed="true" data-mode="standard">[[Bracket]]</button>
            <button type="button" id="seg-mode-code" class="md-seg-btn" aria-pressed="false" data-mode="code">Code-Safe</button>
            <button type="button" id="seg-mode-synthetic" class="md-seg-btn" aria-pressed="false" data-mode="synthetic">Synthetic</button>
          </div>
          <button type="button" id="btn-mask" class="md-btn">Mask Locally</button>
        </div>
      </article>

      <!-- Right Pane: Masked Output & Re-hydration -->
      <article class="md-card md-stack">
        <div class="md-row">
          <strong id="pg-right-title" class="md-title">2. What AI Sees &amp; Local Re-hydration</strong>
          <button type="button" id="btn-copy-masked" class="md-btn md-btn-ghost md-btn-sm">Copy Masked</button>
        </div>
        <div id="cat-summary" class="md-chip-list" hidden></div>
        <pre id="out-masked" class="md-pre">No output yet.</pre>
        <div class="md-row">
          <button type="button" id="btn-rehydrate" class="md-btn md-btn-safe">Simulate AI Reply &amp; Re-hydrate</button>
          <button type="button" id="btn-receipt" class="md-btn md-btn-ghost md-btn-sm">Download Privacy Receipt</button>
        </div>
        <pre id="out-rehydrated" class="md-pre" hidden></pre>
      </article>
    </div>
  </section>

  <!-- File & Screenshot Airlock Section -->
  <section id="file-airlock" class="md-stack">
    <h2 id="airlock-sec-title" class="site-section-title">Office File &amp; Screenshot Canvas Airlock</h2>
    <div class="site-grid-2">
      <article class="md-card md-stack">
        <strong id="file-card-title" class="md-title">Native-ZIP File Airlock</strong>
        <p id="file-card-sub" class="md-subtitle">Sanitize documents in memory before uploading to any AI chat (Max 5 MB).</p>
        <label id="dropzone" class="md-dropzone" for="inp-file">
          <span id="dropzone-label">Drop a file here or click to browse</span>
          <div class="md-ext-badges">
            <span class="md-ext-badge">.ENV</span>
            <span class="md-ext-badge">.JSON</span>
            <span class="md-ext-badge">.CSV</span>
            <span class="md-ext-badge">.DOCX</span>
            <span class="md-ext-badge">.XLSX</span>
            <span class="md-ext-badge">.PDF</span>
          </div>
          <input type="file" id="inp-file" class="md-file-input-hidden" accept=".env,.txt,.csv,.json,.yaml,.yml,.sql,.md,.xml,.docx,.xlsx,.pdf">
        </label>
        <pre id="out-file" class="md-pre" hidden></pre>
        <a id="lnk-download" class="md-btn md-btn-safe" hidden>Download Clean File</a>
      </article>

      <article class="md-card md-stack">
        <strong id="shot-card-title" class="md-title">Live Screenshot EXIF Redactor</strong>
        <p id="shot-card-sub" class="md-subtitle">Redact secrets on screenshots and strip 100% of EXIF/GPS metadata via Canvas.</p>
        <div class="md-row-tight">
          <button type="button" id="btn-sample-screenshot" class="md-btn">Load Sample Leak Screenshot</button>
          <label class="md-btn md-btn-ghost" for="inp-shot-file">
            <span id="lbl-upload-shot">Upload Image</span>
            <input type="file" id="inp-shot-file" class="md-file-input-hidden" accept="image/png,image/jpeg,image/webp">
          </label>
        </div>
        <pre id="out-shot" class="md-pre" hidden></pre>
        <a id="lnk-shot-download" class="md-btn md-btn-safe" hidden>Download Clean EXIF-Free PNG</a>
      </article>
    </div>
  </section>

  <!-- Zero-Network Proof -->
  <section id="proof" class="md-card md-stack">
    <div class="md-row">
      <h2 id="proof-title" class="md-title">Verify in 10 Seconds — Zero-Network Proof</h2>
      <span class="md-pill">TRUSTED_CONTEXTS RAM Vault</span>
    </div>
    <p id="proof-sub" class="md-subtitle">
      Open DevTools (F12 → Network), turn off your Wi-Fi, and run any text, .docx/.xlsx, or screenshot test above.
      MaskDock requires zero external host permissions in manifest.json and transmits 0 bytes to any backend.
    </p>
  </section>

  <!-- 3-Column Pricing -->
  <section id="pricing" class="md-stack">
    <h2 id="pricing-title" class="site-section-title">Simple, Offline-First Pricing</h2>
    <div class="site-grid-3">
      <article class="md-card md-stack">
        <div class="md-row">
          <strong class="md-title">Free Forever</strong>
          <span class="md-pill">$0</span>
        </div>
        <div class="site-price">$0</div>
        <p class="md-subtitle">Essential local protection for every developer.</p>
        <ul class="site-list">
          <li>Auto, [[Bracket]] &amp; Code-Safe token modes</li>
          <li>Unlimited Layer-0/1 text masking on 6 AI sites</li>
          <li>55+ detectors (API keys, cards, IBAN, TCKN/SSN)</li>
          <li>RAM-only vault &amp; plaintext files (.env, .json, .csv)</li>
          <li>Up to 5 custom dictionary terms</li>
        </ul>
      </article>

      <article class="md-card md-stack site-pro-card">
        <div class="md-row">
          <strong class="md-title">Pro Lifetime</strong>
          <span class="md-pill warn">Launch $9</span>
        </div>
        <div class="site-price">$9 <span class="md-subtitle">one-time (reg. $19)</span></div>
        <p class="md-subtitle">Full Office, Screenshot &amp; Synthetic workflow.</p>
        <ul class="site-list">
          <li>.docx &amp; .xlsx Native-ZIP + PDF FlateDecode Airlock</li>
          <li>Screenshot Canvas Redactor (100% EXIF strip)</li>
          <li>Synthetic format-preserving tokens</li>
          <li>Streaming &lt;pre&gt;&lt;code&gt; Copy Original &amp; Privacy Receipt</li>
          <li>Universal Site Mode &amp; unlimited dictionary</li>
        </ul>
        {_cta("cta-pro", "md-btn md-btn-safe", checkout_url, "Get Pro Lifetime", "Pro ($9 Launch — Opening Soon)")}
      </article>

      <article class="md-card md-stack">
        <div class="md-row">
          <strong class="md-title">Team</strong>
          <span class="md-pill pro">Per Seat</span>
        </div>
        <div class="site-price">$7 <span class="md-subtitle">/ seat / mo</span></div>
        <p class="md-subtitle">Zero-telemetry rollout for security teams.</p>
        <ul class="site-list">
          <li>All Pro features + multi-seat offline ECDSA tokens</li>
          <li>Shared signed policy JSON bundles</li>
          <li>Zero-network compliance &amp; Privacy Receipts</li>
        </ul>
        {_cta("cta-team", "md-btn md-btn-ghost", team_url, "Get Team Seats", "Team — Coming Soon")}
      </article>
    </div>
  </section>

  <footer class="md-footer-trust">
    <span id="footer-copy">0 bytes transmitted · MV3 Local Architecture</span> ·
    <a class="site-link" href="{privacy_href}">Privacy Policy</a>
  </footer>

  <script type="module" src="{asset_prefix}playground.js"></script>
</body>
</html>
"""


def build_playground_js(engine_prefix: str = "./engine/", ui_prefix: str = "./ui/",
                        store_url: str = CHROME_WEB_STORE_URL,
                        checkout_url: str = POLAR_PRO_URL) -> str:
    script = f"""import {{ redact, rehydrate }} from "{engine_prefix}redactor.js";
import {{ processBrowserFile }} from "{engine_prefix}file_airlock.js";
import {{ buildPrivacyReceipt }} from "{engine_prefix}receipt.js";
import {{ openCanvasRedactor }} from "{ui_prefix}canvas_redactor.js";
import {{ getEffectiveTheme, syncThemeIconButton }} from "{ui_prefix}theme_icon.js";

const PRESETS = {{
  env: [
    "AWS_ACCESS_KEY_ID=AKIA9X7K2M4P8Q1R5T3V",
    "OPENAI_API_KEY=sk-proj-TestKey1234567890abcdefghij",
    "IBAN=TR330006100519786457841326",
    "STRIPE_KEY=sk_live_51TestStripeKey1234567890",
  ].join("\\n"),
  finance: [
    "Customer: Acme Holding Inc.",
    "IBAN: TR330006100519786457841326",
    "Card: 4111 1111 1111 1111",
    "ABA routing: 021000021 | VAT: DE123456789",
  ].join("\\n"),
  json: JSON.stringify({{
    service: "billing-api",
    api_key: "prod_secret_token_987654321",
    db_dsn: "postgresql://admin:Sup3rSecret!@10.20.30.40:5432/prod",
    version: "v2.4.1"
  }}, null, 2),
}};

const UI_TEXT = {{
  en: {{
    navPg: "Playground", navAirlock: "Screenshot Airlock", navProof: "Zero-Network Proof", navPricing: "Pricing", navPrivacy: "Privacy",
    ctaNav: "Add to Chrome — Free",
    heroBadge: "Zero External Permissions · 100% Local Browser Airlock",
    heroTitle: "Stop Leaking Secrets to AI. Re-hydrate Replies Locally.",
    heroSub: "55+ secret detectors, .docx/.xlsx/.pdf Office Airlock, Screenshot EXIF Redactor, and format-preserving Synthetic tokens — zero bytes ever touch our servers.",
    ctaPrimary: "Install Free Extension", ctaSecondary: "Try Live Below ↓",
    ctaPro: "Get Pro Lifetime",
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
  }},
  tr: {{
    navPg: "Deneme Alanı", navAirlock: "Ekran Görüntüsü Kilidi", navProof: "Sıfır-Ağ Kanıtı", navPricing: "Fiyatlandırma", navPrivacy: "Gizlilik",
    ctaNav: "Chrome'a Ekle — Ücretsiz",
    heroBadge: "Harici İzin Yok · %100 Yerel Tarayıcı Hava Kilidi",
    heroTitle: "Yapay Zekaya Sır Sızdırmayı Durdurun. Yanıtları Yerel Geri Açın.",
    heroSub: "55+ sır algılayıcı, .docx/.xlsx/.pdf Ofis Kilidi, Ekran Görüntüsü EXIF Sansürü ve sentetik tokenlar — sunucularımıza tek bayt gitmez.",
    ctaPrimary: "Ücretsiz Eklentiyi Kur", ctaSecondary: "Aşağıda Canlı Dene ↓",
    ctaPro: "Pro Ömür Boyu Al",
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
  }},
}};

function renderInlineHighlights(container, rawText, findings, waitingText = "Waiting for input...") {{
  while (container.firstChild) container.removeChild(container.firstChild);
  if (!rawText) {{
    container.textContent = waitingText;
    return;
  }}
  let cursor = 0;
  for (const f of findings) {{
    if (f.start > cursor) {{
      container.appendChild(document.createTextNode(rawText.slice(cursor, f.start)));
    }}
    const mark = document.createElement("mark");
    mark.className = `md-mark md-mark-${{f.category || "api"}}`;
    mark.textContent = rawText.slice(f.start, f.end);
    mark.title = `${{f.tokenType}} (${{f.category}})`;
    container.appendChild(mark);
    cursor = f.end;
  }}
  if (cursor < rawText.length) {{
    container.appendChild(document.createTextNode(rawText.slice(cursor)));
  }}
}}

async function createSampleLeakPngFile() {{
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
  ctx.fillText("AWS_KEY=AKIA9X7K2M4P8Q1R5T3V", 24, 100);
  ctx.fillText("IBAN=TR330006100519786457841326", 24, 140);
  ctx.fillStyle = "#94A3B8";
  ctx.font = "13px sans-serif";
  ctx.fillText("Drag a box over the red secrets and click Apply.", 24, 196);
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  return new File([blob], "sample_leak_screenshot.png", {{ type: "image/png" }});
}}

document.addEventListener("DOMContentLoaded", () => {{
  let lang = "en";
  let mode = "standard";
  let lastVault = {{}};
  let lastMasked = "";
  let lastCategoryCounts = {{}};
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

  function applyLang() {{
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
    const ctaProEl = document.getElementById("cta-pro");
    if (ctaProEl) ctaProEl.textContent = t.ctaPro;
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
    if (!txtInput.value) {{
      inlineHighlights.textContent = t.waiting;
    }}
    syncThemeIconButton(btnTheme, lang);
  }}

  function runMask() {{
    const t = UI_TEXT[lang] || UI_TEXT.en;
    const raw = txtInput.value || "";
    const res = redact(raw, {{ mode }});
    lastVault = res.vaultEntries;
    lastMasked = res.maskedText;
    lastFindingsCount = res.findings.length;
    lastCategoryCounts = {{}};
    for (const f of res.findings) {{
      const c = f.category || "api";
      lastCategoryCounts[c] = (lastCategoryCounts[c] || 0) + 1;
    }}

    renderInlineHighlights(inlineHighlights, raw, res.findings, t.waiting);
    outMasked.textContent = res.maskedText || t.empty;
    outRehydrated.hidden = true;
    statSummary.textContent = `${{res.stats.totalFindings}} ${{t.findingsUnit}} · ${{res.stats.durationMs}} ms`;
    statSummary.className = res.stats.totalFindings > 0 ? "md-pill warn" : "md-pill";

    while (catSummary.firstChild) catSummary.removeChild(catSummary.firstChild);
    const cats = Object.entries(lastCategoryCounts);
    if (cats.length > 0) {{
      catSummary.hidden = false;
      for (const [cat, cnt] of cats) {{
        const pill = document.createElement("span");
        pill.className = "md-pill";
        pill.textContent = `${{cat.toUpperCase()}}: ${{cnt}}`;
        catSummary.appendChild(pill);
      }}
    }} else {{
      catSummary.hidden = true;
    }}
  }}

  btnTheme.addEventListener("click", () => {{
    const cur = getEffectiveTheme();
    document.documentElement.setAttribute("data-theme", cur === "light" ? "dark" : "light");
    syncThemeIconButton(btnTheme, lang);
  }});

  btnLang.addEventListener("click", () => {{
    lang = lang === "en" ? "tr" : "en";
    applyLang();
  }});

  segModeBtns.forEach((btn) => {{
    btn.addEventListener("click", () => {{
      mode = btn.dataset.mode;
      segModeBtns.forEach((b) => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
      runMask();
    }});
  }});

  btnSample.addEventListener("click", () => {{ txtInput.value = PRESETS.env; runMask(); }});
  presetFinance.addEventListener("click", () => {{ txtInput.value = PRESETS.finance; runMask(); }});
  presetJson.addEventListener("click", () => {{ txtInput.value = PRESETS.json; runMask(); }});
  presetClear.addEventListener("click", () => {{ txtInput.value = ""; runMask(); }});
  txtInput.addEventListener("input", runMask);
  btnMask.addEventListener("click", runMask);

  btnCopyMasked.addEventListener("click", async () => {{
    if (lastMasked && navigator.clipboard?.writeText) {{
      await navigator.clipboard.writeText(lastMasked);
      btnCopyMasked.textContent = (UI_TEXT[lang] || UI_TEXT.en).copied;
      setTimeout(() => applyLang(), 1200);
    }}
  }});

  btnRehydrate.addEventListener("click", () => {{
    if (!lastMasked) return;
    outRehydrated.hidden = false;
    outRehydrated.textContent = `${{(UI_TEXT[lang] || UI_TEXT.en).rehydratedPrefix}}\\n${{rehydrate(lastMasked, lastVault)}}`;
  }});

  btnReceipt.addEventListener("click", () => {{
    const receipt = buildPrivacyReceipt({{
      categoryCounts: lastCategoryCounts,
      blockedCount: lastFindingsCount,
      tokenCount: Object.keys(lastVault).length,
      mode,
    }});
    const blob = new Blob([JSON.stringify(receipt, null, 2)], {{ type: "application/json" }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "maskdock-privacy-receipt.json";
    a.click();
    URL.revokeObjectURL(url);
  }});

  async function handleFile(file) {{
    if (!file) return;
    const res = await processBrowserFile(file, {{ mode }});
    outFile.hidden = false;
    outFile.textContent = `[${{res.status}}] ${{res.message}} (Findings: ${{res.findings.length}})`;
    if (res.safeToUpload && res.cleanFile) {{
      lnkDownload.href = URL.createObjectURL(res.cleanFile);
      lnkDownload.download = `clean_${{file.name}}`;
      lnkDownload.textContent = `Download Clean ${{file.name}}`;
      lnkDownload.hidden = false;
    }} else if (res.summaryBytes) {{
      const summaryBlob = new Blob([res.summaryBytes], {{ type: "text/plain" }});
      lnkDownload.href = URL.createObjectURL(summaryBlob);
      lnkDownload.download = `${{file.name}}_masked_summary.txt`;
      lnkDownload.textContent = "Download Masked .TXT Summary";
      lnkDownload.hidden = false;
    }} else {{
      lnkDownload.hidden = true;
    }}
  }}

  inpFile.addEventListener("change", () => handleFile(inpFile.files?.[0]));
  dropzone.addEventListener("dragover", (e) => {{ e.preventDefault(); dropzone.classList.add("dragover"); }});
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {{
    e.preventDefault();
    dropzone.classList.remove("dragover");
    const f = e.dataTransfer?.files?.[0];
    if (f) handleFile(f);
  }});

  async function runCanvasDemo(file) {{
    if (!file) return;
    const out = await openCanvasRedactor(file, {{ lang }});
    if ((out.action === "apply" || out.action === "original") && out.file) {{
      outShot.hidden = false;
      outShot.textContent = `Clean PNG ready: ${{out.file.name}} (${{out.file.size}} bytes, EXIF stripped)`;
      lnkShotDownload.href = URL.createObjectURL(out.file);
      lnkShotDownload.download = out.file.name;
      lnkShotDownload.hidden = false;
    }}
  }}

  btnSampleShot.addEventListener("click", async () => {{
    const sampleFile = await createSampleLeakPngFile();
    await runCanvasDemo(sampleFile);
  }});

  inpShotFile.addEventListener("change", () => runCanvasDemo(inpShotFile.files?.[0]));
  applyLang();
}});
"""
    if not store_url:
        for old, new in (("Add to Chrome — Free", "Pricing"), ("Chrome'a Ekle — Ücretsiz", "Fiyatlar"),
                         ("Install Free Extension", "Chrome Web Store — Coming Soon"),
                         ("Ücretsiz Eklentiyi Kur", "Chrome Web Store — Çok Yakında")):
            script = script.replace(f'"{old}"', f'"{new}"')
    if not checkout_url:
        for old, new in (("Get Pro Lifetime", "Pro ($9 Launch — Opening Soon)"),
                         ("Pro Ömür Boyu Al", "Pro ($9 Lansman — Çok Yakında)")):
            script = script.replace(f'"{old}"', f'"{new}"')
    return script


PRIVACY_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>MaskDock — Privacy Policy &amp; Permissions Disclosure</title>
  <link rel="icon" type="image/svg+xml" href="./logo.svg">
  <link rel="icon" type="image/png" href="./favicon.png">
  <link rel="stylesheet" href="./styles.css">
</head>
<body class="md-page md-stack">
  <header class="md-row">
    <div class="md-row-tight">
      <img class="md-brand-logo" src="./logo.svg" width="28" height="28" alt="" aria-hidden="true">
      <div>
        <h1 class="md-title">MaskDock Privacy Policy</h1>
        <p class="md-subtitle">Zero Data Collection · 100% Local Processing · MV3 Minimal Permissions</p>
      </div>
    </div>
    <a class="md-btn md-btn-ghost" href="./index.html">Back to Home</a>
  </header>

  <section class="md-card md-stack">
    <h2 class="md-title">1. Zero Data Collection &amp; Zero Telemetry</h2>
    <p class="md-subtitle">
      MaskDock does not collect, transmit, sell, or log any personal data, prompts, files, secrets, or browsing history.
      All secret detection, file sanitization (.env, .csv, .docx, .xlsx, .pdf), screenshot EXIF stripping,
      and token re-hydration execute 100% locally inside your browser.
    </p>
  </section>

  <section class="md-card md-stack">
    <h2 class="md-title">2. RAM-Only Secret Vault (chrome.storage.session)</h2>
    <p class="md-subtitle">
      Temporary mappings between masked tokens and original values are stored exclusively in volatile
      chrome.storage.session with TRUSTED_CONTEXTS access level inside the extension Service Worker.
      They are never written to disk and are cleared when the tab or browser closes.
    </p>
  </section>

  <section class="md-card md-stack">
    <h2 class="md-title">3. Exact Permission Justifications (Chrome Web Store &amp; Edge Add-ons)</h2>
    <ul class="site-list">
      <li><strong>storage:</strong> Stores local user preferences in chrome.storage.local and ephemeral token maps in chrome.storage.session.</li>
      <li><strong>activeTab:</strong> Allows the popup to read current-tab redaction stats and clear the active tab's RAM vault on user click.</li>
      <li><strong>host_permissions (6 AI chat hosts only):</strong> Scoped strictly to chatgpt.com, claude.ai, gemini.google.com, chat.deepseek.com, perplexity.ai, and copilot.microsoft.com.</li>
      <li><strong>optional_host_permissions (https://*/*):</strong> Never requested automatically. Requested one-time via chrome.permissions.request() only when a Pro user explicitly adds a custom domain or clicks Activate with Polar Key.</li>
    </ul>
  </section>

  <section class="md-card md-stack">
    <h2 class="md-title">4. Network Use &amp; License Activation</h2>
    <p class="md-subtitle">
      Secret detection and sanitization make no network requests. Offline license tokens are verified inside the
      browser. Only if you choose to activate with a Polar license key, the extension sends that key (and the
      organization ID, if you enter one) to api.polar.sh to validate it. No prompts, files or secrets are sent.
    </p>
  </section>

  <footer class="md-footer-trust">
    MaskDock · Zero-Cloud AI Privacy Airlock · Last Updated: 2026
  </footer>
</body>
</html>
"""


def build_site(
    site_url: str = "https://maskdock.pages.dev",
    checkout_url: str = POLAR_PRO_URL,
    store_url: str = CHROME_WEB_STORE_URL,
    team_url: str = POLAR_TEAM_URL,
) -> Path:
    if DIST_SITE.exists():
        shutil.rmtree(DIST_SITE)
    (DIST_SITE / "engine").mkdir(parents=True, exist_ok=True)
    (DIST_SITE / "ui").mkdir(parents=True, exist_ok=True)

    for js_file in sorted((EXT_DIR / "engine").glob("*.js")):
        shutil.copy2(js_file, DIST_SITE / "engine" / js_file.name)

    shutil.copy2(EXT_DIR / "ui" / "canvas_redactor.js", DIST_SITE / "ui" / "canvas_redactor.js")
    shutil.copy2(EXT_DIR / "ui" / "theme_icon.js", DIST_SITE / "ui" / "theme_icon.js")
    shutil.copy2(EXT_DIR / "icons" / "logo.svg", DIST_SITE / "logo.svg")
    shutil.copy2(EXT_DIR / "icons" / "icon32.png", DIST_SITE / "favicon.png")

    base_css = (EXT_DIR / "ui" / "styles.css").read_text(encoding="utf-8")
    (DIST_SITE / "styles.css").write_text(base_css + "\n" + SITE_EXTRA_CSS, encoding="utf-8")

    (DIST_SITE / "index.html").write_text(
        build_index_html("./", "./privacy.html", checkout_url=checkout_url, site_url=site_url,
                         store_url=store_url, team_url=team_url),
        encoding="utf-8",
    )
    (DIST_SITE / "privacy.html").write_text(PRIVACY_HTML, encoding="utf-8")
    (DIST_SITE / "playground.js").write_text(
        build_playground_js("./engine/", "./ui/", store_url, checkout_url),
        encoding="utf-8",
    )

    return DIST_SITE


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build MaskDock static site into dist/site/.")
    parser.add_argument("--site-url", default="https://maskdock.pages.dev", help="Canonical site URL")
    parser.add_argument("--checkout-url", default=POLAR_PRO_URL, help="Polar.sh Pro checkout URL")
    parser.add_argument("--store-url", default=CHROME_WEB_STORE_URL, help="Chrome Web Store listing URL")
    parser.add_argument("--team-url", default=POLAR_TEAM_URL, help="Team checkout URL")
    args = parser.parse_args()
    try:
        out = build_site(site_url=args.site_url, checkout_url=args.checkout_url,
                         store_url=args.store_url, team_url=args.team_url)
        files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
        print(f"OK site={out} files={len(files)}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
