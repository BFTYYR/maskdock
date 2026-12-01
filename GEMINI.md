# MaskDock — Project Constitution

- **Mission:** Zero-cloud, bidirectional AI data-leakage shield & native file airlock (Chrome/Edge MV3).
- **Zero Bloat:** 0 Node.js, 0 npm, 0 bundlers, 0 external CDNs. Pure Vanilla JS (ES modules), HTML5, CSS3.
- **Zero Network Leakage:** No `<all_urls>`, `tabs`, `cookies`, `history`, or external API domains in `manifest.json`.
- **DOM & Code Safety:** `0 innerHTML`, `0 outerHTML`, `0 eval`, `0 new Function`, `0` inline `onclick`, `0 except: pass`.
- **Zero-Trust Vault:** Secret-to-token map lives ONLY in `background.js` `chrome.storage.session` (`TRUSTED_CONTEXTS`), never on `window` or `content.js`.
- **Verification:** Python 3.12 + `pytest` + Playwright Chromium. All tests must pass 100% before every commit.
