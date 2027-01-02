# MaskDock Privacy Policy

**Effective Date:** 2026-12-01

MaskDock operates **100% locally** inside your browser.

1. **Zero Data Collection & Zero Telemetry:** MaskDock does not collect, transmit, log, or sell any personal data, prompts, files, or usage analytics.
2. **Minimal Permissions:** `storage` and `activeTab`, host access scoped to the 6 supported AI chat sites. Broader host access is optional and requested only when you add a custom domain.
3. **Zero-Trust RAM Vault:** Secret-to-token mappings live strictly inside `chrome.storage.session` (`TRUSTED_CONTEXTS`) in the extension Service Worker and are automatically purged when tabs or the browser close.
4. **Licensing and Network Use:** Detection and sanitization make no network requests, and there is no telemetry. The extension runs with `connect-src https://api.creem.io`, so the browser blocks every other destination. That one address is used only if you enter a Creem license key: when you activate it, about once a week to confirm it (at most once a day while Creem cannot be reached), and when you clear it. The request holds the license key, the activation id Creem gave this device and the fixed label "MaskDock browser"; it never holds your text, files, findings or settings. Creem sees your IP address, as any website does. Free users and signed ECDSA P-256 tokens (`MDK1.`) cause no request at all; those tokens are verified inside the browser.
