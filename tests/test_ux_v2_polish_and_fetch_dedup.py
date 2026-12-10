import re
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
ARTIFACTS_UX_V2 = REPO_ROOT / "artifacts" / "maskdock_ux_v2"
sys.path.insert(0, str(REPO_ROOT / "tools"))

import license_issuer  # noqa: E402
from build_site import build_site  # noqa: E402

MOCK_FETCH_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Mock ChatGPT</title></head>
<body>
  <textarea id="prompt-textarea" rows="4" cols="60"></textarea>
</body>
</html>
"""


def test_design_md_brand_tokens_single_logo_and_production_pubkey():
    design_path = REPO_ROOT / "DESIGN.md"
    assert design_path.exists()
    design_lines = design_path.read_text(encoding="utf-8").splitlines()
    assert len(design_lines) <= 45
    design_text = "\n".join(design_lines)
    for token in ("#0B1220", "#F8FAFC", "#2563EB", "#10B981"):
        assert token in design_text

    logo_svg = EXT_DIR / "icons" / "logo.svg"
    assert logo_svg.exists()
    svg_txt = logo_svg.read_text(encoding="utf-8")
    assert "#0B1220" in svg_txt and "#F8FAFC" in svg_txt and "#2563EB" in svg_txt
    assert "#10B981" not in svg_txt and "<circle" not in svg_txt and "rgba(255,255,255,0.12)" in svg_txt

    for sz in (16, 32, 48, 128):
        icon_path = EXT_DIR / "icons" / f"icon{sz}.png"
        assert icon_path.exists()
        with Image.open(icon_path) as im:
            assert im.size == (sz, sz)

    for rel_html in (
        "extension/ui/popup.html",
        "extension/ui/options.html",
        "extension/ui/onboarding.html",
        "playground/index.html",
    ):
        html = (REPO_ROOT / rel_html).read_text(encoding="utf-8")
        assert "logo.svg" in html, f"{rel_html} must reference logo.svg"

    site_dir = build_site()
    assert (site_dir / "logo.svg").exists()
    assert (site_dir / "favicon.png").exists()
    site_index = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "logo.svg" in site_index and "favicon.png" in site_index

    assert license_issuer.fingerprint(license_issuer.embedded_jwk()) == "ce03ea525786f078"


def test_i18n_en_tr_exact_key_and_placeholder_parity(engine_page):
    res = engine_page.evaluate(
        """async () => {
            const mod = await import('/extension/engine/i18n.js');
            const enKeys = Object.keys(mod.DICT.en).sort();
            const trKeys = Object.keys(mod.DICT.tr).sort();
            const missingInTr = enKeys.filter((k) => !Object.prototype.hasOwnProperty.call(mod.DICT.tr, k));
            const extraInTr = trKeys.filter((k) => !Object.prototype.hasOwnProperty.call(mod.DICT.en, k));
            const emptyVals = [];
            const phMismatch = [];
            const phRe = /\\{[a-zA-Z0-9_]+\\}/g;
            for (const k of enKeys) {
                const ev = String(mod.DICT.en[k] ?? '');
                const tv = String(mod.DICT.tr[k] ?? '');
                if (!ev.trim() || !tv.trim()) emptyVals.push(k);
                const ePh = (ev.match(phRe) || []).sort().join(',');
                const tPh = (tv.match(phRe) || []).sort().join(',');
                if (ePh !== tPh) phMismatch.push({ k, ePh, tPh });
            }
            return { missingInTr, extraInTr, emptyVals, phMismatch, count: enKeys.length };
        }"""
    )
    assert res["count"] >= 90
    assert res["missingInTr"] == []
    assert res["extraInTr"] == []
    assert res["emptyVals"] == []
    assert res["phMismatch"] == []


def test_fetch_telemetry_bypass_and_prompt_dedup_single_alert(playwright_instance):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_fetch_dedup_")
    telemetry_calls = []
    prompt_calls = []

    context = playwright_instance.chromium.launch_persistent_context(
        user_data_dir,
        channel="chromium",
        headless=True,
        args=[
            f"--disable-extensions-except={EXT_DIR}",
            f"--load-extension={EXT_DIR}",
        ],
    )
    try:
        def handle_route(route):
            url = route.request.url
            if url == "https://chatgpt.com/mock-telemetry":
                route.fulfill(status=200, content_type="text/html", body=MOCK_FETCH_HTML)
            elif "/backend-api/conversation" in url and not url.endswith("/draft"):
                prompt_calls.append(url)
                route.fulfill(status=200, content_type="application/json", body='{"ok":true}')
            else:
                telemetry_calls.append(url)
                route.fulfill(status=200, content_type="application/json", body='{"ok":true}')

        context.route("https://chatgpt.com/**", handle_route)
        context.route("https://ab.chatgpt.com/**", handle_route)

        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://chatgpt.com/mock-telemetry", wait_until="domcontentloaded")
        page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")

        # Track how many AIRLOCK_BLOCKED messages MAIN world emits
        page.evaluate(
            """() => {
                window.__airlockMsgs = 0;
                window.addEventListener('message', (ev) => {
                    if (ev.data && ev.data.source === 'MASKDOCK_MAIN' && ev.data.type === 'AIRLOCK_BLOCKED') {
                        window.__airlockMsgs++;
                    }
                });
            }"""
        )

        # 1. Background telemetry/draft/sentinel endpoints carrying a key must NOT be blocked
        telemetry_res = page.evaluate(
            """async () => {
                const secret = 'sk-""" """proj-TestKey1234567890abcdefghij';
                const endpoints = [
                    'https://chatgpt.com/ces/v1/t',
                    'https://chatgpt.com/backend-api/sentinel/chat-requirements',
                    'https://chatgpt.com/backend-api/lat/r',
                    'https://chatgpt.com/backend-api/conversations/c1/draft',
                    'https://ab.chatgpt.com/v1/rgstr',
                ];
                const statuses = [];
                for (const u of endpoints) {
                    const r = await fetch(u, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ draft: secret }),
                    });
                    statuses.push(r.status);
                }
                return statuses;
            }"""
        )
        assert telemetry_res == [200, 200, 200, 200, 200]
        assert len(telemetry_calls) == 5
        page.wait_for_timeout(150)
        assert page.evaluate("() => window.__airlockMsgs") == 0
        assert page.locator("#maskdock-shadow-host").count() == 0

        # 2. Five consecutive prompt POSTs with the same secret (even different message_ids)
        # must ALL be blocked, yet emit ONLY 1 alert & increment blockedCount by ONLY 1.
        prompt_res = page.evaluate(
            """async () => {
                const secret = 'sk-""" """proj-TestKey1234567890abcdefghij';
                const blocked = [];
                for (let i = 0; i < 5; i++) {
                    try {
                        await fetch('https://chatgpt.com/backend-api/conversation', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ message_id: 'msg-' + i, prompt: secret }),
                        });
                        blocked.push(false);
                    } catch (e) {
                        blocked.push(e.name === 'AbortError');
                    }
                }
                return blocked;
            }"""
        )
        assert prompt_res == [True, True, True, True, True]
        assert len(prompt_calls) == 0
        page.locator("#maskdock-shadow-host").wait_for(state="attached", timeout=4000)
        page.wait_for_timeout(150)
        assert page.evaluate("() => window.__airlockMsgs") == 1

        sw = page.context.service_workers[0]
        tabs = sw.evaluate("async () => await chrome.tabs.query({})")
        tab_id = tabs[0]["id"]
        ext_id = sw.url.split("/")[2]
        opt_page = context.new_page()
        opt_page.goto(f"chrome-extension://{ext_id}/ui/options.html", wait_until="domcontentloaded")
        stats = opt_page.evaluate(
            """async ({ tabId }) => {
                return await new Promise((resolve) => {
                    chrome.runtime.sendMessage({ type: 'GET_STATS', tabId }, resolve);
                });
            }""",
            {"tabId": tab_id},
        )
        opt_page.close()
        assert stats["blockedCount"] == 1
    finally:
        context.close()
        shutil.rmtree(user_data_dir, ignore_errors=True)


def test_popup_chrome_extension_guard_single_line_switch_hints_and_vault(playwright_browser, static_server_url):
    ARTIFACTS_UX_V2.mkdir(parents=True, exist_ok=True)
    mock_ext_tab_script = """
        window.chrome = {
            tabs: {
                query: async () => [{
                    id: 77,
                    url: 'chrome-extension://cfbbdochjklmnopqrstuvwxyz1234567/ui/options.html'
                }]
            },
            storage: {
                local: {
                    get: async (defs) => ({ ...defs }),
                    set: async () => {}
                }
            }
        };
    """

    for theme, target_lang, shot_name in (
        ("dark", "en", "popup_360_dark_en.png"),
        ("light", "tr", "popup_360_light_tr.png"),
    ):
        ctx = playwright_browser.new_context(locale="en-US", viewport={"width": 360, "height": 640}, color_scheme=theme)
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m, errors=errors: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.add_init_script(mock_ext_tab_script)

        page.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")
        if target_lang == "tr":
            page.click("#btn-lang")

        status_text = page.locator("#status-site").text_content()
        assert "cfbbdoch" not in status_text
        assert "Airlock Active" not in status_text
        if target_lang == "en":
            assert status_text == "MaskDock Settings · Active on supported AI sites"
        else:
            assert status_text == "MaskDock Ayarları · Desteklenen AI sitelerinde aktif"

        # Single-line status bar + right green switch never wraps below status text
        layout = page.evaluate(
            """() => {
                const st = document.getElementById('status-site').getBoundingClientRect();
                const sw = document.getElementById('btn-shield-switch').getBoundingClientRect();
                return {
                    yDiff: Math.abs(st.y - sw.y),
                    swRight: sw.right,
                    winW: window.innerWidth,
                    overflow: document.documentElement.scrollWidth > window.innerWidth,
                };
            }"""
        )
        assert layout["overflow"] is False
        assert layout["yDiff"] < 16
        assert layout["swRight"] <= layout["winW"]

        # Mode hints respond to every Action Mode and Token Format button
        page.click("#seg-action-auto")
        auto_hint = page.locator("#hint-action-mode").text_content()
        page.click("#seg-action-review")
        review_hint = page.locator("#hint-action-mode").text_content()
        assert len(auto_hint.strip()) > 10 and len(review_hint.strip()) > 10 and auto_hint != review_hint

        tok_hints = set()
        for sel in ("#seg-tok-auto", "#seg-tok-standard", "#seg-tok-code", "#seg-tok-synthetic"):
            page.click(sel)
            txt = page.locator("#hint-token-mode").text_content().strip()
            assert len(txt) > 10
            tok_hints.add(txt)
        assert len(tok_hints) == 4

        page.click("#seg-tok-standard")
        page.screenshot(path=str(ARTIFACTS_UX_V2 / shot_name))

        # Populate Vault via Quick Scan and verify token [[MD_OPENAI_KEY_01]] stays single-line
        page.click("#tab-btn-quick")
        page.fill("#txt-quick-test", "OPENAI=sk-" "proj-TestKey1234567890abcdefghij")
        page.click("#btn-quick-test")
        page.click("#tab-btn-vault")
        tok_loc = page.locator("#vault-list .md-vault-token").first
        assert tok_loc.text_content() == "[[MD_OPENAI_KEY_01]]"
        tok_box = tok_loc.bounding_box()
        assert tok_box is not None and tok_box["height"] <= 24
        assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth") is True
        assert errors == []
        ctx.close()

    for fname in ("popup_360_dark_en.png", "popup_360_light_tr.png"):
        p = ARTIFACTS_UX_V2 / fname
        assert p.exists() and p.stat().st_size > 2000


def test_options_5_tabs_exclusivity_and_100_percent_tr_en_parity(playwright_browser, static_server_url):
    ARTIFACTS_UX_V2.mkdir(parents=True, exist_ok=True)
    forbidden_in_tr = [
        "Optional Permission",
        "MaskDock Settings",
        "Verify Offline Token",
        "Screenshot Canvas Airlock",
        "(Free)",
        "(Pro Unlimited)",
        "Airlock Active",
        "Detection Rules",
        "Privacy Receipt",
        "Pro License",
        "Universal Site",
    ]
    turkish_chars_re = re.compile(r"[çğıöşüÇĞİÖŞÜ]")

    tab_pairs = [
        ("#nav-rules", "#sec-rules"),
        ("#nav-profiles", "#sec-profiles"),
        ("#nav-sites", "#sec-sites"),
        ("#nav-advanced", "#sec-advanced"),
        ("#nav-license", "#sec-license"),
    ]

    for theme, lang_target, shot_name in (
        ("dark", "tr", "options_1440_dark_tr.png"),
        ("light", "en", "options_1440_light_en.png"),
    ):
        ctx = playwright_browser.new_context(locale="en-US", viewport={"width": 1440, "height": 900}, color_scheme=theme)
        page = ctx.new_page()
        errors = []
        failed_reqs = []
        page.on("console", lambda m, errors=errors: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.on("response", lambda r, failed_reqs=failed_reqs: failed_reqs.append((r.status, r.url)) if r.status >= 400 else None)

        page.goto(f"{static_server_url}/extension/ui/options.html", wait_until="networkidle")
        if lang_target == "tr":
            page.click("#btn-lang")

        for nav_sel, sec_sel in tab_pairs:
            page.click(nav_sel)
            # Only the active tabpanel is visible; all other 4 are hidden
            for _, candidate_sec in tab_pairs:
                is_vis = page.locator(candidate_sec).is_visible()
                assert is_vis is (candidate_sec == sec_sel), (
                    f"{candidate_sec} visibility={is_vis} when {nav_sel} active"
                )
            assert page.locator(nav_sel).get_attribute("aria-selected") == "true"
            assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth") is True

            body_text = page.locator("main").inner_text()
            if lang_target == "tr":
                for bad in forbidden_in_tr:
                    assert bad not in body_text, f"Forbidden EN string '{bad}' leaked in TR tab {nav_sel}"
            else:
                assert not turkish_chars_re.search(body_text), (
                    f"Turkish text leaked into EN mode on tab {nav_sel}: {body_text}"
                )

        page.click("#nav-rules")
        page.screenshot(path=str(ARTIFACTS_UX_V2 / shot_name))
        assert errors == []
        assert failed_reqs == []
        ctx.close()

    for fname in ("options_1440_dark_tr.png", "options_1440_light_en.png"):
        p = ARTIFACTS_UX_V2 / fname
        assert p.exists() and p.stat().st_size > 2000


def test_free_tier_pro_token_mode_never_swallows_paste(playwright_browser, static_server_url, playwright_instance):
    # 1. Popup in Free mode must NOT persist 'synthetic' (Pro) as active tokenMode
    saved_patches = []
    ctx = playwright_browser.new_context(viewport={"width": 360, "height": 640}, color_scheme="dark")
    pop = ctx.new_page()
    pop.add_init_script(
        """
        window.__saved = [];
        window.chrome = {
            tabs: { query: async () => [{ id: 1, url: 'https://chatgpt.com/' }] },
            storage: {
                local: {
                    get: async (defs) => ({ ...defs }),
                    set: async (patch) => { window.__saved.push(patch); }
                }
            }
        };
        """
    )
    pop.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")
    pop.click("#seg-tok-synthetic")
    saved_patches = pop.evaluate("() => window.__saved")
    assert all(p.get("tokenMode") != "synthetic" for p in saved_patches)
    assert "Pro" in pop.locator("#hint-token-mode").text_content()
    ctx.close()

    # 2. Even if storage already contains tokenMode='synthetic' in Free mode, paste MUST NOT be swallowed
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_free_tok_")
    ext_ctx = playwright_instance.chromium.launch_persistent_context(
        user_data_dir,
        channel="chromium",
        headless=True,
        args=[f"--disable-extensions-except={EXT_DIR}", f"--load-extension={EXT_DIR}"],
    )
    try:
        ext_ctx.route("https://chatgpt.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body=MOCK_FETCH_HTML))
        page = ext_ctx.pages[0] if ext_ctx.pages else ext_ctx.new_page()
        page.goto("https://chatgpt.com/mock-free-tok", wait_until="domcontentloaded")
        page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")
        sw = ext_ctx.service_workers[0]
        sw.evaluate("() => chrome.storage.local.set({ tokenMode: 'synthetic' })")
        page.wait_for_timeout(120)

        page.evaluate(
            """() => {
                const el = document.getElementById('prompt-textarea');
                el.focus();
                const dt = new DataTransfer();
                dt.setData('text/plain', 'Key AKIA""" """9X7K2M4P8Q1R5T3V');
                el.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
            }"""
        )
        page.locator("#maskdock-shadow-host").wait_for(state="attached", timeout=4000)
        page.locator("#maskdock-shadow-host [data-action='mask']").click()
        assert "[[MD_AWS_KEY_01]]" in page.locator("#prompt-textarea").input_value()
    finally:
        ext_ctx.close()
        shutil.rmtree(user_data_dir, ignore_errors=True)


def test_ignore_session_and_allow_once_propagate_to_fetch_airlock(playwright_instance):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_sync_airlock_")
    captured = []
    ext_ctx = playwright_instance.chromium.launch_persistent_context(
        user_data_dir,
        channel="chromium",
        headless=True,
        args=[f"--disable-extensions-except={EXT_DIR}", f"--load-extension={EXT_DIR}"],
    )
    try:
        def handle_route(route):
            url = route.request.url
            if url == "https://chatgpt.com/mock-sync":
                route.fulfill(status=200, content_type="text/html", body=MOCK_FETCH_HTML)
            else:
                captured.append(route.request.post_data or "")
                route.fulfill(status=200, content_type="application/json", body='{"ok":true}')

        ext_ctx.route("https://chatgpt.com/**", handle_route)
        page = ext_ctx.pages[0] if ext_ctx.pages else ext_ctx.new_page()
        page.goto("https://chatgpt.com/mock-sync", wait_until="domcontentloaded")
        page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")

        # 1. Ignore for session -> fetch with JSON wrapping that secret must pass
        page.evaluate(
            """() => {
                const el = document.getElementById('prompt-textarea');
                el.focus();
                const dt = new DataTransfer();
                dt.setData('text/plain', 'Secret AKIA""" """9X7K2M4P8Q1R5T3V');
                el.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
            }"""
        )
        page.locator("#maskdock-shadow-host [data-action='ignore-session']").click()
        page.wait_for_timeout(100)

        s1 = page.evaluate(
            """async () => {
                const r = await fetch('https://chatgpt.com/backend-api/conversation', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ messages: [{ parts: ['Secret AKIA""" """9X7K2M4P8Q1R5T3V'] }] }),
                });
                return r.status;
            }"""
        )
        assert s1 == 200
        assert len(captured) == 1

        # Different secret must STILL be blocked
        err2 = page.evaluate(
            """async () => {
                try {
                    await fetch('https://chatgpt.com/backend-api/conversation', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ messages: [{ parts: ['sk-""" """proj-TestKey1234567890abcdefghij'] }] }),
                    });
                    return null;
                } catch (e) {
                    return e.name;
                }
            }"""
        )
        assert err2 == "AbortError"

        # 2. Allow once -> 1st JSON fetch with that IBAN passes, 2nd is blocked
        page.evaluate(
            """() => {
                const el = document.getElementById('prompt-textarea');
                el.value = '';
                el.focus();
                const dt = new DataTransfer();
                dt.setData('text/plain', 'IBAN TR330006100519786457841326');
                el.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
            }"""
        )
        page.locator("#maskdock-shadow-host [data-action='allow-once']").click()
        page.wait_for_timeout(100)

        s3 = page.evaluate(
            """async () => {
                const r = await fetch('https://chatgpt.com/backend-api/conversation', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ messages: [{ parts: ['IBAN TR330006100519786457841326'] }] }),
                });
                return r.status;
            }"""
        )
        assert s3 == 200
        assert len(captured) == 2

        err4 = page.evaluate(
            """async () => {
                try {
                    await fetch('https://chatgpt.com/backend-api/conversation', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ messages: [{ parts: ['IBAN TR330006100519786457841326'] }] }),
                    });
                    return null;
                } catch (e) {
                    return e.name;
                }
            }"""
        )
        assert err4 == "AbortError"
    finally:
        ext_ctx.close()
        shutil.rmtree(user_data_dir, ignore_errors=True)


def test_onboarding_persists_lang_and_theme_and_site_tr_complete(playwright_browser, static_server_url):
    ctx = playwright_browser.new_context(locale="en-US", viewport={"width": 1280, "height": 800}, color_scheme="dark")
    page = ctx.new_page()
    page.goto(f"{static_server_url}/extension/ui/onboarding.html", wait_until="networkidle")
    page.click("#btn-lang")
    page.click("#btn-theme")
    page.reload(wait_until="networkidle")
    assert page.locator("#btn-lang").text_content() == "TR"
    assert page.evaluate("() => document.documentElement.getAttribute('data-theme')") == "light"
    assert "Girdi bekleniyor" in page.locator("#onb-highlights").text_content()
    ctx.close()

    site_dir = build_site()
    pg_js = (site_dir / "playground.js").read_text(encoding="utf-8")
    assert "Girdi bekleniyor..." in pg_js
    assert "Kopyalandı" in pg_js
    assert "bulgu" in pg_js
