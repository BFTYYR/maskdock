# Changelog

## [0.1.0] - Tur 1
- **Engine (`extension/engine/`)**: Deterministic Layer-1 validators (Luhn, ISO 13616 Mod-97 IBAN, TCKN, US SSN, Shannon entropy + false-positive filter), 30+ linear-time (ReDoS-safe) secret/PII/context patterns, overlap-free format-preserving `redact`/`rehydrate` with `< 80 ms` 100 KB SLA.
- **Native-ZIP File Airlock (`zip_native.js`, `file_airlock.js`)**: Zero-dependency ZIP reader/writer using Web Streams `deflate-raw` + CRC32; sanitizes plaintext (`.env`, `.csv`, `.json`, etc.), `.docx`, and `.xlsx` XML text nodes; honest `SCANNED_PDF_UNSAFE` / `PDF_TEXT_WARNING` inspection; 5 MB cap.
- **MV3 Extension (`extension/`)**: Minimal-permission `manifest.json`, `TRUSTED_CONTEXTS` RAM vault in `background.js`, ProseMirror/Quill/React state-safe `editor_bridge.js`, `MAIN` world `network_airlock.js` fetch gate, CSS-isolated Shadow DOM action bar & response rehydration badges.
- **Verification (`tests/`)**: Playwright Chromium real-runtime unit, file airlock, full MV3 extension E2E, and MV3 store policy hygiene suites.
