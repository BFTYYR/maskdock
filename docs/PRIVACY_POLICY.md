# MaskDock Privacy Policy

**Effective Date:** 2026-12-01

MaskDock operates **100% locally** inside your browser.

1. **Zero Data Collection & Zero Telemetry:** MaskDock does not collect, transmit, log, or sell any personal data, prompts, files, or usage analytics.
2. **Minimal Permissions:** `storage` and `activeTab`, host access scoped to the 6 supported AI chat sites. Broader host access is optional and requested only when you add a custom domain or activate a Polar key.
3. **Zero-Trust RAM Vault:** Secret-to-token mappings live strictly inside `chrome.storage.session` (`TRUSTED_CONTEXTS`) in the extension Service Worker and are automatically purged when tabs or the browser close.
4. **Licensing and Network Use:** Detection and sanitization make no network requests. Offline ECDSA P-256 license tokens are verified inside the browser. Only if you activate with a Polar license key, that key (and the organization ID, if entered) is sent to `api.polar.sh` for validation.
