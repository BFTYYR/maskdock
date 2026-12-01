"""Generates Chrome Web Store & Edge Add-ons showcase PNGs in artifacts/store/ using Playwright Chromium."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "artifacts" / "store"

BASE_CSS = """
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: #0F172A;
  color: #F8FAFC;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
}
.canvas-1280 {
  width: 1280px;
  height: 800px;
  padding: 48px 56px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: radial-gradient(circle at top right, #1E293B 0%, #0F172A 68%);
}
.canvas-440 {
  width: 440px;
  height: 280px;
  padding: 24px 28px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: radial-gradient(circle at top right, #1E293B 0%, #0F172A 70%);
}
.badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border-radius: 999px;
  font-size: 14px;
  font-weight: 700;
  background: rgba(16, 185, 129, 0.16);
  color: #34D399;
  border: 1px solid rgba(52, 211, 153, 0.35);
}
.badge-warn {
  background: rgba(245, 158, 11, 0.16);
  color: #FBBF24;
  border: 1px solid rgba(251, 191, 36, 0.35);
}
h1 {
  margin: 12px 0 8px;
  font-size: 40px;
  line-height: 1.15;
  letter-spacing: -0.02em;
}
.sub {
  margin: 0;
  font-size: 18px;
  color: #94A3B8;
  max-width: 820px;
}
.card {
  background: #1E293B;
  border: 1px solid #334155;
  border-radius: 14px;
  padding: 24px;
}
.grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
}
.grid-3 {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 18px;
}
.code-box {
  background: #0F172A;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 16px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 15px;
  line-height: 1.55;
  white-space: pre-wrap;
}
.token {
  color: #34D399;
  font-weight: 700;
}
.secret {
  color: #FCA5A5;
  text-decoration: line-through;
}
.shadow-bar {
  margin-top: 16px;
  background: #0F172A;
  border: 1px solid #2563EB;
  border-radius: 10px;
  padding: 14px 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.btn {
  display: inline-flex;
  align-items: center;
  padding: 10px 16px;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 700;
  background: #2563EB;
  color: #FFFFFF;
}
.btn-safe {
  background: #10B981;
  color: #0F172A;
}
.footer {
  display: flex;
  justify-content: space-between;
  font-size: 14px;
  color: #94A3B8;
  border-top: 1px solid #334155;
  padding-top: 16px;
}
"""

SLIDE_1_HERO = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-1280">
  <div>
    <span class="badge">100% Zero-Cloud MV3 • Local RAM Vault</span>
    <h1>Stop Secrets From Leaking to AI Chats</h1>
    <p class="sub">MaskDock intercepts API keys, credit cards, IBANs, and PII before they leave your browser — and rehydrates AI replies locally.</p>
  </div>
  <div class="grid-2">
    <div class="card">
      <div style="margin-bottom:10px;font-weight:700;">1. Raw Paste Intercepted (Local Memory)</div>
      <div class="code-box">AWS_ACCESS_KEY_ID=<span class="secret">AKIAIOSFODNN7EXAMPLE</span>
OPENAI_API_KEY=<span class="secret">sk-proj-TestKey1234567890abcd</span>
IBAN: <span class="secret">TR330006100519786457841326</span></div>
      <div class="shadow-bar">
        <span><strong>MaskDock Airlock:</strong> 3 secrets blocked locally</span>
        <span class="btn">Mask &amp; Continue</span>
      </div>
    </div>
    <div class="card">
      <div style="margin-bottom:10px;font-weight:700;">2. Sent to AI &amp; Rehydrated Locally</div>
      <div class="code-box">AWS_ACCESS_KEY_ID=<span class="token">[[MD_AWS_KEY_01]]</span>
OPENAI_API_KEY=<span class="token">[[MD_OPENAI_KEY_01]]</span>
IBAN: <span class="token">[[MD_IBAN_01]]</span></div>
      <div class="shadow-bar">
        <span>AI Reply contains 3 tokens</span>
        <span class="btn btn-safe">Rehydrate Locally</span>
      </div>
    </div>
  </div>
  <div class="footer">
    <span>ChatGPT • Claude • Gemini • DeepSeek • Perplexity • Copilot</span>
    <span>0 External Network Permissions • 0 Telemetry</span>
  </div>
</div></body></html>"""

SLIDE_2_FILES = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-1280">
  <div>
    <span class="badge">Native-ZIP File Airlock • Web Streams</span>
    <h1>Sanitize .docx, .xlsx &amp; .env Files Before Upload</h1>
    <p class="sub">Pure in-browser ZIP decompression and XML sanitization. Original files never touch external servers.</p>
  </div>
  <div class="grid-3">
    <div class="card">
      <span class="badge">Word (.docx)</span>
      <h2 style="margin:14px 0 8px;font-size:22px;">Split-Run &amp; Header Safe</h2>
      <p class="sub" style="font-size:15px;">Reconstructs fragmented &lt;w:t&gt; XML runs, headers, footers, and comments before masking secrets.</p>
    </div>
    <div class="card">
      <span class="badge">Excel (.xlsx)</span>
      <h2 style="margin:14px 0 8px;font-size:22px;">SharedStrings &amp; Sheet Cells</h2>
      <p class="sub" style="font-size:15px;">Scans sharedStrings.xml, inline strings, and numeric card/IBAN cells while preserving OpenXML schema.</p>
    </div>
    <div class="card">
      <span class="badge badge-warn">PDF Inspection</span>
      <h2 style="margin:14px 0 8px;font-size:22px;">Honest Safety Gate</h2>
      <p class="sub" style="font-size:15px;">Flags scanned image-only PDFs (SCANNED_PDF_UNSAFE) instead of falsely claiming a clean upload.</p>
    </div>
  </div>
  <div class="footer">
    <span>5 MB In-Memory Cap • CompressionStream / DecompressionStream</span>
    <span>Zero Node.js • Zero Server Uploads</span>
  </div>
</div></body></html>"""

SLIDE_3_POPUP = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-1280">
  <div>
    <span class="badge">Zero-Trust Architecture • TRUSTED_CONTEXTS</span>
    <h1>0 External Permissions. RAM-Only Secret Vault.</h1>
    <p class="sub">Secret-to-token maps live solely in volatile chrome.storage.session inside the isolated Service Worker.</p>
  </div>
  <div class="grid-2">
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
        <strong style="font-size:22px;">MaskDock Popup</strong>
        <span class="badge">Shield Active</span>
      </div>
      <div class="grid-2" style="gap:12px;">
        <div class="code-box" style="text-align:center;">
          <div style="font-size:34px;font-weight:800;color:#34D399;">14</div>
          <div style="font-size:13px;color:#94A3B8;">Leaks Blocked</div>
        </div>
        <div class="code-box" style="text-align:center;">
          <div style="font-size:34px;font-weight:800;color:#34D399;">6</div>
          <div style="font-size:13px;color:#94A3B8;">RAM Vault Items</div>
        </div>
      </div>
      <div class="shadow-bar" style="border-color:#334155;">
        <span>Mode: Review (Recommended)</span>
        <span class="btn">Clear RAM Vault</span>
      </div>
    </div>
    <div class="card">
      <div style="font-weight:700;font-size:20px;margin-bottom:12px;">Manifest V3 Minimal Permissions</div>
      <div class="code-box">{{
  "permissions": ["storage", "activeTab"],
  "host_permissions": [
    "https://chatgpt.com/*",
    "https://claude.ai/*",
    "https://gemini.google.com/*",
    "https://chat.deepseek.com/*",
    "https://perplexity.ai/*",
    "https://copilot.microsoft.com/*"
  ]
}}</div>
    </div>
  </div>
  <div class="footer">
    <span>Offline ECDSA P-256 Licensing • Optional 1-Time Polar.sh Activation</span>
    <span>WCAG AA Contrast Verified</span>
  </div>
</div></body></html>"""

SLIDE_4_PROMO = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-440">
  <div>
    <span class="badge" style="font-size:11px;padding:4px 10px;">Zero-Cloud MV3</span>
    <h1 style="font-size:26px;margin:10px 0 6px;">MaskDock</h1>
    <p class="sub" style="font-size:13px;">Local AI Privacy Airlock for Prompts, API Keys, Cards &amp; .docx/.xlsx Files.</p>
  </div>
  <div class="code-box" style="padding:10px 12px;font-size:12px;">sk-proj-... <span style="color:#94A3B8;">-&gt;</span> <span class="token">[[MD_OPENAI_KEY_01]]</span></div>
  <div class="footer" style="padding-top:10px;font-size:11px;">
    <span>0 External Servers</span>
    <span>RAM-Only Vault</span>
  </div>
</div></body></html>"""


def generate_assets() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    specs = [
        ("01_hero_airlock_1280x800.png", SLIDE_1_HERO, 1280, 800),
        ("02_docx_xlsx_airlock_1280x800.png", SLIDE_2_FILES, 1280, 800),
        ("03_popup_zero_network_1280x800.png", SLIDE_3_POPUP, 1280, 800),
        ("04_promo_tile_440x280.png", SLIDE_4_PROMO, 440, 280),
    ]
    paths = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for fname, html, width, height in specs:
            page = browser.new_page(viewport={"width": width, "height": height})
            page.set_content(html, wait_until="load")
            out_path = OUT_DIR / fname
            page.screenshot(path=str(out_path))
            page.close()
            paths.append(out_path)
        browser.close()
    return paths


if __name__ == "__main__":
    try:
        created = generate_assets()
        for p in created:
            print(f"OK {p} ({p.stat().st_size} bytes)")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
