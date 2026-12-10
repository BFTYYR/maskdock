import io
import xml.etree.ElementTree as ET
import zipfile


def _run_file_airlock(page, raw_bytes: bytes, file_name: str):
    payload = {"bytes": list(raw_bytes), "fileName": file_name}
    return page.evaluate(
        """async ({ bytes, fileName }) => {
            const airlock = await import('/extension/engine/file_airlock.js');
            const res = await airlock.processFileBytes(new Uint8Array(bytes), fileName);
            return {
                status: res.status,
                safeToUpload: res.safeToUpload,
                findings: res.findings,
                message: res.message,
                cleanBytes: res.cleanBytes ? Array.from(res.cleanBytes) : null,
            };
        }""",
        payload,
    )


def _build_minimal_docx(paragraph_text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>{paragraph_text}</w:t></w:r></w:p></w:body>"
            "</w:document>",
        )
    return buf.getvalue()


def _build_minimal_xlsx(shared_strings: list[str]) -> bytes:
    buf = io.BytesIO()
    items = "".join(f"<si><t>{s}</t></si>" for s in shared_strings)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            "</Types>",
        )
        zf.writestr(
            "xl/sharedStrings.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{items}</sst>',
        )
    return buf.getvalue()


def test_docx_native_zip_round_trip_valid_xml(engine_page):
    raw_docx = _build_minimal_docx(
        "Confidential AWS AKIA" "9X7K2M4P8Q1R5T3V and IBAN TR330006100519786457841326"
    )
    res = _run_file_airlock(engine_page, raw_docx, "report.docx")
    assert res["status"] == "REDACTED"
    assert res["safeToUpload"] is True
    assert res["cleanBytes"] is not None

    cleaned_bytes = bytes(res["cleanBytes"])
    with zipfile.ZipFile(io.BytesIO(cleaned_bytes), "r") as zf:
        assert "word/document.xml" in zf.namelist()
        xml_bytes = zf.read("word/document.xml")

    root = ET.fromstring(xml_bytes)
    text_content = "".join(root.itertext())
    assert "AKIA" "9X7K2M4P8Q1R5T3V" not in text_content
    assert "TR330006100519786457841326" not in text_content
    assert "[[MD_AWS_KEY_01]]" in text_content
    assert "[[MD_IBAN_01]]" in text_content


def test_xlsx_native_zip_round_trip_valid_xml(engine_page):
    raw_xlsx = _build_minimal_xlsx([
        "Employee",
        "alice@acme.org",
        "sk_live_51TestStripeKey1234567890",
    ])
    res = _run_file_airlock(engine_page, raw_xlsx, "payroll.xlsx")
    assert res["status"] == "REDACTED"
    assert res["safeToUpload"] is True

    cleaned_bytes = bytes(res["cleanBytes"])
    with zipfile.ZipFile(io.BytesIO(cleaned_bytes), "r") as zf:
        xml_bytes = zf.read("xl/sharedStrings.xml")

    root = ET.fromstring(xml_bytes)
    text_content = "".join(root.itertext())
    assert "alice@acme.org" not in text_content
    assert "sk_live_51TestStripeKey1234567890" not in text_content
    assert "[[MD_EMAIL_01]]" in text_content
    assert "[[MD_STRIPE_KEY_01]]" in text_content


def test_env_plaintext_file_redacted(engine_page):
    raw_env = b"PORT=8080\nOPENAI_API_KEY=sk-" b"proj-TestKey1234567890abcdefghij\n"
    res = _run_file_airlock(engine_page, raw_env, ".env")
    assert res["status"] == "REDACTED"
    assert res["safeToUpload"] is True
    out = bytes(res["cleanBytes"]).decode("utf-8")
    assert "PORT=8080" in out
    assert "sk-" "proj-TestKey1234567890abcdefghij" not in out
    assert "[[MD_OPENAI_KEY_01]]" in out


def test_csv_plaintext_file_redacted(engine_page):
    raw_csv = b"name,email,iban\nAlice,alice@acme.io,TR330006100519786457841326\n"
    res = _run_file_airlock(engine_page, raw_csv, "customers.csv")
    assert res["status"] == "REDACTED"
    out = bytes(res["cleanBytes"]).decode("utf-8")
    assert "alice@acme.io" not in out
    assert "TR330006100519786457841326" not in out
    assert "[[MD_EMAIL_01]]" in out
    assert "[[MD_IBAN_01]]" in out


def test_file_over_5mb_rejected(engine_page):
    oversized = b"A" * (5 * 1024 * 1024 + 1)
    res = _run_file_airlock(engine_page, oversized, "huge.txt")
    assert res["status"] == "TOO_LARGE"
    assert res["safeToUpload"] is False
    assert res["cleanBytes"] is None


def test_scanned_pdf_honest_unsafe_warning(engine_page):
    fake_scanned_pdf = (
        b"%PDF-1.4\n1 0 obj << /Type /XObject /Subtype /Image /Width 800 /Height 600 >> endobj\n%%EOF"
    )
    res = _run_file_airlock(engine_page, fake_scanned_pdf, "scan.pdf")
    assert res["status"] == "SCANNED_PDF_UNSAFE"
    assert res["safeToUpload"] is False
    assert res["cleanBytes"] is None
    assert "SCANNED_PDF_UNSAFE" in res["message"]


def test_text_pdf_warning_with_secret_detection(engine_page):
    fake_text_pdf = (
        b"%PDF-1.4\n/Font << /F1 2 0 R >>\nBT (Secret AKIA" b"9X7K2M4P8Q1R5T3V) Tj ET\n%%EOF"
    )
    res = _run_file_airlock(engine_page, fake_text_pdf, "contract.pdf")
    assert res["status"] == "PDF_TEXT_WARNING"
    assert res["safeToUpload"] is False
    assert len(res["findings"]) >= 1


def test_docx_split_wt_runs_and_header_redacted(engine_page):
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
            "<w:body><w:p>"
            "<w:r><w:t>Stripe: </w:t></w:r>"
            "<w:r><w:t>sk_live_</w:t></w:r>"
            "<w:r><w:t>51TestStripeKey1234567890</w:t></w:r>"
            "</w:p></w:body></w:document>",
        )
        zf.writestr(
            "word/header1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:p><w:r><w:t>Header IBAN TR330006100519786457841326</w:t></w:r></w:p>"
            "</w:hdr>",
        )

    res = _run_file_airlock(engine_page, buf.getvalue(), "split_runs.docx")
    assert res["status"] == "REDACTED"
    assert res["safeToUpload"] is True

    with zipfile.ZipFile(io.BytesIO(bytes(res["cleanBytes"])), "r") as zf:
        doc_root = ET.fromstring(zf.read("word/document.xml"))
        hdr_root = ET.fromstring(zf.read("word/header1.xml"))

    doc_text = "".join(doc_root.itertext())
    hdr_text = "".join(hdr_root.itertext())
    assert "sk_live_51TestStripeKey1234567890" not in doc_text
    assert "[[MD_STRIPE_KEY_01]]" in doc_text
    assert "TR330006100519786457841326" not in hdr_text
    assert "[[MD_IBAN_01]]" in hdr_text


def test_xlsx_sheet_xml_numeric_card_and_inlinestr_redacted(engine_page):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/></Types>',
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheetData><row r=\"1\">"
            '<c r="A1"><v>4111111111111111</v></c>'
            '<c r="B1" t="inlineStr"><is><t>Key AKIA' '9X7K2M4P8Q1R5T3V</t></is></c>'
            '<c r="C1"><v>42</v></c>'
            "</row></sheetData></worksheet>",
        )

    res = _run_file_airlock(engine_page, buf.getvalue(), "cards.xlsx")
    assert res["status"] == "REDACTED"
    assert res["safeToUpload"] is True

    with zipfile.ZipFile(io.BytesIO(bytes(res["cleanBytes"])), "r") as zf:
        sheet_xml = zf.read("xl/worksheets/sheet1.xml")

    root = ET.fromstring(sheet_xml)
    text_all = "".join(root.itertext())
    assert "4111111111111111" not in text_all
    assert "AKIA" "9X7K2M4P8Q1R5T3V" not in text_all
    assert "[[MD_CARD_01]]" in text_all
    assert "[[MD_AWS_KEY_01]]" in text_all
    assert "42" in text_all
    assert 'r="A1" t="inlineStr"' in sheet_xml.decode("utf-8")
