# MaskDock — Zero-Cloud Bidirectional AI Privacy Airlock (`v1.0.0`)

MaskDock is a zero-cloud, zero-dependency Manifest V3 browser extension (Chrome / Edge) and standalone Web Playground that stops secrets, financial numbers, PII, Office files, and screenshot metadata from leaking to AI chat interfaces — and locally re-hydrates AI responses.

## Key Features
- **55+ Deterministic Detectors & Dev Immunity:** Luhn cards, ISO 13616 Mod-97 IBAN, US ABA 3-7-1 routing, UK NINO, EU VAT, TCKN, US SSN, BIP-39 seed phrases, JSON/YAML/ENV/TOML key-value secrets, and 40+ SaaS/cloud keys (`< 80 ms` 100 KB SLA) with zero false alarms on UUIDs, Git SHAs, CSS hex, or doc examples.
- **3 Token Modes:** `[[MD_TYPE_01]]` (Bracket), `MD_TYPE_01` (Code-Safe), and **Synthetic Mode** (format-preserving valid Mod-97 IBANs, Luhn cards, `@maskdock.invalid` emails, `sk_test_maskdock_` keys).
- **Office, Pure-JS PDF & Screenshot Canvas Airlock:** Sanitizes `.env`, `.csv`, `.json`, `.docx`, `.xlsx`, `/FlateDecode` PDFs (masked `.txt` summary + honest `SCANNED_PDF_UNSAFE`), and pasted screenshots (stripping 100% of EXIF/GPS metadata via `canvas.toBlob("image/png")`).
- **3-Tab Popup, Onboarding & Privacy Receipt:** `Shield | Vault | Quick Scan` 380px cockpit with 5-second single-token reveal, interactive 20s Onboarding sandbox, EN-first i18n (`EN|TR`), and zero-secret JSON/HTML Privacy Receipts.
- **Zero-Trust Vault:** Secret mappings live exclusively in `background.js` `chrome.storage.session` (`TRUSTED_CONTEXTS`).

## Load Unpacked (Chrome / Edge)
1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select `C:\Users\behlu\maskdock\extension`.

## Run Tests, Build Site & Package
```powershell
python -m pytest tests -v
python tools/build_site.py --site-url https://maskdock.pages.dev --checkout-url https://polar.sh/maskdock/pro
python tools/generate_store_assets.py
python tools/build_store_zip.py
```
