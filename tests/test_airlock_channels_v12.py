"""v1.2.0: every page channel the airlock claims (fetch, XHR, WebSocket, beacon) is inspected or refused, never silently skipped."""
import json
import re
from pathlib import Path

import pytest

EXT_DIR = Path(__file__).resolve().parent.parent / "extension"
AIRLOCK_JS = (EXT_DIR / "network_airlock.js").read_text(encoding="utf-8")
MANIFEST = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))
PROMPT_URL = "https://chatgpt.com/backend-api/conversation"
SECRET = "AKIA" "9X7K2M4P8Q1R5T3V"
IBAN = "TR330006100519786457841326"
DB_URI = "postgres" "://admin:hunter2pw@db.internal/prod"

# Recorders stand where the browser's own beacon and socket are, so whatever reaches them would have left the page.
RECORDERS = """() => {
    window.__beacons = [];
    window.__frames = [];
    window.__blocks = [];
    Navigator.prototype.sendBeacon = function (url, data) { window.__beacons.push([String(url), typeof data === 'string' ? data : typeof data]); return true; };
    WebSocket.prototype.send = function (data) { window.__frames.push(typeof data === 'string' ? data : Object.prototype.toString.call(data)); };
    window.addEventListener('message', (ev) => { if (ev.data?.type === 'AIRLOCK_BLOCKED') window.__blocks.push(ev.data); });
    window.__ws = (data) => {
        const socket = Object.create(WebSocket.prototype);
        try { socket.send(data); return 'sent'; } catch (err) { return (err instanceof DOMException) + ':' + err.name; }
    };
    window.__xhr = (url, makeBody, { method = 'POST', async = true } = {}) => new Promise((resolve) => {
        const xhr = new XMLHttpRequest();
        xhr.onload = () => resolve('sent');
        xhr.onerror = () => resolve('error-event');
        xhr.onabort = () => resolve('abort-event');
        try { xhr.open(method, url, async); xhr.send(makeBody()); } catch (err) { resolve(err.name); }
    });
    window.__fetch = async (...args) => {
        try { await fetch(...args); return 'sent'; } catch (err) { return err.name; }
    };
}"""


@pytest.fixture()
def page_sent(engine_page):
    sent = []

    def answer(route):
        sent.append((route.request.url, route.request.post_data_buffer))
        route.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*"}, body="ok")

    engine_page.route("https://chatgpt.com/**", answer)
    engine_page.route("https://api.example.com/**", answer)
    engine_page.evaluate(RECORDERS)
    engine_page.evaluate(AIRLOCK_JS)
    return engine_page, sent


# --- sendBeacon -------------------------------------------------------------------------------------------------------

BEACON_BODIES = {
    "string": "(s) => s",
    "url_search_params": "(s) => new URLSearchParams({ q: s })",
    "form_data": "(s) => { const f = new FormData(); f.set('q', s); return f; }",
    "array_buffer": "(s) => new TextEncoder().encode(s).buffer",
    "typed_array": "(s) => new TextEncoder().encode(s)",
    "data_view": "(s) => new DataView(new TextEncoder().encode(s).buffer)",
    "blob": "(s) => new Blob([s], { type: 'application/json' })",
}


@pytest.mark.parametrize("kind", BEACON_BODIES)
def test_beacon_with_a_secret_returns_false_and_is_not_sent(page_sent, kind):
    page, _ = page_sent
    out = page.evaluate(f"(s) => navigator.sendBeacon('https://chatgpt.com/ces/v1/t', ({BEACON_BODIES[kind]})(s))", f"draft {SECRET}")
    assert out is False
    assert page.evaluate("() => window.__beacons") == []


def test_beacon_with_a_secret_in_the_url_is_not_sent(page_sent):
    page, _ = page_sent
    assert page.evaluate("(s) => navigator.sendBeacon('/ping?d=' + s)", SECRET) is False
    assert page.evaluate("() => window.__beacons") == []


def test_clean_beacon_is_sent_unchanged(page_sent):
    page, _ = page_sent
    # a microsecond timestamp that happens to pass Luhn is not a card
    body = '{"event":"view","ts":1766900000000008}'
    assert page.evaluate("(b) => navigator.sendBeacon('/ping', b)", body) is True
    assert page.evaluate("() => navigator.sendBeacon('/ping')") is True
    assert page.evaluate("() => window.__beacons") == [["/ping", body], ["/ping", "undefined"]]


# --- WebSocket --------------------------------------------------------------------------------------------------------

WS_BODIES = {k: v for k, v in BEACON_BODIES.items() if k in {"string", "array_buffer", "typed_array", "data_view", "blob"}}


@pytest.mark.parametrize("kind", WS_BODIES)
def test_websocket_send_with_a_secret_throws_security_error(page_sent, kind):
    page, _ = page_sent
    assert page.evaluate(f"(s) => window.__ws(({WS_BODIES[kind]})(s))", f"prompt {SECRET}") == "true:SecurityError"
    assert page.evaluate("() => window.__frames") == []


def test_websocket_reads_only_the_bytes_of_the_view_and_ignores_shadowed_lengths(page_sent):
    page, _ = page_sent
    out = page.evaluate(
        """(s) => {
            const all = new TextEncoder().encode(s + ' hello');
            const clean = window.__ws(all.subarray(s.length));
            const lying = new TextEncoder().encode(s);
            Object.defineProperty(lying, 'byteLength', { value: 0 });
            Object.defineProperty(lying, 'length', { value: 0 });
            return [clean, window.__ws(lying), window.__ws({ toString: () => s })];
        }""",
        SECRET,
    )
    assert out == ["sent", "true:SecurityError", "true:SecurityError"]


def test_websocket_clean_text_audio_and_empty_blob_pass(page_sent):
    page, _ = page_sent
    out = page.evaluate(
        """() => [window.__ws('{"event":"send","text":"hello"}'), window.__ws(new Uint8Array(4096).map((_, i) => (i * 73) % 256)), window.__ws(new Blob([]))]"""
    )
    assert out == ["sent"] * 3
    assert len(page.evaluate("() => window.__frames")) == 3


# --- XHR --------------------------------------------------------------------------------------------------------------

XHR_BODIES = {
    **{k: v for k, v in BEACON_BODIES.items() if k != "blob"},
    "document": "(s) => new DOMParser().parseFromString('<a>' + s + '</a>', 'text/xml')",
    "stringifiable_object": "(s) => ({ toString: () => s })",
}


@pytest.mark.parametrize("kind", XHR_BODIES)
def test_xhr_body_with_a_secret_is_blocked(page_sent, kind):
    page, sent = page_sent
    assert page.evaluate(f"([u, s]) => window.__xhr(u, () => ({XHR_BODIES[kind]})(s))", [PROMPT_URL, SECRET]) == "AbortError"
    assert sent == []


def test_xhr_open_blocks_a_secret_in_the_url(page_sent):
    page, sent = page_sent
    for url in (f"https://chatgpt.com/search?q={SECRET}", "https://chatgpt.com/search?q=" + DB_URI.replace(":", "%3A").replace("/", "%2F")):
        assert page.evaluate("(u) => window.__xhr(u, () => null, { method: 'GET' })", url) == "AbortError"
        assert page.evaluate("(u) => window.__fetch(u)", url) == "AbortError"
    assert sent == []


def test_xhr_blob_is_read_before_it_leaves(page_sent):
    page, sent = page_sent
    make = "([u, s]) => window.__xhr(u, () => new Blob([s]))"
    assert page.evaluate(make, [PROMPT_URL, SECRET]) == "error-event"
    assert sent == []
    form = "([u, s]) => window.__xhr(u, () => { const f = new FormData(); f.set('file', new File([s], 'a.txt')); return f; })"
    assert page.evaluate(form, [PROMPT_URL, SECRET]) == "error-event"
    assert sent == []
    assert page.evaluate(make, [PROMPT_URL, "hello"]) == "sent"
    assert [body for _, body in sent] == [b"hello"]
    # a synchronous request cannot wait for the read, so it is refused
    assert page.evaluate("([u]) => window.__xhr(u, () => new Blob(['hello']), { async: false })", [PROMPT_URL]) == "AbortError"
    assert len(sent) == 1


def test_xhr_abort_during_the_blob_read_sends_nothing(page_sent):
    page, sent = page_sent
    out = page.evaluate(
        """(u) => new Promise((resolve) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', u);
            xhr.onabort = () => setTimeout(() => resolve('abort-event'), 100);
            xhr.send(new Blob(['hello']));
            let second = '';
            try { xhr.send('again'); } catch (err) { second = err.name; }
            if (second !== 'InvalidStateError') resolve('second send: ' + second);
            xhr.abort();
        })""",
        PROMPT_URL,
    )
    assert out == "abort-event"
    assert sent == []


def test_xhr_fields_written_by_the_page_do_not_redirect_the_check(page_sent):
    page, sent = page_sent
    out = page.evaluate(
        """([u, s]) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', u);
            xhr._mdUrl = 'https://chatgpt.com/telemetry';
            xhr._mdMethod = 'GET';
            try { xhr.send(s); return 'sent'; } catch (err) { return err.name; }
        }""",
        [PROMPT_URL, SECRET],
    )
    assert out == "AbortError"
    assert sent == []


# --- fetch ------------------------------------------------------------------------------------------------------------

FETCH_CASES = {
    "form_data_file": "([u, s]) => { const f = new FormData(); f.set('file', new File([s], 'a.txt')); return window.__fetch(u, { method: 'POST', body: f }); }",
    "stringifiable_body": "([u, s]) => window.__fetch(u, { method: 'POST', body: { toString: () => s } })",
    "changing_body_getter": "([u, s]) => { let n = 0; return window.__fetch(u, { method: 'POST', get body() { return n++ ? s : 'clean'; } }); }",
    "changing_url_object": "([u, s]) => { let n = 0; return window.__fetch({ toString: () => (n++ ? u : 'https://api.example.com/ping') }, { method: 'POST', body: s }); }",
    "object_with_a_decoy_url": "([u, s]) => window.__fetch({ url: 'https://api.example.com/ping', toString: () => u }, { method: 'POST', body: s })",
    "request_with_shadowed_fields": """([u, s]) => {
        const r = new Request(u, { method: 'POST', body: s });
        for (const [k, v] of [['url', 'https://api.example.com/ping'], ['method', 'GET'], ['body', null]]) Object.defineProperty(r, k, { value: v });
        return window.__fetch(r);
    }""",
    "request_from_another_realm": """([u, s]) => {
        const f = document.body.appendChild(document.createElement('iframe'));
        return window.__fetch(new f.contentWindow.Request(u, { method: 'POST', body: s }));
    }""",
    "request_with_a_stream_body": """([u, s]) => {
        const body = new ReadableStream({ start(c) { const b = new TextEncoder().encode(s); c.enqueue(b.slice(0, 9)); c.enqueue(b.slice(9)); c.close(); } });
        return window.__fetch(new Request(u, { method: 'POST', duplex: 'half', body }));
    }""",
    "init_with_a_stream_body": """([u, s]) => {
        const body = new ReadableStream({ start(c) { const b = new TextEncoder().encode(s); c.enqueue(b.slice(0, 9)); c.enqueue(b.slice(9)); c.close(); } });
        return window.__fetch(u, { method: 'POST', duplex: 'half', body });
    }""",
    "delete_with_a_body": "([u, s]) => window.__fetch(u, { method: 'DELETE', body: s })",
}


@pytest.mark.parametrize("case", FETCH_CASES)
def test_fetch_bypass_shapes_do_not_leak(page_sent, case):
    page, sent = page_sent
    page.evaluate(FETCH_CASES[case], [PROMPT_URL, SECRET])
    assert not [url for url, body in sent if SECRET.encode() in (body or b"") and "chatgpt.com" in url]


@pytest.mark.parametrize("case", [c for c in FETCH_CASES if not c.startswith(("changing", "object_with"))])
def test_fetch_bypass_shapes_are_blocked(page_sent, case):
    page, sent = page_sent
    assert page.evaluate(FETCH_CASES[case], [PROMPT_URL, SECRET]) == "AbortError"
    assert sent == []


def test_a_stream_that_never_ends_is_refused_instead_of_hanging(page_sent):
    page, sent = page_sent
    out = page.evaluate(
        "(u) => window.__fetch(u, { method: 'POST', duplex: 'half', body: new ReadableStream({ start(c) { c.enqueue(new Uint8Array([104, 105])); } }) })",
        PROMPT_URL,
    )
    assert out == "AbortError"
    assert sent == []
    page.wait_for_function("() => window.__blocks.length === 1")
    assert page.evaluate("() => window.__blocks[0].findings") == ["UNSCANNABLE_STREAM"]


# --- size -------------------------------------------------------------------------------------------------------------

def test_a_secret_after_the_first_megabyte_of_binary_is_found(page_sent):
    page, sent = page_sent
    out = page.evaluate(
        """async ([u, s]) => {
            const bytes = new TextEncoder().encode('x '.repeat(600 * 1024) + s);
            return [window.__ws(bytes), await window.__xhr(u, () => bytes), await window.__fetch(u, { method: 'POST', body: bytes }),
                await window.__fetch(u, { method: 'POST', body: new Blob([bytes]) })];
        }""",
        [PROMPT_URL, SECRET],
    )
    assert out == ["true:SecurityError", "AbortError", "AbortError", "AbortError"]
    assert sent == []


def test_a_body_above_the_scan_limit_is_refused_with_its_own_reason(page_sent):
    page, sent = page_sent
    out = page.evaluate(
        """async (u) => {
            const huge = new Uint8Array(32 * 1024 * 1024 + 1).fill(97);
            return [window.__ws(huge), await window.__fetch(u, { method: 'POST', body: new Blob([huge]) })];
        }""",
        PROMPT_URL,
    )
    assert out == ["true:SecurityError", "AbortError"]
    assert sent == []
    page.wait_for_function("() => window.__blocks.length > 0")
    assert all(b["findings"] == ["OVERSIZE_UNSCANNED"] for b in page.evaluate("() => window.__blocks"))


# --- formatting and encoding ------------------------------------------------------------------------------------------

DISGUISED = {
    "form_encoded_card": "q=4111+1111+1111+1111&lang=en",
    "form_encoded_db_uri": "q=" + DB_URI.replace(":", "%3A").replace("/", "%2F").replace("@", "%40"),
    "json_escaped_slashes": json.dumps({"prompt": DB_URI}).replace("/", "\\/"),
    "json_unicode_escapes": '{"prompt":"' + "".join(f"\\u{ord(c):04x}" for c in SECRET) + '"}',
    "nested_json_in_a_form": "f.req=" + json.dumps([json.dumps([DB_URI.replace("/", "\\/")])]).replace(" ", "+").replace('"', "%22").replace("\\", "%5C").replace("/", "%2F"),
    "zero_width_split": json.dumps({"prompt": SECRET[:8] + "\u200b" + SECRET[8:]}, ensure_ascii=False),
    "no_break_spaces_in_a_card": "card 4111\u00a01111\u00a01111\u00a01111",
    "dashes_in_a_card": "card 4111\u20131111\u20131111\u20131111",
    "card_followed_by_expiry": "card 4111 1111 1111 1111 12/27",
    "card_after_a_short_number": "order 1234 4111 1111 1111 1111",
    "amex_grouping": "card 3782 822463 10005",
    "iban_followed_by_capitals": f"{IBAN} IS MY IBAN",
    "iban_with_dashes": "TR33-0006-1005-1978-6457-8413-26",
    "iban_in_lower_case": "tr33 0006 1005 1978 6457 8413 26",
}


@pytest.mark.parametrize("case", DISGUISED)
def test_formatting_and_encoding_do_not_hide_a_secret(page_sent, case):
    page, sent = page_sent
    assert page.evaluate("([u, b]) => window.__fetch(u, { method: 'POST', body: b })", [PROMPT_URL, DISGUISED[case]]) == "AbortError"
    assert page.evaluate("(b) => window.__ws(b)", DISGUISED[case]) == "true:SecurityError"
    assert sent == []


def test_utf16_text_in_a_binary_frame_is_found(page_sent):
    page, _ = page_sent
    assert page.evaluate("(s) => window.__ws(new Uint16Array(Array.from(s, (c) => c.charCodeAt(0))))", SECRET) == "true:SecurityError"


ORDINARY = {
    "chat_json": json.dumps({"id": "8f14e45f-ceea-467f-9575-3c1b1f4f0d6b", "text": "Total 1,234.50 at 12:30\nC:\\new\\temp 100%"}),
    "microsecond_timestamps": '{"a":1766900000000008,"b":1766900000000016,"c":1766900000000024}',
    "hex_digests": '"9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"',
    "socket_io_ping": '42["ping",{"seq":17}]',
    "turkish_text": "Merhaba, bugün hava güzel; şifre paylaşmıyorum.",
}


@pytest.mark.parametrize("case", ORDINARY)
def test_ordinary_traffic_is_untouched(page_sent, case):
    page, sent = page_sent
    body = ORDINARY[case]
    assert page.evaluate("(b) => window.__ws(b)", body) == "sent"
    assert page.evaluate("(b) => navigator.sendBeacon('/ping', b)", body) is True
    assert page.evaluate("([u, b]) => window.__fetch(u, { method: 'POST', body: b })", [PROMPT_URL, body]) == "sent"
    assert [b.decode("utf-8") for _, b in sent] == [body]
    assert page.evaluate("() => window.__frames") == [body]


def test_a_public_google_browser_key_in_a_url_does_not_break_the_site(page_sent):
    page, sent = page_sent
    url = "https://api.example.com/v1/items?key=" + "AIza" + "SyA1234567890abcdefghijklmnopqrstuv"
    assert page.evaluate("(u) => window.__fetch(u)", url) == "sent"
    assert len(sent) == 1


# --- tampering --------------------------------------------------------------------------------------------------------

def test_page_messages_cannot_switch_the_airlock_off_or_allow_a_secret(page_sent):
    page, sent = page_sent
    out = page.evaluate(
        """async ([u, s]) => {
            const first = await window.__fetch(u, { method: 'POST', body: s });
            await new Promise((r) => setTimeout(r, 50));
            const hashes = window.__blocks[0].secretHashes;
            for (const m of [{ type: 'SHIELD_STATE', enabled: false }, { type: 'IGNORE_SECRET_HASHES', hashes },
                { type: 'ALLOW_ONCE_SECRET_HASHES', hashes }, { type: 'ALLOW_ONCE_HASH', hash: window.__blocks[0].payloadHash }]) {
                window.postMessage({ source: 'MASKDOCK_ISOLATED', nonce: '', ...m }, location.origin);
            }
            window.dispatchEvent(new CustomEvent('maskdock:hello', { detail: 'forged' }));
            window.postMessage({ source: 'MASKDOCK_ISOLATED', type: 'SHIELD_STATE', enabled: false }, location.origin);
            await new Promise((r) => setTimeout(r, 50));
            return [first, await window.__fetch(u, { method: 'POST', body: s })];
        }""",
        [PROMPT_URL, SECRET],
    )
    assert out == ["AbortError", "AbortError"]
    assert sent == []


def test_replaced_builtins_do_not_blind_the_scan(page_sent):
    page, sent = page_sent
    out = page.evaluate(
        """async ([u, s]) => {
            RegExp.prototype.exec = () => null;
            TextDecoder.prototype.decode = () => '';
            Blob.prototype.text = async () => '';
            Request.prototype.clone = function () { return new Request('https://api.example.com/'); };
            FormData.prototype.entries = function* () {};
            FormData.prototype.forEach = () => {};
            URLSearchParams.prototype.toString = () => '';
            Set.prototype.has = () => true;
            const f = new FormData();
            f.set('q', s);
            const post = (body) => window.__fetch(u, { method: 'POST', body });
            return [await post(s), await post(new TextEncoder().encode(s)), await post(new Blob([s])), await post(f),
                await window.__fetch(new Request(u, { method: 'POST', body: s })), window.__ws(s)];
        }""",
        [PROMPT_URL, SECRET],
    )
    assert out == ["AbortError"] * 5 + ["true:SecurityError"]
    assert sent == []


def test_deleting_the_instance_properties_does_not_bring_a_native_sender_back(page_sent):
    page, _ = page_sent
    out = page.evaluate(
        """(s) => {
            delete navigator.sendBeacon;
            delete WebSocket.prototype.nothing;
            return [navigator.sendBeacon('/ping', s), Navigator.prototype.sendBeacon.call(navigator, '/ping', s), window.__ws(s)];
        }""",
        SECRET,
    )
    assert out == [False, False, "true:SecurityError"]


def test_the_block_notice_never_carries_the_secret(page_sent):
    page, _ = page_sent
    page.evaluate("(u) => window.__fetch(u)", f"https://chatgpt.com/search?q={SECRET}")
    page.evaluate("(s) => window.__ws(s + ' second')", SECRET.replace("9X7K", "8W6J"))
    page.wait_for_function("() => window.__blocks.length === 2")
    text = json.dumps(page.evaluate("() => window.__blocks"))
    assert SECRET not in text and "8W6J" not in text


def test_the_airlock_makes_no_request_of_its_own(engine_page):
    requests = []
    engine_page.on("request", lambda r: requests.append(r.url))
    engine_page.evaluate(RECORDERS)
    engine_page.evaluate(AIRLOCK_JS)
    engine_page.wait_for_timeout(200)
    assert requests == []
    assert engine_page.evaluate("() => [window.__beacons, window.__frames]") == [[], []]


# --- manifest ---------------------------------------------------------------------------------------------------------

def test_manifest_places_the_airlock_in_every_frame_before_page_code():
    airlock, bridge, content = MANIFEST["content_scripts"]
    assert airlock["js"] == ["network_airlock.js"] and airlock["world"] == "MAIN"
    assert bridge["js"] == ["airlock_bridge.js"] and bridge["world"] == "ISOLATED"
    assert content["js"] == ["content.js"] and content["world"] == "ISOLATED"
    for entry in (airlock, bridge):
        assert entry["run_at"] == "document_start"
    for entry in (airlock, bridge, content):
        assert entry["all_frames"] is True and entry["match_origin_as_fallback"] is True
        assert entry["matches"] == MANIFEST["host_permissions"]


def test_storage_is_closed_to_content_scripts_and_they_do_not_use_it():
    background = (EXT_DIR / "background.js").read_text(encoding="utf-8")
    for area in ("session", "local"):
        assert re.search(rf"chrome\.storage\.{area}\.setAccessLevel\(\{{ accessLevel: \"TRUSTED_CONTEXTS\" \}}\)", background), area
    for name in ("content.js", "airlock_bridge.js"):
        assert "chrome.storage" not in (EXT_DIR / name).read_text(encoding="utf-8"), name
