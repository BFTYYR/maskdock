# MaskDock — Zero-Cloud Bidirectional AI Privacy Airlock

MaskDock is a zero-cloud, zero-dependency Manifest V3 browser extension (Chrome / Edge) and standalone Web Playground that stops secrets, financial numbers, PII, and sensitive Office/text files from leaking to AI chat interfaces — and locally rehydrates AI responses.

## Key Features
- **Deterministic 2-Layer Detection:** Luhn cards, ISO 13616 Mod-97 IBAN, TCKN, US SSN, Shannon entropy (`>= 3.8`) with false-positive filtering, and 30+ linear-time (ReDoS-safe) secret patterns.
- **Bidirectional Round-Trip:** Replaces secrets with `[[MD_TYPE_01]]` (or code-safe `MD_TYPE_01`) and restores them locally via `[Yerel Geri Aç]` / `[Gerçek Değerle Kopyala]`.
- **Native-ZIP File Airlock:** Sanitizes `.env`, `.csv`, `.json`, `.docx` (split `<w:t>` runs + headers/footers), and `.xlsx` (`sharedStrings.xml` + `sheet*.xml` inline strings & numeric cards) using browser-native `CompressionStream`/`DecompressionStream`.
- **Defense-in-Depth:** `MAIN` world `fetch` (`Request`/`URLSearchParams`/`FormData`) & `XMLHttpRequest` airlock + `ISOLATED` world ProseMirror/Quill/React editor bridge + Shadow DOM bar.
- **Zero-Trust Vault:** Secret mappings live exclusively in `background.js` `chrome.storage.session` (`TRUSTED_CONTEXTS`).

## Load Unpacked (Chrome / Edge)
1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select `C:\Users\behlu\maskdock\extension`.

## Run Tests, Build Site & Package
```powershell
python -m pytest tests -v
python tools/build_site.py
python tools/generate_store_assets.py
python tools/build_store_zip.py
```
