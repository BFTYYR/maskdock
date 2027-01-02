"""One file of the extension may open a connection, to one address; signed licenses are activated, shown and cleared offline in the real options page."""
import json
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build_store_bundles as bundles  # noqa: E402
import license_issuer as li  # noqa: E402
from sign_license_dev import _b64u  # noqa: E402

EXTENSION = REPO_ROOT / "extension"
MANIFEST = json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))
CSP = MANIFEST["content_security_policy"]["extension_pages"]
VIEWPORTS = [(390, 844), (1440, 900)]
NETWORK = re.compile(r"\bfetch\s*\(|\bfetchImpl\b|\bXMLHttpRequest\b|\bWebSocket\b|\bEventSource\b|sendBeacon\s*\(|importScripts\s*\(")
TEXT_SUFFIXES = {".js", ".html", ".css", ".json", ".md", ".svg"}


def _extension_sources():
    return [p for p in sorted(EXTENSION.rglob("*")) if p.is_file() and p.suffix in TEXT_SUFFIXES]


def test_extension_contains_no_polar_reference_anywhere():
    sources = _extension_sources()
    assert len(sources) > 20
    assert [p.relative_to(EXTENSION).as_posix() for p in sources if re.search("polar", p.read_text(encoding="utf-8"), re.IGNORECASE)] == []


def test_extension_has_no_network_primitive_and_the_airlock_only_wraps_the_page():
    for path in _extension_sources():
        if path.name == "network_airlock.js":
            continue
        assert bool(NETWORK.search(path.read_text(encoding="utf-8"))) is (path.name == "creem_client.js"), path.name
    airlock = (EXTENSION / "network_airlock.js").read_text(encoding="utf-8")
    assert not re.search(r"new\s+XMLHttpRequest|new\s+WebSocket|sendBeacon\s*\(|\bimportScripts\b", airlock)
    assert "origFetch" in airlock or "window.fetch =" in airlock  # the airlock replaces the page's own fetch with a checking wrapper; it never calls out itself


# Every way out of a page, replaced by a recorder before the airlock loads: a call the airlock makes on its own shows up here.
EGRESS_RECORDERS = """() => {
    window.__out = [];
    const note = (kind, ...rest) => window.__out.push([kind, ...rest.map((v) => typeof v === 'string' ? v : typeof v)]);
    Navigator.prototype.sendBeacon = function (...args) { note('beacon', ...args); return true; };
    window.fetch = async (url) => { note('fetch', String(url)); return new Response('ok'); };
    XMLHttpRequest.prototype.send = function () { note('xhr'); };
    WebSocket.prototype.send = function () { note('ws'); };
    window.EventSource = function () { note('eventsource'); };
    window.Image = function () { note('image'); };
}"""


def test_airlock_stops_a_secret_beacon_passes_a_clean_one_and_sends_nothing_itself(engine_page):
    requests = []
    engine_page.on("request", lambda request: requests.append(request.url))
    engine_page.evaluate(EGRESS_RECORDERS)
    engine_page.evaluate((EXTENSION / "network_airlock.js").read_text(encoding="utf-8"))
    engine_page.wait_for_timeout(300)
    assert engine_page.evaluate("() => window.__out") == []  # loading the airlock causes no traffic

    secret = "postgres" "://admin:hunter2pw@db.internal/prod"
    assert engine_page.evaluate("(s) => navigator.sendBeacon('/ces/v1/t', 'draft ' + s)", secret) is False
    assert engine_page.evaluate("(s) => Navigator.prototype.sendBeacon.call(navigator, '/ces/v1/t', new URLSearchParams({ q: s }))", secret) is False
    engine_page.wait_for_timeout(300)
    assert engine_page.evaluate("() => window.__out") == []  # neither the secret nor any report about it leaves

    assert engine_page.evaluate("() => navigator.sendBeacon('/ces/v1/t', 'page view')") is True
    assert engine_page.evaluate("() => navigator.sendBeacon('/ping')") is True
    engine_page.wait_for_timeout(300)
    assert engine_page.evaluate("() => window.__out") == [["beacon", "/ces/v1/t", "page view"], ["beacon", "/ping"]]  # one page call, one native call
    assert requests == []


def test_manifest_has_no_license_server_host_and_the_strict_policy():
    assert CSP == "script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; connect-src https://api.creem.io"
    hosts = [*MANIFEST["host_permissions"], *MANIFEST.get("optional_host_permissions", [])]
    assert not [h for h in hosts if "polar" in h or "api." in h]
    assert set(MANIFEST["permissions"]) == {"storage", "activeTab"}


def test_privacy_policy_and_store_texts_state_the_zero_egress_truth_without_contradiction():
    for rel in ("site/privacy.html", "docs/PRIVACY_POLICY.md", "docs/STORE_LISTING.md", "docs/STORE_SUBMISSION_KIT.md", "docs/EDGE_SUBMISSION_COPYPASTE.md",
                "README.md", "site/index.html"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "api.polar.sh" not in text and not re.search(r"polar\s+license|activate with polar", text, re.IGNORECASE), rel
    privacy = (REPO_ROOT / "site" / "privacy.html").read_text(encoding="utf-8")
    assert "connect-src https://api.creem.io" in privacy and "MDK1." in privacy and "polar" not in privacy.lower()
    policy = (REPO_ROOT / "docs" / "PRIVACY_POLICY.md").read_text(encoding="utf-8")
    assert "connect-src https://api.creem.io" in policy and "MDK1." in policy
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "connect-src https://api.creem.io" in readme and "fulfill_order.py" in readme
    for rel in ("site/privacy.html", "docs/PRIVACY_POLICY.md", "docs/PRIVACY_AND_STORE_LISTING.md", "docs/STORE_SUBMISSION_KIT.md", "docs/LAUNCH_KIT.md", "README.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "connect-src 'none'" not in text and "no license server" not in text and "no phone-home" not in text, rel  # no longer true


def test_both_languages_carry_the_same_license_keys_and_no_removed_keys():
    source = (EXTENSION / "engine" / "i18n.js").read_text(encoding="utf-8")
    english, turkish = source.split("  tr: {", 1)
    wanted = {"btnClearLicense", "licenseNone", "licenseNever", "licenseSummary", "msgLicenseRejected", "secLicenseDesc", "phEcdsaToken",
              *(f"licReason_{code}" for code in ("MALFORMED", "BAD_BASE64", "BAD_SIGNATURE_LENGTH", "KEY_IMPORT_FAILED", "BAD_SIGNATURE", "BAD_PAYLOAD",
                                                  "KID_MISMATCH", "EXPIRED", "INVALID"))}
    for part in (english, turkish):
        keys = set(re.findall(r"^    ([A-Za-z0-9_]+):", part, re.MULTILINE))
        assert wanted <= keys
        assert not {k for k in keys if "olar" in k}


def test_every_store_bundle_is_free_of_polar_and_network_code(tmp_path):
    report = bundles.build_all(tmp_path)
    for name, item in report.items():
        with zipfile.ZipFile(item["path"]) as archive:
            for member in archive.namelist():
                if member.endswith((".js", ".html", ".json")):
                    text = archive.read(member).decode("utf-8")
                    assert "polar" not in text.lower(), (name, member)
                    if not member.endswith("network_airlock.js"):
                        assert bool(NETWORK.search(text)) is (member == "creem_client.js"), (name, member)


@pytest.fixture(scope="module")
def issued(tmp_path_factory):
    """Throwaway key trusted by a copy of the verifier, and one license per case."""
    base = tmp_path_factory.mktemp("offline_ui")
    verifier = base / "license_verifier.js"
    shutil.copy2(li.VERIFIER, verifier)
    jwk = li.keygen_to_dir(base / "keys", embed=True, verifier=verifier)
    pem = base / "keys" / li.MDK1_KEY_NAME
    now = time.time()
    tokens = {
        "pro": li.issue_mdk1("pro", key_path=pem, verifier=verifier),
        "team": li.issue_mdk1("team", seats=5, key_path=pem, verifier=verifier),
        "lifetime": li.issue_mdk1("pro", days=None, key_path=pem, verifier=verifier),
        "expired": li.issue_mdk1("pro", days=1, key_path=pem, verifier=verifier, now=int(now) - 10 * 86400),
    }
    prefix, body, signature = tokens["pro"].split(".")
    raw = bytearray(li._unb64u(body))
    raw[len(raw) // 2] ^= 1
    tokens["tampered"] = f"{prefix}.{_b64u(bytes(raw))}.{signature}"
    tokens["malformed"] = f"{prefix}.{body}"
    return SimpleNamespace(verifier_js=verifier.read_text(encoding="utf-8"), jwk=jwk, tokens=tokens)


def _open_options(browser, base_url, issued, width, height, locale="en-US"):
    context = browser.new_context(locale=locale, viewport={"width": width, "height": height})
    log = {"external": [], "errors": []}

    def handler(route):
        response = route.fetch()
        route.fulfill(response=response, headers={**response.headers, "content-security-policy": CSP})

    context.route("**/extension/ui/*.html", handler)
    context.route("**/engine/license_verifier.js", lambda route: route.fulfill(status=200, content_type="text/javascript", body=issued.verifier_js))
    page = context.new_page()
    page.add_init_script("window.__csp = []; document.addEventListener('securitypolicyviolation', (e) => window.__csp.push(e.violatedDirective));")
    page.on("request", lambda req: log["external"].append(req.url) if urlparse(req.url).hostname not in {"127.0.0.1", None} else None)
    page.on("console", lambda msg: log["errors"].append(msg.text) if msg.type in {"error", "warning"} else None)
    page.on("pageerror", lambda exc: log["errors"].append(str(exc)))
    page.goto(f"{base_url}/extension/ui/options.html", wait_until="networkidle")
    page.click("#nav-license")
    return context, page, log


def _assert_clean(page, log, width):
    assert log["external"] == []
    assert log["errors"] == []
    assert page.evaluate("window.__csp") == []
    assert page.evaluate("document.querySelectorAll('[style]').length") == 0
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    box = page.locator("#sec-license").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1


def _submit(page, token):
    page.fill("#txt-license", token)
    page.click("#btn-verify-license")


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_pro_license_activates_shows_plan_seats_expiry_and_clears(playwright_browser, static_server_url, issued, width, height):
    context, page, log = _open_options(playwright_browser, static_server_url, issued, width, height)
    try:
        assert page.locator("#license-summary").inner_text() == "No license active."
        assert page.locator("#btn-clear-license").is_disabled()
        _submit(page, issued.tokens["pro"])
        page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Pro Active')")
        summary = page.locator("#license-summary").inner_text()
        assert re.fullmatch(r"Plan: pro · Seats: 1 · Expires: \d{4}-\d{2}-\d{2}", summary), summary
        assert "activated" in page.locator("#msg-license").inner_text()
        page.click("#nav-profiles")
        for index in range(1, 7):
            page.fill("#inp-custom-term", f"ProTerm{index}")
            page.click("#btn-add-term")
        assert page.locator("#list-custom-terms .md-chip").count() == 6
        page.click("#nav-license")
        page.click("#btn-clear-license")
        page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Free')")
        assert page.input_value("#txt-license") == ""
        assert page.locator("#license-summary").inner_text() == "No license active."
        assert page.locator("#btn-clear-license").is_disabled()
        _assert_clean(page, log, width)
    finally:
        context.close()


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_team_five_seats_and_lifetime_licenses_are_described_exactly(playwright_browser, static_server_url, issued, width, height):
    context, page, log = _open_options(playwright_browser, static_server_url, issued, width, height)
    try:
        _submit(page, issued.tokens["team"])
        page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Pro Active')")
        assert re.fullmatch(r"Plan: team · Seats: 5 · Expires: \d{4}-\d{2}-\d{2}", page.locator("#license-summary").inner_text())
        _submit(page, issued.tokens["lifetime"])
        page.wait_for_function("() => document.getElementById('license-summary').textContent.includes('never')")
        assert page.locator("#license-summary").inner_text() == "Plan: pro · Seats: 1 · Expires: never"
        _assert_clean(page, log, width)
    finally:
        context.close()


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_broken_and_expired_licenses_show_a_stable_error_code(playwright_browser, static_server_url, issued, width, height):
    context, page, log = _open_options(playwright_browser, static_server_url, issued, width, height)
    try:
        for name, code in (("expired", "EXPIRED"), ("tampered", "BAD_SIGNATURE"), ("malformed", "MALFORMED")):
            _submit(page, issued.tokens[name])
            page.wait_for_function(f"() => document.getElementById('msg-license').textContent.includes('({code})')")
            assert page.locator("#msg-license").inner_text().startswith(f"License rejected ({code}): ")
            assert "Invalid License" in page.locator("#badge-license").inner_text()
            assert page.locator("#license-summary").inner_text() == "No license active."
        _assert_clean(page, log, width)
    finally:
        context.close()


def test_turkish_interface_shows_the_same_codes_and_labels(playwright_browser, static_server_url, issued):
    context, page, log = _open_options(playwright_browser, static_server_url, issued, 1440, 900)
    try:
        page.click("#btn-lang")
        assert page.locator("#btn-clear-license").inner_text() == "Lisansı Temizle"
        _submit(page, issued.tokens["expired"])
        page.wait_for_function("() => document.getElementById('msg-license').textContent.includes('(EXPIRED)')")
        assert page.locator("#msg-license").inner_text().startswith("Lisans reddedildi (EXPIRED): ")
        _submit(page, issued.tokens["team"])
        page.wait_for_function("() => document.getElementById('license-summary').textContent.startsWith('Plan: team')")
        assert re.fullmatch(r"Plan: team · Koltuk: 5 · Bitiş: \d{4}-\d{2}-\d{2}", page.locator("#license-summary").inner_text())
        _assert_clean(page, log, 1440)
    finally:
        context.close()


def test_an_activated_license_survives_a_reload_and_a_cleared_one_does_not(playwright_browser, static_server_url, issued):
    context, page, log = _open_options(playwright_browser, static_server_url, issued, 1440, 900)
    try:
        _submit(page, issued.tokens["pro"])
        page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Pro Active')")
        page.reload(wait_until="networkidle")
        page.click("#nav-license")
        page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Pro Active')")
        assert page.input_value("#txt-license") == issued.tokens["pro"]
        page.click("#btn-clear-license")
        page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Free')")
        page.reload(wait_until="networkidle")
        page.click("#nav-license")
        assert page.input_value("#txt-license") == ""
        assert "Free" in page.locator("#badge-license").inner_text()
        _assert_clean(page, log, 1440)
    finally:
        context.close()
