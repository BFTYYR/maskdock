# MaskDock — Zero-Cloud Bidirectional AI Privacy Airlock (`v1.2.1`)

MaskDock is a zero-cloud, zero-dependency Manifest V3 browser extension (Chrome / Edge) and standalone Web Playground that stops secrets, financial numbers, PII, Office files, and screenshot metadata from leaking to AI chat interfaces — and locally re-hydrates AI responses.

## Key Features
- **55+ Deterministic Detectors & Dev Immunity:** Luhn cards, ISO 13616 Mod-97 IBAN, US ABA 3-7-1 routing, UK NINO, EU VAT, TCKN, US SSN, BIP-39 seed phrases, JSON/YAML/ENV/TOML key-value secrets, and 40+ SaaS/cloud keys (`< 80 ms` 100 KB SLA) with zero false alarms on UUIDs, Git SHAs, CSS hex, or doc examples.
- **3 Token Modes:** `[[MD_TYPE_01]]` (Bracket), `MD_TYPE_01` (Code-Safe), and **Synthetic Mode** (format-preserving valid Mod-97 IBANs, Luhn cards, `@maskdock.invalid` emails, `sk_test_maskdock_` keys).
- **Office, Pure-JS PDF & Screenshot Canvas Airlock:** Sanitizes `.env`, `.csv`, `.json`, `.docx`, `.xlsx`, `/FlateDecode` PDFs (masked `.txt` summary + honest `SCANNED_PDF_UNSAFE`), and pasted screenshots (stripping 100% of EXIF/GPS metadata via `canvas.toBlob("image/png")`).
- **3-Tab Popup, Onboarding & Privacy Receipt:** `Shield | Vault | Quick Scan` 380px cockpit with 5-second single-token reveal, interactive 20s Onboarding sandbox, EN-first i18n (`EN|TR`), and zero-secret JSON/HTML Privacy Receipts.
- **Zero-Trust Vault:** Secret mappings live exclusively in `background.js` `chrome.storage.session` (`TRUSTED_CONTEXTS`).
- **One Allowed Address:** Masking makes no request and there is no telemetry. Extension pages run with `connect-src https://api.creem.io` and `style-src 'self'`; that address is used only to activate, confirm (about weekly) and clear a Creem license key the user enters, and it gets the key and an activation id, never text or files. An `MDK1.<payload>.<signature>` ECDSA P-256 token is verified on the device by WebCrypto without a request. Settings, License & Pro shows plan, seats and expiry and can clear it. Signed orders are made offline with `tools/fulfill_order.py`.

## Load Unpacked (Chrome / Edge)
1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select the `extension` folder inside your local clone of this repository.

## Run Tests, Build Site & Package
```powershell
python -m pytest tests -v
python tools/build_site.py --site-url https://maskdock.pages.dev
python tools/generate_store_assets.py
python tools/build_store_zip.py
python tools/build_store_bundles.py   # Chrome, Edge and Firefox MV3 zips + dist/SHA256SUMS.txt
```

## Deploy the site to Cloudflare Pages
The publish directory is **`dist/site`**, not the raw `site/` folder. `site/` holds sources only: the build copies the shared engine and UI modules into `dist/site`, concatenates `styles.css`, stamps the service-worker cache and writes the final `index.html`, so `site/` alone is a broken page.

1. Build: `python tools/build_site.py --site-url https://maskdock.pages.dev`
2. Cloudflare Pages: **Build command** `python tools/build_site.py`, **Build output directory** `dist/site`, no framework preset. Or from a terminal: `npx wrangler pages deploy dist/site --project-name maskdock`.
3. Keep `dist/site/_headers`; it carries the strict CSP.

## License
Released under the [MIT License](LICENSE) (`Copyright (c) 2026 BFTYYR`).

Pro is `$19`, one time, for up to 3 devices; the key comes with the Creem receipt and is confirmed with Creem about once a week. If Creem cannot be reached, Pro keeps working for 30 days after the last confirmation. Multi-seat signed tokens (`MDK1.`, ECDSA P-256) are requested via `behlulfaruk0@gmail.com`. No telemetry and no account.
