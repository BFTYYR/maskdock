// ISOLATED world content script: intercepts paste (text + image), drop, file input, and submit;
// handles streaming SSE & <pre><code> rehydration, SPA navigation, and session ignore.

(async () => {
  if (window.__maskdockContentLoaded) return;
  window.__maskdockContentLoaded = true;

  const getUrl = (path) => (
    typeof chrome !== "undefined" && chrome.runtime?.getURL
      ? chrome.runtime.getURL(path)
      : path
  );

  const [
    { scanMatches, hashValueSync },
    { getSiteAdapter, findResponseContainers },
    { resolveEditorTarget, readEditorText, writeEditorText, injectCleanFiles, captureSelectionSnapshot, spliceSnapshotText },
    { showPromptBar, showAlertToast, showAutoShieldToast, attachResponseBadge },
    { t },
  ] = await Promise.all([
    import(getUrl("engine/redactor.js")),
    import(getUrl("adapters/sites.js")),
    import(getUrl("adapters/editor_bridge.js")),
    import(getUrl("ui/shadow_bar.js")),
    import(getUrl("engine/i18n.js")),
  ]);

  const TOKEN_HINT_RE = /\[\[MD_[A-Z0-9_]+_\d{2}\]\]|\bMD_[A-Z0-9_]+_\d{2}\b|\bsk_test_maskdock_\d{6}\b|\bredacted\.\d{2}@maskdock\.invalid\b|\b10\.255\.\d{1,3}\.\d{1,3}\b|\bTR\d{2}0006100519786457\d{6}\b|\b411111\d{10}\b|\b078-05-\d{4}\b|\+1555010\d{4}\b/;
  const TOKEN_GLOBAL_RE = /\[\[MD_[A-Z0-9_]+_\d{2}\]\]|\bMD_[A-Z0-9_]+_\d{2}\b|\bsk_test_maskdock_\d{6}\b|\bredacted\.\d{2}@maskdock\.invalid\b|\b10\.255\.\d{1,3}\.\d{1,3}\b|\bTR\d{2}0006100519786457\d{6}\b|\b411111\d{10}\b|\b078-05-\d{4}\b|\+1555010\d{4}\b/g;
  const allowedOnceTexts = new Set();
  const sessionIgnoredHashes = new Set();
  const airlockToastCooldown = new Map();
  const AIRLOCK_TOAST_COOLDOWN_MS = 15000;

  let runtimeSettings = {
    shieldEnabled: true,
    actionMode: "review",
    tokenMode: "standard",
    autoRehydrate: false,
    lang: "",
  };
  let proScreenshotEnabled = false;

  function activeLang() {
    return runtimeSettings.lang === "tr" || runtimeSettings.lang === "en"
      ? runtimeSettings.lang
      : undefined;
  }

  function postSameOrigin(payload) {
    // airlock_bridge.js signs the message; the airlock ignores anything unsigned.
    globalThis.__maskdockPostToMain?.(payload);
  }

  function syncMainShieldState() {
    postSameOrigin({
      source: "MASKDOCK_ISOLATED",
      type: "SHIELD_STATE",
      enabled: Boolean(runtimeSettings.shieldEnabled),
    });
  }

  async function refreshProScreenshotEntitlement() {
    try {
      const entRes = await sendToBackground({ type: "GET_ENTITLEMENTS" });
      proScreenshotEnabled = Boolean(entRes?.entitlements?.features?.screenshot_redactor);
    } catch {
      proScreenshotEnabled = false;
    }
    return proScreenshotEnabled;
  }

  async function pullSettings() {
    try {
      const res = await sendToBackground({ type: "GET_CONTENT_SETTINGS" });
      if (res?.ok) runtimeSettings = { ...runtimeSettings, ...res.settings };
    } catch {
      // Fallback to defaults
    }
  }

  // The storage area is closed to content scripts, so the service worker answers and pushes changes.
  if (typeof chrome !== "undefined" && chrome.runtime?.onMessage) {
    chrome.runtime.onMessage.addListener((message, sender) => {
      if (sender?.id !== chrome.runtime.id || message?.type !== "CONTENT_SETTINGS_CHANGED") return;
      runtimeSettings = { ...runtimeSettings, ...message.settings };
      if (message.licenseChanged) refreshProScreenshotEntitlement();
    });
    window.addEventListener("pageshow", (ev) => {
      if (ev.persisted) pullSettings();
    });
    await pullSettings();
  }

  function sendToBackground(payload) {
    return new Promise((resolve, reject) => {
      if (typeof chrome === "undefined" || !chrome.runtime?.sendMessage) {
        reject(new Error("chrome.runtime.sendMessage unavailable"));
        return;
      }
      chrome.runtime.sendMessage(payload, (response) => {
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
        } else {
          resolve(response);
        }
      });
    });
  }

  function hashText(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(16);
  }

  function collectSecretHashes(matches) {
    const out = new Set();
    for (const m of matches || []) {
      const val = String(m?.value || "");
      if (!val) continue;
      out.add(hashText(val));
      const compact = val.replace(/[\s-]/g, "");
      if (compact) {
        out.add(hashText(compact));
        out.add(hashText(compact.toUpperCase()));
      }
    }
    return [...out];
  }

  async function maskTextSafe(text) {
    const mode = runtimeSettings.tokenMode || "standard";
    const res = await sendToBackground({ type: "MASK_TEXT", text, mode });
    if (res && !res.ok && res.upgradeRequired && mode !== "standard") {
      return await sendToBackground({ type: "MASK_TEXT", text, mode: "standard" });
    }
    return res;
  }

  function replaceTextNodes(rootEl, text) {
    const badge = rootEl.querySelector(":scope > .maskdock-badge-host");
    if (rootEl.tagName === "PRE") {
      const codeEl = rootEl.querySelector(":scope > code");
      if (codeEl) {
        codeEl.textContent = text;
        if (badge && !rootEl.contains(badge)) rootEl.appendChild(badge);
        return;
      }
    }
    rootEl.textContent = text;
    if (badge) rootEl.appendChild(badge);
  }

  function getContainerRawText(containerEl) {
    const clone = containerEl.cloneNode(true);
    const badge = clone.querySelector(":scope > .maskdock-badge-host");
    if (badge) badge.remove();
    return clone.textContent || "";
  }

  function extractPastedImageFile(clipboardData) {
    if (!clipboardData) return null;
    if (clipboardData.items) {
      for (const item of Array.from(clipboardData.items)) {
        if (item.kind === "file" && item.type && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) return f;
        }
      }
    }
    if (clipboardData.files) {
      for (const f of Array.from(clipboardData.files)) {
        if (f.type && f.type.startsWith("image/")) return f;
      }
    }
    return null;
  }

  // Sync MAIN-world shield flag & cached screenshot entitlement on startup
  syncMainShieldState();
  refreshProScreenshotEntitlement();

  // 1. Intercept Paste (Images -> Canvas Airlock ONLY when Pro active; Text -> Secret Airlock)
  document.addEventListener("paste", async (ev) => {
    if (!runtimeSettings.shieldEnabled) return;
    const lang = activeLang();
    const pasted = ev.clipboardData?.getData("text/plain") || "";
    const imageFile = extractPastedImageFile(ev.clipboardData);

    if (imageFile && !pasted) {
      if (proScreenshotEnabled) {
        ev.preventDefault();
        ev.stopImmediatePropagation();
      } else {
        const hasPro = await refreshProScreenshotEntitlement();
        if (!hasPro) {
          // Silent pass-through in Free tier: never emit unsolicited Pro upgrade toast on normal paste
          return;
        }
      }
      try {
        const { openCanvasRedactor } = await import(getUrl("ui/canvas_redactor.js"));
        const out = await openCanvasRedactor(imageFile, { lang });
        if ((out.action === "apply" || out.action === "original") && out.file) {
          const adapter = getSiteAdapter();
          const fileInput = document.querySelector(adapter.fileInputs.join(","));
          if (fileInput) {
            injectCleanFiles(fileInput, [out.file]);
          }
          showAlertToast(t("airlockScreenshotAttached", { name: out.file.name }, lang), false, lang);
        }
      } catch (err) {
        showAlertToast(t("airlockScreenshotError", { err: err?.message || err }, lang), true, lang);
      }
      return;
    }

    const editor = resolveEditorTarget(ev.target);
    if (!editor) return;
    if (!pasted) return;

    const matches = scanMatches(pasted, { ignoredHashes: sessionIgnoredHashes });
    if (matches.length === 0) return;

    ev.preventDefault();
    ev.stopImmediatePropagation();

    const snapshot = captureSelectionSnapshot(editor);
    const res = await maskTextSafe(pasted);
    if (!res?.ok) return;

    if (!res.findings || res.findings.length === 0) {
      writeEditorText(editor, spliceSnapshotText(snapshot, pasted));
      return;
    }

    const combinedMasked = spliceSnapshotText(snapshot, res.maskedText);
    const combinedRaw = spliceSnapshotText(snapshot, pasted);
    const secretHashes = collectSecretHashes(matches);

    if (runtimeSettings.actionMode === "auto") {
      writeEditorText(editor, combinedMasked);
      showAutoShieldToast({
        count: res.findings.length,
        lang,
        onUndo: () => {
          allowedOnceTexts.add(hashText(combinedRaw));
          writeEditorText(editor, combinedRaw);
          postSameOrigin({ source: "MASKDOCK_ISOLATED", type: "ALLOW_ONCE_SECRET_HASHES", hashes: secretHashes });
        },
        onIgnore: async () => {
          for (const m of matches) sessionIgnoredHashes.add(hashValueSync(m.value));
          allowedOnceTexts.add(hashText(combinedRaw));
          writeEditorText(editor, combinedRaw);
          postSameOrigin({ source: "MASKDOCK_ISOLATED", type: "IGNORE_SECRET_HASHES", hashes: secretHashes });
          await sendToBackground({ type: "IGNORE_SESSION_TEXT", text: pasted });
        },
      });
      return;
    }

    showPromptBar({
      count: res.findings.length,
      types: res.findings.map((f) => f.tokenType),
      lang,
      onMask: () => {
        writeEditorText(editor, combinedMasked);
      },
      onAllowOnce: () => {
        allowedOnceTexts.add(hashText(combinedRaw));
        writeEditorText(editor, combinedRaw);
        postSameOrigin({ source: "MASKDOCK_ISOLATED", type: "ALLOW_ONCE_SECRET_HASHES", hashes: secretHashes });
      },
      onIgnoreSession: async () => {
        for (const m of matches) sessionIgnoredHashes.add(hashValueSync(m.value));
        writeEditorText(editor, combinedRaw);
        postSameOrigin({ source: "MASKDOCK_ISOLATED", type: "IGNORE_SECRET_HASHES", hashes: secretHashes });
        await sendToBackground({ type: "IGNORE_SESSION_TEXT", text: pasted });
      },
    });
  }, true);

  // 2. Intercept Enter / Form Submit
  async function handleSubmitGate(ev, editor) {
    if (!runtimeSettings.shieldEnabled) return;
    const text = readEditorText(editor);
    if (!text) return;

    const h = hashText(text);
    if (allowedOnceTexts.has(h)) {
      allowedOnceTexts.delete(h);
      return;
    }

    const matches = scanMatches(text, { ignoredHashes: sessionIgnoredHashes });
    if (matches.length === 0) return;

    ev.preventDefault();
    ev.stopImmediatePropagation();

    const lang = activeLang();
    const res = await maskTextSafe(text);
    if (!res?.ok || !res.findings || res.findings.length === 0) return;
    const secretHashes = collectSecretHashes(matches);

    showPromptBar({
      count: res.findings.length,
      types: res.findings.map((f) => f.tokenType),
      lang,
      onMask: () => {
        writeEditorText(editor, res.maskedText);
      },
      onAllowOnce: () => {
        allowedOnceTexts.add(hashText(text));
        postSameOrigin({
          source: "MASKDOCK_ISOLATED",
          type: "ALLOW_ONCE_HASH",
          hash: h,
        });
        postSameOrigin({
          source: "MASKDOCK_ISOLATED",
          type: "ALLOW_ONCE_SECRET_HASHES",
          hashes: secretHashes,
        });
      },
      onIgnoreSession: async () => {
        for (const m of matches) sessionIgnoredHashes.add(hashValueSync(m.value));
        postSameOrigin({
          source: "MASKDOCK_ISOLATED",
          type: "IGNORE_SECRET_HASHES",
          hashes: secretHashes,
        });
        await sendToBackground({ type: "IGNORE_SESSION_TEXT", text });
      },
    });
  }

  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter" || ev.shiftKey || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const editor = resolveEditorTarget(ev.target);
    if (!editor) return;
    handleSubmitGate(ev, editor);
  }, true);

  document.addEventListener("click", (ev) => {
    const adapter = getSiteAdapter();
    const btn = ev.target?.closest?.(adapter.sendButtons.join(","));
    if (!btn) return;
    const editor = resolveEditorTarget(document.activeElement) ||
      document.querySelector(adapter.editors.join(","));
    if (editor) {
      handleSubmitGate(ev, editor);
    }
  }, true);

  // 3. Intercept <input type="file"> change
  document.addEventListener("change", async (ev) => {
    if (!runtimeSettings.shieldEnabled) return;
    const target = ev.target;
    if (!target || target.tagName !== "INPUT" || target.type !== "file") return;
    if (target.dataset.maskdockClean === "1") {
      delete target.dataset.maskdockClean;
      return;
    }

    const files = Array.from(target.files || []);
    if (files.length === 0) return;

    ev.preventDefault();
    ev.stopImmediatePropagation();

    const lang = activeLang();
    const cleanFiles = [];
    let totalFindings = 0;

    for (const file of files) {
      const buf = await file.arrayBuffer();
      const res = await sendToBackground({
        type: "MASK_FILE",
        fileName: file.name,
        bytes: Array.from(new Uint8Array(buf)),
      });

      if (!res?.ok || !res.safeToUpload || !res.cleanBytes) {
        target.value = "";
        showAlertToast(res?.message || t("airlockFileError", { name: file.name }, lang), true, lang);
        return;
      }

      totalFindings += res.findings?.length || 0;
      const cleanUint8 = new Uint8Array(res.cleanBytes);
      cleanFiles.push(new File([cleanUint8], file.name, {
        type: file.type || res.mimeType || "application/octet-stream",
        lastModified: Date.now(),
      }));
    }

    injectCleanFiles(target, cleanFiles);
    if (totalFindings > 0) {
      showAlertToast(t("airlockFileMasked", { count: totalFindings }, lang), false, lang);
    }
  }, true);

  // 3b. Intercept Drag & Drop (text or files)
  document.addEventListener("drop", async (ev) => {
    if (!runtimeSettings.shieldEnabled) return;
    const dt = ev.dataTransfer;
    if (!dt) return;
    const lang = activeLang();
    if (dt.files && dt.files.length > 0) {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      const adapter = getSiteAdapter();
      const fileInput = document.querySelector(adapter.fileInputs.join(","));
      const cleanFiles = [];
      let totalFindings = 0;
      for (const file of Array.from(dt.files)) {
        const buf = await file.arrayBuffer();
        const res = await sendToBackground({
          type: "MASK_FILE",
          fileName: file.name,
          bytes: Array.from(new Uint8Array(buf)),
        });
        if (!res?.ok || !res.safeToUpload || !res.cleanBytes) {
          showAlertToast(res?.message || t("airlockFileError", { name: file.name }, lang), true, lang);
          return;
        }
        totalFindings += res.findings?.length || 0;
        cleanFiles.push(new File([new Uint8Array(res.cleanBytes)], file.name, {
          type: file.type || res.mimeType || "application/octet-stream",
          lastModified: Date.now(),
        }));
      }
      if (fileInput) {
        injectCleanFiles(fileInput, cleanFiles);
      }
      if (totalFindings > 0) {
        showAlertToast(t("airlockFileMasked", { count: totalFindings }, lang), false, lang);
      }
      return;
    }

    const editor = resolveEditorTarget(ev.target);
    const droppedText = dt.getData("text/plain") || "";
    const matches = scanMatches(droppedText, { ignoredHashes: sessionIgnoredHashes });
    if (!editor || !droppedText || matches.length === 0) return;

    ev.preventDefault();
    ev.stopImmediatePropagation();
    const res = await maskTextSafe(droppedText);
    if (!res?.ok || !res.findings || res.findings.length === 0) return;
    const secretHashes = collectSecretHashes(matches);
    showPromptBar({
      count: res.findings.length,
      types: res.findings.map((f) => f.tokenType),
      lang,
      onMask: () => writeEditorText(editor, res.maskedText),
      onAllowOnce: () => {
        writeEditorText(editor, droppedText);
        postSameOrigin({ source: "MASKDOCK_ISOLATED", type: "ALLOW_ONCE_SECRET_HASHES", hashes: secretHashes });
      },
    });
  }, true);

  // 4. Listen for MAIN-world fetch airlock blocks (dedup + single alert)
  window.addEventListener("message", (ev) => {
    if (ev.source !== window || ev.data?.source !== "MASKDOCK_MAIN") return;
    if (ev.data.type === "AIRLOCK_BLOCKED") {
      if (!runtimeSettings.shieldEnabled) return;
      const { findings = [], payloadHash, secretKey, secretHashes = [] } = ev.data;
      const dedupKey = secretKey || payloadHash || "airlock";
      const now = Date.now();
      const prev = airlockToastCooldown.get(dedupKey) || 0;
      if (now - prev < AIRLOCK_TOAST_COOLDOWN_MS) return;
      airlockToastCooldown.set(dedupKey, now);

      sendToBackground({
        type: "RECORD_AIRLOCK_BLOCK",
        secretKey: dedupKey,
        secretHashes,
        findings,
      }).catch(() => null);
      if (ev.data.channel === "beacon") return; // counted, but a background ping is no reason to interrupt the user

      const lang = activeLang();
      showPromptBar({
        count: findings.length,
        types: findings,
        subtitle: t("airlockFetchBlocked", {}, lang),
        lang,
        onAllowOnce: () => {
          airlockToastCooldown.delete(dedupKey);
          postSameOrigin({
            source: "MASKDOCK_ISOLATED",
            type: "ALLOW_ONCE_HASH",
            hash: payloadHash,
          });
        },
      });
    }
  });

  // 5. Observe AI response containers & <pre><code> blocks for streaming tokens
  function attachHandlers(targetEl) {
    const lang = activeLang();
    attachResponseBadge(targetEl, {
      lang,
      onRehydrate: async (containerEl, btn) => {
        const raw = getContainerRawText(containerEl);
        const res = await sendToBackground({ type: "REHYDRATE_TEXT", text: raw });
        if (res?.ok && res.restoredText) {
          replaceTextNodes(containerEl, res.restoredText);
          btn.textContent = t("btnRehydrated", {}, activeLang());
        }
      },
      onCopyOriginal: async (containerEl, btn) => {
        const raw = getContainerRawText(containerEl);
        const res = await sendToBackground({ type: "REHYDRATE_TEXT", text: raw });
        if (res?.ok && res.restoredText && navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(res.restoredText);
          btn.textContent = t("btnCopied", {}, activeLang());
        }
      },
    });
  }

  function ghostHydrateElement(containerEl, tokenMap) {
    const walker = document.createTreeWalker(containerEl, NodeFilter.SHOW_TEXT, null);
    const textNodes = [];
    let node;
    while ((node = walker.nextNode())) {
      if (node.parentElement?.closest(".maskdock-badge-host, .md-ghost-hydrated")) continue;
      if (TOKEN_HINT_RE.test(node.nodeValue || "")) textNodes.push(node);
    }
    for (const tn of textNodes) {
      const txt = tn.nodeValue || "";
      const frag = document.createDocumentFragment();
      let cursor = 0;
      let replaced = false;
      TOKEN_GLOBAL_RE.lastIndex = 0;
      let m;
      while ((m = TOKEN_GLOBAL_RE.exec(txt)) !== null) {
        const tok = m[0];
        if (!Object.prototype.hasOwnProperty.call(tokenMap, tok)) continue;
        replaced = true;
        if (m.index > cursor) {
          frag.appendChild(document.createTextNode(txt.slice(cursor, m.index)));
        }
        const span = document.createElement("span");
        span.className = "md-ghost-hydrated";
        span.dataset.mdToken = tok;
        span.title = t("ghostHydratedTooltip", {}, activeLang());
        span.style.borderBottom = "2px dotted #10B981";
        span.style.cursor = "help";
        span.textContent = tokenMap[tok];
        frag.appendChild(span);
        cursor = m.index + tok.length;
      }
      if (replaced) {
        if (cursor < txt.length) frag.appendChild(document.createTextNode(txt.slice(cursor)));
        tn.parentNode.replaceChild(frag, tn);
      }
    }
  }

  async function scanResponses() {
    const containers = findResponseContainers(document);
    for (const el of containers) {
      const text = el.textContent || "";
      if (TOKEN_HINT_RE.test(text)) {
        if (runtimeSettings.autoRehydrate) {
          const foundTokens = text.match(TOKEN_GLOBAL_RE) || [];
          if (foundTokens.length > 0) {
            const res = await sendToBackground({ type: "REHYDRATE_TOKENS", tokens: [...new Set(foundTokens)] }).catch(() => null);
            if (res?.ok && res.map && Object.keys(res.map).length > 0) {
              ghostHydrateElement(el, res.map);
            }
          }
        }
        attachHandlers(el);
      }
      const preBlocks = el.querySelectorAll("pre");
      for (const pre of preBlocks) {
        if (TOKEN_HINT_RE.test(pre.textContent || "")) {
          attachHandlers(pre);
        }
      }
    }
  }

  let scanTimer = null;
  function scheduleScan() {
    if (scanTimer) return;
    scanTimer = setTimeout(() => {
      scanTimer = null;
      scanResponses();
    }, 45);
  }

  let lastHref = location.href;
  const observer = new MutationObserver(() => {
    if (location.href !== lastHref) {
      lastHref = location.href;
    }
    scheduleScan();
  });

  function ensureObserver() {
    if (document.body) {
      observer.disconnect();
      observer.observe(document.body, { childList: true, subtree: true, characterData: true });
      scanResponses();
    }
  }

  ensureObserver();
  document.documentElement.dataset.maskdockReady = "1";
  window.addEventListener("popstate", () => {
    lastHref = location.href;
    ensureObserver();
  document.documentElement.dataset.maskdockReady = "1";
  });
  window.addEventListener("hashchange", () => {
    lastHref = location.href;
    ensureObserver();
  document.documentElement.dataset.maskdockReady = "1";
  });
})();
