"""v1.1 web studio: custom dictionary, canvas redaction, offline PWA, no external hosts, no dead CTAs, render proof."""
import functools
import http.server
import io
import json
import re
import socketserver
import sys
import threading
import zipfile
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_site import build_index_html, build_site  # noqa: E402

PROOF = ROOT / "artifacts" / "v1_1_proof"


def serve(site_dir):
    """Static server that also applies the Cloudflare `_headers` rules, so the CSP is exercised locally."""
    headers = [line.strip().split(": ", 1) for line in (site_dir / "_headers").read_text(encoding="utf-8").splitlines()
               if line.startswith("  ")]

    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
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


def open_page(browser, url, **kwargs):
    ctx = browser.new_context(**kwargs)
    page = ctx.new_page()
    problems = {"console": [], "failed": [], "external": []}
    page.on("console", lambda m: problems["console"].append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems["console"].append(str(e)))
    page.on("requestfailed", lambda r: problems["failed"].append(r.url))
    ctx.on("request", lambda r: problems["external"].append(r.url)
           if r.url.startswith("http") and not r.url.startswith(url) else None)
    response = page.goto(f"{url}/index.html", wait_until="networkidle")
    assert response.status == 200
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
    for name in ("index.html", "playground.js", "studio_core.js", "privacy.html"):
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
    listed = json.loads(re.search(r"const FILES = (\[.*?\]);", worker, re.S).group(1))
    on_disk = {"./" + p.relative_to(site_dir).as_posix() for p in site_dir.rglob("*") if p.is_file()}
    assert set(listed) == (on_disk - {"./sw.js", "./_headers", "./index.html"}) | {"./"}
    for ref in re.findall(r'(?:href|src)="\./([^"#]+)"', html):
        assert (site_dir / ref).is_file(), ref
    version = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))["version"]
    assert version == "1.1.0"
    with zipfile.ZipFile(site_dir / "downloads" / f"maskdock-v{version}.zip") as zf:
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


@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("label,width,height", [("desktop", 1440, 900), ("mobile", 390, 844)])
def test_render_proof(site, playwright_browser, theme, label, width, height):
    ctx, page, problems = open_page(playwright_browser, site[1], viewport={"width": width, "height": height},
                                    color_scheme="light" if theme == "dark" else "dark")
    page.evaluate("(t) => localStorage.setItem('maskdock.theme', t)", theme)
    page.reload(wait_until="networkidle")
    assert page.get_attribute("html", "data-theme") == theme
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
    page.screenshot(path=str(PROOF / f"{label}_{theme}.png"))
    page.screenshot(path=str(PROOF / f"{label}_{theme}_full.png"), full_page=True)
    assert problems == {"console": [], "failed": [], "external": []}
    ctx.close()
