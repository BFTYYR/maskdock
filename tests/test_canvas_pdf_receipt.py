import json
import struct
import sys
import time
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

from sign_license_dev import generate_ephemeral_keypair, sign_license_payload  # noqa: E402


def _make_png_with_fake_exif(width: int, height: int, rgba: tuple[int, int, int, int], exif_payload: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    row = b"\x00" + (bytes(rgba) * width)
    idat = zlib.compress(row * height)
    # Inject both eXIf and tEXt chunks with sensitive GPS/secret strings
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"eXIf", exif_payload)
        + chunk(b"tEXt", b"Comment\x00" + exif_payload)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


def _make_flate_pdf(stream_text: str) -> bytes:
    compressed = zlib.compress(stream_text.encode("latin-1"))
    return (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
        + f"5 0 obj << /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("latin-1")
        + compressed
        + b"\nendstream\nendobj\n%%EOF"
    )


def test_canvas_redactor_strips_exif_and_blacks_out_pixels(engine_page):
    secret_exif = b"Exif\x00\x00GPSLatitude=41.0082;Secret=AKIA" b"9X7K2M4P8Q1R5T3V"
    raw_png = _make_png_with_fake_exif(80, 80, (255, 40, 40, 255), secret_exif)
    assert b"GPSLatitude" in raw_png
    assert b"AKIA" b"9X7K2M4P8Q1R5T3V" in raw_png

    res = engine_page.evaluate(
        """async (pngBytes) => {
            const mod = await import('/extension/ui/canvas_redactor.js');
            const f = new File([new Uint8Array(pngBytes)], 'shot.png', { type: 'image/png' });
            const cleanFile = await mod.exportRedactedPngFile(f, [{ x: 10, y: 10, w: 40, h: 40, mode: 'solid' }]);
            const outBuf = await cleanFile.arrayBuffer();
            const outBytes = Array.from(new Uint8Array(outBuf));

            // Read pixel at (20, 20) inside redacted box and (70, 70) outside box
            const img = await mod.loadFileToBitmapOrImage(cleanFile);
            const c = document.createElement('canvas');
            c.width = img.width; c.height = img.height;
            const ctx = c.getContext('2d');
            ctx.drawImage(img, 0, 0);
            const inside = Array.from(ctx.getImageData(20, 20, 1, 1).data);
            const outside = Array.from(ctx.getImageData(70, 70, 1, 1).data);
            return { name: cleanFile.name, outBytes, inside, outside };
        }""",
        list(raw_png),
    )
    out_raw = bytes(res["outBytes"])
    assert out_raw.startswith(b"\x89PNG\r\n\x1a\n")
    assert b"eXIf" not in out_raw
    assert b"GPSLatitude" not in out_raw
    assert b"AKIA" b"9X7K2M4P8Q1R5T3V" not in out_raw
    assert res["inside"] == [0, 0, 0, 255]
    assert res["outside"][0] > 200  # red pixel preserved outside box


def test_canvas_redactor_interactive_shadow_dom_modal_blur_and_apply(engine_page):
    raw_png = _make_png_with_fake_exif(120, 120, (200, 100, 50, 255), b"GPS=123")
    res = engine_page.evaluate(
        """async (pngBytes) => {
            const mod = await import('/extension/ui/canvas_redactor.js');
            const f = new File([new Uint8Array(pngBytes)], 'modal.png', { type: 'image/png' });
            const promise = mod.openCanvasRedactor(f);
            await new Promise(r => setTimeout(r, 80));
            const host = document.getElementById('maskdock-canvas-host');
            const sr = host.shadowRoot;
            sr.querySelector('[data-action="mode-blur"]').click();
            sr.querySelector('[data-action="apply"]').click();
            const out = await promise;
            return { action: out.action, fileName: out.file?.name, size: out.file?.size };
        }""",
        list(raw_png),
    )
    assert res["action"] == "apply"
    assert res["fileName"] == "modal_clean.png"
    assert res["size"] > 100


def test_pdf_native_flatedecode_extracts_and_masks_summary(engine_page):
    stream_content = (
        "BT\n/F1 12 Tf\n72 720 Td\n"
        "(IBAN: TR330006100519786457841326) Tj\n"
        "[(Key: ) (sk-" "proj-TestKey1234567890abcdefghij)] TJ\n"
        "ET\n"
    )
    pdf_bytes = _make_flate_pdf(stream_content)
    res = engine_page.evaluate(
        """async (pdfArr) => {
            const pdf = await import('/extension/engine/pdf_native.js');
            return await pdf.inspectPdfNative(new Uint8Array(pdfArr));
        }""",
        list(pdf_bytes),
    )
    assert res["status"] == "PDF_TEXT_WARNING"
    assert res["safeToUpload"] is False
    assert len(res["findings"]) == 2
    assert "TR330006100519786457841326" not in res["summaryText"]
    assert "sk-" "proj-TestKey1234567890abcdefghij" not in res["summaryText"]
    assert "[[MD_IBAN_01]]" in res["summaryText"]
    assert "[[MD_OPENAI_KEY_01]]" in res["summaryText"]
    assert res["categoryCounts"]["finance"] == 1
    assert res["categoryCounts"]["api"] == 1


def test_pdf_native_uncompressed_tj_array_detected(engine_page):
    raw_pdf = (
        b"%PDF-1.4\n/Font << /F1 2 0 R >>\n"
        b"BT [(Card: ) (4111111111111111)] TJ ET\n%%EOF"
    )
    res = engine_page.evaluate(
        """async (pdfArr) => {
            const pdf = await import('/extension/engine/pdf_native.js');
            return await pdf.inspectPdfNative(new Uint8Array(pdfArr));
        }""",
        list(raw_pdf),
    )
    assert res["status"] == "PDF_TEXT_WARNING"
    assert any(f["tokenType"] == "CARD" for f in res["findings"])
    assert "4111111111111111" not in res["summaryText"]


def test_pdf_native_scanned_image_pdf_honest_unsafe(engine_page):
    scanned_pdf = b"%PDF-1.4\n1 0 obj << /Type /XObject /Subtype /Image /Width 1000 >> endobj\n%%EOF"
    res = engine_page.evaluate(
        """async (pdfArr) => {
            const pdf = await import('/extension/engine/pdf_native.js');
            return await pdf.inspectPdfNative(new Uint8Array(pdfArr));
        }""",
        list(scanned_pdf),
    )
    assert res["status"] == "SCANNED_PDF_UNSAFE"
    assert res["safeToUpload"] is False
    assert res["summaryText"] is None


def test_privacy_receipt_zero_raw_secrets_in_json_and_html(engine_page):
    raw_secret = "sk-" "proj-UltraSecret9999999999999999"
    res = engine_page.evaluate(
        """async (secret) => {
            const rec = await import('/extension/engine/receipt.js');
            const receipt = rec.buildPrivacyReceipt({
                categoryCounts: { api: 3, finance: 2, [secret]: 1 },
                blockedCount: 6,
                tokenCount: 5,
                engineVersion: '0.2.0',
                mode: 'synthetic',
                leakedField: secret,
            });
            const html = rec.renderPrivacyReceiptHtml(receipt);
            return { receipt, html };
        }""",
        raw_secret,
    )
    json_str = json.dumps(res["receipt"])
    assert raw_secret not in json_str
    assert raw_secret not in res["html"]
    assert res["receipt"]["schema"] == "maskdock.receipt.v1"
    assert res["receipt"]["attestation"]["rawSecretsStored"] == 0
    assert res["receipt"]["attestation"]["externalNetworkCalls"] == 0
    assert res["receipt"]["categories"]["api"] == 3
    assert res["receipt"]["categories"]["finance"] == 2
    assert res["receipt"]["categories"]["other"] == 1


def test_new_tur4_pro_features_gated_in_free_and_unlocked_in_pro(engine_page):
    priv, pub_jwk = generate_ephemeral_keypair()
    token = sign_license_payload(priv, {
        "tier": "pro",
        "exp": int(time.time()) + 86400,
        "seats": 1,
    })
    new_features = [
        "synthetic_mode",
        "screenshot_redactor",
        "pdf_text_airlock",
        "privacy_receipt",
        "code_block_copy",
    ]
    res = engine_page.evaluate(
        """async ({ token, pub_jwk, feats }) => {
            const ent = await import('/extension/engine/entitlements.js');
            const free = await ent.resolveEntitlements({});
            const pro = await ent.resolveEntitlements(
                { proLicense: { source: 'ecdsa', token } },
                { publicKeyJwk: pub_jwk }
            );
            return {
                freeAllowed: feats.map(f => ent.checkFeatureGate(free, f).allowed),
                proAllowed: feats.map(f => ent.checkFeatureGate(pro, f).allowed),
            };
        }""",
        {"token": token, "pub_jwk": pub_jwk, "feats": new_features},
    )
    assert res["freeAllowed"] == [False, False, False, False, False]
    assert res["proAllowed"] == [True, True, True, True, True]
