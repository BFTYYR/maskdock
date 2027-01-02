# MaskDock v1.2.1 — Privacy Statement & Store Listing

Copyright (c) 2026 BFTYYR · License: [MIT](../LICENSE) · Contact: `behlulfaruk0@gmail.com`

This document is verified directly against `extension/manifest.json` (`manifest_version: 3`, `version: "1.2.1"`).

## Store Metadata (Chrome Web Store / Microsoft Edge Add-ons)

- **Name:** MaskDock — Local AI Privacy Airlock
- **Short description:** `Stop API keys, cards, IBANs, PII & .docx/.xlsx secrets from leaking to AI chats. 100% local, zero-cloud MV3 airlock.`
- **Category:** Productivity / Developer Tools
- **Default locale:** `en` (UI supports `EN | TR`)
- **Runtime dependencies:** None (`0` external npm/runtime packages, `0` remote scripts/CDNs)

## Single Purpose & Limited Use Disclosure (Chrome Web Store Aug 2026)

- **Single Purpose:** Locally detecting and masking sensitive secrets, financial identifiers, and personal data before text, files, or screenshots are submitted to AI chat interfaces, and locally restoring tokens inside AI responses on the user's own device.
- **Limited Use:** MaskDock does not collect, sell, transfer, or use user data for advertising, tracking, or creditworthiness. Zero remote code is loaded or executed.
- **AI Platform Integrity:** MaskDock is strictly a user-side data-privacy tool; it does not alter, disable, or interfere with any AI provider's safety filters or moderation systems.

## Verified `extension/manifest.json` Permissions & Declarations

| Field | Exact Declared Value | Plain-Language Justification |
| :--- | :--- | :--- |
| `permissions` | `storage`, `activeTab` | `storage` keeps user settings in `chrome.storage.local` and ephemeral token maps in volatile `chrome.storage.session`. `activeTab` queries/clears the active tab's counter and RAM vault only when the user opens the popup. |
| `host_permissions` | `https://chatgpt.com/*`, `https://claude.ai/*`, `https://gemini.google.com/*`, `https://chat.deepseek.com/*`, `https://perplexity.ai/*`, `https://copilot.microsoft.com/*` | Restricts automatic redaction/re-hydration scripts strictly to these 6 AI chat hosts. No `<all_urls>`, `tabs`, `cookies`, or `history`. |
| `optional_host_permissions` | `https://*/*` | Requested only at runtime via `chrome.permissions.request()` if a Pro user explicitly enables a custom domain. |
| `content_scripts` | `MAIN`: `network_airlock.js` (`document_start`); `ISOLATED`: `airlock_bridge.js` (`document_start`), `content.js` (`document_idle`); all frames of the 6 hosts | Inspects outgoing prompt submissions and restores masked tokens strictly on the 6 approved AI chat hosts; transmits zero data to BFTYYR or third parties. |
| `web_accessible_resources` | `engine/*.js`, `adapters/*.js`, `ui/*.js` (matched to the 6 AI chat hosts) | Exposes bundled local extension modules strictly to those 6 hosts; zero remote scripts are fetched or executed. |
| `content_security_policy.extension_pages` | `script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; connect-src https://api.creem.io` | Blocks every outbound connection except the Creem license check, and blocks inline scripts/styles, plugins, and form submissions from extension pages. |

## Zero-Data-Collection Privacy Statement

- **One possible connection:** Extension pages and the service worker enforce `connect-src https://api.creem.io`. It is used only to activate, confirm (about weekly) and clear a Creem license key the user entered; it carries the key and the activation id, never page content. Free users cause no request.
- **No MaskDock servers, accounts, or telemetry:** MaskDock does not operate a backend server, analytics tracker, crash reporter, or advertising SDK.
- **Local-only processing:** Secret detection, masking, response re-hydration, `.docx`/`.xlsx`/`.pdf` sanitization, screenshot EXIF stripping (`canvas.toBlob("image/png")`), and `MDK1.` ECDSA P-256 license verification run entirely on the user's device.
- **Ephemeral secret vault:** Token-to-secret mappings are stored only in volatile `chrome.storage.session` (`TRUSTED_CONTEXTS`) and are cleared when the browser session ends or when the user clears the vault.
- **Data deletion:** Uninstalling the extension or clearing extension storage removes all local settings and dictionary entries immediately.
- **Billing & Contact:** Hosted checkout (when enabled) is processed by Creem.io as Merchant of Record with a 14-day full refund policy. Pro is a single payment, not a subscription. Contact: `behlulfaruk0@gmail.com`.

## Free vs. Pro

- **Free ($0, MIT source):** Unlimited text redaction on 6 AI sites, RAM vault, plaintext file airlock (`.env`, `.txt`, `.json`, `.csv`), up to 5 custom dictionary terms.
- **Pro ($19 one-time) — license key from Creem, up to 3 devices (signed `MDK1.` keys keep working):** `.docx`/`.xlsx`/`.pdf` airlock, in-chat screenshot EXIF redactor, synthetic token mode, streaming `<pre><code>` Copy Original, Privacy Receipts, custom domains (`optional_host_permissions`), policy JSON export/import, unlimited dictionary. Support: `behlulfaruk0@gmail.com`.
