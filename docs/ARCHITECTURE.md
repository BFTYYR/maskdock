# MaskDock Architecture (Tur 1)

## Overview
MaskDock is a 100% local, zero-cloud Manifest V3 browser extension that intercepts sensitive data before it leaves the browser to AI chat interfaces, replaces secrets with format-preserving tokens, and rehydrates AI responses locally.

## Directory Layout
- `extension/manifest.json` — MV3 manifest with strict minimal permissions.
- `extension/background.js` — Trusted Service Worker holding the `chrome.storage.session` (`TRUSTED_CONTEXTS`) vault.
- `extension/network_airlock.js` — `MAIN` world last-millisecond airlock for `fetch`, `XMLHttpRequest`, `WebSocket.send` and `navigator.sendBeacon`, in every frame.
- `extension/airlock_bridge.js` — `ISOLATED` world `document_start` script: nonce handshake with the airlock and shield on/off sync.
- `extension/content.js` — `ISOLATED` world DOM event interceptor (paste, drop, file input, submit) & response rehydrator.
- `extension/engine/` — Deterministic 2-layer detection (`validators.js`, `patterns.js`), `redactor.js`, and native-ZIP file airlock (`zip_native.js`, `file_airlock.js`).
- `extension/adapters/` — Site selector registry (`sites.js`) and ProseMirror/Quill/React state-safe editor bridge (`editor_bridge.js`).
- `extension/ui/` — CSS-isolated Shadow DOM action bar and response badges (`shadow_bar.js`).
- `tests/` — Playwright Chromium real-runtime unit, file airlock, E2E, and MV3 store policy tests.

## Data Flow
1. User pastes/drops/submits text or selects a file in a supported AI chat.
2. `content.js` sends text to `background.js` (`MASK_TEXT`), which runs `redactor.js` and stores `{ token -> original }` in `chrome.storage.session`.
3. `content.js` shows the Shadow DOM bar; on `[Maskele & Devam Et]`, `editor_bridge.js` writes only masked tokens into the editor.
4. `network_airlock.js` (`MAIN` world) inspects outgoing traffic as a defense-in-depth gate if DOM selectors drift.

| Channel | What is checked | Where | When blocked |
| :--- | :--- | :--- | :--- |
| `fetch` | URL; body | URL everywhere, body on prompt endpoints | rejects with `AbortError` |
| `XMLHttpRequest` | URL in `open`; body in `send` | URL everywhere, body on prompt endpoints | throws `AbortError`; a `Blob` or a form with files is read first and ends in an `error` event |
| `WebSocket.send` | text and binary as UTF-8 | every address | throws `SecurityError` |
| `navigator.sendBeacon` | URL and data | every address | returns `false`; counted, no prompt bar |

Unreadable data is refused, not skipped: over 32 MB, a stream idle for 5 seconds, or a `Blob` on a channel that must answer synchronously.

Known limits: the airlock stops accidental leaks, it is not a sandbox against a hostile page. It does not see traffic from web/service workers, WebRTC, WebTransport, `EventSource`, form submissions, navigations or image/script URLs, nor the URL and subprotocols given to `new WebSocket`. Fetch and XHR bodies to telemetry and draft endpoints are deliberately not checked. Compressed or encrypted data and a secret split over several messages are not recognised.
5. When `[[MD_...]]` tokens appear in AI responses, `content.js` renders Shadow DOM `[Yerel Geri Aç]` / `[Gerçek Değerle Kopyala]` controls that query `background.js` on user click only.
