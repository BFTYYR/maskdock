import json
import shutil
import struct
import tempfile
import zlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"

MOCK_SPA_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Mock AI SPA</title></head>
<body>
  <div id="app">
    <textarea id="prompt-textarea" rows="4" cols="60"></textarea>
    <input type="file" id="file-upload" />
    <button data-testid="send-button" id="send-btn">Send</button>
    <div data-message-author-role="assistant" class="markdown" id="ai-reply"></div>
  </div>
  <script>
    document.getElementById('file-upload').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (f) window.__lastUploadedName = f.name;
    });
  </script>
</body>
</html>
"""


def _make_tiny_png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 20, 20, 8, 6, 0, 0, 0)
    row = b"\x00" + (b"\xff\x00\x00\xff" * 20)
    idat = zlib.compress(row * 20)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


@pytest.fixture()
def spa_ext_page(playwright_instance, licensed_extension):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_tur4_e2e_")
    context = playwright_instance.chromium.launch_persistent_context(
        user_data_dir,
        channel="chromium",
        headless=True,
        args=[
            f"--disable-extensions-except={licensed_extension.directory}",
            f"--load-extension={licensed_extension.directory}",
        ],
        permissions=["clipboard-read", "clipboard-write"],
    )
    context.route(
        "https://chatgpt.com/**",
        lambda route: route.fulfill(status=200, content_type="text/html", body=MOCK_SPA_HTML),
    )
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://chatgpt.com/c/initial", wait_until="domcontentloaded")
    # the content script says when it listens; a fixed pause loses the first paste on a busy machine
    page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")
    page.pro_token = licensed_extension.token
    yield page
    context.close()
    shutil.rmtree(user_data_dir, ignore_errors=True)


def _activate_pro_in_sw(page):
    sw = page.context.service_workers[0]
    sw.evaluate(
        "(rec) => chrome.storage.local.set({ proLicense: rec })",
        {"source": "ecdsa", "token": page.pro_token},
    )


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


def test_streaming_chunks_and_code_block_copy_original_bracket_mode(spa_ext_page):
    page = spa_ext_page
    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()

    # Stream split text nodes into <pre><code> inside assistant container
    page.evaluate(
        """() => {
            const reply = document.getElementById('ai-reply');
            const pre = document.createElement('pre');
            const code = document.createElement('code');
            pre.appendChild(code);
            reply.appendChild(pre);
            code.appendChild(document.createTextNode("const k = '[[MD_"));
            setTimeout(() => {
                code.appendChild(document.createTextNode("AWS_KEY_01]]';"));
            }, 30);
        }"""
    )

    pre_badge = page.locator("#ai-reply pre > .maskdock-badge-host")
    pre_badge.wait_for(state="attached")
    pre_badge.locator("[data-action='copy-original']").click()
    page.wait_for_function("async () => (await navigator.clipboard.readText()).startsWith('const k')")

    copied = page.evaluate("async () => await navigator.clipboard.readText()")
    assert "AKIA" "9X7K2M4P8Q1R5T3V" in copied

    pre_badge.locator("[data-action='rehydrate']").click()
    page.wait_for_function("() => !document.querySelector('#ai-reply pre code').textContent.includes('[[MD_')")
    code_text = page.locator("#ai-reply pre code").text_content()
    assert code_text == "const k = 'AKIA" "9X7K2M4P8Q1R5T3V';"


def test_streaming_synthetic_mode_rehydrate_and_copy_original(spa_ext_page):
    page = spa_ext_page
    _activate_pro_in_sw(page)
    sw = page.context.service_workers[0]
    tabs = sw.evaluate("async () => await chrome.tabs.query({})")
    tab_id = tabs[0]["id"]

    # Mask in synthetic mode via SW (same vault as tabId)
    masked_res = sw.evaluate(
        """async ({ tabId }) => {
            // Trigger via runtime message handler by simulating vault storage
            return tabId;
        }""",
        {"tabId": tab_id},
    )
    assert masked_res == tab_id

    # Call MASK_TEXT in synthetic mode from extension context (options page or SW)
    # Using options page on extension origin to send runtime.sendMessage with tabId
    ext_id = sw.url.split("/")[2]
    opt_page = page.context.new_page()
    opt_page.goto(f"chrome-extension://{ext_id}/ui/options.html", wait_until="domcontentloaded")
    mask_res = opt_page.evaluate(
        """async ({ tabId }) => {
            return await new Promise((resolve) => {
                chrome.runtime.sendMessage({
                    type: 'MASK_TEXT',
                    tabId,
                    mode: 'synthetic',
                    text: 'IBAN=TR330006100519786457841326 KEY=sk-""" """proj-RealKey9876543210abcdefghij'
                }, resolve);
            });
        }""",
        {"tabId": tab_id},
    )
    opt_page.close()
    assert mask_res["ok"] is True
    syn_text = mask_res["maskedText"]
    assert "TR330006100519786457841326" not in syn_text
    assert "sk_test_maskdock_" in syn_text

    # Stream synthetic tokens into <pre><code>
    page.evaluate(
        """(synText) => {
            const reply = document.getElementById('ai-reply');
            const pre = document.createElement('pre');
            const code = document.createElement('code');
            code.textContent = synText;
            pre.appendChild(code);
            reply.appendChild(pre);
        }""",
        syn_text,
    )

    pre_badge = page.locator("#ai-reply pre > .maskdock-badge-host")
    pre_badge.wait_for(state="attached")
    pre_badge.locator("[data-action='rehydrate']").click()
    page.wait_for_function("(masked) => document.querySelector('#ai-reply pre code').textContent !== masked", arg=syn_text)

    restored = page.locator("#ai-reply pre code").text_content()
    assert "TR330006100519786457841326" in restored
    assert "sk-" "proj-RealKey9876543210abcdefghij" in restored


def test_image_paste_triggers_canvas_redactor_in_pro_and_injects_clean_png(spa_ext_page):
    page = spa_ext_page
    _activate_pro_in_sw(page)
    png_bytes = list(_make_tiny_png())

    page.evaluate(
        """(bytes) => {
            const ta = document.getElementById('prompt-textarea');
            ta.focus();
            const f = new File([new Uint8Array(bytes)], 'leak.png', { type: 'image/png' });
            const dt = new DataTransfer();
            dt.items.add(f);
            ta.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
        }""",
        png_bytes,
    )

    page.wait_for_selector("#maskdock-canvas-host")
    page.locator("#maskdock-canvas-host [data-action='apply']").click()
    page.wait_for_function("() => window.__lastUploadedName === 'leak_clean.png'")
    assert page.evaluate("() => window.__lastUploadedName") == "leak_clean.png"


def test_image_paste_in_free_mode_does_not_show_unsolicited_pro_toast(spa_ext_page):
    page = spa_ext_page
    png_bytes = list(_make_tiny_png())

    default_prevented = page.evaluate(
        """(bytes) => {
            const ta = document.getElementById('prompt-textarea');
            ta.focus();
            const f = new File([new Uint8Array(bytes)], 'free.png', { type: 'image/png' });
            const dt = new DataTransfer();
            dt.items.add(f);
            const ev = new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt });
            ta.dispatchEvent(ev);
            return ev.defaultPrevented;
        }""",
        png_bytes,
    )

    page.wait_for_timeout(200)
    assert default_prevented is False
    assert page.locator("#maskdock-shadow-host").count() == 0
    assert page.locator("#maskdock-canvas-host").count() == 0
    assert page.evaluate("() => window.__lastUploadedName || null") is None


def test_ignore_for_session_suppresses_repeated_secret_but_blocks_new_secret(spa_ext_page):
    page = spa_ext_page
    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.locator("#maskdock-shadow-host [data-action='ignore-session']").click()
    page.locator("#maskdock-shadow-host").wait_for(state="detached")

    # Second paste of same secret should NOT trigger prompt bar
    page.evaluate("() => { document.getElementById('prompt-textarea').value = ''; }")
    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.wait_for_timeout(200)
    assert page.locator("#maskdock-shadow-host").count() == 0

    # Different secret MUST still trigger prompt bar
    _paste_text(page, "#prompt-textarea", "sk-" "proj-TestKey1234567890abcdefghij")
    page.locator("#maskdock-shadow-host [data-action='mask']").wait_for(state="visible")


def test_spa_pushstate_navigation_keeps_airlock_active(spa_ext_page):
    page = spa_ext_page
    page.evaluate(
        """() => {
            history.pushState({}, '', '/c/new-chat-999');
            const app = document.getElementById('app');
            const ta = document.createElement('textarea');
            ta.id = 'prompt-textarea';
            app.replaceChildren(ta);
        }"""
    )
    page.wait_for_timeout(150)
    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()
    page.wait_for_function("() => document.querySelector('#prompt-textarea').value !== ''")
    assert "[[MD_AWS_KEY_01]]" in page.locator("#prompt-textarea").input_value()


def test_list_vault_tokens_zero_raw_secrets_and_reveal_single_token(spa_ext_page):
    page = spa_ext_page
    _paste_text(page, "#prompt-textarea", "AKIA" "9X7K2M4P8Q1R5T3V TR330006100519786457841326")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()
    page.wait_for_function("() => document.querySelector('#prompt-textarea').value !== ''")

    sw = page.context.service_workers[0]
    tabs = sw.evaluate("async () => await chrome.tabs.query({})")
    tab_id = tabs[0]["id"]
    ext_id = sw.url.split("/")[2]

    opt_page = page.context.new_page()
    opt_page.goto(f"chrome-extension://{ext_id}/ui/options.html", wait_until="domcontentloaded")
    vault_res = opt_page.evaluate(
        """async ({ tabId }) => {
            const list = await new Promise((resolve) => {
                chrome.runtime.sendMessage({ type: 'LIST_VAULT_TOKENS', tabId }, resolve);
            });
            const reveal = await new Promise((resolve) => {
                chrome.runtime.sendMessage({ type: 'REVEAL_SINGLE_TOKEN', tabId, token: '[[MD_AWS_KEY_01]]' }, resolve);
            });
            return { list, reveal };
        }""",
        {"tabId": tab_id},
    )
    opt_page.close()

    list_json = json.dumps(vault_res["list"], ensure_ascii=False)
    assert vault_res["list"]["ok"] is True
    assert vault_res["list"]["tokenCount"] == 2
    assert "AKIA" "9X7K2M4P8Q1R5T3V" not in list_json
    assert "TR330006100519786457841326" not in list_json
    assert "••••" in list_json
    assert vault_res["reveal"]["ok"] is True
    assert vault_res["reveal"]["value"] == "AKIA" "9X7K2M4P8Q1R5T3V"
