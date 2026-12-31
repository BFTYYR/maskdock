"""Builds the standalone, zero-dependency static site (offline PWA) into dist/site/.

Sources live in site/; the detection engine and the shared UI modules are copied from extension/.
Ready for Cloudflare Pages: no broken relative paths, no CDNs, no unsafe DOM or eval.
"""
import argparse
import hashlib
import html
import json
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
SITE_SRC = REPO_ROOT / "site"
DIST_SITE = REPO_ROOT / "dist" / "site"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_store_zip  # noqa: E402

# Optional hosted checkout configuration; while empty, Pro opens the offline license request dialog.
CHECKOUT_URL = ""
CHECKOUT_URL_ENV = "MASKDOCK_CHECKOUT_URL"  # overrides the constant above
POLAR_URL_ENV = "MASKDOCK_POLAR_URL"  # legacy env fallback kept for backwards compatibility
SITE_BASE_URL_ENV = "SITE_BASE_URL"
CHROME_WEB_STORE_URL = ""
DEFAULT_TEAM_URL = ""
CONTACT_EMAIL_ENV = "MASKDOCK_CONTACT_EMAIL"
DEFAULT_CONTACT_EMAIL = "behlulfaruk0@gmail.com"
TEAM_CONTACT_EMAIL = os.environ.get(CONTACT_EMAIL_ENV, "").strip() or DEFAULT_CONTACT_EMAIL

PRO_LABEL = ("Get Pro Lifetime — $19", "Pro Ömür Boyu Al — $19")
TEAM_LABEL = ("Request Team Pilot", "Ekip Pilotu İste")


def _cta(element_id: str, classes: str, url: str, label: tuple) -> str:
    """A real link when a URL is configured, otherwise a button that opens a local dialog."""
    text, turkish = label
    common = f'id="{element_id}" class="{classes}"'
    if url:
        return f'<a {common} href="{html.escape(url)}" target="_blank" rel="noopener noreferrer" data-tr="{turkish}">{text}</a>'
    return f'<button type="button" {common} data-tr="{turkish}">{text}</button>'


def resolve_checkout_url(explicit: str | None = None) -> str:
    url = (
        explicit
        if explicit is not None
        else os.environ.get(CHECKOUT_URL_ENV, "").strip()
        or os.environ.get(POLAR_URL_ENV, "").strip()
        or CHECKOUT_URL
    )
    if url and not url.startswith("https://"):
        raise ValueError("the checkout URL must start with https://")
    return url


def extension_version() -> str:
    return json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))["version"]


def _resolve_base_url(base_url: str | None = None) -> str:
    raw = (base_url if base_url is not None else os.environ.get(SITE_BASE_URL_ENV, "")).strip().rstrip("/")
    if raw and not raw.startswith("https://"):
        raise ValueError("base url must start with https://")
    if raw and any(ch in raw for ch in " \"'<>\n\r"):
        raise ValueError("base url contains forbidden characters")
    return raw


def _canonical_meta(base_url: str, filename: str, title: str, description: str) -> str:
    if not base_url:
        return ""
    canonical = html.escape(f"{base_url}/{filename}", quote=True)
    return (
        f'<link rel="canonical" href="{canonical}">\n'
        f'  <meta property="og:type" content="website">\n'
        f'  <meta property="og:url" content="{canonical}">\n'
        f'  <meta property="og:title" content="{html.escape(title, quote=True)}">\n'
        f'  <meta property="og:description" content="{html.escape(description, quote=True)}">'
    )


def build_index_html(
    checkout_url: str | None = None,
    site_url: str | None = None,
    store_url: str = CHROME_WEB_STORE_URL,
    team_url: str = DEFAULT_TEAM_URL,
    precache: int = 0,
) -> str:
    checkout_url = resolve_checkout_url(checkout_url)
    base_url = _resolve_base_url(site_url)
    contact_email = os.environ.get(CONTACT_EMAIL_ENV, "").strip() or TEAM_CONTACT_EMAIL
    if store_url:
        store = f'<a id="cta-store" class="site-link" href="{html.escape(store_url)}" target="_blank" rel="noopener noreferrer">Chrome Web Store</a>'
    else:
        store = '<span id="store-note" data-tr="Chrome Web Store: inceleme bekliyor.">Chrome Web Store: CWS Review Pending.</span>'
    canonical_meta = _canonical_meta(
        base_url,
        "",
        "MaskDock — Local AI Privacy Studio",
        "Mask secrets before they reach an AI chat, re-hydrate the reply, and black out screenshots. Runs in your browser, works offline.",
    )
    values = {
        "SITE_URL": html.escape(base_url),
        "CANONICAL_META": canonical_meta,
        "ZIP_NAME": build_store_zip.package_name("chromium", extension_version()),
        "STORE_NOTE": store,
        "PRO_CTA": _cta("cta-pro", "md-btn md-btn-safe", checkout_url, PRO_LABEL),
        "TEAM_CTA": _cta("cta-team", "md-btn md-btn-ghost", team_url, TEAM_LABEL),
        "TEAM_EMAIL": html.escape(contact_email),
    }
    page = (SITE_SRC / "index.html").read_text(encoding="utf-8")
    for key, value in values.items():
        page = page.replace("{{" + key + "}}", value)
    return page.replace('<html lang="en">', f'<html lang="en" data-precache="{precache}">', 1)


def _render_legal_page(name: str, base_url: str, contact_email: str) -> str:
    meta_map = {
        "privacy.html": (
            "MaskDock — Privacy Policy & Permissions Disclosure",
            "Zero data collection, Chrome Web Store Limited Use compliance, and exact MV3 permission justifications for MaskDock.",
        ),
        "terms.html": (
            "MaskDock — Terms of Service",
            "MIT open-source terms, commercial offline license tiers, and engineering-tooling notice for MaskDock by BFTYYR.",
        ),
        "refund.html": (
            "MaskDock — Refund & Cancellation Policy",
            "14-day full refund guarantee for Pro Lifetime and Team plans, plus instant subscription cancellation.",
        ),
    }
    title, desc = meta_map[name]
    doc = (SITE_SRC / name).read_text(encoding="utf-8")
    return (
        doc.replace("{{CANONICAL_META}}", _canonical_meta(base_url, name, title, desc))
        .replace("{{TEAM_EMAIL}}", html.escape(contact_email))
    )


def build_site(
    site_url: str | None = None,
    checkout_url: str | None = None,
    store_url: str = CHROME_WEB_STORE_URL,
    team_url: str = DEFAULT_TEAM_URL,
) -> Path:
    base_url = _resolve_base_url(site_url)
    contact_email = os.environ.get(CONTACT_EMAIL_ENV, "").strip() or TEAM_CONTACT_EMAIL
    if DIST_SITE.exists():
        shutil.rmtree(DIST_SITE)
    for folder in ("engine", "ui", "downloads"):
        (DIST_SITE / folder).mkdir(parents=True, exist_ok=True)

    for js_file in sorted((EXT_DIR / "engine").glob("*.js")):
        shutil.copy2(js_file, DIST_SITE / "engine" / js_file.name)
    for name in ("canvas_redactor.js", "theme_icon.js"):
        shutil.copy2(EXT_DIR / "ui" / name, DIST_SITE / "ui" / name)
    shutil.copy2(EXT_DIR / "icons" / "logo.svg", DIST_SITE / "logo.svg")
    shutil.copy2(EXT_DIR / "icons" / "icon32.png", DIST_SITE / "favicon.png")
    for name in ("studio_core.js", "theme_boot.js", "manifest.webmanifest", "_headers", "icon-192.png", "icon-512.png"):
        shutil.copy2(SITE_SRC / name, DIST_SITE / name)
    for legal_name in ("privacy.html", "terms.html", "refund.html"):
        (DIST_SITE / legal_name).write_text(_render_legal_page(legal_name, base_url, contact_email), encoding="utf-8")
    shutil.copy2(SITE_SRC / "app.js", DIST_SITE / "playground.js")

    ext_css = (EXT_DIR / "ui" / "styles.css").read_text(encoding="utf-8")
    # The extension keeps compact 12.5px fields; the public site needs >=16px so iOS Safari does not auto-zoom.
    compact = "  font-family: inherit;\n  font-size: 12.5px;\n}\n\n.md-textarea {"
    if ext_css.count(compact) != 1:
        raise SystemExit("build_site: shared .md-input rule changed; update the 16px site override")
    ext_css = ext_css.replace(compact, compact.replace("12.5px", "16px"))
    css = ext_css + "\n" + (SITE_SRC / "studio.css").read_text(encoding="utf-8")
    (DIST_SITE / "styles.css").write_text(css, encoding="utf-8")
    zip_path, _, _ = build_store_zip.build_zip()
    shutil.copy2(zip_path, DIST_SITE / "downloads" / zip_path.name)

    files = sorted("./" + p.relative_to(DIST_SITE).as_posix() for p in DIST_SITE.rglob("*") if p.is_file() and p.name != "_headers")
    files = ["./", *files]
    page = build_index_html(checkout_url, base_url, store_url, team_url, precache=len(files))
    (DIST_SITE / "index.html").write_text(page, encoding="utf-8")

    digest = hashlib.sha256(page.encode("utf-8"))
    for rel in files[1:]:
        path = DIST_SITE / rel
        if path.suffix != ".zip":  # zip timestamps change on every build; its sources are what matter
            digest.update(path.read_bytes())
    for path in sorted(EXT_DIR.rglob("*")):
        if path.is_file():
            digest.update(path.read_bytes())
    worker = (SITE_SRC / "sw.js").read_text(encoding="utf-8")
    worker = worker.replace("__BUILD__", digest.hexdigest()[:12]).replace("__FILES__", json.dumps(files, indent=2))
    (DIST_SITE / "sw.js").write_text(worker, encoding="utf-8")
    return DIST_SITE


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build MaskDock static site into dist/site/.")
    parser.add_argument("--base-url", "--site-url", dest="site_url", default=None, help="Optional https:// custom domain for canonical/OG metadata")
    parser.add_argument("--checkout-url", default=None, help="Pro checkout URL")
    parser.add_argument("--store-url", default=CHROME_WEB_STORE_URL, help="Chrome Web Store listing URL")
    parser.add_argument("--team-url", default=DEFAULT_TEAM_URL, help="Team checkout URL")
    args = parser.parse_args()
    try:
        out = build_site(site_url=args.site_url, checkout_url=args.checkout_url,
                         store_url=args.store_url, team_url=args.team_url)
        files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
        print(f"OK site={out} files={len(files)}")
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
