# MaskDock v1.1.4 — Privacy Statement & Store Listing

Copyright (c) 2026 BFTYYR · License: [MIT](../LICENSE) · Contact: `behlulfaruk0@gmail.com`

This document is verified directly against `extension/manifest.json` (`manifest_version: 3`, `version: "1.1.4"`).

## Store Metadata (Chrome Web Store / Microsoft Edge Add-ons)

- **Name:** MaskDock — Local AI Privacy Airlock
- **Short description:** `Stop API keys, cards, IBANs, PII & .docx/.xlsx secrets from leaking to AI chats. 100% local, zero-cloud MV3 airlock.`
- **Category:** Productivity / Developer Tools
- **Default locale:** `en` (UI supports `EN | TR`)
- **Runtime dependencies:** None (`0` external npm/runtime packages, `0` remote scripts/CDNs)

## Verified `extension/manifest.json` Permissions

| Field | Exact Declared Value | Why It Is Needed |
| :--- | :--- | :--- |
| `permissions` | `storage`, `activeTab` | `storage` keeps user settings in `chrome.storage.local` and ephemeral token maps in volatile `chrome.storage.session`. `activeTab` queries/clears the active tab's counter and RAM vault only when the user opens the popup. |
| `host_permissions` | `https://chatgpt.com/*`, `https://claude.ai/*`, `https://gemini.google.com/*`, `https://chat.deepseek.com/*`, `https://perplexity.ai/*`, `https://copilot.microsoft.com/*` | Restricts automatic redaction/re-hydration scripts strictly to these 6 AI chat hosts. No `<all_urls>`, `tabs`, `cookies`, or `history`. |
| `optional_host_permissions` | `https://*/*` | Requested only at runtime via `chrome.permissions.request()` if a Pro user explicitly enables a custom domain. |
| `content_security_policy.extension_pages` | `script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'` | Blocks all outbound network calls (`connect-src 'none'`), inline scripts/styles, plugins, and form submissions from extension pages. |

## Zero-Data-Collection Privacy Statement

- **No network egress from extension pages:** Extension pages (`popup.html`, `options.html`, `onboarding.html`) enforce `connect-src 'none'`.
- **No servers, accounts, or telemetry:** MaskDock does not operate a backend server, analytics tracker, crash reporter, or advertising SDK.
- **Local-only processing:** Secret detection, masking, response re-hydration, `.docx`/`.xlsx`/`.pdf` sanitization, screenshot EXIF stripping (`canvas.toBlob("image/png")`), and `MDK1.` ECDSA P-256 license verification run entirely on the user's device.
- **Ephemeral secret vault:** Token-to-secret mappings are stored only in volatile `chrome.storage.session` (`TRUSTED_CONTEXTS`) and are cleared when the browser session ends or when the user clears the vault.
- **Data deletion:** Uninstalling the extension or clearing extension storage removes all local settings and dictionary entries immediately.
- **Contact & offline commercial license inquiries:** `behlulfaruk0@gmail.com`.

## Free vs. Commercial Offline Tiers

- **Free ($0, MIT source):** Unlimited text redaction on 6 AI sites, RAM vault, plaintext file airlock (`.env`, `.txt`, `.json`, `.csv`), up to 5 custom dictionary terms.
- **Pro ($9) / Team ($7/seat/month) — offline `MDK1.` ECDSA P-256 key:** `.docx`/`.xlsx`/`.pdf` airlock, in-chat screenshot EXIF redactor, synthetic token mode, streaming `<pre><code>` Copy Original, Privacy Receipts, custom domains (`optional_host_permissions`), policy JSON export/import, unlimited dictionary. Request via `behlulfaruk0@gmail.com`.
