import sys
import time
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

from build_store_zip import build_zip  # noqa: E402
from sign_license_dev import generate_ephemeral_keypair, sign_license_payload  # noqa: E402


def test_ecdsa_p256_valid_license_accepted(engine_page):
    priv, pub_jwk = generate_ephemeral_keypair()
    token = sign_license_payload(priv, {
        "tier": "pro",
        "exp": int(time.time()) + 86400,
        "seats": 3,
        "sub": "acme@example.com",
    })
    res = engine_page.evaluate(
        """async ({ token, pub_jwk }) => {
            const mod = await import('/extension/engine/license_verifier.js');
            return await mod.verifyLicenseToken(token, { publicKeyJwk: pub_jwk });
        }""",
        {"token": token, "pub_jwk": pub_jwk},
    )
    assert res["valid"] is True
    assert res["payload"]["tier"] == "pro"
    assert res["payload"]["seats"] == 3


def test_ecdsa_p256_tampered_payload_rejected(engine_page):
    priv, pub_jwk = generate_ephemeral_keypair()
    token = sign_license_payload(priv, {
        "tier": "pro",
        "exp": int(time.time()) + 86400,
        "seats": 1,
    })
    _, sig = token.split(".")
    import base64
    import json
    tampered_payload = base64.urlsafe_b64encode(
        json.dumps({"tier": "enterprise", "exp": int(time.time()) + 999999, "seats": 999}).encode()
    ).rstrip(b"=").decode()
    tampered_token = f"{tampered_payload}.{sig}"

    res = engine_page.evaluate(
        """async ({ token, pub_jwk }) => {
            const mod = await import('/extension/engine/license_verifier.js');
            return await mod.verifyLicenseToken(token, { publicKeyJwk: pub_jwk });
        }""",
        {"token": tampered_token, "pub_jwk": pub_jwk},
    )
    assert res["valid"] is False


def test_ecdsa_p256_expired_license_rejected(engine_page):
    priv, pub_jwk = generate_ephemeral_keypair()
    token = sign_license_payload(priv, {
        "tier": "pro",
        "exp": int(time.time()) - 60,
        "seats": 1,
    })
    res = engine_page.evaluate(
        """async ({ token, pub_jwk }) => {
            const mod = await import('/extension/engine/license_verifier.js');
            return await mod.verifyLicenseToken(token, { publicKeyJwk: pub_jwk });
        }""",
        {"token": token, "pub_jwk": pub_jwk},
    )
    assert res["valid"] is False
    assert "dolmuş" in res["reason"]


def _audit_ui_page(playwright_browser, url: str, width: int, height: int, theme: str, screenshot_path: Path | None = None):
    context = playwright_browser.new_context(
        viewport={"width": width, "height": height},
        color_scheme=theme,
    )
    page = context.new_page()
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: errors.append(str(err)))

    page.goto(url, wait_until="networkidle")
    overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
    if screenshot_path is not None:
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=True)
    context.close()
    assert errors == [], f"Console/Page errors on {url} ({theme} {width}x{height}): {errors}"
    assert overflow is False, f"Horizontal overflow on {url} ({theme} {width}x{height})"
    return {"errors": errors, "overflow": overflow}


def test_popup_light_and_dark_360px_zero_errors_no_overflow(playwright_browser, static_server_url):
    artifacts_dir = REPO_ROOT / "artifacts"
    _audit_ui_page(
        playwright_browser,
        f"{static_server_url}/extension/ui/popup.html",
        360,
        620,
        "light",
        artifacts_dir / "popup_light_360.png",
    )
    _audit_ui_page(
        playwright_browser,
        f"{static_server_url}/extension/ui/popup.html",
        360,
        620,
        "dark",
        artifacts_dir / "popup_dark_360.png",
    )
    assert (artifacts_dir / "popup_light_360.png").stat().st_size > 1000
    assert (artifacts_dir / "popup_dark_360.png").stat().st_size > 1000


def test_options_desktop_and_mobile_light_dark_zero_errors(playwright_browser, static_server_url):
    url = f"{static_server_url}/extension/ui/options.html"
    desktop_light = _audit_ui_page(playwright_browser, url, 1440, 900, "light")
    mobile_dark = _audit_ui_page(playwright_browser, url, 390, 844, "dark")
    assert desktop_light["errors"] == [] and mobile_dark["errors"] == []


def test_playground_desktop_and_mobile_light_dark_zero_errors(playwright_browser, static_server_url):
    artifacts_dir = REPO_ROOT / "artifacts"
    url = f"{static_server_url}/playground/index.html"
    _audit_ui_page(
        playwright_browser,
        url,
        1440,
        900,
        "light",
        artifacts_dir / "playground_desktop_light.png",
    )
    _audit_ui_page(
        playwright_browser,
        url,
        390,
        844,
        "dark",
        artifacts_dir / "playground_mobile_dark.png",
    )
    assert (artifacts_dir / "playground_desktop_light.png").stat().st_size > 1000
    assert (artifacts_dir / "playground_mobile_dark.png").stat().st_size > 1000


def test_playground_interactive_sample_mask_and_rehydrate(playwright_browser, static_server_url):
    context = playwright_browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    page.goto(f"{static_server_url}/playground/index.html", wait_until="networkidle")
    page.click("#btn-sample")
    masked = page.locator("#out-masked").text_content()
    assert "AKIA" "9X7K2M4P8Q1R5T3V" not in masked
    assert "[[MD_AWS_KEY_01]]" in masked

    page.click("#btn-rehydrate")
    restored = page.locator("#out-rehydrated").text_content()
    assert "AKIA" "9X7K2M4P8Q1R5T3V" in restored
    assert "TR330006100519786457841326" in restored
    context.close()


def test_build_store_zip_contains_all_extension_files_no_tests():
    zip_path, size_bytes, sha256 = build_zip()
    assert zip_path.exists()
    assert size_bytes > 5000
    assert len(sha256) == 64

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
    assert "manifest.json" in names
    assert "background.js" in names
    assert "engine/license_verifier.js" in names
    assert "ui/popup.html" in names
    assert "ui/options.html" in names
    assert "icons/icon128.png" in names
    assert not any(n.startswith("tests/") or n.endswith(".py") for n in names)
