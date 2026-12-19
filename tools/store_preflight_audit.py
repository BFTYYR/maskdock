"""Store pre-flight audit for the Edge / Chromium MV3 package (zero network, standard library only).

Checks, on the extension folder and (optionally) the built zip:
  mv3            manifest_version is 3
  root_manifest  manifest.json sits at the zip root, not in a sub-folder
  remote_code    no remote script/import, no eval / new Function, CSP allows no remote or unsafe-eval script sources
  permissions    every declared permission is actually used by the code (no unused permission)
  clean          the zip holds no secrets, tests, .py, .git, key/cert/env or cache files (CLEAN=True)
  version        the zip file name carries the manifest version
  listing        icons exist, store name and description stay within store limits

Usage: python tools/store_preflight_audit.py [--zip dist/maskdock-edge-v1.1.4.zip]   (exit 0 = PASS, 1 = FAIL)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
DIST_DIR = REPO_ROOT / "dist"

# permission -> code patterns proving the extension really calls the API it asks for
PERMISSION_USAGE = {
    "storage": re.compile(r"\b(?:chrome|browser)\.storage\b"),
    "activeTab": re.compile(r"\b(?:chrome|browser)\.(?:tabs|scripting)\b"),
    "scripting": re.compile(r"\b(?:chrome|browser)\.scripting\b"),
    "tabs": re.compile(r"\b(?:chrome|browser)\.tabs\b"),
    "clipboardWrite": re.compile(r"clipboard\.writeText|execCommand\(\s*['\"]copy"),
    "downloads": re.compile(r"\b(?:chrome|browser)\.downloads\b"),
    "alarms": re.compile(r"\b(?:chrome|browser)\.alarms\b"),
}
OPTIONAL_HOST_USAGE = re.compile(r"\b(?:chrome|browser)\.permissions\.(?:request|contains|remove)\b")
REMOTE_PATTERNS = (
    ("remote <script src>", re.compile(r"<script[^>]+\bsrc\s*=\s*[\"']?(?:https?:)?//", re.IGNORECASE)),
    ("remote import()", re.compile(r"\bimport\s*\(\s*[\"'`]https?://")),
    ("remote import from", re.compile(r"\bfrom\s+[\"']https?://")),
    ("importScripts(remote)", re.compile(r"\bimportScripts\s*\(\s*[\"'`]https?://")),
    ("eval(", re.compile(r"\beval\s*\(")),
    ("new Function", re.compile(r"\bnew\s+Function\s*\(")),
)
FORBIDDEN_IN_ZIP = re.compile(
    r"(^|/)(secrets|tests|\.git|\.github|__pycache__|node_modules|\.wrangler)(/|$)"
    r"|\.(py|pyc|pem|key|keystore|p12|env|map)$|(^|/)\.env",
    re.IGNORECASE,
)
NAME_LIMIT, DESCRIPTION_LIMIT = 45, 132


def _read_messages(ext_dir: Path, locale: str) -> dict:
    path = ext_dir / "_locales" / locale / "messages.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _localized(value: str, ext_dir: Path, default_locale: str) -> str:
    match = re.fullmatch(r"__MSG_(\w+)__", value or "")
    if not match:
        return value or ""
    return _read_messages(ext_dir, default_locale).get(match.group(1), {}).get("message", "")


def _code_files(ext_dir: Path):
    return [p for p in sorted(ext_dir.rglob("*")) if p.is_file() and p.suffix.lower() in {".js", ".mjs", ".html"}]


def audit(ext_dir: Path = EXT_DIR, zip_path: Path | None = None) -> dict:
    """Return {"checks": {name: [problems]}, "pass": bool}. An empty problem list means that check passed."""
    checks: dict[str, list[str]] = {name: [] for name in ("mv3", "root_manifest", "remote_code", "permissions", "clean", "version", "listing")}
    manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))

    if manifest.get("manifest_version") != 3:
        checks["mv3"].append(f"manifest_version is {manifest.get('manifest_version')}, expected 3")

    sources = {p: p.read_text(encoding="utf-8", errors="replace") for p in _code_files(ext_dir)}
    for path, text in sources.items():
        for label, pattern in REMOTE_PATTERNS:
            if pattern.search(text):
                checks["remote_code"].append(f"{label} in {path.relative_to(ext_dir).as_posix()}")
    csp = manifest.get("content_security_policy", {})
    for key, policy in (csp.items() if isinstance(csp, dict) else [("extension_pages", csp)]):
        script_src = " ".join(re.findall(r"script-src([^;]*)", str(policy)))
        if "unsafe-eval" in script_src or re.search(r"https?:|\*", script_src):
            checks["remote_code"].append(f"CSP {key} allows remote or unsafe-eval scripts")

    corpus = "\n".join(text for path, text in sources.items() if path.suffix != ".html" or "<script" in text)
    for permission in manifest.get("permissions", []):
        usage = PERMISSION_USAGE.get(permission)
        if usage is None:
            checks["permissions"].append(f"permission '{permission}' has no known usage rule; remove it or teach the audit")
        elif not usage.search(corpus):
            checks["permissions"].append(f"permission '{permission}' is declared but never used")
    if manifest.get("optional_host_permissions") and not OPTIONAL_HOST_USAGE.search(corpus):
        checks["permissions"].append("optional_host_permissions declared but chrome.permissions is never called")

    default_locale = manifest.get("default_locale", "en")
    name = _localized(manifest.get("name", ""), ext_dir, default_locale)
    description = _localized(manifest.get("description", ""), ext_dir, default_locale)
    if not name or len(name) > NAME_LIMIT:
        checks["listing"].append(f"store name must be 1-{NAME_LIMIT} characters (got {len(name)})")
    if not description or len(description) > DESCRIPTION_LIMIT:
        checks["listing"].append(f"store description must be 1-{DESCRIPTION_LIMIT} characters (got {len(description)})")
    for size, rel in manifest.get("icons", {}).items():
        if not (ext_dir / rel).is_file():
            checks["listing"].append(f"icon {size} missing: {rel}")

    if zip_path is not None:
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
            if "manifest.json" not in names:
                checks["root_manifest"].append("manifest.json is not at the zip root")
            else:
                packed = json.loads(archive.read("manifest.json").decode("utf-8"))
                if packed.get("version") != manifest.get("version"):
                    checks["version"].append(f"zip manifest {packed.get('version')} != extension manifest {manifest.get('version')}")
            checks["clean"].extend(f"forbidden file in zip: {n}" for n in names if FORBIDDEN_IN_ZIP.search(n))
            for n in names:
                if n.endswith((".js", ".html")) and n != "manifest.json":
                    text = archive.read(n).decode("utf-8", errors="replace")
                    checks["remote_code"].extend(f"{label} in zip:{n}" for label, pattern in REMOTE_PATTERNS if pattern.search(text))
        if f"v{manifest.get('version')}" not in Path(zip_path).name:
            checks["version"].append(f"zip name {Path(zip_path).name} does not carry version {manifest.get('version')}")

    checks["remote_code"] = sorted(set(checks["remote_code"]))
    return {"checks": checks, "clean": not checks["clean"], "version": manifest.get("version"), "pass": not any(checks.values())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MaskDock Edge/Chromium store pre-flight audit")
    parser.add_argument("--zip", type=Path, default=None, help="built package to audit as well")
    parser.add_argument("--ext-dir", type=Path, default=EXT_DIR)
    args = parser.parse_args(argv)
    try:
        report = audit(args.ext_dir, args.zip)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for name, problems in report["checks"].items():
        print(f"{'OK  ' if not problems else 'FAIL'} {name}" + "".join(f"\n       - {p}" for p in problems))
    print(f"CLEAN={report['clean']} version={report['version']} {'PASS' if report['pass'] else 'FAIL'}")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
