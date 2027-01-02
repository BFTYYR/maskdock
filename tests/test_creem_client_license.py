"""Creem license keys: public client endpoints only, a four-way lock against other stores, and a bounded grace period.

Creem is replaced by a fake that answers in the documented shape; no test reaches the real service.
"""
import json
import re
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
RECORD_JS = (EXT_DIR / "engine" / "creem_record.js").read_text(encoding="utf-8")
PRODUCT = re.search(r'EXPECTED_PRODUCT_ID = "(prod_\w+)"', RECORD_JS).group(1)
STORE = re.search(r'EXPECTED_STORE_ID = "(sto_\w+)"', RECORD_JS).group(1)
KEY = "ABC12-DEF34-GHJ56-KLM78-NPQ90"
DAY = 24 * 60 * 60 * 1000
NOW = 1_798_900_000_000


def answer(**changes):
    body = {
        "id": "lk_1", "object": "license", "mode": "live", "product_id": PRODUCT, "store_id": STORE, "status": "active", "key": KEY,
        "activation": 1, "activation_limit": 3, "expires_at": None, "created_at": "2027-01-02T00:00:00.000Z",
        "instance": {"id": "inst_1", "object": "license-instance", "name": "MaskDock browser", "status": "active"},
    }
    return {**body, **changes}


def instance(status="active", ident="inst_1"):
    return {"id": ident, "object": "license-instance", "name": "MaskDock browser", "status": status}


@pytest.fixture()
def creem(engine_page):
    """engine_page with a fake Creem: `.replies[action] = (status, body)` or None for a dead connection; `.calls` is what was sent."""
    class Fake:
        page = engine_page
        replies: dict = {}
        calls: list = []

        def run(self, script, arg=None):
            return self.page.evaluate(
                "async ([source, arg]) => { const client = await import('/extension/creem_client.js');"
                " const record = await import('/extension/engine/creem_record.js');"
                " const entitlements = await import('/extension/engine/entitlements.js');"
                " return await (eval(source))({ client, record, entitlements }, arg); }", [script, arg])

    fake = Fake()
    fake.replies, fake.calls = {}, []

    def handle(route):
        request = route.request
        action = request.url.rsplit("/", 1)[1]
        cors = {"access-control-allow-origin": "*", "access-control-allow-headers": "content-type", "access-control-allow-methods": "POST"}
        if request.method == "OPTIONS":
            route.fulfill(status=204, headers=cors)
            return
        fake.calls.append({"url": request.url, "method": request.method, "headers": request.headers, "body": json.loads(request.post_data)})
        reply = fake.replies.get(action)
        if reply is None:
            route.abort("internetdisconnected")
            return
        route.fulfill(status=reply[0], content_type="application/json", headers=cors, body=reply[1] if isinstance(reply[1], str) else json.dumps(reply[1]))

    engine_page.route("https://api.creem.io/**", handle)
    return fake


ACTIVATE = "({ client }, [key, current, now]) => client.activateCreemKey(key, current, now)"
CONFIRM = "({ client }, [record, now]) => client.confirmCreemRecord(record, now)"
ENTITLE = "async ({ entitlements }, [record, now]) => { const e = await entitlements.resolveEntitlements({ proLicense: record }, { nowMs: now }); return [e.isPro, e.licenseCode, e.source]; }"


def activated(creem):
    creem.replies["activate"] = (200, answer())
    result = creem.run(ACTIVATE, [KEY, None, NOW])
    assert result["ok"] is True
    creem.calls.clear()
    return result["record"]


def test_activation_uses_the_public_client_endpoint_and_sends_only_the_key_and_a_label(creem):
    creem.replies["activate"] = (200, answer())
    result = creem.run(ACTIVATE, [f"  {KEY}\n", None, NOW])
    assert result["ok"] is True and result["record"]["instanceId"] == "inst_1" and result["record"]["seats"] == 3
    (call,) = creem.calls
    assert call["url"] == "https://api.creem.io/v1/client/licenses/activate" and call["method"] == "POST"
    assert call["body"] == {"key": KEY, "instance_name": "MaskDock browser"}
    assert call["headers"]["content-type"] == "application/json"
    assert not {"x-api-key", "authorization", "cookie", "referer"} & set(call["headers"])
    assert creem.run(ENTITLE, [result["record"], NOW]) == [True, "VALID", "creem"]


def test_a_valid_key_of_another_store_or_product_is_refused_and_its_device_is_given_back(creem):
    for changes in ({"store_id": "sto_someone_else"}, {"product_id": "prod_someone_else"}, {"store_id": None}, {"product_id": None}):
        creem.calls.clear()
        creem.replies.update(activate=(200, answer(**changes)), deactivate=(200, answer(**changes, instance=instance("deactivated"))))
        assert creem.run(ACTIVATE, [KEY, None, NOW]) == {"ok": False, "code": "CREEM_WRONG_PRODUCT"}, changes
        assert [call["url"].rsplit("/", 1)[1] for call in creem.calls] == ["activate", "deactivate"]
        assert creem.calls[1]["body"] == {"key": KEY, "instance_id": "inst_1"}


@pytest.mark.parametrize("changes,code", [
    ({"status": "inactive"}, "CREEM_INACTIVE"),
    ({"status": "disabled"}, "CREEM_INACTIVE"),
    ({"status": "ACTIVE"}, "CREEM_INACTIVE"),
    ({"status": "expired"}, "EXPIRED"),
    ({"expires_at": "2020-01-01T00:00:00.000Z"}, "EXPIRED"),
    ({"expires_at": "not a date"}, "EXPIRED"),
    ({"instance": None}, "CREEM_DEVICE_INACTIVE"),
    ({"instance": instance("deactivated")}, "CREEM_DEVICE_INACTIVE"),
    ({"instance": instance(ident="")}, "CREEM_DEVICE_INACTIVE"),
])
def test_every_lock_closes_on_its_own(creem, changes, code):
    creem.replies.update(activate=(200, answer(**changes)), deactivate=(200, answer()))
    assert creem.run(ACTIVATE, [KEY, None, NOW]) == {"ok": False, "code": code}


@pytest.mark.parametrize("reply,code", [
    ((404, {"error": "Not Found"}), "CREEM_NOT_FOUND"), ((400, {"error": "limit"}), "CREEM_REFUSED"), ((403, {}), "CREEM_REFUSED"),
    ((429, {}), "CREEM_UNREACHABLE"), ((500, {}), "CREEM_UNREACHABLE"), ((503, {}), "CREEM_UNREACHABLE"), (None, "CREEM_UNREACHABLE"),
    ((200, "<html>hotel wifi</html>"), "CREEM_UNREACHABLE"), ((200, []), "CREEM_BAD_ANSWER"),
])
def test_activation_without_a_usable_answer_never_unlocks(creem, reply, code):
    creem.replies["activate"] = reply
    assert creem.run(ACTIVATE, [KEY, None, NOW]) == {"ok": False, "code": code}


def test_pressing_the_button_again_confirms_this_device_instead_of_using_a_second_one(creem):
    record = activated(creem)
    creem.replies["validate"] = (200, answer())
    result = creem.run(ACTIVATE, [KEY, record, NOW + DAY])
    assert result["ok"] is True and result["record"]["validatedAt"] == NOW + DAY
    assert [(c["url"].rsplit("/", 1)[1], c["body"]) for c in creem.calls] == [("validate", {"key": KEY, "instance_id": "inst_1"})]


def test_a_refused_license_is_not_revived_by_pressing_the_button_offline(creem):
    record = {**activated(creem), "refused": "CREEM_INACTIVE"}
    creem.replies["validate"] = None
    assert creem.run(ACTIVATE, [KEY, record, NOW + DAY]) == {"ok": False, "code": "CREEM_UNREACHABLE"}


@pytest.mark.parametrize("reply", [None, (429, {}), (500, {}), (502, "<html>"), (200, "<html>hotel wifi</html>")])
def test_an_undecided_check_keeps_pro_for_thirty_days_and_not_longer(creem, reply):
    record = activated(creem)
    creem.replies["validate"] = reply
    after = creem.run(CONFIRM, [record, NOW + 8 * DAY])
    assert after == {**record, "triedAt": NOW + 8 * DAY}
    assert creem.run(ENTITLE, [after, NOW + 30 * DAY])[:2] == [True, "VALID"]
    assert creem.run(ENTITLE, [after, NOW + 30 * DAY + 1])[:2] == [False, "CREEM_STALE"]


@pytest.mark.parametrize("reply,code", [
    ((200, answer(status="disabled")), "CREEM_INACTIVE"), ((404, {}), "CREEM_NOT_FOUND"), ((400, {}), "CREEM_REFUSED"),
    ((200, answer(instance=instance(ident="inst_other"))), "CREEM_DEVICE_INACTIVE"), ((200, answer(store_id="sto_x")), "CREEM_WRONG_PRODUCT"),
])
def test_a_clear_refusal_turns_pro_off_at_once_and_a_later_yes_turns_it_back_on(creem, reply, code):
    record = activated(creem)
    creem.replies["validate"] = reply
    refused = creem.run(CONFIRM, [record, NOW + 8 * DAY])
    assert creem.run(ENTITLE, [refused, NOW + 8 * DAY])[:2] == [False, code]
    creem.replies["validate"] = (200, answer())
    again = creem.run(CONFIRM, [refused, NOW + 9 * DAY])
    assert creem.run(ENTITLE, [again, NOW + 9 * DAY])[:2] == [True, "VALID"]


def test_check_schedule_is_weekly_and_at_most_daily_while_creem_is_away(creem):
    record = activated(creem)
    due = "({ record: r }, [record, now]) => r.isCheckDue(record, now)"
    assert creem.run(due, [record, NOW + 7 * DAY - 1]) is False
    assert creem.run(due, [record, NOW + 7 * DAY]) is True
    assert creem.run(due, [{**record, "triedAt": NOW + 7 * DAY}, NOW + 8 * DAY - 1]) is False
    assert creem.run(due, [{**record, "triedAt": NOW + 7 * DAY}, NOW + 8 * DAY]) is True
    assert creem.run(due, [{**record, "refused": "CREEM_INACTIVE"}, NOW + DAY]) is True
    assert creem.run(due, [{"source": "ecdsa", "token": "MDK1.a.b"}, NOW + 99 * DAY]) is False
    assert creem.run(due, [None, NOW]) is False


def test_a_stored_record_is_checked_again_when_it_is_read(creem):
    record = activated(creem)
    for changes, code in (({"storeId": "sto_x"}, "CREEM_WRONG_PRODUCT"), ({"productId": "prod_x"}, "CREEM_WRONG_PRODUCT"), ({"instanceId": ""}, "INVALID"),
                          ({"key": "MDK1.a.b"}, "INVALID"), ({"validatedAt": NOW + DAY}, "CREEM_STALE"), ({"validatedAt": None}, "CREEM_STALE"),
                          ({"expiresAt": "2027-01-01T00:00:00Z"}, "EXPIRED")):
        assert creem.run(ENTITLE, [{**record, **changes}, NOW])[:2] == [False, code], changes


def test_key_shapes(creem):
    is_key = "({ record }, text) => record.isCreemKey(text)"
    for text in (KEY, "ABC123-XYZ456-XYZ456-XYZ456", f" {KEY} "):
        assert creem.run(is_key, text) is True, text
    for text in ("", "MDK1.abc.def", "hello", "a-b", "ABCDE-FGHIJ", f"{KEY}/../x", f"{KEY}\n{KEY}", None):
        assert creem.run(is_key, text) is False, text


def test_real_extension_activates_reloads_and_clears_a_key_under_its_own_policy(playwright_instance):
    """The unpacked extension in Chromium: its real CSP lets the license check through and blocks any other address."""
    calls = []

    def handle(route):
        calls.append((route.request.url.rsplit("/", 1)[1], json.loads(route.request.post_data)))
        route.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"}, body=json.dumps(answer()))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        context = playwright_instance.chromium.launch_persistent_context(
            profile, channel="chromium", headless=True, locale="en-US", args=[f"--disable-extensions-except={EXT_DIR}", f"--load-extension={EXT_DIR}"])
        try:
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
            context.route("https://api.creem.io/**", handle)
            page = context.new_page()
            page.goto(f"chrome-extension://{worker.url.split('/')[2]}/ui/options.html")
            page.click("#nav-license")
            page.fill("#txt-license", KEY)
            page.click("#btn-verify-license")
            page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Pro Active')")
            assert page.locator("#license-summary").inner_text() == "Plan: pro · Seats: 3 · Expires: never"
            assert calls == [("activate", {"key": KEY, "instance_name": "MaskDock browser"})]

            assert page.evaluate("() => fetch('https://example.com/').then(() => 'open', () => 'blocked')") == "blocked"
            background = "() => new Promise((done) => chrome.runtime.sendMessage({ type: 'GET_ENTITLEMENTS' }, (r) => done([r.entitlements.isPro, r.entitlements.source])))"
            assert page.evaluate(background) == [True, "creem"]

            page.reload()
            page.click("#nav-license")
            page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Pro Active')")
            assert len(calls) == 1  # a reload asks nobody
            page.click("#btn-clear-license")
            page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Free')")
            page.wait_for_timeout(200)
            assert calls[1:] == [("deactivate", {"key": KEY, "instance_id": "inst_1"})]
            assert page.evaluate(background) == [False, "free"]
        finally:
            context.close()
