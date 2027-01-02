"""v1.2.0 in a real Chromium with the real extension: frames, the authenticated bridge and the closed storage area."""
import base64
import hashlib
import shutil
import socketserver
import tempfile
import threading
from pathlib import Path

import pytest

EXT_DIR = Path(__file__).resolve().parent.parent / "extension"
SECRET = "AKIA" "9X7K2M4P8Q1R5T3V"
PAGE = """<!doctype html><html><head><script>
  // Page code that runs as early as page code can: it watches for the handshake and forges the bridge's messages.
  window.__seen = [];
  for (const type of ['maskdock:hello', 'maskdock:ready']) window.addEventListener(type, (ev) => window.__seen.push([type, ev.detail]), true);
  window.addEventListener('message', (ev) => { if (ev.data?.source === 'MASKDOCK_ISOLATED') window.__seen.push(ev.data); }, true);
  window.dispatchEvent(new CustomEvent('maskdock:ready'));
  window.dispatchEvent(new CustomEvent('maskdock:hello', { detail: 'forged' }));
  window.postMessage({ source: 'MASKDOCK_ISOLATED', nonce: 'forged', type: 'SHIELD_STATE', enabled: false }, location.origin);
</script></head><body><textarea id="prompt-textarea"></textarea></body></html>"""
POST = """async ([win, body]) => {
    const target = win === 'top' ? window : document.querySelector(win).contentWindow;
    try { await target.fetch('https://chatgpt.com/api/chat', { method: 'POST', body }); return 'sent'; } catch (err) { return err.name; }
}"""


@pytest.fixture()
def ext(playwright_instance):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_v12_")
    context = playwright_instance.chromium.launch_persistent_context(
        user_data_dir, channel="chromium", headless=True,
        # the socket test's server runs on this machine, and Chromium otherwise asks the user before a page may reach it
        args=[f"--disable-extensions-except={EXT_DIR}", f"--load-extension={EXT_DIR}",
              "--disable-features=LocalNetworkAccessChecks,LocalNetworkAccessChecksWebSockets"],
    )
    sent = []

    def answer(route):
        if route.request.resource_type == "document":
            route.fulfill(status=200, content_type="text/html", body=PAGE)
        else:
            sent.append(route.request.post_data)
            route.fulfill(status=200, content_type="application/json", body="{}")

    try:
        context.route("https://chatgpt.com/**", answer)
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://chatgpt.com/mock", wait_until="domcontentloaded")
        page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")
        yield page, sent, context.service_workers[0]
    finally:
        context.close()
        shutil.rmtree(user_data_dir, ignore_errors=True)


def test_early_page_code_neither_sees_the_nonce_nor_switches_the_airlock_off(ext):
    page, sent, sw = ext
    assert page.evaluate(POST, ["top", SECRET]) == "AbortError"
    # a genuine change travels over the bridge while the page listens
    sw.evaluate("() => chrome.storage.local.set({ shieldEnabled: true })")
    page.wait_for_timeout(300)
    seen = page.evaluate("() => window.__seen")
    assert [x for x in seen if isinstance(x, list)] == [["maskdock:ready", None], ["maskdock:hello", "forged"]]
    assert [x["nonce"] for x in seen if isinstance(x, dict)] == ["forged"]  # only its own forgery, never a signed message
    assert sent == []


def test_shield_switch_reaches_the_airlock_through_the_service_worker(ext):
    page, sent, sw = ext
    sw.evaluate("() => chrome.storage.local.set({ shieldEnabled: false })")
    page.wait_for_timeout(400)
    assert page.evaluate(POST, ["top", SECRET]) == "sent"
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")
    page.wait_for_timeout(200)
    assert page.evaluate(POST, ["top", SECRET]) == "sent"
    sw.evaluate("() => chrome.storage.local.set({ shieldEnabled: true })")
    page.wait_for_timeout(400)
    assert page.evaluate(POST, ["top", SECRET]) == "AbortError"
    assert len(sent) == 2


def test_settings_change_still_reaches_the_masking_flow(ext):
    page, _, sw = ext
    sw.evaluate("() => chrome.storage.local.set({ actionMode: 'auto' })")
    page.wait_for_timeout(400)
    page.evaluate(
        """(text) => {
            const el = document.querySelector('#prompt-textarea');
            el.focus();
            const dt = new DataTransfer();
            dt.setData('text/plain', text);
            el.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
        }""",
        f"key {SECRET}",
    )
    page.wait_for_function("() => document.querySelector('#prompt-textarea').value.includes('[[MD_')")
    assert SECRET not in page.input_value("#prompt-textarea")


def test_allow_once_on_a_pasted_secret_lets_exactly_one_escaped_send_through(ext):
    page, sent, _ = ext
    uri = "postgres" "://admin:hunter2pw@db.internal/prod"
    page.evaluate(
        """(text) => {
            const el = document.querySelector('#prompt-textarea');
            el.focus();
            const dt = new DataTransfer();
            dt.setData('text/plain', text);
            el.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
        }""",
        uri,
    )
    page.locator("#maskdock-shadow-host [data-action='allow-once']").click()
    page.wait_for_timeout(150)
    # a background beacon with the same secret neither passes nor spends the permission
    assert page.evaluate("(s) => navigator.sendBeacon('/ces/v1/t', s)", uri) is False
    body = '{"prompt":"' + uri.replace("/", "\\/") + '\\nthanks"}'
    assert page.evaluate(POST, ["top", body]) == "sent"
    assert page.evaluate(POST, ["top", body]) == "AbortError"
    assert sent == [body]


def test_content_scripts_cannot_read_the_local_storage_area(ext):
    page, _, sw = ext
    sw.evaluate("() => chrome.storage.local.set({ licenseToken: 'canary' })")
    cdp = page.context.new_cdp_session(page)
    worlds = []
    cdp.on("Runtime.executionContextCreated", lambda ev: worlds.append(ev["context"]))
    cdp.send("Runtime.enable")
    isolated = [w["id"] for w in worlds if w["name"] == "MaskDock — Local AI Privacy Airlock" or w["origin"].startswith("chrome-extension://")]
    assert isolated, worlds
    result = cdp.send("Runtime.evaluate", {
        "contextId": isolated[0], "awaitPromise": True, "returnByValue": True,
        "expression": "chrome.storage.local.get(null).then((v) => JSON.stringify(v), (e) => 'denied: ' + e.message)",
    })["result"]["value"]
    assert result.startswith("denied"), result


@pytest.mark.parametrize("attributes", [{}, {"srcdoc": "<p>x</p>"}, {"src": "https://chatgpt.com/frame"}, {"src": "about:blank"}])
def test_every_frame_kind_has_the_airlock(ext, attributes):
    page, sent, _ = ext
    page.evaluate(
        """(attributes) => new Promise((resolve) => {
            const f = document.createElement('iframe');
            f.id = 'sub';
            for (const [k, v] of Object.entries(attributes)) f.setAttribute(k, v);
            f.onload = () => setTimeout(resolve, 150);
            document.body.append(f);
        })""",
        attributes,
    )
    assert page.evaluate("() => document.querySelector('#sub').contentWindow.__maskdockAirlockInstalled") is True
    assert page.evaluate(POST, ["#sub", SECRET]) == "AbortError"
    assert sent == []
    assert page.evaluate(POST, ["#sub", "hello"]) == "sent"


def test_a_fresh_blank_frame_cannot_lend_its_native_fetch(ext):
    page, sent, _ = ext
    out = page.evaluate(
        """async (body) => {
            const f = document.body.appendChild(document.createElement('iframe'));
            try { await f.contentWindow.fetch('https://chatgpt.com/api/chat', { method: 'POST', body }); return 'sent'; } catch (err) { return err.name; }
        }""",
        SECRET,
    )
    assert out == "AbortError"
    assert sent == []


@pytest.fixture()
def socket_server():
    """A minimal local WebSocket endpoint: (port, payloads of the short masked frames it received)."""
    frames = []

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            key = ""
            while line := self.rfile.readline().strip():
                if line.lower().startswith(b"sec-websocket-key:"):
                    key = line.split(b":", 1)[1].strip().decode()
            accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                              f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
            while len(head := self.rfile.read(2)) == 2 and head[0] & 15 != 8:
                mask, data = self.rfile.read(4), self.rfile.read(head[1] & 127)
                frames.append(bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    class Server(socketserver.ThreadingTCPServer):
        daemon_threads = True

    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1], frames
    finally:
        server.shutdown()
        server.server_close()


def test_a_real_socket_and_a_real_beacon_stay_silent(ext, socket_server):
    page, sent, _ = ext
    port, frames = socket_server
    out = page.evaluate(
        """([s, port]) => new Promise((resolve) => {
            const ws = new WebSocket(`ws://127.0.0.1:${port}/`);
            ws.onerror = () => resolve('no connection');
            ws.onopen = () => {
                let err = '';
                try { ws.send(s); } catch (e) { err = e.name; }
                ws.send('hello');
                setTimeout(() => resolve([err, navigator.sendBeacon('/ces/v1/t', s)]), 200);
            };
        })""",
        [SECRET, port],
    )
    assert out == ["SecurityError", False]
    assert frames == [b"hello"]
    assert sent == []
    page.locator("#maskdock-shadow-host").wait_for(state="attached", timeout=4000)
