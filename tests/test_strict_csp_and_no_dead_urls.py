"""No inline styles, strict extension-page CSP enforced for real in Chromium, and the network surface of the extension pinned down."""
import json
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build_store_bundles as bundles  # noqa: E402

EXTENSION = REPO_ROOT / "extension"
MANIFEST = json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))
CSP = MANIFEST["content_security_policy"]["extension_pages"]
VIEWPORTS = [(390, 844), (1440, 900)]
PAGES = ["popup", "options", "onboarding"]
EXPECTED_CSP = "script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; connect-src https://api.creem.io"


def test_policy_text_is_exactly_the_strict_one():
    assert CSP == EXPECTED_CSP
    assert "unsafe-inline" not in CSP and "unsafe-eval" not in CSP


def test_no_inline_style_attribute_anywhere_in_extension_pages_or_site_template():
    pages = [*sorted(EXTENSION.rglob("*.html")), REPO_ROOT / "site" / "index.html"]
    assert len(pages) >= 4
    offenders = [p.name for p in pages if re.search(r"\sstyle\s*=", p.read_text(encoding="utf-8"), re.IGNORECASE)]
    assert offenders == []
    for script in EXTENSION.rglob("*.js"):
        if script.name != "content.js":  # content.js sets CSSOM properties on the host page's own DOM, which this extension CSP does not govern
            assert not re.search(r"setAttribute\(\s*[\"']style[\"']|\bcssText\b", script.read_text(encoding="utf-8")), script.name


def test_every_store_bundle_carries_the_strict_policy(tmp_path):
    report = bundles.build_all(tmp_path)
    assert sorted(report) == ["chrome", "edge", "firefox"]
    for name, item in report.items():
        with zipfile.ZipFile(item["path"]) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["content_security_policy"]["extension_pages"] == EXPECTED_CSP, name
            for member in archive.namelist():
                if member.endswith(".html"):
                    assert not re.search(r"\sstyle\s*=", archive.read(member).decode("utf-8")), (name, member)


def test_extension_network_surface_is_one_fetch_to_one_address():
    """Apart from the airlock wrapper, one script calls fetch, once, and names one address: the Creem client license endpoint."""
    call = re.compile(r"\bfetchImpl\s*\(|\bfetch\s*\(|\bXMLHttpRequest\b(?!\.prototype)|new\s+WebSocket\s*\(|sendBeacon\s*\(")
    hits = {}
    for script in EXTENSION.rglob("*.js"):
        if script.name == "network_airlock.js":
            continue
        if call.search(script.read_text(encoding="utf-8")):
            hits[script.name] = len(call.findall(script.read_text(encoding="utf-8")))
    assert hits == {"creem_client.js": 1}
    literal = re.compile(r"https?://(?!chatgpt\.com|claude\.ai|gemini\.google\.com|chat\.deepseek\.com|perplexity\.ai|copilot\.microsoft\.com)[a-z0-9.-]+", re.IGNORECASE)
    for script in EXTENSION.rglob("*.js"):
        text = script.read_text(encoding="utf-8")
        expected = ["https://api.creem.io"] if script.name == "creem_client.js" else []
        assert literal.findall(text) == expected, script.name
    client = (EXTENSION / "creem_client.js").read_text(encoding="utf-8")
    assert '"https://api.creem.io/v1/client/licenses"' in client and "x-api-key" not in client.lower() and "license_key" not in client


def _serve_with_policy(context):
    def handler(route):
        response = route.fetch()
        route.fulfill(response=response, headers={**response.headers, "content-security-policy": CSP})

    context.route("**/extension/ui/*.html", handler)


@pytest.mark.parametrize("name", PAGES)
@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_pages_run_clean_under_the_real_policy(playwright_browser, static_server_url, name, width, height):
    context = playwright_browser.new_context(viewport={"width": width, "height": height})
    try:
        _serve_with_policy(context)
        page = context.new_page()
        problems, external = [], []
        page.add_init_script("window.__csp = []; document.addEventListener('securitypolicyviolation', (e) => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));")
        page.on("console", lambda msg: problems.append(msg.text) if msg.type in {"error", "warning"} else None)
        page.on("pageerror", lambda exc: problems.append(str(exc)))
        page.on("request", lambda req: external.append(req.url) if urlparse(req.url).hostname not in {"127.0.0.1", None} else None)
        page.goto(f"{static_server_url}/extension/ui/{name}.html", wait_until="networkidle")
        assert page.evaluate("window.__csp") == []
        assert problems == []
        assert external == []
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        if name == "options":
            for tab in ("rules", "profiles", "sites", "advanced", "license"):
                page.click(f"#nav-{tab}")
                assert page.evaluate("window.__csp") == []
    finally:
        context.close()


def test_the_policy_really_blocks_style_attributes_and_outbound_fetches(playwright_browser, static_server_url):
    context = playwright_browser.new_context()
    try:
        _serve_with_policy(context)
        page = context.new_page()
        page.add_init_script("window.__csp = []; document.addEventListener('securitypolicyviolation', (e) => window.__csp.push(e.violatedDirective));")
        page.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")
        outcome = page.evaluate(
            """async () => {
                const probe = document.createElement('p');
                probe.setAttribute('style', 'color: red');
                document.body.append(probe);
                const reached = await fetch('https://api.example.invalid/ping').then(() => true, () => false);
                return { reached, styled: getComputedStyle(probe).color === 'rgb(255, 0, 0)' };
            }"""
        )
        assert outcome == {"reached": False, "styled": False}
        assert {"style-src-attr", "connect-src"} <= set(page.evaluate("window.__csp"))
    finally:
        context.close()
