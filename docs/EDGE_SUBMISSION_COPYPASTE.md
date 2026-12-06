# Microsoft Edge Add-ons Partner Center — Copy-Paste Form Guide

## Listing Name
MaskDock — Local AI Privacy Studio

## Short Description (119 / 132 chars)
Mask API keys, IBANs, and PII locally before pasting into AI chats, then restore replies in your browser with zero server.

## Full Description
MaskDock cleans sensitive text, Office documents, and screenshots directly inside your browser before you paste them into an AI chat.

What it does:
- Local secret masking: detects API keys, tokens, IBANs, payment cards, emails, and custom terms in browser memory before messages leave your screen.
- Reply restoration: paste an AI reply back into MaskDock to swap placeholders with your original values on your device.
- File and screenshot airlock: extract and redact text from DOCX, XLSX, CSV, and PDF files, and black out regions on screenshots with EXIF stripping.
- Offline-ready and zero telemetry: runs without user accounts, cookies, analytics, or external CDNs.

## Privacy Policy Summary & URL
- URL: https://maskdock.pages.dev/privacy.html
- Summary: MaskDock collects, stores, and transmits no prompts, files, keys, or browsing history to external servers. Temporary token mappings stay in volatile RAM (`storage.session`) inside the extension and clear when the tab or browser closes. Local preferences stay in `storage.local`. Scoped host access covers 6 supported AI chat sites; optional all-site access (`optional_host_permissions`) is requested only when a user manually adds a custom domain or clicks license activation (`api.polar.sh`).

## Test Notes for Reviewer
No account or API key is needed to review MaskDock:
1. Click the MaskDock toolbar icon and open the local sample payload (or visit `https://maskdock.pages.dev/`).
2. Open DevTools -> Network, click Mask, and verify zero outbound requests and 0 bytes uploaded while secrets become `[[TOKEN_...]]` placeholders.
3. Paste the masked output into the Re-hydrate tab and confirm original values restore locally from volatile session storage.
4. Click Clear Session (or close the tab) to confirm the volatile mapping is wiped immediately.
