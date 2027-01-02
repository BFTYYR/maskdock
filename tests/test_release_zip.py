"""The GitHub Release packager: deterministic, clean MV3 zip with a matching SHA256SUMS.txt."""
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_release_zip as release


def test_release_zip_is_a_clean_mv3_package_with_matching_checksums(tmp_path):
    zip_path = release.package(tmp_path / "a")
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read("manifest.json"))
    assert manifest["manifest_version"] == 3 and zip_path.name == f"maskdock-v{manifest['version']}.zip"
    assert names == sorted(names)
    assert not [n for n in names if n.startswith(("tests/", ".git")) or "/.git" in n or n.endswith((".py", ".pyc"))]
    digest, name = (tmp_path / "a" / "SHA256SUMS.txt").read_text(encoding="utf-8").split()
    assert name == zip_path.name and digest == hashlib.sha256(zip_path.read_bytes()).hexdigest()


def test_release_zip_bytes_do_not_depend_on_line_endings_or_leftovers(tmp_path, monkeypatch):
    first = release.package(tmp_path / "a").read_bytes()
    crlf = tmp_path / "extension"
    shutil.copytree(release.store.EXT_DIR, crlf)
    for path in crlf.rglob("*.js"):
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (crlf / "tests").mkdir()
    (crlf / "tests" / "leftover.js").write_text("// not shipped\n", encoding="utf-8")
    monkeypatch.setattr(release.store, "EXT_DIR", crlf)
    assert release.package(tmp_path / "b").read_bytes() == first


def test_release_packager_refuses_an_unexpected_file(tmp_path, monkeypatch, capsys):
    bad = tmp_path / "extension"
    shutil.copytree(release.store.EXT_DIR, bad)
    (bad / "notes.txt").write_text("internal\n", encoding="utf-8")
    monkeypatch.setattr(release.store, "EXT_DIR", bad)
    assert release.main(["--out-dir", str(tmp_path / "out")]) == 1
    assert "notes.txt" in capsys.readouterr().err
