# MaskDock — Project Constitution (AGENTS.md, single source of truth)

- **Mission:** Zero-cloud, bidirectional AI data-leakage shield & native file airlock (Chrome/Edge MV3).
- **Zero Bloat:** 0 Node.js, 0 npm, 0 bundlers, 0 external CDNs. Pure Vanilla JS (ES modules), HTML5, CSS3.
- **Zero Network Leakage:** No `<all_urls>`, `tabs`, `cookies`, `history`, or external API domains in `manifest.json`, with one exception: `connect-src https://api.creem.io` for the license check in `extension/creem_client.js`, the only file that may open a connection.
- **DOM & Code Safety:** `0 innerHTML`, `0 outerHTML`, `0 eval`, `0 new Function`, `0` inline `onclick`, `0 except: pass`.
- **Zero-Trust Vault:** Secret-to-token map lives ONLY in `background.js` `chrome.storage.session` (`TRUSTED_CONTEXTS`), never on `window` or `content.js`.
- **Verification:** Python 3.12 + `pytest` + Playwright Chromium. All tests must pass 100% before every commit.
- **Secrets:** Never read, print or commit `.env*`, `secrets/`, `*.pem`, `*.key`, `*.keystore`. Test/demo canaries live only in `tests/`, `site/`, `playground/` and are listed in `.ai_company_secret_allowlist.json`.
- **No weakening:** Never delete, skip or loosen a test, assertion, linter or gate to make it pass; fix the code instead.
- **Portability:** No absolute user paths; build paths with `Path(__file__)` / `Path.home()`.
- **Deliver:** `python -m pytest -q` green and `ruff check .` clean before every commit; one atomic commit per change.
