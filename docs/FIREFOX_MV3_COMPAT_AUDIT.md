# MaskDock - Firefox 140+ MV3 Compatibility Audit

Static API scan across all files under `extension/` (`manifest.json`, background, content, engine, UI):

## Unsupported Chrome-Only APIs Found: 0
- `chrome.sidePanel`: 0 occurrences
- `chrome.offscreen`: 0 occurrences
- `chrome.declarativeNetRequest`: 0 occurrences

## Feature-Guarded APIs
- `chrome.storage.session.setAccessLevel` (`extension/background.js`): wrapped in `if (chrome.storage?.session?.setAccessLevel)` with `.catch(() => {})` so engines lacking `setAccessLevel` stay safe.

## Supported Firefox 140+ MV3 APIs Verified
- `chrome.storage.local` (`get`/`set`), `chrome.storage.session` (`get`/`set`/`remove`), `chrome.storage.onChanged`
- `chrome.runtime` (`getURL`, `onInstalled`, `onMessage`, `sendMessage`, `lastError`, `openOptionsPage`)
- `chrome.tabs` (`create`, `query`, `onRemoved`), `chrome.action` (`setBadgeText`, `setBadgeBackgroundColor`)
- `chrome.permissions` (`request`, `remove`), `chrome.i18n.getMessage`
- Content script worlds (`MAIN` at `document_start`, `ISOLATED` at `document_idle`) and `optional_host_permissions`

## Build-Time Firefox Manifest Transform (`tools/build_store_zip.py --browser firefox`)
- Disk `extension/manifest.json` stays untouched (preserving Chromium/Edge behavior).
- Packaged Firefox zip (`maskdock-firefox-v1.1.5.zip`) injects `browser_specific_settings.gecko` (`id`: `maskdock@maskdock.dev`, `strict_min_version`: `140.0`, `data_collection_permissions.required`: `["none"]`), adds `background.scripts: ["background.js"]`, and converts `options_page` into `options_ui: {"page": "ui/options.html", "open_in_tab": true}`.
