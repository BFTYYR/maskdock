"""The store pre-flight audit passes on the real package and fails on each defect it exists to catch."""
import json
import shutil
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build_store_zip  # noqa: E402
import store_preflight_audit as audit_tool  # noqa: E402


def _copy_extension(tmp_path):
    target = tmp_path / "extension"
    shutil.copytree(audit_tool.EXT_DIR, target)
    return target


def _manifest(ext_dir):
    return json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))


def _write_manifest(ext_dir, manifest):
    (ext_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_real_edge_package_passes_every_check(tmp_path):
    zip_path, _, _ = build_store_zip.build_zip("chromium", tmp_path)
    report = audit_tool.audit(audit_tool.EXT_DIR, zip_path)
    assert report["pass"] is True, report["checks"]
    assert report["clean"] is True
    assert zip_path.name == f"maskdock-edge-v{report['version']}.zip"
    assert audit_tool.main(["--zip", str(zip_path)]) == 0


def test_manifest_v2_is_rejected(tmp_path):
    ext = _copy_extension(tmp_path)
    manifest = _manifest(ext)
    manifest["manifest_version"] = 2
    _write_manifest(ext, manifest)
    assert audit_tool.audit(ext)["checks"]["mv3"]


def test_remote_code_is_rejected(tmp_path):
    ext = _copy_extension(tmp_path)
    (ext / "ui" / "evil.js").write_text("const r = await import('https://cdn.example.com/x.js');\nnew Function('return 1')();\n", encoding="utf-8")
    problems = audit_tool.audit(ext)["checks"]["remote_code"]
    assert any("remote import()" in p for p in problems) and any("new Function" in p for p in problems)


def test_unsafe_csp_is_rejected(tmp_path):
    ext = _copy_extension(tmp_path)
    manifest = _manifest(ext)
    manifest["content_security_policy"] = {"extension_pages": "script-src 'self' https://cdn.example.com; object-src 'self'"}
    _write_manifest(ext, manifest)
    assert audit_tool.audit(ext)["checks"]["remote_code"]


def test_unused_permission_is_rejected(tmp_path):
    ext = _copy_extension(tmp_path)
    manifest = _manifest(ext)
    manifest["permissions"] = [*manifest["permissions"], "alarms"]
    _write_manifest(ext, manifest)
    assert any("alarms" in p for p in audit_tool.audit(ext)["checks"]["permissions"])


def test_unknown_permission_is_not_waved_through(tmp_path):
    ext = _copy_extension(tmp_path)
    manifest = _manifest(ext)
    manifest["permissions"] = [*manifest["permissions"], "history"]
    _write_manifest(ext, manifest)
    assert any("history" in p for p in audit_tool.audit(ext)["checks"]["permissions"])


def test_zip_with_nested_manifest_and_dirty_files_is_rejected(tmp_path):
    bad = tmp_path / "maskdock-edge-v9.9.9.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("extension/manifest.json", "{}")
        archive.writestr("secrets/license-private.pem", "x")
        archive.writestr("tools/helper.py", "x")
        archive.writestr(".env", "x")
    report = audit_tool.audit(audit_tool.EXT_DIR, bad)
    assert report["pass"] is False and report["clean"] is False
    assert report["checks"]["root_manifest"] and report["checks"]["version"]
    assert len(report["checks"]["clean"]) >= 3
    assert audit_tool.main(["--zip", str(bad)]) == 1


def test_store_name_and_description_limits(tmp_path):
    ext = _copy_extension(tmp_path)
    manifest = _manifest(ext)
    manifest["name"] = "N" * 60
    manifest["description"] = "D" * 200
    _write_manifest(ext, manifest)
    assert len(audit_tool.audit(ext)["checks"]["listing"]) == 2
