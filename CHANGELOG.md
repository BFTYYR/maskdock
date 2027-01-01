# Changelog

## [1.2.1] Perplexity on its real address, one Pro price
- Perplexity: the site answers on `www.perplexity.ai`, which the manifest did not list, so the extension stayed off there. Both addresses are listed now and the adapter treats them as one site.
- Pro is $19 one time in the extension, the studio, the site and the store texts. The studio page no longer shows a "regular" price that was never charged.
- The $7 per-seat plan is gone from the site, the terms and the refund page: it was shown but never sold. A multi-seat license is a question by e-mail.
- Browser tests wait for the content script's own ready signal instead of a fixed 350 ms pause; on a busy machine the first paste could arrive before the listener did. Their local servers queue 128 connections instead of 5.

## [1.2.0] Network airlock: sockets, beacons, frames and unreadable bodies
- `WebSocket.send` (text, `ArrayBuffer`, typed arrays) throws a `SecurityError`, and `navigator.sendBeacon` returns `false`, when the data holds a secret. Request URLs are checked in `XMLHttpRequest.open` and `fetch`.
- XHR and fetch bodies: `URLSearchParams`, `FormData` with files, `Blob`, `Document`, streams and objects that stringify are all read. Binary data was only checked up to 512 KB; it is now checked whole.
- Nothing is skipped silently: more than 32 MB (`OVERSIZE_UNSCANNED`), a stalled stream (`UNSCANNABLE_STREAM`) and a `Blob` in a socket frame, beacon or synchronous XHR (`UNSCANNABLE_BLOB`) are refused.
- Secrets hidden by form encoding, JSON escapes, invisible characters or unusual spaces and dashes are found, and so are a card followed by its expiry date and an IBAN followed by capitals.
- The airlock runs in every frame, including `about:blank` and `srcdoc`. A new `airlock_bridge.js` signs its control messages; before, any page script could post "shield off" or "allow".
- `chrome.storage.local`, which holds the license token, is closed to content scripts; they receive their five settings from the service worker.

## [1.1.6] Network airlock: URL-object fetch bypass closed
- `extension/network_airlock.js`: `fetch(new URL(...), init)` (and any other object fetch turns into a string) is now checked like a string URL; the page address was checked instead, so a secret could reach an AI prompt endpoint.
- Tests cover string, `URL`, stringifiable, `Request` and `XMLHttpRequest` + `URL` inputs, both blocked with a secret and sent unchanged when clean.

## [1.1.5] Deep hardening seal & Creem.io / CWS 2026 compliance
- Hardened MV3 sender/tabId trust boundary, extension-page sender verification, and WebCrypto `multi-kid` / `iat` clock-skew checks.
- Added `privacy.html` (Single Purpose, Limited Use, complete `manifest.json` justifications), `terms.html`, and `refund.html`, plus optional `--base-url` / `SITE_BASE_URL` canonical/OG metadata in `tools/build_site.py`.
- Unified version `1.1.5` across `extension/manifest.json`, receipts, store bundles, `dist/site/`, and documentation.

## [1.1.4] Release packaging & phone boundary fix
- `extension/engine/patterns.js`: `e164_phone` boundary now matches numbers after `=`, quotes, commas, and semicolons (`TEL=+90 532 123 45 67`).
- Added adversarial stress tests, `docs/PRIVACY_AND_STORE_LISTING.md`, and `docs/LAUNCH_KIT.md`.
- Unified version `1.1.4` across `extension/manifest.json`, receipts, store bundles, `dist/site/`, and documentation.

## [1.1.3] Launch polish
- `privacy.html`: the "Back to Home" link is now 44px tall (it measured 36px); `dist/site/index.html` and `privacy.html` both score 95/100 with 0 defects under a live Chromium audit.
- README and `site/README.md` state that Cloudflare Pages publishes `dist/site`, not the raw `site/` sources.
- One version, 1.1.3, across the extension manifest, receipts, store packages, `SHA256SUMS.txt` and the docs.

## [1.1.2] Phone masking + release hygiene
- Engine masks spaced and national phone numbers (`+90 532 123 45 67`, `0532 123 45 67`); they previously leaked.
- Store packages are named from `extension/manifest.json` (`maskdock-edge-v<version>.zip`); `tools/store_preflight_audit.py` checks MV3, remote code, unused permissions and CLEAN.
- `ruff check .` is clean under the minimal `pyproject.toml` config; blind `except Exception` blocks in tools narrowed.

## [1.1.1+site] Site: mobile input size + proof strip (was mislabelled 1.1.3)
- Visible `input`/`textarea` use 16px (inline) so iOS Safari does not auto-zoom.
- Hero shows a measured proof line: 0 bytes sent, 100% offline, 172/172 automated tests pass. Extension manifest unchanged at 1.1.1.

## [1.1.1] Honest Free / Pro boundary
- Web studio enforces the pricing cards: own Office/PDF upload, Synthetic mode, more than 5 custom terms and receipt download need a P-256 offline license; the web studio screenshot redactor is Free (the extension's in-chat paste redaction stays Pro).
- Team requests go to a real address, with copy-to-clipboard for visitors without a mail client. `MASKDOCK_POLAR_URL` can override the checkout link.
- `build_store_zip.py` reads the private signing key only with `--verify-signing-key`.

## [1.1.0] Privacy Studio
- Web studio rebuilt from `site/` sources: wide layout, saved dark/light theme, sample masked on first paint, paste-reply re-hydration, local custom dictionary.
- Interactive screenshot redactor (blackout, pixelate, undo, reset, metadata-free PNG) and an offline PWA with a cache-first service worker and a strict CSP.
- Pricing buttons all do something; the Pro button opens the offline license dialog until `POLAR_CHECKOUT_URL` is set. Extension package is downloadable from the site.
- Fix: custom dictionary terms that start or end with non-ASCII letters (for example Turkish names) are now matched.

## [1.0.0] UX v3
- Visor-M logo; Code-Safe token mode is free (Synthetic stays Pro); $9 launch price and pricing link; TR/EN copy and browser-language default; localized privacy receipt with manifest version; profile summary.

## [1.0.0] - Final Release (Tur 7 Autonomous UX, Flake-Free Suite & Release Seal)
- **Autonomous UX Layer (`redactor.js`, `content.js`, `shadow_bar.js`, `popup`, `options`)**: Added smart `Auto` token routing (`detectContentKind` selecting `synthetic`/`code` for structured/code text and `bracket` for prose; 4-button Popup Token Format bar); `Auto-Shield` non-blocking 5s `[Undo] · [Ignore]` toast; Pro `autoRehydrate` local ghost restoration (`md-ghost-hydrated`); and Sun/Moon SVG theme icon sync (`theme_icon.js`).
- **Flake-Free Suite & Release Manifest (`test_engine_validators.py`, `test_editor_and_airlock_e2e.py`, `build_store_zip.py`)**: Added deterministic V8 JIT warmup before 100 KB `< 80 ms` SLA measurement and deterministic `maskdockReady` wait in MV3 E2E tests; generated `dist/release_manifest.json` and sealed `v1.0.0`.

## [1.0.0-tur6] - Tur 6 Visual QA, Premium Store Assets & Release Bundle
- **5 Visual Bug Fixes & Real Render QA Gate (`styles.css`, `popup.html`, `options.html`, `onboarding.html`, `build_site.py`, `test_ui_v2_premium_gate.py`)**: Added `[hidden] { display: none !important; }` to isolate Popup tabs strictly; high-contrast Light/Dark `.tab-btn` and `.md-seg-btn` active states (`>= 4.5:1` WCAG AA); SVG Moon theme icon buttons; single-row `<= 68px` mobile site header + `2x2` preset grid; breathable `<mark>` spacing; 2-column Desktop Hero with Live Architecture Proof card and `--site-url` / `--checkout-url` CLI flags.
- **v1.0.0 Store Release (`manifest.json`, `generate_store_assets.py`, `STORE_LISTING.md`, `README.md`)**: Bumped manifest to `1.0.0`, regenerated 4 `1Password × Linear` store showcase PNGs in `artifacts/store/`, updated store listing & review justifications, and built `dist/maskdock-v1.0.0.zip`.

## [0.2.0-tur5] - Tur 5 (1Password × Linear UI/UX, 3-Tab Popup, Onboarding & 1440px Split-Pane Site)
- **Design System & 3-Tab Popup (`styles.css`, `popup.html`, `popup.js`, `shadow_bar.js`, `canvas_redactor.js`, `i18n.js`)**: Dark-first 60-30-10 design system (`#0B1120` / `#111827` / `#1E293B`) + Light theme with WCAG AA (`>= 4.5:1`) contrast, zero raw `<select>` or visible `Choose File` inputs (tactile `role="switch"` pills, segmented controls, custom dropzones), SVG shield-dock logo, EN-first default with zero-mixed-language `EN|TR` switcher, and `380px` 3-tab Popup (`Shield | Vault | Quick Scan`) with `LIST_VAULT_TOKENS`, 5s `REVEAL_SINGLE_TOKEN`, and Privacy Receipt export.
- **Options Cockpit & Onboarding Sandbox (`options.html`, `options.js`, `onboarding.html`, `onboarding.js`, `background.js`)**: 2-column settings cockpit with tactile category switches, one-click profile pills, Privacy Receipt JSON/HTML export, Universal Sites, and Polar/ECDSA licensing; interactive 20-second 3-step `onboarding.html` sandbox opened non-intrusively on install (`active: false`).
- **1440px Split-Pane Landing & Playground (`playground/`, `tools/build_site.py`, `tests/test_ui_v2_premium_gate.py`)**: Sticky header, compact hero, 1440px split-pane workbench with preset pills, live `<mark>` inline leak highlights (0 `innerHTML`), Bracket/Code-Safe/Synthetic segmented mode (fixed `SYN_SECRET` counter collision), File Airlock dropzone, live Canvas EXIF Redactor demo, Zero-Network proof, and 3-column pricing.

## [0.2.0-tur4] - Tur 4 (Engine v2, Canvas Screenshot Airlock, Pure-JS PDF & Streaming/SPA)
- **Engine v2 & EN/TR i18n (`validators.js`, `patterns.js`, `redactor.js`, `i18n.js`, `_locales/`)**: Expanded to 55+ linear-time signatures (GitLab, Azure SAS/Storage, GCP SA, Cloudflare, Supabase, Vercel, HuggingFace, SendGrid, Twilio, NPM, PyPI, Discord/Slack webhooks, Bearer/Basic auth, UK NINO, US ABA 3-7-1 checksum, EU VAT, BIP-39 seed phrases, JSON/YAML/ENV/TOML key-aware detection); developer false-positive immunity (UUID, Git SHA, CSS hex, SHA-256, semver, ISO dates, `127.0.0.1`/`localhost`, doc examples); `synthetic` format-preserving token mode (valid Mod-97 IBAN, Luhn card, `@maskdock.invalid`, `10.255.x.x`, `sk_test_maskdock_`); `ignoredHashes` session ignore; `default_locale: "en"` + EN/TR `_locales`.
- **Canvas Screenshot Airlock, Pure-JS PDF & Privacy Receipt (`canvas_redactor.js`, `pdf_native.js`, `receipt.js`)**: Shadow DOM `<canvas>` redactor (`Solid Black` / `Pixelate Blur`) stripping 100% of EXIF/GPS metadata via `canvas.toBlob("image/png")`; pure-JS `DecompressionStream('deflate')` `/FlateDecode` PDF text extractor producing masked `.txt` summaries & category reports (plus honest `SCANNED_PDF_UNSAFE`); zero-secret JSON/HTML Local Privacy Receipt.
- **Streaming SSE, `<pre><code>` Copy Original, SPA & Image Paste (`content.js`, `shadow_bar.js`, `background.js`)**: Image paste interception into Canvas Redactor; debounced `MutationObserver` for chunked streaming & `<pre><code>` `Copy Original` / `Reveal` (both bracket and synthetic tokens); `history.pushState` / `popstate` SPA resilience; `"Ignore for session"`; `LIST_VAULT_TOKENS` (masked previews, 0 raw secrets) and `REVEAL_SINGLE_TOKEN`.

## [0.2.0] - Tur 3 (Commercialization, Static Site & Store Packaging)
- **Entitlements & Polar.sh Bridge (`extension/engine/entitlements.js`, `background.js`, `options.js`)**: Deterministic Free vs. Pro (`$14 Launch / $19`) feature gate (Free: 6 AI sites, plaintext file airlock, 5 custom terms; Pro: `.docx`/`.xlsx` Office airlock, unlimited dictionary, work profiles, code-safe token mode, Universal Site Mode via `optional_host_permissions`, signed policy JSON). Two-path offline-first activation: zero-network ECDSA P-256 or explicit user-triggered one-time `api.polar.sh` permission request.
- **Field Edge-Case Hardening**: OpenXML-safe `.xlsx` `<c>` cell sanitization (strips conflicting `<f>` formulas and prevents cross-cell regex bleed; verified with `openpyxl`), `Blob` (`<= 512 KB`) & `Uint8Array`/`ArrayBuffer` `fetch` airlock coverage, and selection-preserving multi-paste in `editor_bridge.js` & `content.js`.
- **Publishable Static Site (`tools/build_site.py` -> `dist/site/`)**: Standalone landing page, pricing table, live zero-server Web Playground, and HTTPS `privacy.html` with 0 404s and WCAG AA (`>= 4.5:1`) contrast verified in Light & Dark modes.
- **Store Showcase & Release (`tools/generate_store_assets.py`, `docs/STORE_LISTING.md`)**: Generated 4 Chrome Web Store / Edge Add-ons showcase PNGs in `artifacts/store/`, complete store listing & permission justifications, and `dist/maskdock-v0.2.0.zip`.

## [0.1.0] - Tur 1 & Tur 2
- **Engine (`extension/engine/`)**: Deterministic Layer-1 validators (Luhn, ISO 13616 Mod-97 IBAN, TCKN, US SSN, Shannon entropy + false-positive filter), 30+ linear-time (ReDoS-safe) secret/PII/context patterns, overlap-free format-preserving `redact`/`rehydrate` with `< 80 ms` 100 KB SLA.
- **Native-ZIP File Airlock (`zip_native.js`, `file_airlock.js`)**: Zero-dependency ZIP reader/writer using Web Streams `deflate-raw` + CRC32; sanitizes plaintext (`.env`, `.csv`, `.json`, etc.), `.docx` (including split `<w:t>` runs and headers/footers/comments), and `.xlsx` (`sharedStrings.xml` + `sheet*.xml` inlineStr and numeric cells); honest `SCANNED_PDF_UNSAFE` / `PDF_TEXT_WARNING` inspection; 5 MB cap.
- **MV3 Extension (`extension/`)**: Minimal-permission `manifest.json`, `TRUSTED_CONTEXTS` RAM vault in `background.js` (SW-sleep-resilient `chrome.storage.session`), ProseMirror/Quill/React state-safe `editor_bridge.js`, `MAIN` world `network_airlock.js` (`fetch`, `Request`, `URLSearchParams`, `FormData`, `XMLHttpRequest`), CSS-isolated Shadow DOM action bar & response rehydration badges.
- **UI, Playground & Release (`extension/ui/`, `playground/`, `tools/`)**: Dual-theme 60-30-10 Popup & Options (categories, custom dictionary, profiles, policy JSON export/import), zero-server Web Playground, offline WebCrypto ECDSA P-256 license verifier, and `tools/build_store_zip.py` store packager.
- **Verification (`tests/`)**: Playwright Chromium real-runtime unit, file airlock, full MV3 extension E2E, MV3 store policy hygiene, ECDSA license, responsive UI, and store ZIP packaging suites.
