import functools
import http.server
import re
import socketserver
import sys
import threading
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

from build_site import build_index_html, build_site  # noqa: E402


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def dist_site_server():
    site_dir = build_site()
    handler = functools.partial(_QuietHandler, directory=str(site_dir))
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield site_dir, f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


WCAG_AND_RADIUS_AUDIT_JS = """() => {
  function parseColor(str) {
    const m = str.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
    if (!m) return { r: 0, g: 0, b: 0, a: 0 };
    return {
      r: Number(m[1]),
      g: Number(m[2]),
      b: Number(m[3]),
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
    if (acc.a === 0) acc = { r: 248, g: 250, b: 252, a: 1 };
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
    const l1 = relLum(c1);
    const l2 = relLum(c2);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  const failures = [];
  const els = document.querySelectorAll('h1, h2, h3, p, a, button, label, span, li, .md-stat-num, .md-stat-label, .md-pill, .md-footer-trust');
  for (const el of els) {
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || el.hidden) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    // Skip elements that only wrap other elements without direct text
    const directText = Array.from(el.childNodes)
      .filter((n) => n.nodeType === 3)
      .map((n) => n.textContent.trim())
      .join('');
    if (!directText) continue;

    const fg = parseColor(style.color);
    const bg = effectiveBg(el);
    const ratio = contrastRatio(fg.a < 1 ? blend(fg, bg) : fg, bg);
    const fontSize = parseFloat(style.fontSize) || 14;
    const isLarge = fontSize >= 24 || (fontSize >= 18.66 && Number(style.fontWeight) >= 700);
    const minRatio = isLarge ? 3.0 : 4.5;
    if (ratio < minRatio) {
      failures.push({
        tag: el.tagName,
        id: el.id || '',
        cls: el.className || '',
        text: directText.slice(0, 30),
        ratio: Number(ratio.toFixed(2)),
        minRatio,
      });
    }
  }

  // Concentric radius check: nested .md-btn / .md-input / .md-stat-box <= .md-card radius
  const card = document.querySelector('.md-card');
  const inner = document.querySelector('.md-card .md-btn, .md-card .md-input, .md-card .md-stat-box');
  const rOut = card ? parseFloat(getComputedStyle(card).borderTopLeftRadius) : 14;
  const rIn = inner ? parseFloat(getComputedStyle(inner).borderTopLeftRadius) : 8;
  const overflow = document.documentElement.scrollWidth > window.innerWidth;

  return { failures, rOut, rIn, overflow };
}"""


def test_dist_site_policy_and_zero_404(dist_site_server, playwright_browser):
    site_dir, base_url = dist_site_server

    # Static safety checks on dist/site
    for f in sorted(site_dir.rglob("*")):
        if f.is_file() and f.suffix in {".html", ".js"}:
            txt = f.read_text(encoding="utf-8")
            assert not re.search(r"\binnerHTML\b", txt), f"innerHTML in {f}"
            assert not re.search(r"\bouterHTML\b", txt), f"outerHTML in {f}"
            assert not re.search(r"\beval\s*\(", txt), f"eval in {f}"
            assert not re.search(r"\bonclick\s*=", txt, re.IGNORECASE), f"inline onclick in {f}"

    for page_name in ("index.html", "privacy.html", "terms.html", "refund.html"):
        context = playwright_browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        failed_requests = []
        console_errors = []

        page.on("response", lambda r, failed_requests=failed_requests: failed_requests.append((r.status, r.url)) if r.status >= 400 else None)
        page.on("requestfailed", lambda r, failed_requests=failed_requests: failed_requests.append(("FAILED", r.url)))
        page.on("console", lambda m, console_errors=console_errors: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e, console_errors=console_errors: console_errors.append(str(e)))

        resp = page.goto(f"{base_url}/{page_name}", wait_until="networkidle")
        assert resp.status == 200
        assert failed_requests == [], f"Failed requests on {page_name}: {failed_requests}"
        assert console_errors == [], f"Console errors on {page_name}: {console_errors}"
        context.close()


def test_dist_site_live_playground_and_docx_airlock(dist_site_server, playwright_browser, tmp_path, unlock_pro):
    _, base_url = dist_site_server
    context = playwright_browser.new_context(viewport={"width": 1280, "height": 800}, service_workers="block")
    unlock_pro(context)  # own .docx upload is a Pro feature
    page = context.new_page()
    page.goto(f"{base_url}/index.html", wait_until="networkidle")
    page.wait_for_function("() => document.documentElement.dataset.plan === 'pro'")

    page.click("#btn-sample")
    masked = page.locator("#out-masked").text_content()
    assert "AKIA" "9X7K2M4P8Q1R5T3V" not in masked
    assert "[[MD_AWS_KEY_01]]" in masked

    page.click("#btn-rehydrate")
    restored = page.locator("#out-rehydrated").text_content()
    assert "AKIA" "9X7K2M4P8Q1R5T3V" in restored
    assert "TR330006100519786457841326" in restored

    docx_path = tmp_path / "site_test.docx"
    with zipfile.ZipFile(docx_path, "w") as zf:
        zf.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>')
        zf.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>IBAN TR330006100519786457841326</w:t></w:r></w:p></w:body></w:document>")

    page.set_input_files("#inp-file", str(docx_path))
    page.wait_for_function("() => !document.getElementById('out-file').hidden")
    out_file_text = page.locator("#out-file").text_content()
    assert "[REDACTED]" in out_file_text
    assert page.locator("#lnk-download").is_visible()
    context.close()


@pytest.mark.parametrize(
    "target,width,height,theme",
    [
        ("ext:popup.html", 360, 620, "light"),
        ("ext:popup.html", 360, 620, "dark"),
        ("ext:options.html", 1024, 800, "light"),
        ("ext:options.html", 1024, 800, "dark"),
        ("ext:options.html", 390, 844, "light"),
        ("ext:options.html", 390, 844, "dark"),
        ("site:index.html", 1440, 900, "light"),
        ("site:index.html", 1440, 900, "dark"),
        ("site:index.html", 390, 844, "light"),
        ("site:index.html", 390, 844, "dark"),
    ],
)
def test_wcag_aa_contrast_concentric_radius_and_no_overflow(
    target, width, height, theme, playwright_browser, static_server_url, dist_site_server
):
    _, site_base = dist_site_server
    if target.startswith("ext:"):
        url = f"{static_server_url}/extension/ui/{target.split(':', 1)[1]}"
    else:
        url = f"{site_base}/{target.split(':', 1)[1]}"

    context = playwright_browser.new_context(
        viewport={"width": width, "height": height},
        color_scheme=theme,
    )
    page = context.new_page()
    page.goto(url, wait_until="networkidle")
    audit = page.evaluate(WCAG_AND_RADIUS_AUDIT_JS)
    context.close()

    assert audit["overflow"] is False, f"Horizontal overflow on {target} ({theme} {width}x{height})"
    assert audit["rIn"] <= audit["rOut"], f"Concentric radius violated: R_in={audit['rIn']} > R_out={audit['rOut']}"
    assert audit["failures"] == [], f"WCAG AA contrast failures on {target} ({theme} {width}x{height}): {audit['failures']}"


def test_site_sells_only_free_and_the_one_time_pro():
    """A $7 per-seat plan was shown but never sold: store reviewers compare the site with the listing."""
    out = build_site(checkout_url="https://pay.example/pro")
    for name in ("index.html", "terms.html", "refund.html", "privacy.html"):
        page = (out / name).read_text(encoding="utf-8")
        assert set(re.findall(r"\$\d+(?:\.\d+)?", page)) <= {"$0", "$19"}, name
        assert not re.search(r"7\s*/\s*(?:seat|month)|/\s*(?:seat|month|mo)\b|per seat|team plan|cta-team|team-dialog|subscriptions? can be", page, re.IGNORECASE), name
        assert "{{" not in page, name
    index = (out / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'class="site-price">(\$\d+)', index) == ["$0", "$19"]
    assert index.count("Team / multi-seat license? Contact") == 1
    assert "team" not in (out / "playground.js").read_text(encoding="utf-8").lower()
    build_site()  # leave the default build behind for the other tests


def test_install_and_pro_buttons_never_share_the_payment_page(monkeypatch):
    monkeypatch.delenv("SITE_BASE_URL", raising=False)
    waiting = build_index_html(checkout_url="")
    assert '<a id="cta-hero-primary" class="md-btn" href="#playground"' in waiting
    assert '<button type="button" id="cta-pro"' in waiting
    assert "Get Pro Lifetime — $19" in waiting and "CWS Review Pending" in waiting
    assert "255/255 automated tests pass" in waiting and "172/172" not in waiting
    assert "reg. $19" not in waiting and "normal $19" not in waiting
    assert 'id="nav-pricing"' not in waiting and 'id="cta-nav-install"' in waiting
    assert "Coming Soon" not in waiting and "Opening Soon" not in waiting
    assert "polar.sh" not in waiting
    assert 'rel="canonical"' not in waiting
    for legal_page in ("./privacy.html", "./terms.html", "./refund.html"):
        assert f'href="{legal_page}"' in waiting
    monkeypatch.setenv("SITE_BASE_URL", "https://maskdock.bftyyr.com/")
    canonical_html = build_index_html()
    assert '<link rel="canonical" href="https://maskdock.bftyyr.com/">' in canonical_html
    live = build_index_html(
        checkout_url="https://buy.polar.sh/test-pro",
        store_url="https://store.example/md",
    )
    assert '<a id="cta-hero-primary" class="md-btn" href="#playground"' in live
    assert 'id="cta-store" class="site-link" href="https://store.example/md"' in live
    assert '<a id="cta-pro" class="md-btn md-btn-safe" href="https://buy.polar.sh/test-pro"' in live
    assert live.count('href="https://buy.polar.sh/test-pro"') == 1
