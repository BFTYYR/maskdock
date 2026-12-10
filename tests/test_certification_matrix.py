"""Release certification on the SHIPPED site build (dist/site): masking, unmasking, zero network, offline, offline licence, checkout link.

Runs at phone (390x844) and desktop (1440x900). Everything stays on localhost; the licence key is a throwaway P-256 key
(conftest.test_license), never anything under secrets/.
"""
import functools
import http.server
import re
import shutil
import socketserver
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build_site  # noqa: E402

VIEWPORTS = [(390, 844), (1440, 900)]

# Turkish + English sensitive values, each with the exact text that must never survive masking.
SECRETS = {
    "iban": "TR330006100519786457841326",
    "tckn": "10000000146",
    "email": "ayse.yilmaz@sirket-ornek.com",
    "api_key": "sk-" "proj-Ab3dE5gH7jK9mN1pQ3rS5tU7vW9xY1zA3bC5dE7f",
    "phone": "+90 532 123 45 67",
    "card": "4111 1111 1111 1111",
    "email_en": "john.doe@acme-example.org",
}
# Substrings that identify each value inside the text (the card and phone are compared digit-only below).
NEEDLES = {
    "iban": "TR3300061005",
    "tckn": "10000000146",
    "email": "ayse.yilmaz@",
    "api_key": "sk-proj-Ab3dE5",
    "phone": "532 123 45 67",
    "card": "4111 1111 1111 1111",
    "email_en": "john.doe@",
}
PROMPT = (
    "Merhaba, IBAN'ım {iban}, TCKN {tckn}, e-posta {email}, telefon {phone}. "
    "Please charge card {card} and call me; my backup mail is {email_en}. API key: {api_key}"
).format(**SECRETS)


def _serve(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a, **k: None
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


@pytest.fixture(scope="module")
def shipped_site():
    build_site.build_site()
    httpd, url = _serve(build_site.DIST_SITE)
    yield url
    httpd.shutdown()
    httpd.server_close()


def _open(browser, url, width, height, **context_args):
    context = browser.new_context(viewport={"width": width, "height": height}, service_workers="allow", **context_args)
    page = context.new_page()
    problems, requests = [], []
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.goto(url, wait_until="networkidle")
    return context, page, problems, requests


def _mask_and_rehydrate(page):
    page.fill("#txt-input", PROMPT)
    page.click("#btn-mask")
    page.wait_for_function("document.querySelector('#out-masked').textContent.trim().length > 20")
    masked = page.inner_text("#out-masked")
    page.fill("#txt-reply", masked)
    page.click("#btn-rehydrate")
    page.wait_for_function("document.querySelector('#out-rehydrated').textContent.trim().length > 20")
    return masked, page.inner_text("#out-rehydrated")


def _assert_fully_masked(masked, restored):
    for name, needle in NEEDLES.items():
        assert needle not in masked, f"{name} leaked into the masked output"
    digits = re.sub(r"\D", "", masked)
    assert "4111111111111111" not in digits and "10000000146" not in digits
    for name, needle in NEEDLES.items():
        assert needle in restored, f"{name} was not restored by unmask"


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_masks_all_sensitive_values_and_unmasks_with_zero_network(playwright_browser, shipped_site, width, height):
    context, page, problems, requests = _open(playwright_browser, shipped_site + "/index.html", width, height)
    page.evaluate("() => navigator.serviceWorker ? navigator.serviceWorker.ready.then(() => 0) : 0")
    page.wait_for_timeout(500)
    baseline = len(requests)
    masked, restored = _mask_and_rehydrate(page)
    overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
    foreign = [u for u in requests if not u.startswith(shipped_site) and not u.startswith(("data:", "blob:"))]
    after_load = requests[baseline:]
    context.close()
    _assert_fully_masked(masked, restored)
    assert after_load == [], f"masking/unmasking made network requests: {after_load}"
    assert foreign == [], f"requests left the origin: {foreign}"
    assert problems == [] and overflow is False


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_masking_still_works_fully_offline(playwright_browser, shipped_site, width, height):
    context, page, problems, _requests = _open(playwright_browser, shipped_site + "/index.html", width, height)
    page.evaluate("() => navigator.serviceWorker.ready.then(() => 0)")
    page.wait_for_timeout(800)
    context.set_offline(True)
    page.reload(wait_until="domcontentloaded")  # served by the service worker precache while offline
    masked, restored = _mask_and_rehydrate(page)
    context.close()
    _assert_fully_masked(masked, restored)
    assert problems == []


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_offline_license_flow_valid_unlocks_and_forged_or_broken_is_refused(
        playwright_browser, shipped_site, test_license, width, height):
    verifier_js, good_token = test_license
    context = playwright_browser.new_context(viewport={"width": width, "height": height}, service_workers="block")
    context.route("**/engine/license_verifier.js",
                  lambda route: route.fulfill(status=200, content_type="text/javascript", body=verifier_js))
    page = context.new_page()
    problems = []
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto(shipped_site + "/index.html", wait_until="networkidle")
    assert page.evaluate("document.documentElement.dataset.plan") == "free"

    def try_token(token):
        page.click("#btn-license-open")
        page.fill("#inp-license", token)
        page.click("#btn-license-verify")
        page.wait_for_function("document.querySelector('#license-result').textContent.trim().length > 0")
        result = page.inner_text("#license-result")
        plan = page.evaluate("document.documentElement.dataset.plan")
        page.evaluate("document.querySelector('#license-dialog').close()")
        return result, plan

    payload, signature = good_token.split(".")
    broken = {
        "garbage": "not-a-token",
        "unsigned": payload + ".",
        "tampered_payload": payload[:-2] + ("AA" if not payload.endswith("AA") else "BB") + "." + signature,
        "bad_signature": payload + "." + signature[:-4] + "AAAA",
    }
    for name, token in broken.items():
        result, plan = try_token(token)
        assert plan == "free", f"{name} must not unlock Pro"
        assert result, f"{name} must show a refusal message"
    refusal = try_token(broken["garbage"])[0]
    result, plan = try_token(good_token)
    context.close()
    assert plan == "pro" and result != refusal
    assert problems == []


@pytest.mark.parametrize("width,height", VIEWPORTS)
def test_checkout_link_is_never_dead_and_is_clean_when_configured(playwright_browser, shipped_site, tmp_path, width, height):
    for label, checkout, expect_link in (("empty", "", False), ("creem", "https://creem.io/payment/prod_test123", True)):
        site = tmp_path / label
        shutil.copytree(build_site.DIST_SITE, site)
        (site / "index.html").write_text(build_site.build_index_html(checkout_url=checkout, precache=0), encoding="utf-8")
        httpd, url = _serve(site)
        context, page, problems, _ = _open(playwright_browser, url + "/index.html", width, height)
        kind = page.evaluate("document.querySelector('#cta-pro').tagName")
        attrs = page.evaluate("""() => { const e = document.querySelector('#cta-pro');
            return { href: e.getAttribute('href'), target: e.getAttribute('target'), rel: e.getAttribute('rel') }; }""")
        dead = page.evaluate("[...document.querySelectorAll('a[href]')].filter(a => ['#', ''].includes(a.getAttribute('href').trim())).length")
        if expect_link:
            assert kind == "A" and attrs["href"] == checkout
            assert attrs["target"] == "_blank" and set(attrs["rel"].split()) >= {"noopener", "noreferrer"}
        else:
            assert kind == "BUTTON" and attrs["href"] is None  # no link at all, so no '#'-style dead link
            page.click("#cta-pro")
            assert page.evaluate("document.querySelector('#license-dialog').open") is True
        assert dead == 0
        assert problems == []
        context.close()
        httpd.shutdown()
        httpd.server_close()
    with pytest.raises(ValueError):
        build_site.build_index_html(checkout_url="http://insecure.example/pay")


def test_formatted_phone_numbers_are_masked_without_eating_dates_or_amounts(engine_page):
    verdict = engine_page.evaluate(
        """async () => {
            const r = await import('/extension/engine/redactor.js');
            const phones = ['+90 532 123 45 67', '+90 (532) 123-45-67', '0532 123 45 67', '05321234567', '+905321234567',
                            '+44 20 7946 0958', '+1 415-555-0132'];
            const keep = ['Tarih 2026-12-07 14:30, sipariş 12345, tutar 1.234,56 TL', 'Version 1.2.3, port 8080, oda 05 kat 3'];
            return {
                masked: phones.map((p) => r.redact('Ara: ' + p + ' lütfen').maskedText.includes(p)),
                kept: keep.map((k) => r.redact(k).maskedText === k),
            };
        }"""
    )
    assert verdict["masked"] == [False] * 7, verdict
    assert verdict["kept"] == [True, True], verdict
