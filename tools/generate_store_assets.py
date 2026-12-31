"""Generates Chrome Web Store & Edge Add-ons 1Password-grade showcase PNGs in artifacts/store/."""
import json
import re
import sys
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "artifacts" / "store"
VERSION = json.loads((REPO_ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))["version"]

LOGO_SVG = (REPO_ROOT / "extension" / "icons" / "logo.svg").read_text(encoding="utf-8").replace(
    "<svg ",
    '<svg width="28" height="28" aria-hidden="true" ',
    1,
)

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

# Slide 1: raw prompt on the left, the text the real engine returns on the right. Every value is made up.
SAMPLE_PROMPT = "\n".join((
    "Why does this payout fail?",
    "key: sk-" + "proj-Vq7Lm2Xw9Rt4Yb6Zc1Hn",
    "iban: DE89 3704 0044 0532 0130 00",
    "mail: dana.reed@northlane.test",
))
ENGINE_ORIGIN = "http://maskdock.invalid"

BEFORE_AFTER_CSS = """
* { box-sizing: border-box; margin: 0; }
body { width: 1280px; height: 800px; overflow: hidden; display: grid; grid-template-rows: 236px 1fr 92px;
  background: #0B1120; color: #F8FAFC; font-family: "Segoe UI", system-ui, -apple-system, Roboto, sans-serif; }
header { padding: 28px 56px 0; }
.brand { display: flex; align-items: center; gap: 10px; font-size: 24px; font-weight: 700; }
h1 { margin-top: 10px; font-size: 76px; line-height: 1.05; letter-spacing: -0.02em; white-space: nowrap; }
.sub { margin-top: 18px; font-size: 34px; line-height: 1.2; color: #CBD5E1; white-space: nowrap; }
main { display: grid; grid-template-columns: 1fr 1fr; }
section { padding: 32px 48px 0 56px; }
.before { background: #4A0F17; border-top: 10px solid #F87171; }
.after { background: #E8F7EE; color: #0B1F14; border-top: 10px solid #059669; }
h2 { font-size: 38px; line-height: 1.2; white-space: nowrap; }
.before h2 { color: #FECACA; }
.after h2 { color: #065F46; }
pre { margin-top: 26px; font: 600 27px/2.4 Consolas, ui-monospace, Menlo, monospace; }
mark { padding: 5px 8px; border-radius: 5px; }
.before mark { background: #F87171; color: #2A0509; }
.after mark { background: #065F46; color: #FFFFFF; }
footer { padding: 0 56px; display: flex; align-items: center; font-size: 34px; font-weight: 700; white-space: nowrap; }
"""


def _marked(text: str, values: list[str]) -> str:
    """HTML-escaped text with every listed value highlighted."""
    if not values:
        return escape(text)
    parts = re.split("(" + "|".join(map(re.escape, values)) + ")", text)
    return "".join(f"<mark>{escape(p)}</mark>" if p in values else escape(p) for p in parts)


def mask_with_engine(browser, text: str) -> dict:
    """Run the shipped extension engine on the text: {"maskedText", "vaultEntries": {token: value}}. No network is used."""
    def serve(route):
        name = route.request.url.removeprefix(ENGINE_ORIGIN + "/")
        path = REPO_ROOT / "extension" / "engine" / name
        if name.endswith(".js") and path.is_file():
            route.fulfill(status=200, content_type="text/javascript; charset=utf-8", body=path.read_text(encoding="utf-8"))
        else:
            route.fulfill(status=200, content_type="text/html", body="<!doctype html><title>engine</title>")

    page = browser.new_page()
    try:
        page.route("**/*", serve)
        page.goto(ENGINE_ORIGIN + "/")
        return page.evaluate("async (text) => { const r = (await import('/redactor.js')).redact(text); return { maskedText: r.maskedText, vaultEntries: r.vaultEntries }; }", text)
    finally:
        page.close()


def before_after_html(browser) -> str:
    result = mask_with_engine(browser, SAMPLE_PROMPT)
    vault = result["vaultEntries"]
    if len(vault) != 3 or any(value in result["maskedText"] for value in vault.values()):
        raise ValueError(f"engine must mask the 3 sample values, masked {len(vault)}")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><style>{BEFORE_AFTER_CSS}</style></head><body>
<header><div class="brand">{LOGO_SVG}<span>MaskDock</span></div><h1>Stop Leaking Secrets to AI</h1><p class="sub">Mask locally before sending.</p></header>
<main><section class="before"><h2>Before: raw key and IBAN</h2><pre>{_marked(SAMPLE_PROMPT, list(vault.values()))}</pre></section>
<section class="after"><h2>After: safe masked prompt</h2><pre>{_marked(result["maskedText"], list(vault))}</pre></section></main>
<footer><span>0 Cloud · Works on ChatGPT, Claude, Gemini, Perplexity</span></footer></body></html>"""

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
    <span>Offline ECDSA P-256 · Zero Egress · No Server</span>
    <span>WCAG AA Contrast Verified · EN / TR</span>
  </div>
</div></body></html>"""

SLIDE_4_PROMO = f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}</style></head>
<body><div class="canvas-440">
  <div>
    <div class="brand-row" style="margin-bottom:4px;">{LOGO_SVG}<strong style="font-size:16px;">MaskDock</strong><span class="badge" style="font-size:11px;padding:3px 9px;">v{VERSION} MV3</span></div>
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
        ("01_hero_airlock_1280x800.png", before_after_html, 1280, 800),
        ("02_office_canvas_pdf_1280x800.png", SLIDE_2_OFFICE_CANVAS, 1280, 800),
        ("03_popup_vault_receipt_1280x800.png", SLIDE_3_POPUP_VAULT, 1280, 800),
        ("04_promo_tile_440x280.png", SLIDE_4_PROMO, 440, 280),
    ]
    paths = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for fname, html, width, height in specs:
            page = browser.new_page(viewport={"width": width, "height": height})
            page.set_content(html(browser) if callable(html) else html, wait_until="load")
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
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
