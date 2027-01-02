# MaskDock v1.2.1 — Chrome Web Store & Microsoft Edge Add-ons Listing

## Store Metadata
- **Title:** MaskDock — Local AI Privacy Airlock
- **Short Description (118 / 132 chars):**
  `Stop API keys, cards, IBANs, PII & .docx/.xlsx secrets from leaking to AI chats. 100% local, zero-cloud MV3 airlock.`
- **Category:** Productivity / Developer Tools
- **Language:** English (`default_locale: "en"`, optional `tr`)
- **Privacy Policy URL:** `https://maskdock.pages.dev/privacy.html` (generated in `dist/site/privacy.html`)

## Full Store Description (v1.2.1)
MaskDock is a **100% local, zero-cloud Manifest V3 privacy airlock** that prevents sensitive data from leaking into AI chat interfaces (ChatGPT, Claude, Gemini, DeepSeek, Perplexity, Microsoft Copilot) — and locally re-hydrates AI responses in your browser.

### Key Capabilities in v1.2.1
- **55+ Verified Linear-Time Detectors:** Catches AWS/OpenAI/Anthropic/GitHub/GitLab/Azure/GCP/Cloudflare/Supabase/Vercel/HuggingFace/SendGrid/Twilio/NPM/PyPI/Stripe keys, Discord & Slack webhooks, Bearer/Basic auth headers, JSON/YAML/ENV/TOML key-value secrets, Luhn cards, ISO 13616 Mod-97 IBANs, US ABA 3-7-1 routing numbers, UK NINO, EU VAT, TCKN/SSN, and BIP-39 12/24-word crypto seed phrases in `< 80 ms` per 100 KB.
- **Developer False-Positive Immunity:** Zero false alarms on UUIDs, Git commit SHAs, CSS hex colors, SHA-256 digests, semver, ISO dates, `127.0.0.1`/`localhost`, and known documentation examples.
- **3 Token Modes:** Standard `[[MD_TYPE_01]]`, Code-Safe `MD_TYPE_01`, and **Format-Preserving Synthetic Mode** (valid Mod-97 IBANs, Luhn cards, `@maskdock.invalid` emails, `sk_test_maskdock_` keys) with 100% bidirectional re-hydration.
- **Office, PDF & Screenshot EXIF Airlock:** Sanitizes `.env`, `.csv`, `.json`, `.docx` (split runs & headers), `.xlsx` (shared strings & sheet cells), `/FlateDecode` PDF text streams (producing masked `.txt` summaries + honest `SCANNED_PDF_UNSAFE` warnings), and pasted screenshots via an interactive **Canvas Redactor** that strips 100% of EXIF/GPS metadata.
- **Streaming `<pre><code>` Copy Original & 3-Tab Cockpit:** Debounced streaming token detection on AI replies and `<pre><code>` blocks, SPA navigation resilience, `"Ignore for session"`, 3-tab Popup (`Shield | Vault | Quick Scan`) with 5-second single-token reveal, and zero-secret JSON/HTML **Local Privacy Receipts**.
- **One network address, for licensing only:** Masking sends nothing. If you buy Pro, the extension checks your license key with Creem, the payment provider, when you activate it and about once a week. Only the key and an activation id are sent. Free users never make this request.
- **Zero-Trust RAM Vault:** Original secrets live exclusively in volatile `chrome.storage.session` (`TRUSTED_CONTEXTS`) inside the extension Service Worker.

### Free vs. Pro
- **Free Forever ($0):** Unlimited Layer-0/1 text masking on 6 AI sites, manual masking, RAM vault, plaintext file airlock (`.env`, `.txt`, `.json`, `.csv`), up to 5 custom dictionary terms.
- **Pro ($19 one-time launch price):** `.docx`/`.xlsx`/`.pdf` File Airlock, in-chat Screenshot Canvas EXIF Redactor (the web studio redactor is free), Synthetic token mode (Auto, Bracket and Code-Safe are free), streaming `<pre><code>` Copy Original, Privacy Receipts, Universal Site Mode (`optional_host_permissions`), work profiles, signed policy JSON export/import, and unlimited dictionary.

---

## Review Team Permission Justifications
- **Single Purpose:** Locally detecting and masking sensitive secrets, PII, and financial data before submission to AI chat interfaces, and locally restoring tokens in AI responses.
- **`storage`:** Stores user preferences in `chrome.storage.local` and ephemeral token-to-secret maps in volatile `chrome.storage.session` (`TRUSTED_CONTEXTS`).
- **`activeTab`:** Used only when opening the Popup to query the current tab's redaction counter, list masked vault previews, or wipe that tab's RAM vault.
- **`host_permissions` (6 AI chat hosts):** Restricted strictly to `chatgpt.com`, `claude.ai`, `gemini.google.com`, `chat.deepseek.com`, `perplexity.ai`, and `copilot.microsoft.com`. Zero `<all_urls>`, `tabs`, `cookies`, or `history`.
- **`optional_host_permissions` (`https://*/*`):** Requested one-time via `chrome.permissions.request()` ONLY when a Pro user explicitly adds a custom domain.

---

## 5-Minute Live Release Checklist (Desktop Chrome / Edge)
1. Install `dist/maskdock-edge-v1.2.1.zip` (or load unpacked `extension/`) and verify the non-intrusive `onboarding.html` 3-step sandbox.
2. Open the `380px` Popup -> verify `Shield | Vault | Quick Scan` tabs, `EN|TR` & Theme icon toggles, and zero console errors.
3. On `chatgpt.com` / `claude.ai`, paste an AWS key + IBAN -> click **Mask & Continue** -> verify `Copy Original` on the `<pre><code>` response.
4. Paste a PNG screenshot (Pro) -> draw a Solid Black / Blur box -> click **Apply & Attach Clean PNG** -> verify EXIF-free upload.
5. Export a **Local Privacy Receipt** (JSON/HTML) from Popup Vault or Options -> confirm 0 raw secrets inside.
