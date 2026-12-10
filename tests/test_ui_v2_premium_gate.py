import functools
import http.server
import socketserver
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS_V2 = REPO_ROOT / "artifacts" / "ui_v2"
ARTIFACTS_V3 = REPO_ROOT / "artifacts" / "ui_v3"
sys.path.insert(0, str(REPO_ROOT / "tools"))

from build_site import build_site  # noqa: E402


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def site_v2_server():
    site_dir = build_site()
    handler = functools.partial(_QuietHandler, directory=str(site_dir))
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield site_dir, f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


AUDIT_JS = """() => {
  function parseColor(str) {
    const m = str.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
    if (!m) return { r: 0, g: 0, b: 0, a: 0 };
    return {
      r: Number(m[1]), g: Number(m[2]), b: Number(m[3]),
      a: m[4] !== undefined ? Number(m[4]) : 1,
    };
  }
  function blend(fg, bg) {
    const a = fg.a;
    return {
      r: Math.round(fg.r * a + bg.r * (1 - a)),
      g: Math.round(fg.g * a + bg.g * (1 - a)),
      b: Math.round(fg.b * a + bg.b * (1 - a)),
      a: 1,
    };
  }
  function effectiveBg(el) {
    const chain = [];
    let cur = el;
    while (cur && cur.nodeType === 1) {
      chain.push(parseColor(getComputedStyle(cur).backgroundColor));
      cur = cur.parentElement;
    }
    let acc = parseColor(getComputedStyle(document.documentElement).backgroundColor);
    if (acc.a === 0) acc = { r: 11, g: 17, b: 32, a: 1 };
    for (let i = chain.length - 1; i >= 0; i--) {
      if (chain[i].a > 0) acc = blend(chain[i], acc);
    }
    return acc;
  }
  function relLum(c) {
    const toLin = (v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * toLin(c.r) + 0.7152 * toLin(c.g) + 0.0722 * toLin(c.b);
  }
  function contrastRatio(c1, c2) {
    const l1 = relLum(c1), l2 = relLum(c2);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  const wcagFailures = [];
  const els = document.querySelectorAll('h1, h2, h3, p, a, button, label, span, li, strong, .md-stat-num, .md-stat-label, .md-pill, .md-footer-trust');
  for (const el of els) {
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden' || el.hidden) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    const directText = Array.from(el.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join('');
    if (!directText) continue;

    const fg = parseColor(st.color);
    const bg = effectiveBg(el);
    const ratio = contrastRatio(fg.a < 1 ? blend(fg, bg) : fg, bg);
    const fs = parseFloat(st.fontSize) || 14;
    const isLarge = fs >= 24 || (fs >= 18.66 && Number(st.fontWeight) >= 700);
    const minRatio = isLarge ? 3.0 : 4.5;
    if (ratio < minRatio) {
      wcagFailures.push({ tag: el.tagName, id: el.id || '', text: directText.slice(0, 25), ratio: Number(ratio.toFixed(2)) });
    }
  }

  const rawSelects = Array.from(document.querySelectorAll('select')).filter(s => getComputedStyle(s).display !== 'none').length;
  const visibleFileInputs = Array.from(document.querySelectorAll('input[type="file"]')).filter(i => {
    const st = getComputedStyle(i);
    const r = i.getBoundingClientRect();
    return st.display !== 'none' && parseFloat(st.opacity) > 0 && r.width > 4;
  }).length;
  const overflow = document.documentElement.scrollWidth > window.innerWidth;
  return { wcagFailures, rawSelects, visibleFileInputs, overflow };
}"""


def _run_page_audit(playwright_browser, url: str, width: int, height: int, theme: str):
    ctx = playwright_browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme)
    page = ctx.new_page()
    errors = []
    failed_reqs = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: failed_reqs.append((r.status, r.url)) if r.status >= 400 else None)
    page.on("requestfailed", lambda r: failed_reqs.append(("FAILED", r.url)))

    page.goto(url, wait_until="networkidle")
    res = page.evaluate(AUDIT_JS)
    ctx.close()
    assert errors == [], f"Console errors on {url}: {errors}"
    assert failed_reqs == [], f"404/failed requests on {url}: {failed_reqs}"
    assert res["overflow"] is False, f"Horizontal overflow on {url} ({theme} {width}x{height})"
    assert res["rawSelects"] == 0, f"Raw <select> found on {url}"
    assert res["visibleFileInputs"] == 0, f"Visible raw file input found on {url}"
    assert res["wcagFailures"] == [], f"WCAG AA failures on {url} ({theme} {width}x{height}): {res['wcagFailures']}"
    return res


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_popup_380_dark_and_light_audit(playwright_browser, static_server_url, theme):
    assert _run_page_audit(playwright_browser, f"{static_server_url}/extension/ui/popup.html", 380, 640, theme)["overflow"] is False


@pytest.mark.parametrize("width,height,theme", [(1280, 800, "dark"), (1280, 800, "light"), (390, 844, "dark"), (390, 844, "light")])
def test_options_cockpit_audit(playwright_browser, static_server_url, width, height, theme):
    assert _run_page_audit(playwright_browser, f"{static_server_url}/extension/ui/options.html", width, height, theme)["overflow"] is False


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_onboarding_sandbox_audit(playwright_browser, static_server_url, theme):
    assert _run_page_audit(playwright_browser, f"{static_server_url}/extension/ui/onboarding.html", 1280, 800, theme)["overflow"] is False


@pytest.mark.parametrize("width,height,theme", [(1440, 900, "dark"), (1440, 900, "light"), (390, 844, "dark"), (390, 844, "light")])
def test_dist_site_1440_and_mobile_audit(playwright_browser, site_v2_server, width, height, theme):
    _, base_url = site_v2_server
    assert _run_page_audit(playwright_browser, f"{base_url}/index.html", width, height, theme)["overflow"] is False


def test_popup_3_tabs_vault_receipt_and_screenshots(playwright_browser, static_server_url):
    ARTIFACTS_V2.mkdir(parents=True, exist_ok=True)
    ctx = playwright_browser.new_context(viewport={"width": 380, "height": 640}, color_scheme="dark")
    page = ctx.new_page()
    page.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")

    # Screenshot 1: Popup Dark Shield 380
    page.screenshot(path=str(ARTIFACTS_V2 / "popup_dark_shield_380.png"))

    # Quick Scan tab -> populate preview vault -> switch to Vault tab
    page.click("#tab-btn-quick")
    page.fill("#txt-quick-test", "AWS=AKIA" "9X7K2M4P8Q1R5T3V IBAN=TR330006100519786457841326")
    page.click("#btn-quick-test")
    assert "[[MD_AWS_KEY_01]]" in page.locator("#out-quick-test").text_content()

    page.click("#tab-btn-vault")
    assert page.locator("#vault-list .md-vault-item").count() == 2

    # Switch to Light theme and capture Screenshot 2: Popup Light Vault 380
    page.click("#btn-theme")
    page.screenshot(path=str(ARTIFACTS_V2 / "popup_light_vault_380.png"))

    # Trigger Export Privacy Receipt download
    with page.expect_download() as dl_info:
        page.click("#btn-export-receipt")
    assert dl_info.value.suggested_filename == "maskdock-privacy-receipt.json"
    ctx.close()


def test_options_and_onboarding_interactive_and_screenshots(playwright_browser, static_server_url):
    ARTIFACTS_V2.mkdir(parents=True, exist_ok=True)

    # Options Dark 1280
    ctx = playwright_browser.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    page = ctx.new_page()
    page.goto(f"{static_server_url}/extension/ui/options.html", wait_until="networkidle")
    page.screenshot(path=str(ARTIFACTS_V2 / "options_dark_1280.png"))
    page.click("#nav-advanced")
    with page.expect_download() as dl_info:
        page.click("#btn-receipt-json")
    assert dl_info.value.suggested_filename == "maskdock-privacy-receipt.json"
    ctx.close()

    # Onboarding Dark 1280
    ctx2 = playwright_browser.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    page2 = ctx2.new_page()
    page2.goto(f"{static_server_url}/extension/ui/onboarding.html", wait_until="networkidle")
    page2.click("#btn-onb-sample")
    assert page2.locator("#onb-highlights mark.md-mark").count() >= 3
    page2.click("#seg-onb-synthetic")
    page2.click("#btn-onb-rehydrate")
    assert "AKIA" "9X7K2M4P8Q1R5T3V" in page2.locator("#onb-rehydrated").text_content()
    page2.screenshot(path=str(ARTIFACTS_V2 / "onboarding_dark_1280.png"))
    ctx2.close()


def test_site_playground_inline_highlights_synthetic_canvas_i18n_and_screenshots(playwright_browser, site_v2_server, unlock_pro):
    ARTIFACTS_V2.mkdir(parents=True, exist_ok=True)
    _, base_url = site_v2_server

    ctx = playwright_browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark", service_workers="block")
    unlock_pro(ctx)  # Synthetic mode is a Pro feature
    page = ctx.new_page()
    page.goto(f"{base_url}/index.html", wait_until="networkidle")
    page.wait_for_function("() => document.documentElement.dataset.plan === 'pro'")

    # Preset -> inline <mark> highlights -> Synthetic -> Rehydrate
    page.click("#btn-sample")
    assert page.locator("#inline-highlights mark.md-mark").count() >= 4
    page.click("#seg-mode-synthetic")
    assert "sk_test_maskdock_" in page.locator("#out-masked").text_content()
    page.click("#btn-rehydrate")
    assert "AKIA" "9X7K2M4P8Q1R5T3V" in page.locator("#out-rehydrated").text_content()

    # Screenshot 5: Site Desktop Dark 1440
    page.screenshot(path=str(ARTIFACTS_V2 / "site_desktop_dark_1440.png"))

    # Live Canvas Screenshot Demo
    page.click("#btn-sample-screenshot")
    page.wait_for_selector("#maskdock-canvas-host")
    page.locator("#maskdock-canvas-host [data-action='apply']").click()
    page.wait_for_selector("#lnk-shot-download:not([hidden])")

    # EN <-> TR zero mixed language check
    assert "Stop Leaking Secrets" in page.locator("#hero-title").text_content()
    page.click("#btn-lang")
    assert "Yapay Zekaya Sır Sızdırmayı" in page.locator("#hero-title").text_content()
    assert "Masa" in page.locator("#pg-title").text_content()
    ctx.close()

    # Screenshot 6: Site Mobile Dark 390
    ctx_mob = playwright_browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")
    page_mob = ctx_mob.new_page()
    page_mob.goto(f"{base_url}/index.html", wait_until="networkidle")
    page_mob.screenshot(path=str(ARTIFACTS_V2 / "site_mobile_dark_390.png"))
    ctx_mob.close()

    for fname in (
        "popup_dark_shield_380.png",
        "popup_light_vault_380.png",
        "options_dark_1280.png",
        "onboarding_dark_1280.png",
        "site_desktop_dark_1440.png",
        "site_mobile_dark_390.png",
    ):
        p = ARTIFACTS_V2 / fname
        assert p.exists() and p.stat().st_size > 2000, f"Missing or tiny screenshot: {p}"


def test_real_render_qa_gate_popup_tabs_contrast_mobile_header_and_v3_screenshots(
    playwright_browser, static_server_url, site_v2_server
):
    ARTIFACTS_V3.mkdir(parents=True, exist_ok=True)
    _, site_base = site_v2_server

    # 1. Popup: exactly 1 panel visible per tab + Light/Dark tab-btn & segmented contrast + v3 screenshots
    for theme in ("dark", "light"):
        ctx = playwright_browser.new_context(viewport={"width": 380, "height": 640}, color_scheme=theme)
        page = ctx.new_page()
        page.goto(f"{static_server_url}/extension/ui/popup.html", wait_until="networkidle")

        # Check all 3 tabs isolate visibility strictly
        for active_btn, active_panel in (
            ("#tab-btn-shield", "#panel-shield"),
            ("#tab-btn-vault", "#panel-vault"),
            ("#tab-btn-quick", "#panel-quick"),
        ):
            page.click(active_btn)
            panels = ["#panel-shield", "#panel-vault", "#panel-quick"]
            for p_sel in panels:
                is_vis = page.locator(p_sel).is_visible()
                disp = page.evaluate("(s) => getComputedStyle(document.querySelector(s)).display", p_sel)
                if p_sel == active_panel:
                    assert is_vis is True and disp != "none", f"{p_sel} should be visible when {active_btn} is active"
                else:
                    assert is_vis is False and disp == "none", f"{p_sel} leaked when {active_btn} is active"

            # Verify ONLY the clicked tab has aria-selected="true" and distinct active bg/border
            tab_state = page.evaluate(
                """(activeSel) => {
                    const tabs = Array.from(document.querySelectorAll('.tab-btn'));
                    return tabs.map(el => ({
                        id: '#' + el.id,
                        selected: el.getAttribute('aria-selected'),
                        bg: getComputedStyle(el).backgroundColor,
                        border: getComputedStyle(el).borderColor,
                        isTarget: ('#' + el.id) === activeSel,
                    }));
                }""",
                active_btn,
            )
            active_tabs = [t for t in tab_state if t["isTarget"]]
            passive_tabs = [t for t in tab_state if not t["isTarget"]]
            assert len(active_tabs) == 1 and active_tabs[0]["selected"] == "true"
            assert all(t["selected"] == "false" for t in passive_tabs)
            assert all(t["bg"] != active_tabs[0]["bg"] for t in passive_tabs)
            assert all(t["border"] != active_tabs[0]["border"] for t in passive_tabs)

        # Verify active vs passive segmented button background differs
        seg_check = page.evaluate(
            """() => {
                const active = document.querySelector('.md-seg-btn[aria-pressed="true"]');
                const passive = document.querySelector('.md-seg-btn[aria-pressed="false"]');
                return {
                    activeBg: getComputedStyle(active).backgroundColor,
                    passiveBg: getComputedStyle(passive).backgroundColor,
                };
            }"""
        )
        assert seg_check["activeBg"] != seg_check["passiveBg"]

        # Full WCAG AA audit on popup in this theme
        audit = page.evaluate(AUDIT_JS)
        assert audit["wcagFailures"] == [], f"Popup WCAG failures ({theme}): {audit['wcagFailures']}"

        if theme == "dark":
            page.click("#tab-btn-shield")
            page.screenshot(path=str(ARTIFACTS_V3 / "popup_dark_shield_380.png"))
        else:
            page.click("#tab-btn-quick")
            page.fill("#txt-quick-test", "AWS=AKIA" "9X7K2M4P8Q1R5T3V IBAN=TR330006100519786457841326")
            page.click("#btn-quick-test")
            page.click("#tab-btn-vault")
            body_rgb = page.evaluate(
                """() => {
                    const m = getComputedStyle(document.body).backgroundColor.match(/\\d+/g);
                    return m ? m.slice(0, 3).map(Number) : [0, 0, 0];
                }"""
            )
            assert all(c > 220 for c in body_rgb), f"Expected light body background (>220), got {body_rgb}"
            page.screenshot(path=str(ARTIFACTS_V3 / "popup_light_vault_380.png"))
        ctx.close()

    # 2. Onboarding Dark 1280 (Synthetic active clearly visible)
    ctx_onb = playwright_browser.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    p_onb = ctx_onb.new_page()
    p_onb.goto(f"{static_server_url}/extension/ui/onboarding.html", wait_until="networkidle")
    p_onb.click("#btn-onb-sample")
    p_onb.click("#seg-onb-synthetic")
    p_onb.click("#btn-onb-rehydrate")
    p_onb.screenshot(path=str(ARTIFACTS_V3 / "onboarding_dark_1280.png"))
    ctx_onb.close()

    # 3. Site Desktop Dark 1440 (top + full_page)
    ctx_desk = playwright_browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
    p_desk = ctx_desk.new_page()
    p_desk.goto(f"{site_base}/index.html", wait_until="networkidle")
    p_desk.click("#btn-sample")
    assert p_desk.locator(".site-hero-proof").is_visible()
    p_desk.screenshot(path=str(ARTIFACTS_V3 / "site_desktop_dark_top_1440.png"))
    p_desk.screenshot(path=str(ARTIFACTS_V3 / "site_desktop_dark_full_1440.png"), full_page=True)
    ctx_desk.close()

    # 4. Site Mobile Dark 390: header height <= 72px
    ctx_mob = playwright_browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")
    p_mob = ctx_mob.new_page()
    p_mob.goto(f"{site_base}/index.html", wait_until="networkidle")
    header_box = p_mob.locator("header.site-header").bounding_box()
    assert header_box is not None and header_box["height"] <= 72, f"Mobile header too tall: {header_box}"
    p_mob.screenshot(path=str(ARTIFACTS_V3 / "site_mobile_dark_390.png"))
    ctx_mob.close()

    for fname in (
        "popup_dark_shield_380.png",
        "popup_light_vault_380.png",
        "onboarding_dark_1280.png",
        "site_desktop_dark_top_1440.png",
        "site_desktop_dark_full_1440.png",
        "site_mobile_dark_390.png",
    ):
        p = ARTIFACTS_V3 / fname
        assert p.exists() and p.stat().st_size > 2000, f"Missing or tiny v3 screenshot: {p}"
