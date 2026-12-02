"""Generates Chrome Web Store & Edge Add-ons 1Password-grade showcase PNGs in artifacts/store/."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "artifacts" / "store"

LOGO_SVG = """<svg width="28" height="28" viewBox="0 0 24 24" fill="none" aria-hidden="true">
  <path d="M12 2L4 5.5V11.5C4 16.5 7.4 20.9 12 22C16.6 20.9 20 16.5 20 11.5V5.5L12 2Z" stroke="#34D399" stroke-width="2" fill="#0F172A"/>
  <rect x="8.5" y="10" width="7" height="5.5" rx="1.5" fill="#2563EB"/>
  <path d="M10 10V8.5C10 7.4 10.9 6.5 12 6.5C13.1 6.5 14 7.4 14 8.5V10" stroke="#F8FAFC" stroke-width="1.5"/>
</svg>"""

BASE_CSS = """
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Inter, Roboto, sans-serif;
  background: #0B1120;
  color: #F8FAFC;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
}
.canvas-1280 {
  width: 1280px;
  height: 800px;
  padding: 44px 52px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: radial-gradient(circle at top right, #1E293B 0%, #0B1120 65%);
}
.canvas-440 {
  width: 440px;
  height: 280px;
  padding: 24px 28px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: radial-gradient(circle at top right, #1E293B 0%, #0B1120 70%);
}
.brand-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
  background: rgba(5, 150, 105, 0.18);
  color: #34D399;
  border: 1px solid rgba(52, 211, 153, 0.35);
}
.badge-warn {
  background: rgba(217, 119, 6, 0.18);
  color: #FBBF24;
  border: 1px solid rgba(251, 191, 36, 0.35);
}
h1 {
  margin: 8px 0;
  font-size: 38px;
  line-height: 1.15;
  letter-spacing: -0.02em;
}
.sub {
  margin: 0;
  font-size: 17px;
  color: #94A3B8;
  max-width: 840px;
}
.card {
  background: #111827;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 14px;
  padding: 22px;
}
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 22px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
.code-box {
  background: #1E293B;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 8px;
  padding: 15px;
  font-family: ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
  font-size: 14.5px;
  line-height: 1.6;
  white-space: pre-wrap;
}
.token { color: #34D399; font-weight: 700; }
.secret { color: #FCA5A5; text-decoration: line-through; }
.shadow-bar {
  margin-top: 14px;
  background: #0B1120;
  border: 1px solid #2563EB;
  border-radius: 10px;
  padding: 12px 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13.5px;
}
.btn {
  display: inline-flex;
  align-items: center;
  padding: 8px 14px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 700;
  background: #2563EB;
  color: #FFFFFF;
}
.btn-safe {
  background: #047857;
  color: #FFFFFF;
}
.seg {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 4px;
  background: #1E293B;
  padding: 3px;
  border-radius: 8px;
  margin-bottom: 14px;
  text-align: center;
  font-size: 12.5px;
  font-weight: 700;
}
.seg-item { padding: 6px; border-radius: 6px; color: #94A3B8; }
.seg-active { background: #2563EB; color: #FFFFFF; }
.footer {
  display: flex;
  justify-content: space-between;
  font-size: 13.5px;
  color: #94A3B8;
  border-top: 1px solid rgba(148, 163, 184, 0.18);
  padding-top: 14px;
}
"""

SLIDE_1_HERO = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-1280">
  <div>
    <div class="brand-row">{LOGO_SVG}<strong style="font-size:18px;">MaskDock v1.0</strong><span class="badge">Zero-Cloud MV3 · 55+ Detectors</span></div>
    <h1>Stop Leaking Secrets to AI. Re-hydrate Replies Locally.</h1>
    <p class="sub">Intercepts API keys, Luhn cards, Mod-97 IBANs, and PII on ChatGPT &amp; Claude — with format-preserving Synthetic tokens.</p>
  </div>
  <div class="grid-2">
    <div class="card">
      <div style="margin-bottom:10px;font-weight:700;">1. Raw Paste Intercepted (Local RAM)</div>
      <div class="code-box">AWS_ACCESS_KEY_ID=<span class="secret">AKIA9X7K2M4P8Q1R5T3V</span>
OPENAI_API_KEY=<span class="secret">sk-proj-RealKey9876543210abcd</span>
IBAN: <span class="secret">TR330006100519786457841326</span></div>
      <div class="shadow-bar">
        <span><strong>MaskDock Airlock:</strong> 3 sensitive items blocked</span>
        <span class="btn">Mask &amp; Continue</span>
      </div>
    </div>
    <div class="card">
      <div style="margin-bottom:10px;font-weight:700;">2. Synthetic Mode &amp; Code-Block Re-hydration</div>
      <div class="code-box">AWS_ACCESS_KEY_ID=<span class="token">sk_test_maskdock_000001</span>
OPENAI_API_KEY=<span class="token">sk_test_maskdock_000002</span>
IBAN: <span class="token">TR570006100519786457000001</span></div>
      <div class="shadow-bar">
        <span>Streaming &lt;pre&gt;&lt;code&gt; Reply Ready</span>
        <span class="btn btn-safe">Copy Original</span>
      </div>
    </div>
  </div>
  <div class="footer">
    <span>ChatGPT · Claude · Gemini · DeepSeek · Perplexity · Copilot</span>
    <span>0 Mandatory External Hosts · 0 Telemetry</span>
  </div>
</div></body></html>"""

SLIDE_2_OFFICE_CANVAS = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-1280">
  <div>
    <div class="brand-row">{LOGO_SVG}<strong style="font-size:18px;">MaskDock File &amp; Image Airlock</strong><span class="badge">Native ZIP · FlateDecode PDF · EXIF Strip</span></div>
    <h1>Sanitize .docx, .xlsx, .pdf &amp; Screenshots Before Upload</h1>
    <p class="sub">Pure in-browser Web Streams decompression and Canvas EXIF stripping. Original files never leave your machine.</p>
  </div>
  <div class="grid-3">
    <div class="card">
      <span class="badge">.DOCX / .XLSX</span>
      <h2 style="margin:14px 0 8px;font-size:21px;">Native-ZIP XML Airlock</h2>
      <p class="sub" style="font-size:14.5px;">Reconstructs split &lt;w:t&gt; Word runs, headers, and Excel sharedStrings/sheet cells while preserving OpenXML schema.</p>
    </div>
    <div class="card">
      <span class="badge">.PDF FlateDecode</span>
      <h2 style="margin:14px 0 8px;font-size:21px;">Pure-JS Stream Scanner</h2>
      <p class="sub" style="font-size:14.5px;">Decompresses /FlateDecode streams locally to export masked .txt summaries, or flags scanned PDFs honestly.</p>
    </div>
    <div class="card">
      <span class="badge badge-warn">PNG / JPG / WEBP</span>
      <h2 style="margin:14px 0 8px;font-size:21px;">Canvas EXIF Redactor</h2>
      <p class="sub" style="font-size:14.5px;">Draw Solid Black or Pixelate Blur boxes on pasted screenshots and strip 100% of EXIF/GPS metadata on export.</p>
    </div>
  </div>
  <div class="footer">
    <span>CompressionStream / DecompressionStream · Canvas toBlob("image/png")</span>
    <span>Zero Node.js · Zero Server Uploads</span>
  </div>
</div></body></html>"""

SLIDE_3_POPUP_VAULT = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-1280">
  <div>
    <div class="brand-row">{LOGO_SVG}<strong style="font-size:18px;">MaskDock Zero-Trust Cockpit</strong><span class="badge">TRUSTED_CONTEXTS RAM Vault</span></div>
    <h1>3-Tab Popup, 5-Second Token Reveal &amp; Privacy Receipt</h1>
    <p class="sub">Original secrets live solely in volatile chrome.storage.session. Export zero-secret JSON/HTML Privacy Receipts anytime.</p>
  </div>
  <div class="grid-2">
    <div class="card">
      <div class="seg">
        <div class="seg-item">Shield</div>
        <div class="seg-item seg-active">Vault (3)</div>
        <div class="seg-item">Quick Scan</div>
      </div>
      <div class="code-box" style="font-size:13.5px;">[[MD_AWS_KEY_01]]   · AWS_KEY  · AKIA••••5T3V   [Reveal 5s]
[[MD_IBAN_01]]      · IBAN     · TR33••••1326   [Reveal 5s]
[[MD_CARD_01]]      · CARD     · 4111••••1111   [Reveal 5s]</div>
      <div class="shadow-bar" style="border-color:rgba(148,163,184,0.2);">
        <span>Export Privacy Receipt (0 raw secrets)</span>
        <span class="btn btn-safe">Export JSON / HTML</span>
      </div>
    </div>
    <div class="card">
      <div style="font-weight:700;font-size:19px;margin-bottom:12px;">MV3 Minimal Permissions &amp; Offline Licensing</div>
      <div class="code-box" style="font-size:13.5px;">{{
  "manifest_version": 3,
  "default_locale": "en",
  "permissions": ["storage", "activeTab"],
  "host_permissions": [ /* 6 AI chat hosts only */ ],
  "optional_host_permissions": ["https://*/*"]
}}</div>
    </div>
  </div>
  <div class="footer">
    <span>Offline ECDSA P-256 · One-Time Optional Polar.sh Activation</span>
    <span>WCAG AA Contrast Verified · EN / TR</span>
  </div>
</div></body></html>"""

SLIDE_4_PROMO = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-440">
  <div>
    <div class="brand-row" style="margin-bottom:4px;">{LOGO_SVG}<strong style="font-size:16px;">MaskDock</strong><span class="badge" style="font-size:11px;padding:3px 9px;">v1.0 MV3</span></div>
    <p class="sub" style="font-size:13px;margin-top:6px;">Local AI Privacy Airlock for Prompts, Office Files &amp; Screenshots.</p>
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
        ("02_office_canvas_pdf_1280x800.png", SLIDE_2_OFFICE_CANVAS, 1280, 800),
        ("03_popup_vault_receipt_1280x800.png", SLIDE_3_POPUP_VAULT, 1280, 800),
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
