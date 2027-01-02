"""Builds store zip packages for Chrome Web Store, Edge Add-ons, and Firefox AMO.

Runs pre-package policy checks (manifest permissions, icons, zero unsafe DOM/eval)
and outputs archive size + SHA-256 digest.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
DIST_DIR = REPO_ROOT / "dist"
ARTIFACTS_DIR = REPO_ROOT / "artifacts"
SUPPORTED_BROWSERS = ("chromium", "firefox")
FIREFOX_GECKO_SETTINGS = {
    "id": "maskdock@maskdock.dev",
    "strict_min_version": "140.0",
    # A Creem license key the user types in is sent to Creem to be checked; Mozilla files that under authenticationInfo.
    "data_collection_permissions": {"required": ["authenticationInfo"]},
}

FORBIDDEN_PERMS = {"<all_urls>", "tabs", "cookies", "history", "webRequest", "declarativeNetRequest"}
FORBIDDEN_JS = [
    ("innerHTML", re.compile(r"\binnerHTML\b")),
    ("outerHTML", re.compile(r"\bouterHTML\b")),
    ("eval(", re.compile(r"\beval\s*\(")),
    ("new Function", re.compile(r"\bnew\s+Function\s*\(")),
    ("inline onclick", re.compile(r"""\bonclick\s*=""", re.IGNORECASE)),
]


def validate_extension() -> dict:
    manifest_path = EXT_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if manifest.get("manifest_version") != 3:
        raise ValueError("manifest_version must be 3")

    perms = set(manifest.get("permissions", []))
    if not perms.issubset({"storage", "activeTab"}):
        raise ValueError(f"Unexpected permissions: {perms}")
    if not FORBIDDEN_PERMS.isdisjoint(perms):
        raise ValueError(f"Forbidden permissions present: {perms & FORBIDDEN_PERMS}")

    hosts = manifest.get("host_permissions", [])
    for h in hosts:
        if "localhost" in h or "127.0.0.1" in h or h == "<all_urls>":
            raise ValueError(f"Forbidden host_permission: {h}")

    for size, rel in manifest.get("icons", {}).items():
        icon_path = EXT_DIR / rel
        if not icon_path.exists():
            raise ValueError(f"Missing icon {size}: {rel}")

    for js_file in sorted(EXT_DIR.rglob("*.js")):
        text = js_file.read_text(encoding="utf-8")
        for label, pat in FORBIDDEN_JS:
            if pat.search(text):
                raise ValueError(f"Forbidden '{label}' in {js_file}")

    return manifest


FORBIDDEN_NAME = re.compile(r"(^|/)(\.env[^/]*|secrets|tests?|\.git)(/|$)|\.(pem|key|p8|py|pyc)$", re.IGNORECASE)


# A real key block, not the detector patterns that merely name the header.
PEM_PRIVATE_KEY = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40,}")


def assert_clean_zip(zip_path: Path) -> int:
    """Refuse a package holding tests, env files or private key material; returns the file count."""
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        bad = [n for n in names if FORBIDDEN_NAME.search(n) or PEM_PRIVATE_KEY.search(zf.read(n))]
    if bad:
        zip_path.unlink()
        raise ValueError(f"Forbidden content in package: {bad}")
    return len(names)


def transform_manifest_for_browser(manifest: dict, browser: str) -> dict:
    """Return browser-specific manifest dictionary without mutating disk files."""
    if browser not in SUPPORTED_BROWSERS:
        raise ValueError(f"Unsupported browser: {browser}")
    if browser == "chromium":
        return manifest

    patched = json.loads(json.dumps(manifest))
    bss = patched.setdefault("browser_specific_settings", {})
    gecko = bss.setdefault("gecko", {})
    gecko["id"] = FIREFOX_GECKO_SETTINGS["id"]
    gecko["strict_min_version"] = FIREFOX_GECKO_SETTINGS["strict_min_version"]
    gecko["data_collection_permissions"] = {
        "required": list(FIREFOX_GECKO_SETTINGS["data_collection_permissions"]["required"])
    }

    bg = patched.get("background")
    if isinstance(bg, dict) and bg.get("service_worker"):
        bg["scripts"] = [bg["service_worker"]]

    options_page = patched.pop("options_page", None)
    if options_page:
        patched["options_ui"] = {"page": options_page, "open_in_tab": True}

    return patched


def package_name(browser: str, version: str) -> str:
    """Single source for store package file names; the version always comes from extension/manifest.json."""
    if browser not in SUPPORTED_BROWSERS:
        raise ValueError(f"Unsupported browser: {browser}")
    return f"maskdock-{'firefox' if browser == 'firefox' else 'edge'}-v{version}.zip"


def build_zip(browser: str = "chromium", output_dir: Path | None = None) -> tuple[Path, int, str]:
    """Package the extension into a validated Chromium or Firefox archive."""
    if browser not in SUPPORTED_BROWSERS:
        raise ValueError(f"Unsupported browser: {browser}")

    manifest = validate_extension()
    version = manifest.get("version", "0.1.0")
    if browser == "firefox":
        target_dir = output_dir if output_dir is not None else (ARTIFACTS_DIR / "firefox_submission")
        zip_path = target_dir / package_name(browser, version)
        patched_manifest = transform_manifest_for_browser(manifest, "firefox")
        manifest_bytes = (json.dumps(patched_manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    else:
        target_dir = output_dir if output_dir is not None else DIST_DIR
        zip_path = target_dir / package_name(browser, version)
        manifest_bytes = None

    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(EXT_DIR.rglob("*")):
            if file_path.is_dir():
                continue
            rel = file_path.relative_to(EXT_DIR).as_posix()
            if rel == "manifest.json" and manifest_bytes is not None:
                zf.writestr(rel, manifest_bytes)
            else:
                zf.write(file_path, rel)

    assert_clean_zip(zip_path)
    raw = zip_path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    return zip_path, len(raw), sha256


def write_release_manifest(zip_path: Path, size_bytes: int, sha256: str, version: str, tests_passed: int | None = None) -> Path:
    site_dir = DIST_DIR / "site"
    site_files = []
    if site_dir.exists():
        for p in sorted(site_dir.rglob("*")):
            if p.is_file():
                site_files.append({
                    "path": p.relative_to(site_dir).as_posix(),
                    "bytes": p.stat().st_size,
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                })
    try:
        git_sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(REPO_ROOT),
            text=True,
            timeout=10,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        git_sha = "unknown"

    manifest_obj = {
        "name": "MaskDock",
        "version": version,
        "generatedAtUtc": datetime.now(UTC).isoformat(),
        "gitCommit": git_sha,
        "testsPassed": tests_passed,
        "package": {
            "path": zip_path.relative_to(REPO_ROOT).as_posix(),
            "bytes": size_bytes,
            "sha256": sha256,
        },
        "siteFilesCount": len(site_files),
        "siteFiles": site_files,
    }
    out = DIST_DIR / "release_manifest.json"
    out.write_text(json.dumps(manifest_obj, indent=2), encoding="utf-8")
    return out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags for store package generation."""
    parser = argparse.ArgumentParser(description="Build clean browser store extension packages.")
    parser.add_argument("--browser", choices=SUPPORTED_BROWSERS, default="chromium")
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--tests-passed", type=int, default=None)
    parser.add_argument("--verify-signing-key", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Build requested store zip and print verification summary."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = parse_args(argv)
        out_dir = Path(args.out_dir) if args.out_dir else None
        out_path, size_bytes, digest = build_zip(browser=args.browser, output_dir=out_dir)
        manifest = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))
        rel_path = None
        if args.browser == "chromium" and out_dir is None:
            rel_path = write_release_manifest(
                out_path, size_bytes, digest, manifest.get("version", "1.0.0"), args.tests_passed
            )
        print(f"files={assert_clean_zip(out_path)}")
        # The private key is read only when a human asks for it; a normal build never touches secrets/.
        if args.verify_signing_key:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from license_issuer import status

            print(status())
        else:
            print("signing key check skipped (pass --verify-signing-key to read the private key)")
        msg = f"OK browser={args.browser} path={out_path} bytes={size_bytes} sha256={digest}"
        if rel_path is not None:
            msg += f" manifest={rel_path}"
        print(msg)
        return 0
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
