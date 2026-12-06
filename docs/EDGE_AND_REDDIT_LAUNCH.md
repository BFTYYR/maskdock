# MaskDock — Zero-Budget Launch Copy (Edge Add-ons + Reddit/X)

## 1. Microsoft Edge Add-ons Store Listing

**Short Description (<= 132 chars):**
Mask API keys, IBANs, and PII locally before pasting into AI chats, then restore replies offline. Zero servers, zero accounts.

**Detailed Description:**
MaskDock cleans sensitive text, Office files, and screenshots inside your browser before you share them with an AI assistant.

- **Local-only masking:** Detects AWS keys, tokens, IBANs, cards, emails, and custom terms directly in browser memory.
- **Re-hydrate replies:** Paste the AI response back to restore original values locally without sending secrets over the wire.
- **Screenshot & file airlock:** Black out sensitive regions on screenshots and redact `.docx`/`.xlsx`/`.pdf` text client-side.
- **Verifiable zero-network guarantee:** Open DevTools → Network, switch offline after first load, and verify 0 bytes uploaded. No analytics, no cookies, no account required.

---

## 2. r/SideProject & r/LocalLLaMA Technical Proof Post

**Title:**
I built a zero-server browser extension + offline PWA that masks API keys/PII before pasting into AI chats and re-hydrates the reply locally (0 bytes network proof)

**Body:**
When debugging logs, `.env` snippets, or customer invoices with an LLM, manually redacting every key/IBAN is error-prone—and once you paste the reply back, you have to put the real values back in by hand.

I built **MaskDock** to handle both directions completely client-side:
1. Paste raw text, Office docs, or a screenshot into the local workbench (or Edge/Chrome extension).
2. MaskDock replaces detected secrets with deterministic placeholders (`[[TOKEN_1]]` or code-safe identifiers) and keeps the mapping only in local memory.
3. Send the masked prompt to any LLM, paste the reply back, and re-hydrate the real values locally.

**Technical proof (verify in 10 seconds):**
- Open DevTools → Network tab (or turn on Airplane Mode after first visit — it installs as an offline PWA).
- Run the sample payload (`Developer .env` or `Finance IBAN/Card`): **0 outbound requests, 0 bytes uploaded, 0 external CDNs, 0 analytics.**
- 172 automated tests cover secret detection, round-trip re-hydration, and zero-network invariants.

Feedback welcome—especially on edge-case secret formats or code-safe token syntax you run into daily.
