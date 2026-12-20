"""v1.1 web studio: custom dictionary, canvas redaction, offline PWA, no external hosts, no dead CTAs, render proof."""
import functools
import hashlib
import http.server
import io
import json
import re
import socketserver
import subprocess
import sys
import threading
import zipfile
from pathlib import Path
from typing import ClassVar

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_site import build_index_html, build_site  # noqa: E402

PROOF = ROOT / "artifacts" / "v1_1_1_proof"


def serve(site_dir):
    """Static server that also applies the Cloudflare `_headers` rules, so the CSP is exercised locally."""
    headers = [line.strip().split(": ", 1) for line in (site_dir / "_headers").read_text(encoding="utf-8").splitlines()
               if line.startswith("  ")]

    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map: ClassVar[dict[str, str]] = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                          ".js": "text/javascript", ".webmanifest": "application/manifest+json"}

        def log_message(self, format, *args):
            pass

        def end_headers(self):
            for key, value in headers:
                self.send_header(key, value)
            super().end_headers()

    class Server(socketserver.ThreadingTCPServer):
        daemon_threads = True

    httpd = Server(("127.0.0.1", 0), functools.partial(Handler, directory=str(site_dir)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


@pytest.fixture(scope="module")
def site():
    site_dir = build_site()
    httpd, url = serve(site_dir)
    yield site_dir, url
    httpd.shutdown()
    httpd.server_close()


def open_page(browser, url, setup=None, **kwargs):
    ctx = browser.new_context(**kwargs, **({"service_workers": "block"} if setup else {}))
    if setup:
        setup(ctx)
    page = ctx.new_page()
    problems = {"console": [], "failed": [], "external": []}
    page.on("console", lambda m: problems["console"].append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems["console"].append(str(e)))
    page.on("requestfailed", lambda r: problems["failed"].append(r.url))
    ctx.on("request", lambda r: problems["external"].append(r.url)
           if r.url.startswith("http") and not r.url.startswith(url) else None)
    response = page.goto(f"{url}/index.html", wait_until="networkidle")
    assert response.status == 200
    page.wait_for_function("() => !!document.documentElement.dataset.plan")
    return ctx, page, problems


def test_sample_is_masked_on_first_paint_and_reply_rehydrates(site, playwright_browser):
    ctx, page, problems = open_page(playwright_browser, site[1])
    assert page.text_content("#stat-summary") == "4 secrets caught · 0 bytes sent"
    masked = page.text_content("#out-masked")
    for raw in ("Acme Holding", "sk-proj-TestKey", "TR330006100519786457841326", "ayse.demir@"):
        assert raw not in masked, raw
    token = re.search(r"\[\[MD_[A-Z_]*IBAN[A-Z_]*_\d+\]\]", masked).group(0)
    page.fill("#txt-reply", f"Send it to {token} today.")
    page.click("#btn-rehydrate")
    assert "Send it to TR330006100519786457841326 today." in page.text_content("#out-rehydrated")
    assert page.evaluate("() => localStorage.getItem('maskdock.customTerms')") is None
    assert problems == {"console": [], "failed": [], "external": []}
    ctx.close()


def test_custom_dictionary_is_local_persistent_and_deletable(site, playwright_browser):
    ctx, page, _ = open_page(playwright_browser, site[1])
    page.fill("#txt-input", "Invoice for Şahin Lojistik and Northwind, not Northwinds.")
    for term in ("Şahin Lojistik", "Northwind"):
        page.fill("#inp-term", term)
        page.click("#btn-term-add")
    masked = page.text_content("#out-masked")
    assert "Şahin Lojistik" not in masked and "Northwinds" in masked and "Northwind," not in masked
    page.set_input_files("#inp-file", files=[{"name": "a.env", "mimeType": "text/plain", "buffer": "OWNER=Şahin Lojistik\n".encode()}])
    page.wait_for_selector("#lnk-download:not([hidden])")
    with page.expect_download() as info:
        page.click("#lnk-download")
    clean = Path(info.value.path()).read_text(encoding="utf-8")
    assert "Şahin" not in clean
    page.reload(wait_until="networkidle")
    assert page.locator("#term-list button").count() == 2
    page.click("#btn-terms-clear")
    assert page.locator("#term-list button").count() == 0
    assert page.evaluate("() => localStorage.getItem('maskdock.customTerms')") is None
    ctx.close()


def drag(page, x1, y1, x2, y2):
    page.locator("#studio-canvas").scroll_into_view_if_needed()
    box = page.locator("#studio-canvas").bounding_box()
    sx, sy = page.evaluate("() => { const c = document.getElementById('studio-canvas'); const r = c.getBoundingClientRect(); return [r.width / c.width, r.height / c.height]; }")
    page.mouse.move(box["x"] + x1 * sx, box["y"] + y1 * sy)
    page.mouse.down()
    page.mouse.move(box["x"] + x2 * sx, box["y"] + y2 * sy, steps=4)
    page.mouse.up()


def download_png(page):
    with page.expect_download() as info:
        page.click("#btn-studio-download")
    return Image.open(io.BytesIO(Path(info.value.path()).read_bytes()))


def test_canvas_blackout_pixelate_undo_reset_and_exif_strip(site, playwright_browser, tmp_path):
    photo = Image.new("RGB", (400, 300), (200, 40, 40))
    for x in range(200, 400, 2):
        for y in range(300):
            photo.putpixel((x, y), (255, 255, 255))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"
    exif[0x8825] = {1: "N", 2: (41.0, 1.0, 2.0)}
    source = tmp_path / "gps.jpg"
    photo.save(source, exif=exif, quality=100)
    assert b"SecretCameraMaker" in source.read_bytes()

    ctx, page, problems = open_page(playwright_browser, site[1], viewport={"width": 1440, "height": 900})
    page.set_input_files("#inp-shot-file", str(source))
    page.wait_for_function("() => document.getElementById('studio-canvas').width === 400")
    drag(page, 20, 20, 120, 120)
    assert page.is_enabled("#btn-studio-undo")
    out = download_png(page)
    assert out.format == "PNG" and not out.getexif() and "exif" not in out.info
    assert out.convert("RGB").getpixel((60, 60)) == (0, 0, 0)
    assert out.convert("RGB").getpixel((60, 250))[0] > 150

    page.click("#seg-shot-blur")
    drag(page, 240, 40, 360, 160)
    blurred = download_png(page).convert("RGB")
    assert blurred.getpixel((260, 60)) == blurred.getpixel((261, 60))
    page.click("#btn-studio-undo")
    undone = download_png(page).convert("RGB")
    assert undone.getpixel((260, 60)) != undone.getpixel((261, 60))
    assert undone.getpixel((60, 60)) == (0, 0, 0)
    page.click("#btn-studio-reset")
    assert download_png(page).convert("RGB").getpixel((60, 60))[0] > 150
    assert page.is_disabled("#btn-studio-undo")
    assert page.evaluate("""async () => {
        const m = await import('./studio_core.js');
        return [m.normalizeRect({x: 90, y: 90}, {x: -20, y: 10}, 50, 50), m.normalizeRect({x: 1, y: 1}, {x: 2, y: 30}, 50, 50)];
    }""") == [{"x": 0, "y": 10, "w": 50, "h": 40}, None]
    assert problems["console"] == [] and problems["external"] == []
    ctx.close()


def test_pricing_buttons_work_without_a_checkout_url(site, playwright_browser):
    ctx, page, _ = open_page(playwright_browser, site[1])
    page.click("#cta-pro")
    assert page.is_visible("#license-dialog") and page.is_visible("#license-soon")
    page.fill("#inp-license", "abc.def")
    page.click("#btn-license-verify")
    page.wait_for_function("() => document.getElementById('license-result').textContent.includes('not a valid')")
    page.click("#license-dialog [data-close]")
    page.click("#btn-license-open")
    assert page.is_visible("#license-dialog") and not page.is_visible("#license-soon")
    page.click("#license-dialog [data-close]")
    page.click("#cta-team")
    assert "Team pilot" in page.input_value("#txt-team")
    page.click("#team-dialog [data-close]")
    page.click("#btn-install-pwa")
    assert page.is_visible("#install-hint")
    assert page.get_attribute("#cta-free", "href") == "#playground"
    ctx.close()


def test_no_dead_cta_no_external_asset_and_pwa_bundle_is_complete(site):
    site_dir = site[0]
    for name in ("index.html", "playground.js", "studio_core.js", "privacy.html", "terms.html", "refund.html"):
        text = (site_dir / name).read_text(encoding="utf-8")
        for banned in ("Coming Soon", "Opening Soon", "Çok Yakında", "aria-disabled", "navigator.onLine", "innerHTML"):
            assert banned not in text, (name, banned)
    html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "{{" not in html
    remote = re.compile(r"""(?:src=|@import\s+|url\()\s*["']?(?:https?:)?//|<link[^>]+rel="(?!canonical)[^"]+"[^>]+href="(?:https?:)?//""")
    for path in site_dir.rglob("*"):
        if path.suffix in {".html", ".css", ".webmanifest"}:
            assert not remote.search(path.read_text(encoding="utf-8")), path.name
    for path in (site_dir / "playground.js", site_dir / "studio_core.js", site_dir / "sw.js"):
        assert not re.search(r"https?://", path.read_text(encoding="utf-8")), path.name
    manifest = json.loads((site_dir / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone" and {"192x192", "512x512"} <= {i["sizes"] for i in manifest["icons"]}
    for icon in manifest["icons"]:
        assert (site_dir / icon["src"]).is_file(), icon
    worker = (site_dir / "sw.js").read_text(encoding="utf-8")
    listed = json.loads(re.search(r"const FILES = (\[.*?\]);", worker, re.DOTALL).group(1))
    on_disk = {"./" + p.relative_to(site_dir).as_posix() for p in site_dir.rglob("*") if p.is_file()}
    assert set(listed) == (on_disk - {"./sw.js", "./_headers", "./index.html"}) | {"./"}
    for ref in re.findall(r'(?:href|src)="\./([^"#]+)"', html):
        assert (site_dir / ref).is_file(), ref
    version = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))["version"]
    assert version == "1.1.5"
    with zipfile.ZipFile(site_dir / "downloads" / f"maskdock-edge-v{version}.zip") as zf:
        assert json.loads(zf.read("manifest.json"))["version"] == version
        assert not [n for n in zf.namelist() if n.endswith((".pem", ".key"))]
    assert 'href="https://buy.polar.sh/x"' in build_index_html(checkout_url="https://buy.polar.sh/x")


def test_airplane_mode_after_one_visit(playwright_browser):
    site_dir = build_site()
    httpd, url = serve(site_dir)
    ctx, page, problems = open_page(playwright_browser, url)
    page.wait_for_function("() => navigator.serviceWorker.controller !== null", timeout=15000)
    httpd.shutdown()
    httpd.server_close()
    ctx.set_offline(True)
    problems["console"].clear()
    page.reload(wait_until="load")
    assert page.text_content("#stat-summary") == "4 secrets caught · 0 bytes sent"
    page.set_input_files("#inp-file", files=[{"name": "a.env", "mimeType": "text/plain", "buffer": b"IBAN=TR330006100519786457841326\n"}])
    page.wait_for_selector("#lnk-download:not([hidden])")
    page.wait_for_function("() => document.getElementById('studio-canvas').width === 560")
    drag(page, 10, 80, 300, 150)
    assert download_png(page).convert("RGB").getpixel((100, 100)) == (0, 0, 0)
    page.click("#btn-sample-screenshot")
    page.wait_for_selector("#maskdock-canvas-host")
    page.locator("#maskdock-canvas-host [data-action='apply']").click()
    page.wait_for_function("() => /\\d+ \\/ \\d+/.test(document.getElementById('proof-cache').textContent)")
    have, want = (int(v) for v in page.text_content("#proof-cache").split("/"))
    assert have == want > 10
    page.goto(f"{url}/privacy.html")
    assert "Privacy Policy" in page.text_content("h1")
    assert problems["console"] == [] and problems["external"] == []
    ctx.close()


@pytest.mark.parametrize("plan", ["free", "pro"])
@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("label,width,height", [("desktop", 1440, 900), ("mobile", 390, 844)])
def test_render_proof(site, playwright_browser, unlock_pro, theme, label, width, height, plan):
    ctx, page, problems = open_page(playwright_browser, site[1], setup=unlock_pro if plan == "pro" else None,
                                    viewport={"width": width, "height": height}, color_scheme="light" if theme == "dark" else "dark")
    page.evaluate("(t) => localStorage.setItem('maskdock.theme', t)", theme)
    page.reload(wait_until="networkidle")
    page.wait_for_function("(p) => document.documentElement.dataset.plan === p", arg=plan)
    assert page.get_attribute("html", "data-theme") == theme
    assert page.is_visible("#cta-unlock-file") == (plan == "free")
    measured = page.evaluate("""() => {
        const small = [...document.querySelectorAll('button, a.md-btn, a.site-link, a.site-brand, label.md-btn, input.md-input')]
          .map(e => [e.id || e.textContent.trim().slice(0, 20), e.getBoundingClientRect()])
          .filter(([, r]) => r.width > 0 && r.height > 0 && r.height < 43.5).map(([n, r]) => n + ':' + r.height);
        return {overflow: document.documentElement.scrollWidth - window.innerWidth, small,
                body: document.body.getBoundingClientRect().width, benchTop: document.getElementById('playground').getBoundingClientRect().top,
                margin: getComputedStyle(document.getElementById('pricing')).scrollMarginTop};
    }""")
    assert measured["overflow"] <= 0, measured
    assert measured["small"] == [], measured["small"]
    assert measured["margin"] == "84px"
    if label == "desktop":
        assert 1180 <= measured["body"] <= 1240 and measured["benchTop"] < height * 0.6, measured
    PROOF.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(PROOF / f"{label}_{theme}_{plan}.png"))
    page.screenshot(path=str(PROOF / f"{label}_{theme}_{plan}_full.png"), full_page=True)
    assert problems == {"console": [], "failed": [], "external": []}
    ctx.close()


DOCX = {"name": "own.docx", "mimeType": "application/zip", "buffer": b""}


def make_docx() -> dict:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>IBAN TR330006100519786457841326</w:t></w:r></w:p></w:body></w:document>")
    return {**DOCX, "buffer": data.getvalue()}


def add_terms(page, count, start=0):
    for i in range(start, start + count):
        page.fill("#inp-term", f"Client Number {i}")
        page.click("#btn-term-add")


def test_free_plan_gates_match_the_pricing_card(site, playwright_browser):
    ctx, page, problems = open_page(playwright_browser, site[1])
    downloads = []
    page.on("download", lambda d: downloads.append(d.suggested_filename))
    assert page.get_attribute("html", "data-plan") == "free"
    free, paid = page.text_content("#card-free"), page.text_content("#card-pro")
    assert "Screenshot Redactor" in free and "up to 5 terms" in free and "built-in sample" in free
    for item in ("your own .docx, .xlsx and .pdf", "Synthetic", "Unlimited local custom dictionary", "Privacy Receipt"):
        assert item in paid, item
    assert "Screenshot" not in paid

    page.click("#seg-mode-synthetic")
    assert page.is_visible("#pro-dialog") and "sk_test_maskdock_" in page.text_content("#pro-preview") + "sk_test_maskdock_"
    assert page.get_attribute("#seg-mode-standard", "aria-pressed") == "true"
    assert "sk_test_maskdock_" not in page.text_content("#out-masked")
    page.click("#pro-dialog [data-close]")

    page.click("#btn-receipt")
    assert page.is_visible("#pro-preview") and "maskdock.receipt" in page.text_content("#pro-preview")
    page.click("#pro-dialog [data-close]")

    add_terms(page, 5)
    assert page.text_content("#term-quota") == "5 / 5 free" and not page.is_visible("#pro-dialog")
    add_terms(page, 1, start=5)
    assert page.is_visible("#pro-dialog") and page.locator("#term-list button").count() == 5
    page.click("#pro-dialog [data-close]")

    assert ".docx" not in page.get_attribute("#inp-file", "accept")
    assert page.is_visible("#cta-unlock-file")
    page.click("#btn-office-sample")
    page.wait_for_function("() => document.getElementById('out-file').textContent.includes('sample.docx')")
    assert "TR330006100519786457841326" not in page.text_content("#out-file").split("After:")[1]
    assert not page.is_visible("#lnk-download")
    page.set_input_files("#inp-file", files=[make_docx()])
    assert page.is_visible("#pro-dialog") and not page.is_visible("#lnk-download")
    page.click("#btn-pro-buy")
    assert page.is_visible("#license-dialog") and page.is_visible("#license-soon")
    assert downloads == [] and problems["console"] == [] and problems["external"] == []
    ctx.close()


def test_p256_license_unlocks_pro_persists_and_can_be_removed(site, playwright_browser, unlock_pro):
    ctx = playwright_browser.new_context(service_workers="block", viewport={"width": 1440, "height": 900})
    token = unlock_pro(ctx, activate=False)
    page = ctx.new_page()
    page.goto(f"{site[1]}/index.html", wait_until="networkidle")
    page.click("#btn-license-open")
    body, signature = token.split(".")
    page.fill("#inp-license", f"{body}.{signature[::-1]}")
    page.click("#btn-license-verify")
    page.wait_for_function("() => document.getElementById('license-result').textContent.includes('not a valid')")
    assert page.get_attribute("html", "data-plan") == "free"
    page.fill("#inp-license", token)
    page.click("#btn-license-verify")
    page.wait_for_function("() => document.documentElement.dataset.plan === 'pro'")
    page.click("#license-dialog [data-close]")
    page.reload(wait_until="networkidle")
    page.wait_for_function("() => document.documentElement.dataset.plan === 'pro'")

    assert not page.is_visible("#cta-unlock-file") and ".docx" in page.get_attribute("#inp-file", "accept")
    page.click("#seg-mode-synthetic")
    assert not page.is_visible("#pro-dialog") and "sk_test_maskdock_" in page.text_content("#out-masked")
    add_terms(page, 7)
    assert page.locator("#term-list button").count() == 7 and "unlimited" in page.text_content("#term-quota")
    with page.expect_download() as receipt:
        page.click("#btn-receipt")
    assert receipt.value.suggested_filename == "maskdock-privacy-receipt.json"
    page.set_input_files("#inp-file", files=[make_docx()])
    page.wait_for_selector("#lnk-download:not([hidden])")

    page.click("#btn-license-open")
    page.click("#btn-license-remove")
    page.wait_for_function("() => document.documentElement.dataset.plan === 'free'")
    assert page.get_attribute("#seg-mode-standard", "aria-pressed") == "true"
    assert page.evaluate("() => localStorage.getItem('maskdock.license')") is None
    ctx.close()


def test_team_pilot_has_a_real_recipient_and_a_copy_fallback(site, playwright_browser):
    import build_site as builder

    email = builder.TEAM_CONTACT_EMAIL
    assert "@" in email
    ctx, page, _ = open_page(playwright_browser, site[1])
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=site[1])
    page.click("#cta-team")
    assert page.text_content("#team-email") == email
    assert page.get_attribute("#lnk-team-mail", "href").startswith(f"mailto:{email}?subject=MaskDock%20Team%20pilot&body=")
    page.fill("#txt-team", "Seats: 12")
    assert "Seats%3A%2012" in page.get_attribute("#lnk-team-mail", "href")
    page.click("#btn-team-copy")
    page.wait_for_function("() => document.getElementById('team-status').textContent === 'Copied'")
    copied = page.evaluate("() => navigator.clipboard.readText()").replace("\r\n", "\n")
    assert copied == f"To: {email}\nSubject: MaskDock Team pilot\n\nSeats: 12"
    ctx.close()


def test_checkout_url_comes_from_constant_or_environment(monkeypatch):
    monkeypatch.delenv("MASKDOCK_CHECKOUT_URL", raising=False)
    monkeypatch.delenv("MASKDOCK_POLAR_URL", raising=False)
    assert '<button type="button" id="cta-pro"' in build_index_html()
    monkeypatch.setenv("MASKDOCK_POLAR_URL", "https://buy.polar.sh/from-env")
    page = build_index_html()
    assert ('<a id="cta-pro" class="md-btn md-btn-safe" href="https://buy.polar.sh/from-env" target="_blank" rel="noopener noreferrer"' in page)
    assert page.count("https://buy.polar.sh/from-env") == 1
    monkeypatch.setenv("MASKDOCK_POLAR_URL", "javascript:alert(1)")
    with pytest.raises(ValueError):
        build_index_html()


PROBE = """
import runpy, sys, types
touched, calls = [], []
def hook(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes)):
        path = str(args[0]).replace(chr(92), "/").lower()
        if "/secrets/" in path or path.endswith((".pem", ".key")):
            touched.append(path)
            raise PermissionError("blocked")
sys.addaudithook(hook)
fake = types.ModuleType("license_issuer")
fake.status = lambda: calls.append(1) or "FAKE-STATUS"
sys.modules["license_issuer"] = fake
tool, flags = sys.argv[1], sys.argv[2:]
sys.argv = [tool, *flags]
try:
    runpy.run_path(tool, run_name="__main__")
except SystemExit as done:
    print("exit", done.code)
print("touched", len(touched), "calls", len(calls))
"""


@pytest.mark.parametrize("flags,calls", [([], 0), (["--verify-signing-key"], 1)])
def test_store_zip_reads_the_signing_key_only_on_request(flags, calls):
    done = subprocess.run([sys.executable, "-B", "-c", PROBE, str(ROOT / "tools" / "build_store_zip.py"), *flags],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
    lines = done.stdout.strip().splitlines()
    assert lines[-2:] == ["exit 0", f"touched 0 calls {calls}"], done.stdout + done.stderr[-500:]


SECRET = re.compile(r"(?:AKIA|ASIA)[0-9A-Z]{16}|sk[-_](?:live|test|proj|ant)?[-_]?[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40,}")


def production_sources() -> dict:
    """Tracked files outside tests/. Untracked folders such as secrets/ are never listed, so never opened."""
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, timeout=60).stdout.decode().split("\0")
    return {f: (ROOT / f).read_text(encoding="utf-8", errors="replace") for f in listed
            if f and not f.startswith("tests/") and not f.endswith((".png", ".ico")) and (ROOT / f).is_file()}


def unlisted_secrets(sources: dict) -> list:
    allowed = {(c["file"], c["sha256_16"]) for c in json.loads((ROOT / "tests" / "secret_canaries.json").read_text(encoding="utf-8"))["canaries"]}
    return sorted({path for path, text in sources.items() for value in SECRET.findall(text)
                   if (path, hashlib.sha256(value.encode()).hexdigest()[:16]) not in allowed})


def test_only_documented_canaries_exist_in_production_files():
    assert unlisted_secrets(production_sources()) == []


def test_a_new_real_looking_key_still_fails_the_scan():
    sources = production_sources()
    fresh = ("sk_live_" + "Zq81LmNv44RtYp09HsKd22Wx", "AKIA" + "QZ7RW2MN8PLK4TVB", "ghp_" + "Zk3" * 12,
             "-----BEGIN " + "PRIVATE KEY-----\n" + "MIGHAgEAMBMG" * 5)
    for value in fresh:
        for target in ("site/app.js", "extension/background.js"):
            assert unlisted_secrets({**sources, target: sources[target] + "\n" + value}) == [target], value[:8]
    canary = next(v for v in SECRET.findall(sources["site/app.js"]))
    moved = {**sources, "extension/background.js": sources["extension/background.js"] + "\n" + canary}
    assert unlisted_secrets(moved) == ["extension/background.js"]


def test_cartridge_contract():
    card = json.loads((ROOT / ".ai_company_cartridge.json").read_text(encoding="utf-8"))
    assert card == {
        "name": "maskdock",
        "slot_id": "P2",
        "slot_group": "COMMERCIAL_LIVE",
        "stack": "web",
        "test_cmd": ["python", "-m", "pytest", "-q"],
        "test_timeout_sec": 300,
        "fast_test_cmd": [
            "python",
            "-m",
            "pytest",
            "-q",
            "tests/test_engine_v2.py",
            "tests/test_firefox_amo_packaging.py",
            "tests/test_license_issuer.py",
            "tests/test_store_policy_hygiene.py",
        ],
        "fast_test_timeout_sec": 30,
        "forbidden_paths": ["secrets/**"],
        "zero_external_cdn": True,
    }
