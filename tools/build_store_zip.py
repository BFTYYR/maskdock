"""Builds dist/maskdock-v<version>.zip for Chrome Web Store & Edge Add-ons.

Runs pre-package policy checks (manifest permissions, icons, zero unsafe DOM/eval)
and outputs archive size + SHA-256 digest.
"""
import hashlib
import json
import re
import sys
import zipfile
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

    raw = zip_path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    return zip_path, len(raw), sha256


if __name__ == "__main__":
    try:
        out_path, size_bytes, digest = build_zip()
        print(f"OK path={out_path} bytes={size_bytes} sha256={digest}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
