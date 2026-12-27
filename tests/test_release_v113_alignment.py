"""v1.1.3: one version everywhere, SHA256SUMS covers every active release zip, privacy link is a 44px target, Pages docs name dist/site."""
import hashlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
import build_store_bundles as bundles  # noqa: E402
import build_store_zip as store  # noqa: E402

VERSION = "1.1.6"


def read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def test_one_version_across_manifest_receipts_readme_changelog_and_docs():
    assert json.loads(read("extension/manifest.json"))["version"] == VERSION
    assert f'|| "{VERSION}"' in read("extension/engine/receipt.js")
    assert read("README.md").splitlines()[0].endswith(f"(`v{VERSION}`)")
    assert read("CHANGELOG.md").split("## [", 2)[1].startswith(VERSION)
    assert read("docs/STORE_SUBMISSION_KIT.md").startswith(f"# MaskDock {VERSION}")
    stale = re.compile(r"v?1\.1\.[12345]\b")
    for rel in ("README.md", "docs/STORE_LISTING.md", "docs/STORE_SUBMISSION_KIT.md", "docs/FIREFOX_AMO_COPYPASTE.md",
                "docs/FIREFOX_MV3_COMPAT_AUDIT.md", "extension/manifest.json", "extension/engine/receipt.js"):
        assert not stale.search(read(rel)), rel


def test_checksums_cover_bundles_and_the_current_versioned_zip_only(tmp_path):
    out = tmp_path / "dist"
    out.mkdir()
    zip_path, _, _ = store.build_zip("chromium", out)
    assert zip_path.name == f"maskdock-edge-v{VERSION}.zip"
    shutil.copy2(zip_path, out / "maskdock-edge-v0.0.1.zip")  # an old release must not become an active one
    report = bundles.build_all(out)
    listed = dict(line.split("  ", 1)[::-1] for line in (out / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines())
    assert set(listed) == {"maskdock_chrome_mv3.zip", "maskdock_edge_mv3.zip", "maskdock_firefox_mv3.zip", zip_path.name}
    assert listed["maskdock_firefox_mv3.zip"] == report["firefox"]["sha256"]
    for name, digest in listed.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
        with zipfile.ZipFile(out / name) as archive:
            assert archive.testzip() is None
            assert not [n for n in archive.namelist() if bundles.CLEAN_NAME.search(n)]
    assert bundles.verify_checksums(out)


def test_verify_checksums_rejects_an_unlisted_current_zip_and_a_bogus_entry(tmp_path):
    out = tmp_path / "dist"
    out.mkdir()
    store.build_zip("chromium", out)
    bundles.build_all(out)
    sums = (out / "SHA256SUMS.txt").read_text(encoding="utf-8")
    (out / "SHA256SUMS.txt").write_text("\n".join(line for line in sums.splitlines() if f"v{VERSION}" not in line) + "\n", encoding="utf-8")
    assert not bundles.verify_checksums(out)
    (out / "SHA256SUMS.txt").write_text(sums + f"{'0' * 64}  maskdock-v0.1.0.zip\n", encoding="utf-8")
    assert not bundles.verify_checksums(out)


def test_privacy_back_link_is_a_44px_target_in_the_shared_site_css():
    css = read("site/studio.css")
    assert re.search(r"body\.md-page a\.md-btn\s*\{[^}]*min-height:\s*44px", css)
    assert 'class="md-btn md-btn-ghost" href="./index.html"' in read("site/privacy.html")


def test_cloudflare_pages_docs_name_dist_site_as_the_publish_directory():
    for rel in ("README.md", "site/README.md"):
        text = read(rel)
        assert "Cloudflare Pages" in text and "`dist/site`" in text, rel
    assert "Build output directory** `dist/site`" in read("README.md")
