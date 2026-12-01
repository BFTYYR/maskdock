# MaskDock Privacy Policy

**Effective Date:** 2026-12-01

MaskDock operates **100% locally** inside your browser.

1. **Zero Data Collection & Zero Telemetry:** MaskDock does not collect, transmit, log, or sell any personal data, prompts, files, or usage analytics.
2. **Zero External Network Calls:** MaskDock has zero external server permissions in `manifest.json` (`storage` and `activeTab` only, scoped to the 6 supported AI chat hosts).
3. **Zero-Trust RAM Vault:** Secret-to-token mappings live strictly inside `chrome.storage.session` (`TRUSTED_CONTEXTS`) in the extension Service Worker and are automatically purged when tabs or the browser close.
4. **Offline Licensing:** Pro license keys are verified 100% offline using WebCrypto ECDSA P-256 without contacting any license server.
