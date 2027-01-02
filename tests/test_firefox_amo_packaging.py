"""Hermetic packaging tests for Firefox AMO and Chromium store bundles."""
import json
import zipfile
from pathlib import Path

import pytest

from tools.build_store_zip import EXT_DIR, assert_clean_zip, build_zip, main


def test_firefox_zip_injects_gecko_manifest_without_modifying_disk(tmp_path: Path) -> None:
    """Firefox package gets Gecko AMO fields while extension/manifest.json stays intact."""
    disk_manifest_path = EXT_DIR / "manifest.json"
    before_bytes = disk_manifest_path.read_bytes()

    zip_path, size_bytes, digest = build_zip(browser="firefox", output_dir=tmp_path)

    assert zip_path.name == "maskdock-firefox-v1.2.1.zip"
    assert size_bytes > 0 and len(digest) == 64
    assert assert_clean_zip(zip_path) > 0

    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert not any(n.startswith(("tests/", ".git/", "secrets/")) for n in names)
        packaged_manifest = json.loads(zf.read("manifest.json").decode("utf-8"))

    gecko = packaged_manifest["browser_specific_settings"]["gecko"]
    assert gecko["id"] == "maskdock@maskdock.dev"
    assert gecko["strict_min_version"] == "140.0"
    assert gecko["data_collection_permissions"] == {"required": ["authenticationInfo"]}

    bg = packaged_manifest["background"]
    assert bg["service_worker"] == "background.js"
    assert bg["scripts"] == ["background.js"]
    assert bg["type"] == "module"
    assert packaged_manifest["options_ui"] == {"page": "ui/options.html", "open_in_tab": True}
    assert "options_page" not in packaged_manifest

    after_bytes = disk_manifest_path.read_bytes()
    assert after_bytes == before_bytes
    assert b"browser_specific_settings" not in after_bytes


def test_extension_has_no_unsupported_firefox_mv3_apis() -> None:
    """Extension JS uses zero Chrome-only MV3 APIs and guards setAccessLevel."""
    unsupported = ("chrome.sidePanel", "chrome.offscreen", "chrome.declarativeNetRequest")
    js_files = sorted(EXT_DIR.rglob("*.js"))
    assert len(js_files) > 0
    for js_file in js_files:
        text = js_file.read_text(encoding="utf-8")
        for api in unsupported:
            assert api not in text, f"{api} found in {js_file}"
    bg_text = (EXT_DIR / "background.js").read_text(encoding="utf-8")
    assert "if (chrome.storage?.session?.setAccessLevel)" in bg_text


def test_creem_checkout_url_and_no_dead_hash_links(monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty checkout keeps offline button without dead # links; Creem HTTPS renders safe CTA."""
    from tools.build_site import build_index_html

    monkeypatch.delenv("MASKDOCK_CHECKOUT_URL", raising=False)
    monkeypatch.delenv("MASKDOCK_POLAR_URL", raising=False)
    default_html = build_index_html(checkout_url="")
    assert '<button type="button" id="cta-pro"' in default_html
    assert 'href="#"' not in default_html

    creem_url = "https://www.creem.io/payment/prod_maskdock_pro"
    monkeypatch.setenv("MASKDOCK_CHECKOUT_URL", creem_url)
    creem_html = build_index_html()
    assert f'<a id="cta-pro" class="md-btn md-btn-safe" href="{creem_url}" target="_blank" rel="noopener noreferrer"' in creem_html

    for bad_url in ("#", "http://creem.io/x", "javascript:alert(1)"):
        monkeypatch.setenv("MASKDOCK_CHECKOUT_URL", bad_url)
        with pytest.raises(ValueError, match="https://"):
            build_index_html()


def test_chromium_default_zip_stays_unchanged(tmp_path: Path) -> None:
    """Default Chromium build preserves exact disk manifest.json bytes."""
    disk_manifest_bytes = (EXT_DIR / "manifest.json").read_bytes()

    zip_path, _, _ = build_zip(output_dir=tmp_path)

    assert zip_path.name == "maskdock-edge-v1.2.1.zip"
    assert assert_clean_zip(zip_path) > 0

    with zipfile.ZipFile(zip_path) as zf:
        packaged_bytes = zf.read("manifest.json")

    assert packaged_bytes == disk_manifest_bytes
    packaged_manifest = json.loads(packaged_bytes.decode("utf-8"))
    assert "browser_specific_settings" not in packaged_manifest
    assert "scripts" not in packaged_manifest["background"]


def test_invalid_browser_rejected_and_cli_firefox_succeeds(tmp_path: Path) -> None:
    """Unsupported browsers fail fast while --browser firefox succeeds via CLI."""
    with pytest.raises(ValueError, match="Unsupported browser"):
        build_zip(browser="safari", output_dir=tmp_path)

    rc = main(["--browser", "firefox", "--out-dir", str(tmp_path)])
    assert rc == 0
    assert (tmp_path / "maskdock-firefox-v1.2.1.zip").exists()
