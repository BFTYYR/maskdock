// ISOLATED world content script: intercepts paste, drop, file input, and submit;
// delegates vault storage & masking to Trusted Service Worker (background.js).

(async () => {
  if (window.__maskdockContentLoaded) return;
  window.__maskdockContentLoaded = true;

  const getUrl = (path) => (
    typeof chrome !== "undefined" && chrome.runtime?.getURL
      ? chrome.runtime.getURL(path)
      : path
  );

  const [
    { scanMatches },
    { getSiteAdapter, findResponseContainers },
    { resolveEditorTarget, readEditorText, writeEditorText, injectCleanFiles, captureSelectionSnapshot, spliceSnapshotText },
    { showPromptBar, showAlertToast, attachResponseBadge },
  ] = await Promise.all([
    import(getUrl("engine/redactor.js")),
    import(getUrl("adapters/sites.js")),
    import(getUrl("adapters/editor_bridge.js")),
    import(getUrl("ui/shadow_bar.js")),
  ]);

  const TOKEN_HINT_RE = /\[\[MD_[A-Z0-9_]+_\d{2}\]\]/;
  const allowedOnceTexts = new Set();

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

  function replaceTextNodes(rootEl, text) {
    // Preserve badge host if present
    const badge = rootEl.querySelector(":scope > .maskdock-badge-host");
    rootEl.textContent = text;
    if (badge) rootEl.appendChild(badge);
  }

  // 1. Intercept Paste
  document.addEventListener("paste", async (ev) => {
    const editor = resolveEditorTarget(ev.target);
    if (!editor) return;
    const pasted = ev.clipboardData?.getData("text/plain") || "";
    if (!pasted) return;

    const matches = scanMatches(pasted);
    if (matches.length === 0) return;

    ev.preventDefault();
    ev.stopImmediatePropagation();

    const snapshot = captureSelectionSnapshot(editor);
    const res = await sendToBackground({ type: "MASK_TEXT", text: pasted });
    if (!res?.ok) return;

    const combinedMasked = spliceSnapshotText(snapshot, res.maskedText);
    const combinedRaw = spliceSnapshotText(snapshot, pasted);

    showPromptBar({
      count: res.findings.length,
      types: res.findings.map((f) => f.tokenType),
      onMask: () => {
        writeEditorText(editor, combinedMasked);
      },
      onAllowOnce: () => {
        allowedOnceTexts.add(hashText(combinedRaw));
        writeEditorText(editor, combinedRaw);
      },
    });
  }, true);

  // 2. Intercept Enter / Form Submit
  async function handleSubmitGate(ev, editor) {
    const text = readEditorText(editor);
    if (!text) return;

    const h = hashText(text);
    if (allowedOnceTexts.has(h)) {
      allowedOnceTexts.delete(h);
      return;
    }

    const matches = scanMatches(text);
    if (matches.length === 0) return;

    ev.preventDefault();
    ev.stopImmediatePropagation();

    const res = await sendToBackground({ type: "MASK_TEXT", text });
    if (!res?.ok) return;

    showPromptBar({
      count: res.findings.length,
      types: res.findings.map((f) => f.tokenType),
      onMask: () => {
        writeEditorText(editor, res.maskedText);
      },
      onAllowOnce: () => {
        allowedOnceTexts.add(hashText(text));
        window.postMessage({
          source: "MASKDOCK_ISOLATED",
          type: "ALLOW_ONCE_HASH",
          hash: h,
        }, "*");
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
        showAlertToast(res?.message || `${file.name} güvenli şekilde temizlenemedi.`, true);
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
      showAlertToast(`Dosya Hava Kilidi: ${totalFindings} hassas öğe yerel olarak maskelendi.`, false);
    }
  }, true);

  // 3b. Intercept Drag & Drop (text or files)
  document.addEventListener("drop", async (ev) => {
    const dt = ev.dataTransfer;
    if (!dt) return;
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
          showAlertToast(res?.message || `${file.name} güvenli şekilde temizlenemedi.`, true);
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
        showAlertToast(`Dosya Hava Kilidi: ${totalFindings} hassas öğe yerel olarak maskelendi.`, false);
      }
      return;
    }

    const editor = resolveEditorTarget(ev.target);
    const droppedText = dt.getData("text/plain") || "";
    if (!editor || !droppedText) return;
    if (scanMatches(droppedText).length === 0) return;

    ev.preventDefault();
    ev.stopImmediatePropagation();
    const res = await sendToBackground({ type: "MASK_TEXT", text: droppedText });
    if (!res?.ok) return;
    showPromptBar({
      count: res.findings.length,
      types: res.findings.map((f) => f.tokenType),
      onMask: () => writeEditorText(editor, res.maskedText),
      onAllowOnce: () => writeEditorText(editor, droppedText),
    });
  }, true);

  // 4. Listen for MAIN-world fetch airlock blocks
  window.addEventListener("message", (ev) => {
    if (ev.source !== window || ev.data?.source !== "MASKDOCK_MAIN") return;
    if (ev.data.type === "AIRLOCK_BLOCKED") {
      const { findings = [], payloadHash } = ev.data;
      showPromptBar({
        count: findings.length,
        types: findings,
        subtitle: "Giden ağ isteğinde (fetch) maskelenmemiş sır engellendi.",
        onAllowOnce: () => {
          window.postMessage({
            source: "MASKDOCK_ISOLATED",
            type: "ALLOW_ONCE_HASH",
            hash: payloadHash,
          }, "*");
        },
      });
    }
  });

  // 5. Observe AI response containers for [[MD_...]] tokens
  function scanResponses() {
    const containers = findResponseContainers(document);
    for (const el of containers) {
      const text = el.textContent || "";
      if (!TOKEN_HINT_RE.test(text)) continue;
      attachResponseBadge(el, {
        onRehydrate: async (containerEl, btn) => {
          const raw = containerEl.textContent || "";
          const res = await sendToBackground({ type: "REHYDRATE_TEXT", text: raw });
          if (res?.ok && res.restoredText) {
            replaceTextNodes(containerEl, res.restoredText);
            btn.textContent = "Geri Açıldı";
          }
        },
        onCopyOriginal: async (containerEl, btn) => {
          const raw = containerEl.textContent || "";
          const res = await sendToBackground({ type: "REHYDRATE_TEXT", text: raw });
          if (res?.ok && res.restoredText && navigator.clipboard?.writeText) {
            await navigator.clipboard.writeText(res.restoredText);
            btn.textContent = "Kopyalandı";
          }
        },
      });
    }
  }

  const observer = new MutationObserver(() => scanResponses());
  if (document.body) {
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    scanResponses();
  }
})();
