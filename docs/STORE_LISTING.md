# MaskDock — Chrome Web Store & Microsoft Edge Add-ons Listing

## Store Metadata
- **Title:** MaskDock — Local AI Privacy Airlock
- **Short Description (118 / 132 chars):**
  `Stop API keys, cards, IBANs, PII & .docx/.xlsx secrets from leaking to AI chats. 100% local, zero-cloud MV3 airlock.`
- **Category:** Productivity / Developer Tools
- **Language:** English
- **Privacy Policy URL:** `https://<your-pages-domain>/privacy.html` (generated in `dist/site/privacy.html`)

## Full Store Description
MaskDock is a **100% local, zero-cloud Manifest V3 privacy airlock** that prevents sensitive data from leaking into AI chat interfaces (ChatGPT, Claude, Gemini, DeepSeek, Perplexity, Microsoft Copilot) — and locally rehydrates AI responses in your browser.

### Why MaskDock?
- **Deterministic 2-Layer Detection:** Catches AWS/OpenAI/Anthropic/GitHub/Stripe/Slack/Telegram keys, PEM private keys, DB URIs, Luhn-validated credit cards, ISO 13616 Mod-97 IBANs, TCKN/SSN, emails, phones, and private IPs in `< 80 ms`.
- **Bidirectional Round-Trip:** Replaces secrets with format-preserving tokens like `[[MD_OPENAI_KEY_01]]` (or code/SQL-safe `MD_OPENAI_KEY_01`) before sending, then lets you locally rehydrate or copy the original values from AI replies.
- **Native-ZIP File Airlock:** Sanitizes `.env`, `.csv`, `.json`, `.docx` (including split XML runs & headers/footers), and `.xlsx` (shared strings & sheet cells) directly in browser memory.
- **Defense-in-Depth:** Combines an `ISOLATED` world editor bridge (ProseMirror, Quill, React textareas) with a `MAIN` world last-millisecond `fetch` (`Blob`, `Uint8Array`, `FormData`, `Request`) and `XHR` airlock.
- **Zero-Trust RAM Vault:** Original secrets live exclusively in volatile `chrome.storage.session` (`TRUSTED_CONTEXTS`) inside the extension Service Worker — never on `window`, `localStorage`, or external servers.

### Free vs. Pro
- **Free Forever:** Unlimited Layer-0/1 text masking on 6 AI sites, manual masking, RAM vault, plaintext file airlock (`.env`, `.txt`, `.json`, `.csv`), up to 5 custom dictionary terms.
- **Pro ($14 Launch / $19 One-Time):** `.docx` & `.xlsx` Office File Airlock, auto-rehydrate & 1-click copy original, unlimited custom dictionary & work profiles, code/SQL-safe token mode, Universal Site Mode (`optional_host_permissions`), and signed policy JSON export/import.

---

## Review Team Permission Justifications

- **Single Purpose Description:**
  MaskDock has a single purpose: locally detecting and masking sensitive secrets, PII, and financial data before they are submitted to AI chat interfaces, and locally restoring tokens in AI responses.
- **`storage`:**
  Used to store user preferences (theme, detection categories, custom dictionary) in `chrome.storage.local` and ephemeral token-to-secret mappings in volatile `chrome.storage.session` (`TRUSTED_CONTEXTS`).
- **`activeTab`:**
  Used only when the user opens the extension Popup to query the current tab's redaction counter or clear that tab's RAM vault.
- **`host_permissions` (6 AI chat hosts):**
  Restricted strictly to `https://chatgpt.com/*`, `https://claude.ai/*`, `https://gemini.google.com/*`, `https://chat.deepseek.com/*`, `https://perplexity.ai/*`, and `https://copilot.microsoft.com/*` to run the local editor/paste/file/fetch airlock. No `<all_urls>`, `tabs`, `cookies`, or `history` permissions are requested.
- **`optional_host_permissions` (`https://*/*`):**
  Never requested on install or in the background. Requested one-time via `chrome.permissions.request()` ONLY when a Pro user explicitly adds a custom domain in Options or clicks "Activate with Polar Key" (`https://api.polar.sh/*`).

---

## 5-Minute Manual Smoke Test Checklist (Desktop Chrome / Edge)
1. **Load Unpacked:** Open `chrome://extensions` -> Enable Developer Mode -> Load unpacked `extension/` (or install `dist/maskdock-v0.2.0.zip`).
2. **Popup & Options Check:** Click MaskDock icon -> verify `0` leaks, toggle theme, open Options -> add 5 custom terms -> verify 6th term prompts Pro upgrade.
3. **ChatGPT / Claude / Gemini Paste Test:**
   - Open `chatgpt.com`, `claude.ai`, or `gemini.google.com`.
   - Paste `AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE` into the prompt box.
   - Verify the Shadow DOM airlock bar appears and clicking **Mask & Continue** inserts `[[MD_AWS_KEY_01]]` without breaking React/ProseMirror/Quill state.
   - Type a clean prefix first, paste a secret at the end, and verify the clean prefix is preserved.
4. **Rehydrate Test:** When the AI replies with `[[MD_AWS_KEY_01]]`, click **Rehydrate Locally** / **Copy Original** on the response badge and verify `AKIAIOSFODNN7EXAMPLE` is restored.
5. **File Airlock Test:** Upload a `.env` file containing a fake key (works in Free) and verify the uploaded payload contains `[[MD_...]]`; activate Pro and verify `.docx` / `.xlsx` upload sanitization.
