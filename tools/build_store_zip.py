"""Builds dist/maskdock-v<version>.zip for Chrome Web Store & Edge Add-ons.

Runs pre-package policy checks (manifest permissions, icons, zero unsafe DOM/eval)
and outputs archive size + SHA-256 digest.
"""
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
DIST_DIR = REPO_ROOT / "dist"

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


FORBIDDEN_NAME = re.compile(r"(^|/)(\.env[^/]*|secrets|tests?)(/|$)|\.(pem|key|p8|py|pyc)$", re.IGNORECASE)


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


def build_zip() -> tuple[Path, int, str]:
    manifest = validate_extension()
    version = manifest.get("version", "0.1.0")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = DIST_DIR / f"maskdock-v{version}.zip"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(EXT_DIR.rglob("*")):
            if file_path.is_dir():
                continue
            rel = file_path.relative_to(EXT_DIR).as_posix()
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
        ).strip()
    except Exception:
        git_sha = "unknown"

    manifest_obj = {
        "name": "MaskDock",
        "version": version,
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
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


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        out_path, size_bytes, digest = build_zip()
        manifest = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))
        passed = int(argv[argv.index("--tests-passed") + 1]) if "--tests-passed" in argv else None
        rel_path = write_release_manifest(out_path, size_bytes, digest, manifest.get("version", "1.0.0"), passed)
        print(f"files={assert_clean_zip(out_path)}")
        # The private key is read only when a human asks for it; a normal build never touches secrets/.
        if "--verify-signing-key" in argv:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from license_issuer import status

            print(status())
        else:
            print("signing key check skipped (pass --verify-signing-key to read the private key)")
        print(f"OK path={out_path} bytes={size_bytes} sha256={digest} manifest={rel_path}")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
