// Trusted Service Worker: holds the Zero-Trust Vault in chrome.storage.session (TRUSTED_CONTEXTS)

import { redact, rehydrate } from "./engine/redactor.js";
import { processFileBytes } from "./engine/file_airlock.js";

if (chrome.storage?.session?.setAccessLevel) {
  chrome.storage.session.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" }).catch(() => {});
}

function vaultKey(tabId) {
  return `vault_${tabId ?? "global"}`;
}

async function loadVault(tabId) {
  const key = vaultKey(tabId);
  const stored = await chrome.storage.session.get(key);
  if (stored[key]) return stored[key];
  return {
    valueToToken: {},
    tokenToValue: {},
    counters: {},
    blockedCount: 0,
    ignoreHashes: [],
  };
}

async function saveVault(tabId, vault) {
  const key = vaultKey(tabId);
  await chrome.storage.session.set({ [key]: vault });
  if (typeof tabId === "number" && tabId >= 0 && chrome.action?.setBadgeText) {
    const text = vault.blockedCount > 0 ? String(vault.blockedCount) : "";
    chrome.action.setBadgeText({ tabId, text }).catch(() => {});
    chrome.action.setBadgeBackgroundColor({ tabId, color: "#0f766e" }).catch(() => {});
  }
}

chrome.tabs?.onRemoved?.addListener((tabId) => {
  chrome.storage.session.remove(vaultKey(tabId)).catch(() => {});
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  const tabId = sender?.tab?.id ?? message?.tabId ?? "global";

  (async () => {
    const vault = await loadVault(tabId);
    const sessionState = {
      valueToToken: vault.valueToToken,
      tokenToValue: vault.tokenToValue,
      counters: vault.counters,
    };

    switch (message?.type) {
      case "MASK_TEXT": {
        const res = redact(message.text || "", {
          mode: message.mode || "standard",
          customTerms: message.customTerms || [],
          sessionState,
        });
        if (res.findings.length > 0) {
          vault.blockedCount += res.findings.length;
          await saveVault(tabId, vault);
        }
        return {
          ok: true,
          maskedText: res.maskedText,
          findings: res.findings,
          stats: res.stats,
          blockedCount: vault.blockedCount,
        };
      }

      case "MASK_FILE": {
        const bytes = new Uint8Array(message.bytes || []);
        const res = await processFileBytes(bytes, message.fileName || "file.txt", {
          mode: message.mode || "standard",
          customTerms: message.customTerms || [],
          sessionState,
        });
        if (res.findings.length > 0) {
          vault.blockedCount += res.findings.length;
          await saveVault(tabId, vault);
        }
        return {
          ok: true,
          status: res.status,
          safeToUpload: res.safeToUpload,
          findings: res.findings,
          message: res.message,
          mimeType: res.mimeType || "application/octet-stream",
          cleanBytes: res.cleanBytes ? Array.from(res.cleanBytes) : null,
        };
      }

      case "REHYDRATE_TEXT": {
        const restoredText = rehydrate(message.text || "", vault.tokenToValue);
        return {
          ok: true,
          restoredText,
          tokenCount: Object.keys(vault.tokenToValue).length,
        };
      }

      case "IGNORE_ONCE_HASH": {
        if (message.hash && !vault.ignoreHashes.includes(message.hash)) {
          vault.ignoreHashes.push(message.hash);
          if (vault.ignoreHashes.length > 50) vault.ignoreHashes.shift();
          await saveVault(tabId, vault);
        }
        return { ok: true };
      }

      case "CLEAR_VAULT": {
        await chrome.storage.session.remove(vaultKey(tabId));
        if (typeof tabId === "number" && tabId >= 0 && chrome.action?.setBadgeText) {
          chrome.action.setBadgeText({ tabId, text: "" }).catch(() => {});
        }
        return { ok: true };
      }

      case "GET_STATS": {
        return {
          ok: true,
          blockedCount: vault.blockedCount,
          tokenCount: Object.keys(vault.tokenToValue).length,
        };
      }

      default:
        return { ok: false, error: "Unknown message type" };
    }
  })()
    .then((result) => sendResponse(result))
    .catch((err) => sendResponse({ ok: false, error: String(err?.message || err) }));

  return true; // keep message channel open for async response
});
