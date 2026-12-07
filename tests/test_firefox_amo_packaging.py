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

    assert zip_path.name == "maskdock-firefox-v1.1.1.zip"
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
    assert gecko["data_collection_permissions"] == {"required": ["none"]}

    bg = packaged_manifest["background"]
    assert bg["service_worker"] == "background.js"
    assert bg["scripts"] == ["background.js"]
    assert bg["type"] == "module"

    after_bytes = disk_manifest_path.read_bytes()
    assert after_bytes == before_bytes
    assert b"browser_specific_settings" not in after_bytes


def test_chromium_default_zip_stays_unchanged(tmp_path: Path) -> None:
    """Default Chromium build preserves exact disk manifest.json bytes."""
    disk_manifest_bytes = (EXT_DIR / "manifest.json").read_bytes()

    zip_path, _, _ = build_zip(output_dir=tmp_path)

    assert zip_path.name == "maskdock-v1.1.1.zip"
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
    assert (tmp_path / "maskdock-firefox-v1.1.1.zip").exists()
