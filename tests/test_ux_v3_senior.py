from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts" / "maskdock_ux_v3"
PRICING = "https://maskdock.pages.dev/#pricing"


def mock_chrome(mode):
    return """window.__saved = [];
    window.chrome = {tabs: {query: async () => [{id: 1, url: 'https://chatgpt.com/'}]},
      storage: {local: {get: async (d) => ({...d, tokenMode: 'MODE'}), set: async (p) => { window.__saved.push(p); }}}};""".replace("MODE", mode)


def test_free_code_safe_is_selectable_and_stale_synthetic_is_not_lit(playwright_browser, static_server_url):
    ctx = playwright_browser.new_context(viewport={"width": 360, "height": 640})
    page = ctx.new_page()
    page.add_init_script(mock_chrome("synthetic"))
    page.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")
    assert page.get_attribute("#seg-tok-synthetic", "aria-pressed") == "false"
    assert page.get_attribute("#seg-tok-standard", "aria-pressed") == "true"
    page.click("#seg-tok-code")
    assert page.get_attribute("#seg-tok-code", "aria-pressed") == "true"
    assert page.evaluate("() => window.__saved.some(p => p.tokenMode === 'code')")
    page.click("#seg-tok-synthetic")
    assert page.get_attribute("#seg-tok-synthetic", "aria-pressed") == "false"
    assert page.get_attribute("#seg-tok-code", "aria-pressed") == "true"
    ctx.close()


def test_free_entitlements_allow_code_safe_but_not_synthetic(engine_page):
    res = engine_page.evaluate("""async () => {
        const e = await import('/extension/engine/entitlements.js');
        const free = await e.resolveEntitlements({});
        return [e.checkFeatureGate(free, 'code_token_mode').allowed, e.checkFeatureGate(free, 'synthetic_mode').allowed,
                e.PRO_FEATURES.includes('code_token_mode'), e.CHECKOUT_URL];
    }""")
    assert res == [True, False, False, PRICING]


def test_turkish_options_copy_price_link_and_profile_summary(playwright_browser, static_server_url):
    source = (ROOT / "extension" / "engine" / "i18n.js").read_text(encoding="utf-8")
    html = (ROOT / "extension" / "ui" / "options.html").read_text(encoding="utf-8")
    for banned in ("/ Kurumsal", "olu\u015fturulmu\u015ftur", "$14"):
        assert banned not in source and banned not in html
    ctx = playwright_browser.new_context(locale="tr-TR", viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.goto(f"{static_server_url}/extension/ui/options.html", wait_until="networkidle")
    assert page.text_content("#nav-advanced").strip() == "Geli\u015fmi\u015f ve Kurumsal"
    assert page.eval_on_selector("#nav-advanced", "e => e.scrollWidth <= e.clientWidth")
    assert page.text_content("#btn-activate-polar").strip() == "Polar Anahtar\u0131yla Etkinle\u015ftir"
    assert "$9" in page.text_content("#lnk-upgrade-pro")
    assert page.get_attribute("#lnk-upgrade-pro", "href") == PRICING
    page.click("#nav-profiles")
    assert page.text_content("#profile-summary").startswith("Etkin alg\u0131lama:")
    assert page.is_visible("#dict-empty")
    ctx.close()


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_receipt_version_and_no_overflow(engine_page, playwright_browser, lang):
    res = engine_page.evaluate("""async (lang) => {
        const r = await import('/extension/engine/receipt.js');
        const receipt = r.buildPrivacyReceipt({categoryCounts: {api: 2}, engineVersion: '0.2.0', lang});
        return {receipt, html: r.renderPrivacyReceiptHtml(receipt, lang)};
    }""", lang)
    assert res["receipt"]["engineVersion"] == "1.1.2"
    assert "0.2.0" not in res["html"] and "1.1.2" in res["html"]
    if lang == "tr":
        assert "TRUSTED_CONTEXTS (yaln\u0131zca RAM)" in res["html"]
    page = playwright_browser.new_page(viewport={"width": 320, "height": 640})
    page.set_content(res["html"])
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
    page.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("locale", ["tr-TR", "en-US"])
@pytest.mark.parametrize("name,width,height", [("popup", 360, 640), ("options", 1440, 900)])
def test_layout_has_no_overflow_or_console_errors(playwright_browser, static_server_url, name, width, height, locale, scheme):
    ctx = playwright_browser.new_context(locale=locale, color_scheme=scheme, viewport={"width": width, "height": height})
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{static_server_url}/extension/ui/{name}.html", wait_until="networkidle")
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
    ART.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(ART / f"{name}_{locale}_{scheme}.png"))
    assert errors == []
    ctx.close()
