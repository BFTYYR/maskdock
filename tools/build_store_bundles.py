"""One command, three deterministic MV3 store bundles in dist/: Chrome, Edge and Firefox, plus SHA256SUMS.txt.

  python tools/build_store_bundles.py

Every bundle is rebuilt byte for byte from extension/ (fixed timestamps, sorted entries), so the checksums only change when the
extension changes. A bundle is refused when it is not clean (no .git, __pycache__, tests, key material), exceeds 250 KB, or its
manifest breaks the egress rules (strict extension-page CSP with the license check as the only connection, no remote script,
minimal permissions).
"""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_store_zip as store

MAX_BUNDLE_BYTES = 250 * 1024
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
BUNDLES = {"chrome": "chromium", "edge": "chromium", "firefox": "firefox"}
CLEAN_NAME = re.compile(r"(^|/)(\.git[^/]*|__pycache__|tests?|secrets)(/|$)|\.(pem|key|p8|py|pyc)$", re.IGNORECASE)
REQUIRED_CSP = ("script-src 'self'", "style-src 'self'", "object-src 'none'", "base-uri 'none'")
LICENSE_ORIGIN = "https://api.creem.io"  # the one origin the extension may contact, and only for the license check
FORBIDDEN_CSP = ("unsafe-eval", "unsafe-inline", "wasm-unsafe-eval", "http:", "https:", "*")


def bundle_name(browser: str) -> str:
    return f"maskdock_{browser}_mv3.zip"


def check_manifest(manifest: dict, browser: str) -> None:
    """Raise ValueError when a bundle manifest would not pass the store and zero-egress rules."""
    if manifest.get("manifest_version") != 3:
        raise ValueError(f"{browser}: manifest_version must be 3")
    csp = manifest.get("content_security_policy", {}).get("extension_pages", "")
    connect = [part.split()[1:] for part in csp.split(";") if part.split()[:1] == ["connect-src"]]
    if connect != [[LICENSE_ORIGIN]]:
        raise ValueError(f"{browser}: extension_pages CSP connect-src must be exactly {LICENSE_ORIGIN}, got {connect}")
    missing = [part for part in REQUIRED_CSP if part not in csp]
    bad = [part for part in FORBIDDEN_CSP if part in csp.replace("'self'", "").replace("'none'", "").replace(f"connect-src {LICENSE_ORIGIN}", "")]
    if missing or bad:
        raise ValueError(f"{browser}: extension_pages CSP missing {missing} or contains {bad}")
    if not set(manifest.get("permissions", [])) <= {"storage", "activeTab"}:
        raise ValueError(f"{browser}: permissions exceed storage + activeTab")
    background = manifest.get("background", {})
    if browser == "firefox":
        gecko = manifest.get("browser_specific_settings", {}).get("gecko", {})
        if not gecko.get("id") or not gecko.get("strict_min_version") or not background.get("scripts"):
            raise ValueError("firefox: gecko id, strict_min_version and background.scripts are required")
    elif not background.get("service_worker"):
        raise ValueError(f"{browser}: background.service_worker is required")


def _entries(browser: str, manifest: dict) -> list[tuple[str, bytes]]:
    target = store.transform_manifest_for_browser(manifest, BUNDLES[browser])
    check_manifest(target, browser)
    manifest_bytes = (json.dumps(target, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    entries = []
    for path in sorted(store.EXT_DIR.rglob("*")):
        if path.is_file():
            rel = path.relative_to(store.EXT_DIR).as_posix()
            entries.append((rel, manifest_bytes if rel == "manifest.json" else path.read_bytes()))
    return entries


def write_bundle(browser: str, manifest: dict, out_dir: Path) -> Path:
    zip_path = out_dir / bundle_name(browser)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for rel, data in _entries(browser, manifest):
            info = zipfile.ZipInfo(rel, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data, compresslevel=9)
    return zip_path


def assert_bundle_clean(zip_path: Path) -> int:
    """File count of a bundle with nothing forbidden in it and within the size ceiling; the bundle is deleted when it fails."""
    size = zip_path.stat().st_size
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
    dirty = [name for name in names if CLEAN_NAME.search(name)]
    if dirty or size > MAX_BUNDLE_BYTES:
        zip_path.unlink()
        raise ValueError(f"{zip_path.name}: dirty entries {dirty} or {size} bytes over the {MAX_BUNDLE_BYTES} byte ceiling")
    store.assert_clean_zip(zip_path)
    return len(names)


def release_zips(out_dir: Path, version: str) -> list[Path]:
    """Versioned store zips of the CURRENT extension version (``maskdock-edge-v1.2.1.zip``); older versions are not active releases."""
    if not re.fullmatch(r"\d+(\.\d+)*", version):
        return []
    return sorted(out_dir.glob(f"maskdock-*-v{version}.zip"))


def build_all(out_dir: Path | None = None) -> dict[str, dict]:
    """Build the three bundles and SHA256SUMS.txt; returns {browser: {path, bytes, sha256, files}}."""
    out_dir = out_dir or store.DIST_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = store.validate_extension()
    report, lines = {}, []
    for browser in BUNDLES:
        zip_path = write_bundle(browser, manifest, out_dir)
        files = assert_bundle_clean(zip_path)
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        report[browser] = {"path": zip_path, "bytes": zip_path.stat().st_size, "sha256": digest, "files": files}
        lines.append(f"{digest}  {zip_path.name}")
    for extra in release_zips(out_dir, str(manifest.get("version", ""))):  # the versioned store zip that build_store_zip.py wrote
        store.assert_clean_zip(extra)
        lines.append(f"{hashlib.sha256(extra.read_bytes()).hexdigest()}  {extra.name}")
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return report


def verify_checksums(out_dir: Path) -> bool:
    """True when every line of SHA256SUMS.txt matches the file next to it, all three bundles are listed, and the only other
    entries are the current-version store zips present in ``out_dir``."""
    listed = {}
    for line in (out_dir / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        listed[name] = digest
    names = {bundle_name(browser) for browser in BUNDLES}
    version = str(json.loads((store.EXT_DIR / "manifest.json").read_text(encoding="utf-8")).get("version", ""))
    active = names | {path.name for path in release_zips(out_dir, version)}
    return set(listed) == active and all(hashlib.sha256((out_dir / name).read_bytes()).hexdigest() == digest for name, digest in listed.items())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Chrome, Edge and Firefox MV3 store bundles.")
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        report = build_all(args.out_dir)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for browser, item in report.items():
        print(f"{browser}: {item['path'].name} bytes={item['bytes']} files={item['files']} sha256={item['sha256']} CLEAN=True")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
