"""Builds the standalone, zero-dependency static site into dist/site/.

Ready for Cloudflare Pages / GitHub Pages drag-and-drop deployment with zero
broken relative paths (0 404s), 0 CDNs, and 0 unsafe DOM/eval.
"""
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
DIST_SITE = REPO_ROOT / "dist" / "site"

SITE_EXTRA_CSS = """
/* Static Site Layout Extensions (60-30-10, Concentric Radius, WCAG AA) */
body.md-site {
  max-width: 1120px;
  margin: 0 auto;
  padding: 24px 16px 48px;
}

.site-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--md-border);
}

.site-nav-links {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.site-link {
  color: var(--md-text);
  text-decoration: none;
  font-weight: 600;
  font-size: 13px;
  padding: 6px 10px;
  border-radius: var(--md-r-in);
}

.site-link:hover {
  background: var(--md-card);
}

.site-hero {
  padding: 28px 24px;
  border-radius: var(--md-r-out);
  background: var(--md-card);
  border: 1px solid var(--md-border);
}

.site-hero h1 {
  margin: 0 0 10px;
  font-size: clamp(24px, 4vw, 36px);
  line-height: 1.2;
}

.site-hero p {
  margin: 0 0 18px;
  font-size: 15px;
  color: var(--md-muted);
  max-width: 720px;
}

.site-cta-row {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.site-grid-2 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 12px;
}

.site-grid-3 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 12px;
}

.site-price {
  font-size: 26px;
  font-weight: 800;
  margin: 4px 0;
}

.site-list {
  margin: 8px 0 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}

.site-section-title {
  margin: 8px 0 0;
  font-size: 20px;
  font-weight: 700;
}
"""

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>MaskDock — 100% Zero-Network Local AI Privacy Airlock</title>
  <meta name="description" content="Zero-cloud bidirectional AI data-leakage shield and native .docx/.xlsx file airlock for Chrome and Edge.">
  <link rel="stylesheet" href="./styles.css">
</head>
<body class="md-site md-stack">
  <nav class="site-nav">
    <div class="md-row">
      <strong class="md-title">MaskDock</strong>
      <span class="md-pill">Zero-Cloud MV3</span>
    </div>
    <div class="site-nav-links">
      <a class="site-link" href="#proof">Security Proof</a>
      <a class="site-link" href="#pricing">Pricing</a>
      <a class="site-link" href="#playground">Live Playground</a>
      <a class="site-link" href="./privacy.html">Privacy Policy</a>
      <button type="button" id="btn-theme" class="md-btn md-btn-ghost">Toggle Theme</button>
    </div>
  </nav>

  <header class="site-hero">
    <h1>Stop Secrets From Leaking to AI Chats — 100% Locally.</h1>
    <p>
      MaskDock is a zero-cloud Manifest V3 privacy airlock for Chrome and Edge. It intercepts API keys,
      Luhn credit cards, Mod-97 IBANs, PII, and sensitive <code>.docx</code> / <code>.xlsx</code> files
      in browser memory before a single byte leaves your machine, then locally rehydrates AI replies.
    </p>
    <div class="site-cta-row">
      <a class="md-btn" href="#playground">Try Live Playground</a>
      <a class="md-btn md-btn-safe" href="https://polar.sh/maskdock/pro" target="_blank" rel="noopener noreferrer">Get Pro — $14 Launch ($19)</a>
      <a class="md-btn md-btn-ghost" href="./privacy.html">Chrome &amp; Edge Privacy Spec</a>
    </div>
  </header>

  <section id="proof" class="md-stack">
    <h2 class="site-section-title">100% Zero-Network Local Airlock Architecture</h2>
    <div class="site-grid-2">
      <article class="md-card md-stack">
        <div class="md-row">
          <h3 class="md-title">Zero External Host Permissions</h3>
          <span class="md-pill">Manifest V3</span>
        </div>
        <p class="md-subtitle">
          <code>manifest.json</code> contains zero <code>&lt;all_urls&gt;</code>, zero <code>tabs</code>/<code>cookies</code>/<code>history</code>,
          and zero mandatory external API servers. Only the 6 supported AI chat hosts are scoped.
        </p>
      </article>
      <article class="md-card md-stack">
        <div class="md-row">
          <h3 class="md-title">RAM-Only Trusted Vault</h3>
          <span class="md-pill">TRUSTED_CONTEXTS</span>
        </div>
        <p class="md-subtitle">
          Original secrets never touch disk, <code>localStorage</code>, or page scripts. Token mappings live
          solely inside <code>chrome.storage.session</code> in the isolated extension Service Worker.
        </p>
      </article>
      <article class="md-card md-stack">
        <div class="md-row">
          <h3 class="md-title">Native-ZIP Office File Airlock</h3>
          <span class="md-pill">Web Streams</span>
        </div>
        <p class="md-subtitle">
          Sanitizes <code>.env</code>, <code>.csv</code>, <code>.json</code>, <code>.docx</code> (split runs &amp; headers),
          and <code>.xlsx</code> (shared strings &amp; sheet cells) directly in memory using browser-native CompressionStream.
        </p>
      </article>
      <article class="md-card md-stack">
        <div class="md-row">
          <h3 class="md-title">MAIN-World Fetch &amp; XHR Gate</h3>
          <span class="md-pill">Defense-in-Depth</span>
        </div>
        <p class="md-subtitle">
          Even if an AI site updates its DOM editor, MaskDock's last-millisecond <code>fetch</code> (<code>Blob</code>,
          <code>Uint8Array</code>, <code>FormData</code>, <code>Request</code>) and <code>XHR</code> airlock blocks unmasked secrets.
        </p>
      </article>
    </div>
  </section>

  <section id="pricing" class="md-stack">
    <h2 class="site-section-title">Simple, Offline-First Licensing</h2>
    <div class="site-grid-3">
      <article class="md-card md-stack">
        <div class="md-row">
          <h3 class="md-title">Free Forever</h3>
          <span class="md-pill">$0</span>
        </div>
        <div class="site-price">$0</div>
        <p class="md-subtitle">Essential local protection for every developer.</p>
        <ul class="site-list">
          <li>Unlimited Layer-0/1 text masking on 6 AI sites</li>
          <li>API keys, Luhn cards, Mod-97 IBAN, TCKN/SSN, email, phone, private IP</li>
          <li>RAM-only vault &amp; manual masking</li>
          <li>Plaintext file airlock (<code>.env</code>, <code>.txt</code>, <code>.json</code>, <code>.csv</code>)</li>
          <li>Up to 5 custom dictionary terms</li>
        </ul>
      </article>

      <article class="md-card md-stack">
        <div class="md-row">
          <h3 class="md-title">MaskDock Pro</h3>
          <span class="md-pill warn">Launch $14</span>
        </div>
        <div class="site-price">$14 <span class="md-subtitle">one-time (reg. $19)</span></div>
        <p class="md-subtitle">Full Office file airlock &amp; power-user workflow.</p>
        <ul class="site-list">
          <li><code>.docx</code> &amp; <code>.xlsx</code> Native-ZIP Office Airlock</li>
          <li>Auto-rehydrate &amp; 1-click copy original</li>
          <li>Unlimited custom dictionary &amp; work profiles</li>
          <li>Code / SQL-safe token mode (<code>MD_TYPE_01</code>)</li>
          <li>Universal Site Mode (<code>optional_host_permissions</code>)</li>
          <li>Signed policy JSON export / import</li>
        </ul>
        <a class="md-btn md-btn-safe" href="https://polar.sh/maskdock/pro" target="_blank" rel="noopener noreferrer">Upgrade via Polar.sh</a>
      </article>

      <article class="md-card md-stack">
        <div class="md-row">
          <h3 class="md-title">Team / Compliance</h3>
          <span class="md-pill">Per Seat</span>
        </div>
        <div class="site-price">$7 <span class="md-subtitle">/ seat</span></div>
        <p class="md-subtitle">Zero-telemetry rollout for security-conscious teams.</p>
        <ul class="site-list">
          <li>All Pro features + multi-seat offline ECDSA P-256 tokens</li>
          <li>Shared signed policy JSON bundles</li>
          <li>Zero-network compliance for air-gapped &amp; regulated orgs</li>
        </ul>
        <a class="md-btn md-btn-ghost" href="https://polar.sh/maskdock/pro" target="_blank" rel="noopener noreferrer">Get Team Seats</a>
      </article>
    </div>
  </section>

  <section id="playground" class="md-card md-stack">
    <div class="md-row">
      <div>
        <h2 class="md-title">Interactive Zero-Server Web Playground</h2>
        <p class="md-subtitle">Runs the exact MaskDock ES modules locally in your browser. Nothing leaves this tab.</p>
      </div>
      <button type="button" id="btn-sample" class="md-btn md-btn-safe">Load Realistic Leak</button>
    </div>

    <div class="md-row">
      <label for="txt-input" class="md-subtitle">1. Raw Prompt Input</label>
      <select id="sel-mode" class="md-select" style="max-width: 220px;">
        <option value="standard">Standard [[MD_...]]</option>
        <option value="code">Code-Safe MD_...</option>
      </select>
    </div>
    <textarea id="txt-input" class="md-textarea" rows="5" placeholder="Paste API keys, IBAN, credit cards, TCKN, or .env content..."></textarea>
    <div class="md-row">
      <button type="button" id="btn-mask" class="md-btn">Mask Locally</button>
      <span id="stat-summary" class="md-pill">Ready</span>
    </div>

    <div class="md-row">
      <h3 class="md-title">2. Masked Output (Sent to AI)</h3>
      <button type="button" id="btn-rehydrate" class="md-btn md-btn-ghost">Simulate AI Reply &amp; Rehydrate</button>
    </div>
    <pre id="out-masked" class="md-pre">No output yet.</pre>
    <pre id="out-rehydrated" class="md-pre" hidden></pre>

    <h3 class="md-title">3. File Airlock (.env, .csv, .docx, .xlsx, .pdf)</h3>
    <div id="dropzone" class="md-dropzone">
      <p class="md-subtitle">Drag &amp; drop or choose a file (Max 5 MB)</p>
      <input type="file" id="inp-file" accept=".env,.txt,.csv,.json,.yaml,.yml,.sql,.md,.xml,.docx,.xlsx,.pdf">
    </div>
    <pre id="out-file" class="md-pre" hidden></pre>
    <a id="lnk-download" class="md-btn md-btn-safe" hidden>Download Clean File</a>
  </section>

  <footer class="md-footer-trust">
    External Network Permissions: 0 • <a class="site-link" href="./privacy.html">Privacy Policy</a> • All Processing Local in Browser Memory
  </footer>

  <script type="module" src="./playground.js"></script>
</body>
</html>
"""

PRIVACY_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>MaskDock — Privacy Policy &amp; Permissions Disclosure</title>
  <link rel="stylesheet" href="./styles.css">
</head>
<body class="md-page md-stack">
  <header class="md-row">
    <div>
      <h1 class="md-title">MaskDock Privacy Policy</h1>
      <p class="md-subtitle">Zero Data Collection • 100% Local Processing • MV3 Minimal Permissions</p>
    </div>
    <a class="md-btn md-btn-ghost" href="./index.html">Back to Home</a>
  </header>

  <section class="md-card md-stack">
    <h2 class="md-title">1. Zero Data Collection &amp; Zero Telemetry</h2>
    <p class="md-subtitle">
      MaskDock does not collect, transmit, sell, or log any personal data, prompts, files, secrets, or browsing history.
      All secret detection, file sanitization (<code>.env</code>, <code>.csv</code>, <code>.docx</code>, <code>.xlsx</code>),
      and token rehydration execute 100% locally inside your browser.
    </p>
  </section>

  <section class="md-card md-stack">
    <h2 class="md-title">2. RAM-Only Secret Vault (chrome.storage.session)</h2>
    <p class="md-subtitle">
      Temporary mappings between masked tokens (e.g., <code>[[MD_AWS_KEY_01]]</code>) and original values are stored
      exclusively in volatile <code>chrome.storage.session</code> with <code>TRUSTED_CONTEXTS</code> access level inside
      the extension Service Worker. They are never written to disk and are automatically cleared when the tab or browser closes.
    </p>
  </section>

  <section class="md-card md-stack">
    <h2 class="md-title">3. Exact Permission Justifications (Chrome Web Store &amp; Edge Add-ons)</h2>
    <ul class="site-list">
      <li><strong><code>storage</code>:</strong> Stores local user preferences (theme, detection categories, custom dictionary) in <code>chrome.storage.local</code> and ephemeral token maps in <code>chrome.storage.session</code>.</li>
      <li><strong><code>activeTab</code>:</strong> Allows the popup to read current-tab redaction stats and clear the active tab's RAM vault on user click.</li>
      <li><strong><code>host_permissions</code> (6 AI chat hosts only):</strong> Scoped strictly to <code>chatgpt.com</code>, <code>claude.ai</code>, <code>gemini.google.com</code>, <code>chat.deepseek.com</code>, <code>perplexity.ai</code>, and <code>copilot.microsoft.com</code> so the local airlock can protect paste, file upload, and outgoing fetch requests.</li>
      <li><strong><code>optional_host_permissions</code> (<code>https://*/*</code>):</strong> Never requested automatically. Requested one-time via <code>chrome.permissions.request()</code> only when a Pro user explicitly adds a custom internal AI domain or clicks "Activate with Polar Key" (which validates the key once against <code>https://api.polar.sh/v1/customer-portal/license-keys/validate</code>).</li>
    </ul>
  </section>

  <section class="md-card md-stack">
    <h2 class="md-title">4. Offline-First Licensing</h2>
    <p class="md-subtitle">
      Offline ECDSA P-256 license tokens are verified locally via WebCrypto with zero network calls.
      Optional Polar.sh license key activation transmits only the license key and optional organization ID to Polar.sh
      when the user explicitly clicks the activation button.
    </p>
  </section>

  <footer class="md-footer-trust">
    MaskDock • Zero-Cloud AI Privacy Airlock • Last Updated: 2026
  </footer>
</body>
</html>
"""

PLAYGROUND_JS = """import { redact, rehydrate } from "./engine/redactor.js";
import { processBrowserFile } from "./engine/file_airlock.js";

const SAMPLE_LEAK = [
  "Customer: Acme Holding Inc.",
  "AWS_ACCESS_KEY_ID=AKIA9X7K2M4P8Q1R5T3V",
  "OPENAI_API_KEY=sk-proj-TestKey1234567890abcdefghij",
  "IBAN: TR330006100519786457841326",
  "Card: 4111 1111 1111 1111",
  "TCKN: 10000000146 | Contact: dev@acme.io",
].join("\\n");

let lastVault = {};
let lastMasked = "";

document.addEventListener("DOMContentLoaded", () => {
  const btnTheme = document.getElementById("btn-theme");
  const btnSample = document.getElementById("btn-sample");
  const btnMask = document.getElementById("btn-mask");
  const btnRehydrate = document.getElementById("btn-rehydrate");
  const txtInput = document.getElementById("txt-input");
  const selMode = document.getElementById("sel-mode");
  const statSummary = document.getElementById("stat-summary");
  const outMasked = document.getElementById("out-masked");
  const outRehydrated = document.getElementById("out-rehydrated");
  const inpFile = document.getElementById("inp-file");
  const dropzone = document.getElementById("dropzone");
  const outFile = document.getElementById("out-file");
  const lnkDownload = document.getElementById("lnk-download");

  if (btnTheme) {
    btnTheme.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme");
      document.documentElement.setAttribute("data-theme", cur === "dark" ? "light" : "dark");
    });
  }

  function runMask() {
    const res = redact(txtInput.value || "", { mode: selMode.value });
    lastVault = res.vaultEntries;
    lastMasked = res.maskedText;
    outMasked.textContent = res.maskedText || "(empty)";
    outRehydrated.hidden = true;
    statSummary.textContent = `${res.stats.totalFindings} findings • ${res.stats.durationMs} ms`;
    statSummary.className = res.stats.totalFindings > 0 ? "md-pill warn" : "md-pill";
  }

  btnSample.addEventListener("click", () => {
    txtInput.value = SAMPLE_LEAK;
    runMask();
  });

  btnMask.addEventListener("click", runMask);

  btnRehydrate.addEventListener("click", () => {
    if (!lastMasked) return;
    const simulatedAiReply = `AI Reply (Locally Rehydrated):\\n${rehydrate(lastMasked, lastVault)}`;
    outRehydrated.hidden = false;
    outRehydrated.textContent = simulatedAiReply;
  });

  async function handleFile(file) {
    if (!file) return;
    const res = await processBrowserFile(file, { mode: selMode.value });
    outFile.hidden = false;
    outFile.textContent = `[${res.status}] ${res.message} (Findings: ${res.findings.length})`;
    if (res.safeToUpload && res.cleanFile) {
      const url = URL.createObjectURL(res.cleanFile);
      lnkDownload.href = url;
      lnkDownload.download = `clean_${file.name}`;
      lnkDownload.textContent = `Download Clean ${file.name}`;
      lnkDownload.hidden = false;
    } else {
      lnkDownload.hidden = true;
    }
  }

  inpFile.addEventListener("change", () => handleFile(inpFile.files?.[0]));

  if (dropzone) {
    dropzone.addEventListener("dragover", (e) => e.preventDefault());
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      const f = e.dataTransfer?.files?.[0];
      if (f) handleFile(f);
    });
  }
});
"""


def build_site() -> Path:
    if DIST_SITE.exists():
        shutil.rmtree(DIST_SITE)
    (DIST_SITE / "engine").mkdir(parents=True, exist_ok=True)

    # Copy all engine/*.js modules
    for js_file in sorted((EXT_DIR / "engine").glob("*.js")):
        shutil.copy2(js_file, DIST_SITE / "engine" / js_file.name)

    # Build combined styles.css
    base_css = (EXT_DIR / "ui" / "styles.css").read_text(encoding="utf-8")
    (DIST_SITE / "styles.css").write_text(base_css + "\n" + SITE_EXTRA_CSS, encoding="utf-8")

    # Write static pages & playground module
    (DIST_SITE / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (DIST_SITE / "privacy.html").write_text(PRIVACY_HTML, encoding="utf-8")
    (DIST_SITE / "playground.js").write_text(PLAYGROUND_JS, encoding="utf-8")

    return DIST_SITE


if __name__ == "__main__":
    try:
        out = build_site()
        files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
        print(f"OK site={out} files={len(files)} items={files}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
