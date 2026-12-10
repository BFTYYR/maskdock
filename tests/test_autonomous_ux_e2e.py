import hashlib
import shutil
import tempfile
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"

MOCK_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Mock AI</title></head>
<body>
  <textarea id="prompt-textarea" rows="4" cols="60"></textarea>
  <div data-message-author-role="assistant" class="markdown" id="ai-reply"></div>
</body>
</html>
"""


@pytest.fixture()
def auto_ext_page(playwright_instance):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_tur7_")
    context = playwright_instance.chromium.launch_persistent_context(
        user_data_dir,
        channel="chromium",
        headless=True,
        args=[
            f"--disable-extensions-except={EXT_DIR}",
            f"--load-extension={EXT_DIR}",
        ],
    )
    context.route(
        "https://chatgpt.com/**",
        lambda r: r.fulfill(status=200, content_type="text/html", body=MOCK_HTML),
    )
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://chatgpt.com/mock-auto", wait_until="domcontentloaded")
    page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")
    yield page
    context.close()
    shutil.rmtree(user_data_dir, ignore_errors=True)


def _paste_text(page, selector: str, text: str):
    page.evaluate(
        """({ selector, text }) => {
            const el = document.querySelector(selector);
            el.focus();
            const dt = new DataTransfer();
            dt.setData('text/plain', text);
            el.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
        }""",
        {"selector": selector, "text": text},
    )


def _activate_pro(page):
    validated_at = int(time.time())
    key = "MD-TUR7-PRO"
    ih = hashlib.sha256(f"maskdock.polar.v1|{key}||{validated_at}".encode()).hexdigest()
    sw = page.context.service_workers[0]
    sw.evaluate(
        "(rec) => chrome.storage.local.set({ proLicense: rec })",
        {
            "source": "polar",
            "key": key,
            "organizationId": "",
            "validatedAt": validated_at,
            "status": "granted",
            "tier": "pro",
            "seats": 1,
            "integrityHash": ih,
        },
    )


def test_smart_auto_token_routing_json_code_vs_prose(engine_page):
    res = engine_page.evaluate(
        """async () => {
            const r = await import('/extension/engine/redactor.js');
            const jsonText = '{"api_key": "AKIA""" """9X7K2M4P8Q1R5T3V"}';
            const proseText = 'Please check AKIA""" """9X7K2M4P8Q1R5T3V for me.';
            const proJson = r.redact(jsonText, { mode: 'auto', allowSynthetic: true });
            const freeJson = r.redact(jsonText, { mode: 'auto', allowSynthetic: false });
            const prose = r.redact(proseText, { mode: 'auto', allowSynthetic: true });
            return {
                proJsonMasked: proJson.maskedText,
                proJsonRestored: r.rehydrate(proJson.maskedText, proJson.vaultEntries),
                freeJsonMasked: freeJson.maskedText,
                freeJsonRestored: r.rehydrate(freeJson.maskedText, freeJson.vaultEntries),
                proseMasked: prose.maskedText,
                proseRestored: r.rehydrate(prose.maskedText, prose.vaultEntries),
                jsonText,
                proseText,
            };
        }"""
    )
    assert "sk_test_maskdock_" in res["proJsonMasked"]
    assert res["proJsonRestored"] == res["jsonText"]
    assert "MD_AWS_KEY_01" in res["freeJsonMasked"]
    assert "[[" not in res["freeJsonMasked"]
    assert res["freeJsonRestored"] == res["jsonText"]
    assert "[[MD_AWS_KEY_01]]" in res["proseMasked"]
    assert res["proseRestored"] == res["proseText"]


def test_auto_shield_paste_masks_immediately_and_undo_restores(auto_ext_page):
    page = auto_ext_page
    sw = page.context.service_workers[0]
    sw.evaluate("() => chrome.storage.local.set({ actionMode: 'auto' })")
    page.wait_for_timeout(100)

    _paste_text(page, "#prompt-textarea", "AWS=AKIA" "9X7K2M4P8Q1R5T3V")
    page.wait_for_selector("#maskdock-shadow-host [data-toast='auto-shield']")
    assert "[[MD_AWS_KEY_01]]" in page.locator("#prompt-textarea").input_value()

    page.locator("#maskdock-shadow-host [data-action='undo']").click()
    assert page.locator("#prompt-textarea").input_value() == "AWS=AKIA" "9X7K2M4P8Q1R5T3V"


def test_auto_shield_ignore_suppresses_second_paste(auto_ext_page):
    page = auto_ext_page
    sw = page.context.service_workers[0]
    sw.evaluate("() => chrome.storage.local.set({ actionMode: 'auto' })")
    page.wait_for_timeout(100)

    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.wait_for_selector("#maskdock-shadow-host [data-action='ignore']")
    page.locator("#maskdock-shadow-host [data-action='ignore']").click()
    assert page.locator("#prompt-textarea").input_value() == "AKIA" "9X7K2M4P8Q1R5T3V"

    page.evaluate("() => { document.getElementById('prompt-textarea').value = ''; }")
    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.wait_for_timeout(200)
    assert page.locator("#maskdock-shadow-host").count() == 0


@pytest.mark.parametrize("mode,action", [("auto", "ignore"), ("review", "ignore-session")])
def test_ignore_restores_raw_text_within_the_click(auto_ext_page, mode, action):
    """The restore must not wait for the service worker: read the value in the same task as the click."""
    page = auto_ext_page
    sw = page.context.service_workers[0]
    sw.evaluate("(m) => chrome.storage.local.set({ actionMode: m })", mode)
    page.wait_for_timeout(100)

    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.wait_for_selector(f"#maskdock-shadow-host [data-action='{action}']")
    value = page.evaluate(
        """(action) => {
            document.getElementById('maskdock-shadow-host').shadowRoot
                .querySelector(`[data-action='${action}']`).click();
            return document.getElementById('prompt-textarea').value;
        }""",
        action,
    )
    assert value == "AKIA" "9X7K2M4P8Q1R5T3V"


def test_auto_rehydrate_pro_ghost_restores_and_free_stays_locked(auto_ext_page):
    page = auto_ext_page
    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()

    sw = page.context.service_workers[0]
    # 1. Free mode: autoRehydrate=true must NOT ghost-hydrate
    sw.evaluate("() => chrome.storage.local.set({ autoRehydrate: true })")
    page.wait_for_timeout(100)
    page.evaluate("() => { document.getElementById('ai-reply').textContent = 'Reply: [[MD_AWS_KEY_01]]'; }")
    page.wait_for_timeout(200)
    assert page.locator("#ai-reply .md-ghost-hydrated").count() == 0

    # 2. Pro mode: autoRehydrate=true automatically ghost-hydrates locally
    _activate_pro(page)
    page.wait_for_timeout(100)
    page.evaluate("() => { document.getElementById('ai-reply').textContent = 'Pro reply: [[MD_AWS_KEY_01]]'; }")
    page.wait_for_selector("#ai-reply .md-ghost-hydrated")
    ghost = page.locator("#ai-reply .md-ghost-hydrated")
    assert ghost.text_content() == "AKIA" "9X7K2M4P8Q1R5T3V"
    assert ghost.get_attribute("data-md-token") == "[[MD_AWS_KEY_01]]"


def test_theme_icon_sync_sun_in_dark_moon_in_light(playwright_browser, static_server_url):
    # Dark mode -> Sun icon
    ctx_d = playwright_browser.new_context(viewport={"width": 380, "height": 640}, color_scheme="dark")
    p_d = ctx_d.new_page()
    p_d.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")
    assert p_d.locator("#btn-theme svg[data-icon='sun']").count() == 1
    p_d.click("#btn-theme")
    assert p_d.locator("#btn-theme svg[data-icon='moon']").count() == 1
    ctx_d.close()

    # Light mode -> Moon icon
    ctx_l = playwright_browser.new_context(viewport={"width": 1024, "height": 800}, color_scheme="light")
    p_l = ctx_l.new_page()
    p_l.goto(f"{static_server_url}/extension/ui/options.html", wait_until="networkidle")
    assert p_l.locator("#btn-theme svg[data-icon='moon']").count() == 1
    p_l.click("#btn-theme")
    assert p_l.locator("#btn-theme svg[data-icon='sun']").count() == 1
    ctx_l.close()


def test_popup_4_token_buttons_no_overflow_at_360px(playwright_browser, static_server_url):
    ctx = playwright_browser.new_context(viewport={"width": 360, "height": 640}, color_scheme="dark")
    page = ctx.new_page()
    page.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")
    for sel in ("#seg-tok-auto", "#seg-tok-standard", "#seg-tok-code", "#seg-tok-synthetic"):
        assert page.locator(sel).is_visible()
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth") is True
    ctx.close()
