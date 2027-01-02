"""Three deterministic MV3 store bundles, and proof that the extension pages never talk to the network."""
import hashlib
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

MAX_BYTES = 250 * 1024
VIEWPORTS = [(390, 844), (1440, 900)]
PAGES = ["popup", "options", "onboarding"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("bundles")
    return out, bundles.build_all(out)


def _manifest(zip_path: Path) -> dict:
    with zipfile.ZipFile(zip_path) as archive:
        return json.loads(archive.read("manifest.json"))


def test_three_bundles_are_clean_small_and_match_sha256sums(built):
    out, report = built
    assert sorted(report) == ["chrome", "edge", "firefox"]
    assert sorted(p.name for p in out.glob("*.zip")) == ["maskdock_chrome_mv3.zip", "maskdock_edge_mv3.zip", "maskdock_firefox_mv3.zip"]
    assert bundles.verify_checksums(out)
    for item in report.values():
        assert 0 < item["bytes"] <= MAX_BYTES
        assert item["sha256"] == hashlib.sha256(item["path"].read_bytes()).hexdigest()
        with zipfile.ZipFile(item["path"]) as archive:
            names = archive.namelist()
            assert not [n for n in names if bundles.CLEAN_NAME.search(n)]
            assert not any(n.endswith("/") for n in names)
            assert "manifest.json" in names and "ui/popup.html" in names
            assert len({info.date_time for info in archive.infolist()}) == 1
    (out / "maskdock_edge_mv3.zip").write_bytes(b"tampered")
    assert not bundles.verify_checksums(out)


def test_bundles_are_reproducible(built, tmp_path):
    first = bundles.build_all(tmp_path / "first")
    second = bundles.build_all(tmp_path / "second")
    assert {name: item["sha256"] for name, item in first.items()} == {name: item["sha256"] for name, item in second.items()}
    assert len({item["sha256"] for item in first.values()}) == 2  # chrome and edge are identical; firefox differs


def test_manifests_per_browser_and_strict_csp(tmp_path):
    report = bundles.build_all(tmp_path)
    chrome, edge, firefox = (_manifest(report[name]["path"]) for name in ("chrome", "edge", "firefox"))
    for manifest in (chrome, edge, firefox):
        assert manifest["manifest_version"] == 3
        assert set(manifest["permissions"]) <= {"storage", "activeTab"}
        csp = manifest["content_security_policy"]["extension_pages"]
        assert "script-src 'self'" in csp and "connect-src https://api.creem.io" in csp and "object-src 'none'" in csp
        assert not re.search(r"unsafe-eval|unsafe-inline|https?:|\*", csp.replace("connect-src https://api.creem.io", ""))
    assert chrome["background"]["service_worker"] == "background.js" and "browser_specific_settings" not in chrome
    assert edge == chrome
    gecko = firefox["browser_specific_settings"]["gecko"]
    assert gecko["id"] and float(gecko["strict_min_version"]) >= 109
    assert firefox["background"]["scripts"] == ["background.js"]


def test_manifest_gate_rejects_unsafe_csp_and_missing_background():
    good = json.loads((REPO_ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    assert bundles.check_manifest(good, "chrome") is None
    api = "connect-src https://api.creem.io"
    for csp in (f"script-src 'self' 'unsafe-eval'; style-src 'self'; object-src 'none'; base-uri 'none'; {api}",
                f"script-src 'self' https://cdn.example; style-src 'self'; object-src 'none'; base-uri 'none'; {api}",
                f"script-src 'self' https://api.creem.io; style-src 'self'; object-src 'none'; base-uri 'none'; {api}",
                f"script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; {api} https://other.example",
                f"script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; {api}; {api}",
                "script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; connect-src *",
                "script-src 'self'; object-src 'none'; base-uri 'none'"):
        broken = {**good, "content_security_policy": {"extension_pages": csp}}
        with pytest.raises(ValueError, match="CSP"):
            bundles.check_manifest(broken, "chrome")
    with pytest.raises(ValueError, match="CSP"):
        bundles.check_manifest({k: v for k, v in good.items() if k != "content_security_policy"}, "edge")
    with pytest.raises(ValueError, match="gecko"):
        bundles.check_manifest(good, "firefox")


def test_only_the_creem_client_calls_out_and_no_remote_scripts():
    sources = [p for p in (REPO_ROOT / "extension").rglob("*") if p.suffix in {".js", ".html"}]
    call = re.compile(r"\bfetch\s*\(|new\s+WebSocket\s*\(|new\s+EventSource\s*\(|sendBeacon\s*\(|importScripts\s*\(")
    remote_script = re.compile(r"<script[^>]+src\s*=\s*[\"']?(https?:)?//", re.IGNORECASE)
    for path in sources:
        text = path.read_text(encoding="utf-8")
        if path.name != "network_airlock.js":  # it only wraps the host page's own fetch/XHR to inspect outgoing prompts; it sends nothing itself
            assert bool(call.search(text)) is (path.name == "creem_client.js"), path.name
        assert not remote_script.search(text), path.name


def _audit(page, base: str, name: str, width: int, height: int) -> dict:
    external, errors = [], []
    page.on("request", lambda req: external.append(req.url) if urlparse(req.url).scheme in {"http", "https", "ws", "wss"} and urlparse(req.url).hostname != "127.0.0.1" else None)
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_viewport_size({"width": width, "height": height})
    page.goto(f"{base}/extension/ui/{name}.html", wait_until="networkidle")
    overflow = page.evaluate(
        """() => {
            const wide = document.documentElement.scrollWidth > window.innerWidth + 1;
            const outside = [...document.querySelectorAll('body *')].filter((el) => {
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0 && (r.right > window.innerWidth + 1 || r.left < -1) && !el.closest('[hidden]');
            }).map((el) => el.id || el.tagName);
            return { wide, outside };
        }"""
    )
    return {"external": external, "errors": errors, "overflow": overflow}


@pytest.mark.parametrize("name", PAGES)
@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_extension_pages_make_zero_external_requests(playwright_browser, static_server_url, name, width, height):
    context = playwright_browser.new_context()
    try:
        page = context.new_page()
        result = _audit(page, static_server_url, name, width, height)
    finally:
        context.close()
    assert result["external"] == []
    assert result["errors"] == []
    assert result["overflow"] == {"wide": False, "outside": []}


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_options_shows_the_static_veritas_gate_bridge_without_links_or_styles(playwright_browser, static_server_url, width, height):
    context = playwright_browser.new_context()
    try:
        page = context.new_page()
        external = []
        page.on("request", lambda req: external.append(req.url) if urlparse(req.url).hostname not in {"127.0.0.1", None} else None)
        page.set_viewport_size({"width": width, "height": height})
        page.goto(f"{static_server_url}/extension/ui/options.html", wait_until="networkidle")
        page.click("#nav-advanced")
        block = page.locator("#sec-veritas")
        assert block.is_visible()
        assert "VERITAS-GATE" in block.inner_text()
        box = block.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1
        assert page.evaluate("() => document.querySelectorAll('#sec-veritas a, #sec-veritas [style]').length") == 0
        page.click("#btn-lang")
        assert "VERITAS-GATE" in page.locator("#sec-veritas-title").inner_text()
        assert external == []
    finally:
        context.close()


def test_file_airlock_runs_with_zero_external_requests(engine_page):
    external = []
    engine_page.on("request", lambda req: external.append(req.url) if urlparse(req.url).hostname not in {"127.0.0.1", None} else None)
    result = engine_page.evaluate(
        """async () => {
            const airlock = await import('/extension/engine/file_airlock.js');
            const bytes = new TextEncoder().encode('musteri: ali@example.com');
            const res = await airlock.processFileBytes(bytes, 'notes.txt');
            return { keys: Object.keys(res).sort() };
        }"""
    )
    assert result["keys"]
    assert external == []
