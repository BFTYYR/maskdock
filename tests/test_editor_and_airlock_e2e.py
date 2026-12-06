import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"

MOCK_CHAT_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Mock AI Chat</title></head>
<body>
  <textarea id="prompt-textarea" rows="4" cols="60"></textarea>
  <div class="ProseMirror" contenteditable="true" id="pm-editor"></div>
  <input type="file" id="file-upload" />
  <button data-testid="send-button" id="send-btn">Send</button>
  <div data-message-author-role="assistant" class="markdown" id="ai-reply"></div>
  <script>
    window.__pmInputs = 0;
    document.getElementById('pm-editor').addEventListener('input', () => {
      window.__pmInputs++;
    });
    window.__uploadedFileNames = [];
    document.getElementById('file-upload').addEventListener('change', async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const buf = await f.arrayBuffer();
      window.__lastUploaded = { name: f.name, bytes: Array.from(new Uint8Array(buf)) };
    });
    document.getElementById('send-btn').addEventListener('click', async () => {
      const prompt = document.getElementById('prompt-textarea').value;
      try {
        const resp = await fetch('https://chatgpt.com/api/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ prompt })
        });
        const data = await resp.json();
        document.getElementById('ai-reply').textContent = data.reply;
      } catch (err) {
        window.__lastFetchError = String(err && err.message || err);
      }
    });
  </script>
</body>
</html>
"""


def _build_minimal_docx(paragraph_text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/></Types>',
        )
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>{paragraph_text}</w:t></w:r></w:p></w:body>"
            "</w:document>",
        )
    return buf.getvalue()


@pytest.fixture()
def ext_page(playwright_instance):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_e2e_")
    captured_requests = []

    context = playwright_instance.chromium.launch_persistent_context(
        user_data_dir,
        channel="chromium",
        headless=True,
        args=[
            f"--disable-extensions-except={EXT_DIR}",
            f"--load-extension={EXT_DIR}",
        ],
        permissions=["clipboard-read", "clipboard-write"],
    )

    def handle_route(route):
        url = route.request.url
        if url == "https://chatgpt.com/mock-chat":
            route.fulfill(status=200, content_type="text/html", body=MOCK_CHAT_HTML)
        elif url == "https://chatgpt.com/api/chat":
            body = route.request.post_data or ""
            captured_requests.append(body)
            parsed = json.loads(body) if body else {}
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"reply": f"AI_ACK: {parsed.get('prompt', '')}"}),
            )
        else:
            route.abort()

    context.route("https://chatgpt.com/**", handle_route)
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://chatgpt.com/mock-chat", wait_until="domcontentloaded")
    page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")
    yield page, captured_requests
    context.close()

    shutil.rmtree(user_data_dir, ignore_errors=True)


def _dispatch_paste(page, selector: str, text: str):
    page.evaluate(
        """({ selector, text }) => {
            const el = document.querySelector(selector);
            el.focus();
            const dt = new DataTransfer();
            dt.setData('text/plain', text);
            const ev = new ClipboardEvent('paste', {
                bubbles: true,
                cancelable: true,
                clipboardData: dt,
            });
            el.dispatchEvent(ev);
        }""",
        {"selector": selector, "text": text},
    )


def test_paste_aws_and_iban_opens_shadow_bar_and_blocks_raw_paste(ext_page):
    page, _ = ext_page
    _dispatch_paste(page, "#prompt-textarea", "Key AKIA9X7K2M4P8Q1R5T3V IBAN TR330006100519786457841326")
    bar = page.locator("#maskdock-shadow-host")
    bar.wait_for(state="attached", timeout=4000)

    header_text = bar.locator(".md-header").text_content()
    assert "2 hassas öğe tespit edildi" in header_text
    assert page.locator("#prompt-textarea").input_value() == ""


def test_mask_and_continue_sends_only_tokens_over_fetch(ext_page):
    page, captured = ext_page
    _dispatch_paste(page, "#prompt-textarea", "Key AKIA9X7K2M4P8Q1R5T3V IBAN TR330006100519786457841326")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()

    val = page.locator("#prompt-textarea").input_value()
    assert "AKIA9X7K2M4P8Q1R5T3V" not in val
    assert "TR330006100519786457841326" not in val
    assert "[[MD_AWS_KEY_01]]" in val
    assert "[[MD_IBAN_01]]" in val

    page.locator("#send-btn").click()
    page.wait_for_function("() => document.getElementById('ai-reply').textContent.includes('AI_ACK:')")

    assert len(captured) == 1
    assert "AKIA9X7K2M4P8Q1R5T3V" not in captured[0]
    assert "TR330006100519786457841326" not in captured[0]
    assert "[[MD_AWS_KEY_01]]" in captured[0]
    assert "[[MD_IBAN_01]]" in captured[0]


def test_response_rehydrate_and_copy_original(ext_page):
    page, _ = ext_page
    _dispatch_paste(page, "#prompt-textarea", "IBAN TR330006100519786457841326")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()
    page.locator("#send-btn").click()

    badge = page.locator("#ai-reply .maskdock-badge-host")
    badge.wait_for(state="attached", timeout=4000)

    # Copy original first
    badge.locator("[data-action='copy-original']").click()
    page.wait_for_timeout(200)
    copied = page.evaluate("() => navigator.clipboard.readText()")
    assert "TR330006100519786457841326" in copied

    # Rehydrate in DOM
    badge.locator("[data-action='rehydrate']").click()
    page.wait_for_function(
        "() => document.getElementById('ai-reply').textContent.includes('TR330006100519786457841326')"
    )


def test_prosemirror_contenteditable_paste_and_mask(ext_page):
    page, _ = ext_page
    _dispatch_paste(page, "#pm-editor", "Stripe sk_live_51TestStripeKey1234567890")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()

    pm_text = page.locator("#pm-editor").text_content()
    assert "sk_live_51TestStripeKey1234567890" not in pm_text
    assert "[[MD_STRIPE_KEY_01]]" in pm_text
    assert page.evaluate("() => window.__pmInputs") >= 1


def test_main_world_network_airlock_blocks_when_dom_selector_broken(ext_page):
    page, captured = ext_page
    err = page.evaluate(
        """async () => {
            try {
                await fetch('https://chatgpt.com/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ prompt: 'Leak AKIA9X7K2M4P8Q1R5T3V' }),
                });
                return null;
            } catch (e) {
                return e.name + ':' + e.message;
            }
        }"""
    )
    assert err is not None and "AbortError" in err
    assert len(captured) == 0
    page.locator("#maskdock-shadow-host").wait_for(state="attached", timeout=4000)


def test_main_world_airlock_allow_once_permits_single_send(ext_page):
    page, captured = ext_page
    payload = json.dumps({"prompt": "Bypass AKIA9X7K2M4P8Q1R5T3V"})
    page.evaluate(
        """async (body) => {
            try {
                await fetch('https://chatgpt.com/api/chat', { method: 'POST', body });
            } catch {}
        }""",
        payload,
    )
    page.locator("#maskdock-shadow-host [data-action='allow-once']").click()
    page.wait_for_timeout(150)

    status = page.evaluate(
        """async (body) => {
            const r = await fetch('https://chatgpt.com/api/chat', { method: 'POST', body });
            return r.status;
        }""",
        payload,
    )
    assert status == 200
    assert len(captured) == 1
    assert "AKIA9X7K2M4P8Q1R5T3V" in captured[0]


def test_file_airlock_env_and_docx_upload_sanitized(ext_page, tmp_path):
    page, _ = ext_page
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=sk-proj-TestKey1234567890abcdefghij\n", encoding="utf-8")

    page.set_input_files("#file-upload", str(env_file))
    page.wait_for_function("() => window.__lastUploaded && window.__lastUploaded.name === '.env'")
    uploaded_env = bytes(page.evaluate("() => window.__lastUploaded.bytes")).decode("utf-8")
    assert "sk-proj-TestKey1234567890abcdefghij" not in uploaded_env
    assert "[[MD_OPENAI_KEY_01]]" in uploaded_env

    # Activate Pro entitlement for Office (.docx/.xlsx) Airlock
    import hashlib, time
    validated_at = int(time.time())
    key = "MD-E2E-PRO"
    integrity_hash = hashlib.sha256(f"maskdock.polar.v1|{key}||{validated_at}".encode("utf-8")).hexdigest()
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
            "integrityHash": integrity_hash,
        },
    )

    docx_file = tmp_path / "secret.docx"
    docx_file.write_bytes(_build_minimal_docx("IBAN TR330006100519786457841326"))
    page.set_input_files("#file-upload", str(docx_file))
    page.wait_for_function("() => window.__lastUploaded && window.__lastUploaded.name === 'secret.docx'")
    uploaded_docx = bytes(page.evaluate("() => window.__lastUploaded.bytes"))
    with zipfile.ZipFile(io.BytesIO(uploaded_docx), "r") as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
    assert "TR330006100519786457841326" not in doc_xml
    assert "[[MD_IBAN_01]]" in doc_xml


def test_zero_trust_vault_not_exposed_on_window(ext_page):
    page, _ = ext_page
    secret = "AKIA9X7K2M4P8Q1R5T3V"
    _dispatch_paste(page, "#prompt-textarea", f"Secret {secret}")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()

    leak_check = page.evaluate(
        """(secret) => {
            const winKeys = Object.keys(window).filter(k => k.toLowerCase().includes('vault') || k.toLowerCase().includes('maskdock'));
            const ls = JSON.stringify(localStorage);
            const ss = JSON.stringify(sessionStorage);
            return {
                winKeys,
                inLocalStorage: ls.includes(secret),
                inSessionStorage: ss.includes(secret),
                inBodyText: document.body.innerText.includes(secret),
            };
        }""",
        secret,
    )
    assert leak_check["inLocalStorage"] is False
    assert leak_check["inSessionStorage"] is False
    assert leak_check["inBodyText"] is False
    # Only __maskdockAirlockInstalled is allowed on window (MAIN world guard), no vault keys
    assert all("vault" not in k.lower() for k in leak_check["winKeys"])


def test_service_worker_reload_preserves_session_vault_rehydration(ext_page):
    page, _ = ext_page
    _dispatch_paste(page, "#prompt-textarea", "IBAN TR330006100519786457841326")
    page.locator("#maskdock-shadow-host [data-action='mask']").click()

    # Reload page (simulates fresh tab/SW wake-up relying on chrome.storage.session)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("() => document.documentElement.dataset.maskdockReady === '1'")

    page.evaluate(
        "() => { document.getElementById('ai-reply').textContent = 'Restored: [[MD_IBAN_01]]'; }"
    )
    badge = page.locator("#ai-reply .maskdock-badge-host")
    badge.wait_for(state="attached", timeout=4000)
    badge.locator("[data-action='rehydrate']").click()
    page.wait_for_function(
        "() => document.getElementById('ai-reply').textContent.includes('TR330006100519786457841326')"
    )
    assert "TR330006100519786457841326" in page.inner_text("#ai-reply")


def test_main_world_blocks_fetch_request_object_and_xhr(ext_page):
    page, captured = ext_page
    req_err = page.evaluate(
        """async () => {
            try {
                const req = new Request('https://chatgpt.com/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ prompt: 'AKIA9X7K2M4P8Q1R5T3V' }),
                });
                await fetch(req);
                return null;
            } catch (e) {
                return e.name;
            }
        }"""
    )
    assert req_err == "AbortError"

    xhr_err = page.evaluate(
        """() => {
            try {
                const xhr = new XMLHttpRequest();
                xhr.open('POST', 'https://chatgpt.com/api/chat');
                xhr.send(JSON.stringify({ prompt: 'sk_live_51TestStripeKey1234567890' }));
                return null;
            } catch (e) {
                return e.name;
            }
        }"""
    )
    assert xhr_err == "AbortError"
    assert len(captured) == 0
