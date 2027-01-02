# MaskDock - Firefox AMO Submission Copy-Paste

## Add-on Name
MaskDock - Local AI Privacy Airlock

## Summary (max 250 chars)
Masks API keys, tokens, IBANs, and PII locally before you paste into AI web chats, then restores real values from the reply. Zero telemetry; masking works offline.

## Description
MaskDock keeps sensitive keys and client identifiers out of AI prompts while letting you copy usable answers back into your workflow.

What stays on your device:
- Detects API keys, tokens, cards, IBANs, and custom workspace terms locally and swaps them for deterministic tokens (`[[TOKEN_1]]`).
- Stores the active mapping only in volatile session RAM (`storage.session`), cleared when you reset or close the tab.
- Restores real identifiers locally when you paste the AI answer back.
- Handles local redaction for DOCX, XLSX, CSV, PDF, and screenshots with EXIF metadata removal.
- Runs locally across Firefox, Edge, and Chrome alongside an offline web studio (`https://maskdock.pages.dev/`).
- Core text masking is free forever; an optional $19 one-time license unlocks Pro file redaction with no recurring monthly subscription.

Verify with 0-byte network proof: open DevTools Network tab, mask any sample payload, and confirm zero outbound requests leave your browser.

## Data Collection Permissions
- Select **Authentication information** (`browser_specific_settings.gecko.data_collection_permissions.required = ["authenticationInfo"]`): a Creem license key the user enters is sent to Creem to be checked. Nothing else is sent.
- No crash telemetry, analytics or page content is sent. The one remote call is the license check in `creem_client.js`.

## Reviewer Test Steps
1. Load `maskdock-firefox-v1.2.1.zip` in Firefox or open the offline companion studio at `https://maskdock.pages.dev/`.
2. Open Browser DevTools -> Network tab before testing.
3. Click **Mask** on a sample text containing a dummy key (`sk_test_12345`) or IBAN, copy the masked output, and click **Restore** on the reply.
4. Confirm 0 outbound network requests during both steps, deterministic token replacement, and clean restoration of the original strings.
5. Source note: all JavaScript files inside the package are plain, unminified source modules with zero external CDN imports.
