# MaskDock v1.2.1 — Launch Kit

Copyright (c) 2026 BFTYYR · License: [MIT](../LICENSE) · Contact: `behlulfaruk0@gmail.com`

All metrics below are directly measured from this repository on Windows 10 / Python 3.12 + headless Chromium (no invented benchmarks).

## 1. Verified Facts & Measurements

- **Architecture:** Zero-cloud Manifest V3 browser extension (Chrome / Edge / Firefox bundles) + offline PWA playground (`dist/site/`)
- **CSP (`extension/manifest.json`):** `script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; connect-src https://api.creem.io`
- **Declared permissions:** `storage`, `activeTab` + 6 AI chat `host_permissions` + opt-in `optional_host_permissions: ["https://*/*"]`
- **Automated tests:** `255` passed (`0` failed, `0` skipped), including `tests/test_adversarial_stress.py`
- **Adversarial stress latency (Phase 5):** 260 KB chunked mixed Turkish PII/secrets round-trip (`roundTripExact=true`, `deterministic=true`, `findings=9`) = **`42.8 ms`**; 100 KB ReDoS worst-case (`email_dots`) = **`42.3 ms`**
- **Security audit:** `appsec_redteam scan-frontend-f12` `100/100 PASS` (`0` CRITICAL, `0` HIGH) on `dist/site/`

## 2. GitHub Release Notes Draft (`v1.2.1`)

### English
MaskDock v1.2.1 is an MIT-licensed, zero-cloud Manifest V3 AI privacy airlock that redacts secrets, cards, IBANs, TCKNs, phones, emails, Office files, and screenshot metadata locally — and re-hydrates AI responses in the browser.

- `55+` deterministic detectors with dev false-positive immunity, 3 token modes (`[[MD_TYPE_01]]`, `MD_TYPE_01`, synthetic valid checksums), `.docx`/`.xlsx`/`.pdf` sanitization, and Canvas EXIF stripping (`canvas.toBlob("image/png")`).
- Zero-trust volatile RAM vault (`chrome.storage.session`, `TRUSTED_CONTEXTS`), `connect-src https://api.creem.io` (license check only) on extension pages, and offline ECDSA P-256 (`MDK1.`) license verification via WebCrypto.
- Fixed real phone-detection boundary bug caught by Phase 5 stress tests: `e164_phone` now catches values immediately following `=`, quotes, commas, or semicolons (e.g., `TEL=+90 532 123 45 67`).
- Added `docs/PRIVACY_AND_STORE_LISTING.md` verified against `extension/manifest.json` and `tests/test_adversarial_stress.py` (`255` passed; 260 KB round-trip `42.8 ms`, 100 KB ReDoS `42.3 ms`).

### Türkçe
MaskDock v1.2.1; MIT lisanslı, sıfır bulutlu bir Manifest V3 yapay zekâ gizlilik hava kilididir. Sırları, kartları, IBAN/TCKN/telefon/e-posta değerlerini, Ofis belgelerini ve ekran görüntüsü üst verilerini cihazda maskeler ve yanıtı tarayıcıda geri çözer.

- Geliştirici yanlış-pozitif bağışıklıklı `55+` deterministik dedektör, 3 jeton modu, `.docx`/`.xlsx`/`.pdf` temizleme ve Canvas EXIF silme.
- Uçucu RAM kasa (`chrome.storage.session`, `TRUSTED_CONTEXTS`), eklenti sayfalarında yalnız lisans denetimine izin veren `connect-src https://api.creem.io` ve WebCrypto tabanlı çevrimdışı `MDK1.` P-256 lisans doğrulama.
- Faz 5 stres testinde yakalanan telefon sınır hatası düzeltildi: `e164_phone` artık `=`, tırnak, virgül ve noktalı virgülden hemen sonra gelen numaraları (`TEL=+90 532 123 45 67`) da yakalar.
- `extension/manifest.json` izinleriyle doğrulanmış `docs/PRIVACY_AND_STORE_LISTING.md` ve `tests/test_adversarial_stress.py` eklendi (`255` geçti; 260 KB gidiş-dönüş `42.8 ms`, 100 KB ReDoS `42.3 ms`).

## 3. Technical Launch Post Drafts

### Show HN
**Title:** Show HN: MaskDock – Zero-cloud MV3 privacy airlock for AI chats (MIT, masking makes no request)

MaskDock is a zero-dependency Manifest V3 extension that intercepts API keys, Luhn cards, ISO 13616 Mod-97 IBANs, TCKNs, phones, `.docx`/`.xlsx`/PDF secrets, and screenshot EXIF metadata locally before pasting into AI chats (ChatGPT, Claude, Gemini, DeepSeek, Perplexity, Copilot), then restores tokens locally in replies.

Verified numbers:
- Extension pages run under `connect-src https://api.creem.io` (used only to check a Pro key) and `style-src 'self'`; only `storage`, `activeTab`, and those 6 AI hosts are declared (plus opt-in `optional_host_permissions`).
- `255` passing tests (`0` fail, `0` skip) including a 260 KB chunked mixed Turkish PII + secret payload completing lossless round-trip in `42.8 ms` and 100 KB regex-trap worst-case in `42.3 ms`.
- Writing the 260 KB stress test caught a real boundary gap in `e164_phone` (`TEL=+90 ...` missed `=` prefix), now fixed.

MIT-licensed source; optional Pro (`$19`, one-time) with a Creem license key for up to 3 devices.

### Reddit (`r/netsec` / `r/privacy`)
**Title:** MaskDock v1.2.1 (MIT): local-only MV3 extension that redacts secrets/PII before AI chats, with no request while masking

Sharing an open-source (MIT) Manifest V3 privacy airlock with zero backend, zero telemetry, and a browser policy that allows one address only: the Pro license check at Creem.

- Exact permissions in `extension/manifest.json`: `storage`, `activeTab`, 6 AI chat hosts, and opt-in `https://*/*`.
- Secret-to-token maps live only in volatile `chrome.storage.session` (`TRUSTED_CONTEXTS`).
- `255` passing Playwright + unit tests (`42.8 ms` on a 260 KB chunked round-trip, `42.3 ms` worst-case 100 KB ReDoS trap).

## 4. Direct License Inquiry Workflow

1. Buyer sends the order reference for Pro (`$19`), or the seat count for a multi-seat quote, to `behlulfaruk0@gmail.com`.
2. Vendor signs an offline `MDK1.` token outside the git repo via `python -B tools/fulfill_order.py`.
3. Buyer pastes the token into Settings -> License & Pro; WebCrypto verifies it locally with zero network calls.
