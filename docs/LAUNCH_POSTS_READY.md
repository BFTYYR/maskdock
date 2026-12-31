# MaskDock — Ready-to-Post Launch Drafts

## 1. r/LocalLLaMA
**Title:**
MaskDock: A zero-server browser extension + offline PWA that masks API keys/PII before AI chats and restores replies locally (0 bytes uploaded)

**Body:**
Even when testing cloud models alongside local setups, developers routinely paste error logs, config files, and SQL rows containing real API keys, tokens, or IBANs.

MaskDock keeps masking and un-masking strictly inside your browser:
- Detects keys, tokens, cards, IBANs, and custom workspace terms locally and swaps them for deterministic tokens (`[[TOKEN_1]]` or code-safe names).
- Holds the temporary map only in volatile session RAM (`chrome.storage.session`), wiped when you clear or close the tab.
- Pastes the model reply back and restores your real identifiers locally.
- Keeps masking strictly in your browser across Edge, Firefox, and Chrome plus an offline PWA, avoiding cloud proxies; core masking is free with an optional $19 one-time Pro file unlock instead of recurring monthly plans.
- Also handles client-side redaction for DOCX, XLSX, CSV, PDF, and screenshots with EXIF removal.

**Verify in 10 seconds:** Open DevTools -> Network, run a sample payload on `https://maskdock.pages.dev/` (or disconnect your Wi-Fi after first visit), and confirm 0 outbound requests and 0 bytes sent. Covered by 172 automated tests.

---

## 2. r/SideProject
**Title:**
I built an offline browser tool to scrub secrets and invoices before pasting into AI chats, then restore the reply back cleanly

**Body:**
Manually blurring screenshots or replacing client names before asking an AI tool takes time—and fixing the reply afterward takes twice as long.

I shipped **MaskDock** as an Edge/Chrome extension + installable offline web studio:
- 0 servers, 0 cloud proxies, 0 accounts, 0 analytics, and 0 external CDNs.
- Works across Edge, Firefox, Chrome, and an offline web studio for text, configs, Office docs, PDFs, and screenshots; free core masking with a $19 one-time file-redaction upgrade instead of monthly fees.
- Re-hydrates the AI answer on your own machine from volatile tab memory.

You can test it offline right in the browser at `https://maskdock.pages.dev/` with DevTools Network open (0 bytes leave the page). Feedback on missing secret patterns or false positives is appreciated.

---

## 3. Show HN
**Title:**
Show HN: MaskDock – Client-side secret masker and reply re-hydrator for AI chats (0-byte network proof)

**Body:**
Hi HN,

MaskDock is a local-only browser extension (MV3) and offline PWA for redacting secrets (API keys, tokens, IBANs, PII, Office docs, screenshots) before pasting into AI web chats, and re-hydrating placeholders locally once the model responds.

Constraints I kept strict while building it:
- Zero backend, zero cloud proxy, zero analytics, zero external CDN dependencies (automated tests pass, offline Service Worker included).
- Volatile session-only mapping in RAM (`storage.session`), never written to disk and cleared on tab close.
- Cross-browser 0-byte local architecture: runs on Firefox, Edge, and Chrome with a free core tier plus optional $19 one-time Pro file-redaction license instead of monthly SaaS pricing.
- Open-source verifiable via DevTools Network tab (0 outbound bytes on sample payloads) and Chrome/Edge minimal permissions (`storage`, `activeTab`, 6 AI chat hosts; `optional_host_permissions` only requested on explicit user action).

Live workbench (works offline after load): https://maskdock.pages.dev/
Would love critical feedback from anyone handling sensitive logs or finance docs with LLMs.
