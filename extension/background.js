// Trusted Service Worker: holds the Zero-Trust Vault in chrome.storage.session (TRUSTED_CONTEXTS)

import { redact, rehydrate, scanMatches, hashValueSync } from "./engine/redactor.js";
import { processFileBytes } from "./engine/file_airlock.js";
import {
  CHECKOUT_URL,
  checkFeatureGate,
  resolveEntitlements,
} from "./engine/entitlements.js";
import { isCheckDue } from "./engine/creem_record.js";
import { confirmCreemRecord } from "./creem_client.js";

if (chrome.storage?.session?.setAccessLevel) {
  chrome.storage.session.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" }).catch(() => {});
}
// The local area holds the license token; content scripts get only the settings below, by message.
if (chrome.storage?.local?.setAccessLevel) {
  chrome.storage.local.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" }).catch(() => {});
}

const CONTENT_SETTINGS_DEFAULTS = Object.freeze({
  shieldEnabled: true,
  actionMode: "review",
  tokenMode: "standard",
  autoRehydrate: false,
  lang: "",
});

async function getContentSettings() {
  if (!chrome.storage?.local) return { ...CONTENT_SETTINGS_DEFAULTS };
  return await chrome.storage.local.get({ ...CONTENT_SETTINGS_DEFAULTS });
}

chrome.storage?.onChanged?.addListener(async (changes, area) => {
  if (area !== "local") return;
  const licenseChanged = Boolean(changes.proLicense || changes.licenseToken);
  if (!licenseChanged && !Object.keys(CONTENT_SETTINGS_DEFAULTS).some((k) => changes[k])) return;
  const message = { type: "CONTENT_SETTINGS_CHANGED", settings: await getContentSettings(), licenseChanged };
  for (const tab of await chrome.tabs.query({})) {
    chrome.tabs.sendMessage(tab.id, message).catch(() => {}); // tabs without the content script have no receiver
  }
});

chrome.runtime?.onInstalled?.addListener((details) => {
  if (details?.reason === "install" && chrome.tabs?.create) {
    chrome.tabs.create({ url: chrome.runtime.getURL("ui/onboarding.html"), active: false }).catch(() => {});
  }
});

// A Creem license is confirmed about once a week, in the background; nobody waits for it. One check at a time.
let creemCheck = null;
function confirmCreemWhenDue(record) {
  if (creemCheck || !isCheckDue(record)) return;
  creemCheck = confirmCreemRecord(record)
    .then(async (next) => {
      const { proLicense: latest } = await chrome.storage.local.get(["proLicense"]);
      // The user may have cleared or replaced the license while Creem was answering.
      if (latest?.source === "creem" && latest.key === record.key && latest.instanceId === record.instanceId) {
        await chrome.storage.local.set({ proLicense: next });
      }
    })
    .finally(() => {
      creemCheck = null;
    });
}

async function getEntitlements() {
  if (!chrome.storage?.local) {
    return await resolveEntitlements({});
  }
  const stored = await chrome.storage.local.get(["proLicense", "licenseToken"]);
  const proLicense = stored.proLicense || (
    stored.licenseToken ? { source: "ecdsa", token: stored.licenseToken } : null
  );
  confirmCreemWhenDue(proLicense);
  return await resolveEntitlements({ proLicense });
}

function maskPreview(val) {
  const s = String(val || "");
  if (s.length <= 6) return "••••";
  if (s.length <= 10) return `••••${s.slice(-2)}`;
  return `${s.slice(0, 4)}••••${s.slice(-4)}`;
}

function getFileExtensionLower(fileName) {
  const base = (fileName || "").split(/[\\/]/).pop() || "";
  const dot = base.toLowerCase().lastIndexOf(".");
  return dot > 0 ? base.toLowerCase().slice(dot + 1) : "";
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
    tokenMeta: {},
    categoryCounts: {},
    counters: {},
    blockedCount: 0,
    ignoreHashes: [],
    countedBlockHashes: {},
  };
}

const BLOCK_DEDUP_MS = 30000;

function recordUniqueBlocks(vault, entries) {
  vault.countedBlockHashes = vault.countedBlockHashes || {};
  const now = Date.now();
  for (const [k, ts] of Object.entries(vault.countedBlockHashes)) {
    if (now - ts > BLOCK_DEDUP_MS) delete vault.countedBlockHashes[k];
  }
  let added = 0;
  for (const item of entries) {
    const hash = item.hash;
    if (!hash) continue;
    const prev = vault.countedBlockHashes[hash];
    if (typeof prev === "number" && now - prev < BLOCK_DEDUP_MS) continue;
    vault.countedBlockHashes[hash] = now;
    vault.blockedCount = (vault.blockedCount || 0) + 1;
    if (item.category) {
      vault.categoryCounts = vault.categoryCounts || {};
      vault.categoryCounts[item.category] = (vault.categoryCounts[item.category] || 0) + 1;
    }
    added++;
  }
  return added;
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

const PRIVILEGED_ACTIONS = new Set([
  "SAVE_ECDSA_LICENSE",
  "LIST_VAULT_TOKENS",
  "REVEAL_SINGLE_TOKEN",
  "CLEAR_VAULT",
  "GET_RECEIPT_DATA",
]);

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  const expectedId = chrome.runtime?.id;
  if (expectedId && sender?.id && sender.id !== expectedId) {
    sendResponse({ ok: false, error: "Untrusted sender" });
    return false;
  }
  const extOrigin = chrome.runtime?.getURL ? chrome.runtime.getURL("") : "";
  const isExtensionPage = Boolean(
    (extOrigin && typeof sender?.url === "string" && sender.url.startsWith(extOrigin)) ||
    (!sender?.tab && !sender?.url)
  );
  const isContentSender = !isExtensionPage && sender?.tab?.id !== undefined && sender?.tab?.id !== null;
  if (isContentSender && PRIVILEGED_ACTIONS.has(message?.type)) {
    sendResponse({ ok: false, error: "Privileged action requires extension page" });
    return false;
  }
  const tabId = isContentSender ? sender.tab.id : (message?.tabId ?? "global");

  (async () => {
    const vault = await loadVault(tabId);
    const sessionState = {
      valueToToken: vault.valueToToken,
      tokenToValue: vault.tokenToValue,
      counters: vault.counters,
    };

    switch (message?.type) {
      case "MASK_TEXT": {
        const ent = await getEntitlements();
        const reqMode = message.mode || "standard";
        if (reqMode === "synthetic") {
          const gate = checkFeatureGate(ent, "synthetic_mode");
          if (!gate.allowed) {
            return {
              ok: false,
              upgradeRequired: true,
              checkoutUrl: CHECKOUT_URL,
              error: gate.reason,
            };
          }
        }
        const rawTerms = Array.isArray(message.customTerms) ? message.customTerms : [];
        if (message.strictEntitlements && rawTerms.length > ent.maxCustomTerms) {
          return {
            ok: false,
            upgradeRequired: true,
            checkoutUrl: CHECKOUT_URL,
            error: `Ücretsiz sürümde en fazla ${ent.maxCustomTerms} özel sözlük kelimesi kullanılabilir.`,
          };
        }
        const cappedTerms = Number.isFinite(ent.maxCustomTerms)
          ? rawTerms.slice(0, ent.maxCustomTerms)
          : rawTerms;

        const res = redact(message.text || "", {
          mode: reqMode,
          allowSynthetic: checkFeatureGate(ent, "synthetic_mode").allowed,
          customTerms: cappedTerms,
          ignoredHashes: vault.ignoreHashes || [],
          sessionState,
        });
        if (res.findings.length > 0) {
          vault.tokenMeta = vault.tokenMeta || {};
          const entriesToCount = [];
          for (const f of res.findings) {
            vault.tokenMeta[f.token] = { category: f.category || "api", tokenType: f.tokenType };
            const rawVal = vault.tokenToValue?.[f.token] || f.token;
            entriesToCount.push({
              hash: `mask_${hashValueSync(rawVal)}`,
              category: f.category || "api",
            });
          }
          recordUniqueBlocks(vault, entriesToCount);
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
        const ent = await getEntitlements();
        const ext = getFileExtensionLower(message.fileName || "file.txt");
        if (ext === "docx" || ext === "xlsx") {
          const gate = checkFeatureGate(ent, "docx_xlsx_airlock");
          if (!gate.allowed) {
            return {
              ok: false,
              status: "PRO_REQUIRED",
              safeToUpload: false,
              upgradeRequired: true,
              checkoutUrl: CHECKOUT_URL,
              findings: [],
              message: gate.reason,
              cleanBytes: null,
            };
          }
        }
        const rawTerms = Array.isArray(message.customTerms) ? message.customTerms : [];
        const cappedTerms = Number.isFinite(ent.maxCustomTerms)
          ? rawTerms.slice(0, ent.maxCustomTerms)
          : rawTerms;
        const bytes = new Uint8Array(message.bytes || []);
        const res = await processFileBytes(bytes, message.fileName || "file.txt", {
          mode: message.mode || "standard",
          customTerms: cappedTerms,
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

      case "GET_CONTENT_SETTINGS": {
        return { ok: true, settings: await getContentSettings() };
      }

      case "GET_ENTITLEMENTS": {
        const ent = await getEntitlements();
        return { ok: true, entitlements: ent };
      }


      case "SAVE_ECDSA_LICENSE": {
        const token = String(message.token || "").trim();
        const ent = await resolveEntitlements({ proLicense: { source: "ecdsa", token } });
        if (!ent.isPro) {
          return { ok: false, reason: "Geçersiz veya süresi dolmuş ECDSA P-256 lisans tokenı." };
        }
        await chrome.storage.local.set({
          proLicense: { source: "ecdsa", token },
          licenseToken: token,
        });
        return { ok: true, entitlements: ent };
      }

      case "REHYDRATE_TEXT": {
        const restoredText = rehydrate(message.text || "", vault.tokenToValue);
        return {
          ok: true,
          restoredText,
          tokenCount: Object.keys(vault.tokenToValue).length,
        };
      }

      case "REHYDRATE_TOKENS": {
        const ent = await getEntitlements();
        if (!checkFeatureGate(ent, "auto_rehydrate").allowed) {
          return { ok: false, upgradeRequired: true, map: {} };
        }
        const reqTokens = Array.isArray(message.tokens) ? message.tokens : [];
        const map = {};
        for (const tok of reqTokens) {
          if (Object.prototype.hasOwnProperty.call(vault.tokenToValue || {}, tok)) {
            map[tok] = vault.tokenToValue[tok];
          }
        }
        return { ok: true, map };
      }

      case "RECORD_AIRLOCK_BLOCK": {
        const rawHashes = Array.isArray(message.secretHashes) && message.secretHashes.length > 0
          ? message.secretHashes
          : [message.secretKey || "airlock"];
        const counted = recordUniqueBlocks(
          vault,
          rawHashes.map((h) => ({ hash: `airlock_${String(h)}`, category: "api" }))
        );
        if (counted > 0) {
          await saveVault(tabId, vault);
        }
        return { ok: true, counted, blockedCount: vault.blockedCount || 0 };
      }

      case "IGNORE_ONCE_HASH": {
        if (message.hash && !vault.ignoreHashes.includes(message.hash)) {
          vault.ignoreHashes.push(message.hash);
          if (vault.ignoreHashes.length > 50) vault.ignoreHashes.shift();
          await saveVault(tabId, vault);
        }
        return { ok: true };
      }

      case "IGNORE_SESSION_TEXT": {
        const matches = scanMatches(message.text || "");
        let added = 0;
        for (const m of matches) {
          const h = hashValueSync(m.value);
          if (!vault.ignoreHashes.includes(h)) {
            vault.ignoreHashes.push(h);
            if (vault.ignoreHashes.length > 100) vault.ignoreHashes.shift();
            added++;
          }
        }
        if (added > 0) await saveVault(tabId, vault);
        return { ok: true, added };
      }

      case "LIST_VAULT_TOKENS": {
        const tokens = Object.entries(vault.tokenToValue || {}).map(([token, val]) => ({
          token,
          category: vault.tokenMeta?.[token]?.category || "api",
          tokenType: vault.tokenMeta?.[token]?.tokenType || "SECRET",
          preview: maskPreview(val),
        }));
        return {
          ok: true,
          tokens,
          blockedCount: vault.blockedCount || 0,
          tokenCount: tokens.length,
        };
      }

      case "REVEAL_SINGLE_TOKEN": {
        const tok = String(message.token || "");
        const has = Object.prototype.hasOwnProperty.call(vault.tokenToValue || {}, tok);
        return {
          ok: has,
          token: tok,
          value: has ? vault.tokenToValue[tok] : null,
        };
      }

      case "GET_RECEIPT_DATA": {
        return {
          ok: true,
          categoryCounts: vault.categoryCounts || {},
          blockedCount: vault.blockedCount || 0,
          tokenCount: Object.keys(vault.tokenToValue || {}).length,
        };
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
