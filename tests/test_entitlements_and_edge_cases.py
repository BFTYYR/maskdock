import io
import shutil
import sys
import tempfile
import time
from pathlib import Path

import openpyxl

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"
sys.path.insert(0, str(REPO_ROOT / "tools"))

from sign_license_dev import generate_ephemeral_keypair, sign_license_payload  # noqa: E402


def test_free_mode_blocks_docx_and_sixth_custom_term_with_upgrade_url(engine_page):
    res = engine_page.evaluate(
        """async () => {
            const ent = await import('/extension/engine/entitlements.js');
            const free = await ent.resolveEntitlements({});
            const docxGate = ent.checkFeatureGate(free, 'docx_xlsx_airlock');
            const fifthOk = ent.checkCustomTermLimit(free, 4);
            const sixthBlocked = ent.checkCustomTermLimit(free, 5);
            return { free, docxGate, fifthOk, sixthBlocked, checkout: ent.CHECKOUT_URL };
        }"""
    )
    assert res["free"]["isPro"] is False
    assert res["free"]["tier"] == "free"
    assert res["docxGate"]["allowed"] is False
    assert res["docxGate"]["upgradeRequired"] is True
    assert res["docxGate"]["checkoutUrl"] == res["checkout"]
    assert res["fifthOk"]["allowed"] is True
    assert res["sixthBlocked"]["allowed"] is False
    assert res["sixthBlocked"]["upgradeRequired"] is True


def test_options_ui_enforces_five_custom_terms_in_free_mode(playwright_browser, static_server_url):
    context = playwright_browser.new_context(viewport={"width": 1024, "height": 800})
    page = context.new_page()
    page.goto(f"{static_server_url}/extension/ui/options.html", wait_until="networkidle")
    page.click("#nav-profiles")

    for i in range(1, 6):
        page.fill("#inp-custom-term", f"SecretTerm{i}")
        page.click("#btn-add-term")

    assert page.locator("#list-custom-terms .md-chip").count() == 5

    page.fill("#inp-custom-term", "SecretTerm6")
    page.click("#btn-add-term")

    assert page.locator("#list-custom-terms .md-chip").count() == 5
    msg = page.locator("#msg-custom-term").text_content()
    assert "Pro" in msg
    assert "maskdock.pages.dev/#pricing" in msg
    context.close()


def test_valid_ecdsa_p256_license_unlocks_pro_features_and_rejects_tamper(engine_page):
    priv, pub_jwk = generate_ephemeral_keypair()
    token = sign_license_payload(priv, {
        "tier": "pro",
        "exp": int(time.time()) + 86400,
        "seats": 1,
        "sub": "pro@maskdock.dev",
    })

    res = engine_page.evaluate(
        """async ({ token, pub_jwk }) => {
            const ent = await import('/extension/engine/entitlements.js');
            const pro = await ent.resolveEntitlements(
                { proLicense: { source: 'ecdsa', token } },
                { publicKeyJwk: pub_jwk }
            );
            const docxGate = ent.checkFeatureGate(pro, 'docx_xlsx_airlock');
            const sixthOk = ent.checkCustomTermLimit(pro, 5);
            const codeGate = ent.checkFeatureGate(pro, 'code_token_mode');

            const tampered = await ent.resolveEntitlements({
                proLicense: {
                    source: 'polar',
                    key: 'FAKE-KEY',
                    organizationId: 'org1',
                    validatedAt: 1700000000,
                    status: 'granted',
                    integrityHash: 'deadbeef',
                }
            });
            return { pro, docxGate, sixthOk, codeGate, tampered };
        }""",
        {"token": token, "pub_jwk": pub_jwk},
    )
    assert res["pro"]["isPro"] is True
    assert res["pro"]["source"] == "ecdsa"
    assert res["docxGate"]["allowed"] is True
    assert res["sixthOk"]["allowed"] is True
    assert res["codeGate"]["allowed"] is True
    assert res["tampered"]["isPro"] is False
    assert res["tampered"]["source"] == "free"


def test_polar_activation_flow_success_and_rejection_in_options_ui(playwright_browser, static_server_url):
    context = playwright_browser.new_context(locale="en-US", viewport={"width": 1024, "height": 800})
    page = context.new_page()
    page.goto(f"{static_server_url}/extension/ui/options.html", wait_until="networkidle")
    page.click("#btn-lang")  # Switch to TR locale for Turkish badge assertions

    page.evaluate(
        """() => {
            window.__maskdockFetchImpl = async (url, init) => {
                const payload = JSON.parse(init.body || '{}');
                if (payload.key === 'MD-VALID-2026') {
                    return {
                        ok: true,
                        status: 200,
                        json: async () => ({ status: 'granted', limit_activations: 2 }),
                    };
                }
                return {
                    ok: false,
                    status: 404,
                    json: async () => ({ detail: 'Not found' }),
                };
            };
        }"""
    )

    # 1. Invalid key rejected
    page.click("#nav-license")
    page.fill("#inp-polar-key", "MD-INVALID-999")
    page.click("#btn-activate-polar")
    page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Reddedildi')")
    assert "Ücretsiz" not in page.locator("#badge-license").text_content() or "Reddedildi" in page.locator("#badge-license").text_content()

    # 2. Valid key activates Pro immediately and unlocks 6th custom term
    page.fill("#inp-polar-key", "MD-VALID-2026")
    page.fill("#inp-polar-org", "org_maskdock")
    page.click("#btn-activate-polar")
    page.wait_for_function("() => document.getElementById('badge-license').textContent.includes('Pro Aktif')")
    assert "polar" in page.locator("#badge-license").text_content()

    page.click("#nav-profiles")
    for i in range(1, 7):
        page.fill("#inp-custom-term", f"ProTerm{i}")
        page.click("#btn-add-term")
    assert page.locator("#list-custom-terms .md-chip").count() == 6
    context.close()


def test_xlsx_openpyxl_real_workbook_reads_sanitized_cells(engine_page):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Secrets"
    ws["A1"] = "API Key"
    ws["B1"] = "sk-" "proj-TestKey1234567890abcdefghij"
    ws["A2"] = "Card"
    ws["B2"] = 4111111111111111
    ws["A3"] = "FormulaCard"
    ws["B3"] = '=CONCATENATE("4111","111111111111")'

    in_buf = io.BytesIO()
    wb.save(in_buf)
    raw_bytes = list(in_buf.getvalue())

    res = engine_page.evaluate(
        """async (bytesArr) => {
            const mod = await import('/extension/engine/file_airlock.js');
            const out = await mod.processFileBytes(new Uint8Array(bytesArr), 'real.xlsx');
            return {
                status: out.status,
                safeToUpload: out.safeToUpload,
                findingsCount: out.findings.length,
                cleanBytes: out.cleanBytes ? Array.from(out.cleanBytes) : null,
            };
        }""",
        raw_bytes,
    )
    assert res["status"] == "REDACTED"
    assert res["safeToUpload"] is True
    assert res["findingsCount"] >= 2

    out_wb = openpyxl.load_workbook(io.BytesIO(bytes(res["cleanBytes"])), data_only=False)
    out_ws = out_wb["Secrets"]
    all_vals = [str(out_ws[cell].value or "") for cell in ("A1", "B1", "A2", "B2", "A3", "B3")]
    joined = "\n".join(all_vals)
    assert "sk-" "proj-TestKey1234567890abcdefghij" not in joined
    assert "4111111111111111" not in joined
    assert "[[MD_OPENAI_KEY_01]]" in joined
    assert "[[MD_CARD_01]]" in joined


def test_network_airlock_blocks_blob_and_uint8array_fetch_bodies(engine_page):
    airlock_js = (EXT_DIR / "network_airlock.js").read_text(encoding="utf-8")
    engine_page.evaluate(airlock_js)

    res = engine_page.evaluate(
        """async () => {
            const results = {};
            // Override fetch target with a mock after airlock is installed? No, airlock already captured origFetch,
            // so we test that airlock throws AbortError BEFORE calling origFetch.
            try {
                await fetch('https://chatgpt.com/api/chat', {
                    method: 'POST',
                    body: new Blob([JSON.stringify({ key: 'AKIA""" """9X7K2M4P8Q1R5T3V' })], { type: 'application/json' }),
                });
                results.blobBlocked = false;
            } catch (err) {
                results.blobBlocked = err.name === 'AbortError';
            }

            try {
                await fetch('https://chatgpt.com/api/chat', {
                    method: 'POST',
                    body: new TextEncoder().encode('token=sk-""" """proj-TestKey1234567890abcdefghij'),
                });
                results.uint8Blocked = false;
            } catch (err) {
                results.uint8Blocked = err.name === 'AbortError';
            }
            return results;
        }"""
    )
    assert res["blobBlocked"] is True
    assert res["uint8Blocked"] is True


def test_multi_paste_preserves_existing_clean_text_in_textarea_and_prosemirror(playwright_instance, tmp_path):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_multipaste_")
    html = """<!doctype html><html><body>
      <textarea id="prompt-textarea" rows="4" cols="60"></textarea>
      <div class="ProseMirror" contenteditable="true" id="pm-editor"></div>
    </body></html>"""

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
        context.route("https://chatgpt.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body=html))
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://chatgpt.com/mock-multipaste", wait_until="domcontentloaded")
        page.wait_for_timeout(300)

        # 1. Textarea: existing clean prefix + middle paste
        page.evaluate(
            """() => {
                const ta = document.getElementById('prompt-textarea');
                ta.value = 'Prefix:  Suffix';
                ta.focus();
                ta.setSelectionRange(8, 8);
                const dt = new DataTransfer();
                dt.setData('text/plain', 'AKIA""" """9X7K2M4P8Q1R5T3V');
                ta.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
            }"""
        )
        page.locator("#maskdock-shadow-host [data-action='mask']").click()
        ta_val = page.locator("#prompt-textarea").input_value()
        assert ta_val == "Prefix: [[MD_AWS_KEY_01]] Suffix"

        # 2. ProseMirror contenteditable: existing clean text + paste at end
        page.evaluate(
            """() => {
                const pm = document.getElementById('pm-editor');
                pm.textContent = 'Clean intro: ';
                pm.focus();
                const sel = window.getSelection();
                const range = document.createRange();
                range.selectNodeContents(pm);
                range.collapse(false);
                sel.removeAllRanges();
                sel.addRange(range);
                const dt = new DataTransfer();
                dt.setData('text/plain', 'sk-""" """proj-TestKey1234567890abcdefghij');
                pm.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
            }"""
        )
        page.locator("#maskdock-shadow-host [data-action='mask']").click()
        pm_val = page.locator("#pm-editor").inner_text()
        assert "Clean intro:" in pm_val
        assert "[[MD_OPENAI_KEY_01]]" in pm_val
    finally:
        context.close()
        shutil.rmtree(user_data_dir, ignore_errors=True)


def test_e2e_free_mode_blocks_docx_upload_with_pro_toast(playwright_instance, tmp_path):
    user_data_dir = tempfile.mkdtemp(prefix="maskdock_freedocx_")
    html = """<!doctype html><html><body>
      <input type="file" id="file-upload" />
      <script>
        document.getElementById('file-upload').addEventListener('change', (e) => {
          window.__uploaded = e.target.files && e.target.files[0] ? e.target.files[0].name : null;
        });
      </script>
    </body></html>"""

    # Build minimal docx
    import zipfile
    docx_path = tmp_path / "blocked.docx"
    with zipfile.ZipFile(docx_path, "w") as zf:
        zf.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>')
        zf.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>AKIA" "9X7K2M4P8Q1R5T3V</w:t></w:r></w:p></w:body></w:document>")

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
        context.route("https://chatgpt.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body=html))
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://chatgpt.com/mock-freedocx", wait_until="domcontentloaded")
        page.wait_for_timeout(300)

        page.set_input_files("#file-upload", str(docx_path))
        page.wait_for_selector("#maskdock-shadow-host .md-bar .md-detail")
        toast_text = page.locator("#maskdock-shadow-host .md-bar .md-detail").text_content()
        assert "Pro" in toast_text
        assert page.evaluate("() => window.__uploaded || null") is None
    finally:
        context.close()
        shutil.rmtree(user_data_dir, ignore_errors=True)
