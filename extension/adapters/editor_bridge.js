// ProseMirror / Quill / React state-safe editor & file input bridge

export function isEditorElement(el) {
  if (!el || el.nodeType !== 1) return false;
  const tag = el.tagName;
  if (tag === "TEXTAREA") return true;
  if (tag === "INPUT" && (!el.type || el.type === "text" || el.type === "search")) return true;
  if (el.isContentEditable) return true;
  return false;
}

export function resolveEditorTarget(target) {
  if (!target || target.nodeType !== 1) return null;
  if (isEditorElement(target)) return target;
  return target.closest?.("textarea, [contenteditable='true'], [contenteditable='']") || null;
}

export function readEditorText(el) {
  if (!el) return "";
  if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
    return el.value || "";
  }
  return el.innerText ?? el.textContent ?? "";
}

/**
 * Captures the current editor text and selection offsets before async masking.
 */
export function captureSelectionSnapshot(el) {
  const value = readEditorText(el);
  if (!el) return { start: 0, end: 0, value: "" };

  if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
    const start = typeof el.selectionStart === "number" ? el.selectionStart : value.length;
    const end = typeof el.selectionEnd === "number" ? el.selectionEnd : start;
    return { start, end, value };
  }

  if (el.isContentEditable && typeof window !== "undefined" && window.getSelection) {
    const sel = window.getSelection();
    if (sel && sel.rangeCount > 0 && el.contains(sel.anchorNode)) {
      try {
        const r = sel.getRangeAt(0);
        const preStart = document.createRange();
        preStart.selectNodeContents(el);
        preStart.setEnd(r.startContainer, r.startOffset);
        const start = preStart.toString().length;

        const preEnd = document.createRange();
        preEnd.selectNodeContents(el);
        preEnd.setEnd(r.endContainer, r.endOffset);
        const end = preEnd.toString().length;
        return {
          start: Math.min(start, value.length),
          end: Math.min(Math.max(end, start), value.length),
          value,
        };
      } catch {
        // Fallback to end of editor
      }
    }
  }
  return { start: value.length, end: value.length, value };
}

export function spliceSnapshotText(snapshot, insertedText) {
  const val = snapshot?.value || "";
  const start = Math.max(0, Math.min(snapshot?.start ?? val.length, val.length));
  const end = Math.max(start, Math.min(snapshot?.end ?? start, val.length));
  return val.slice(0, start) + insertedText + val.slice(end);
}

/**
 * Updates <textarea>, <input>, or ProseMirror/Quill [contenteditable]
 * while triggering React/framework state synchronization events.
 */
export function writeEditorText(el, newText) {
  if (!el) return false;

  if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
    const proto = el.tagName === "TEXTAREA"
      ? HTMLTextAreaElement.prototype
      : HTMLInputElement.prototype;
    const nativeSetter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
    if (nativeSetter) {
      nativeSetter.call(el, newText);
    } else {
      el.value = newText;
    }
    el.dispatchEvent(new InputEvent("input", {
      bubbles: true,
      cancelable: true,
      inputType: "insertReplacementText",
      data: newText,
    }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }

  if (el.isContentEditable) {
    el.focus();
    const sel = window.getSelection();
    if (sel) {
      const range = document.createRange();
      range.selectNodeContents(el);
      sel.removeAllRanges();
      sel.addRange(range);
    }

    const beforeEvt = new InputEvent("beforeinput", {
      bubbles: true,
      cancelable: true,
      inputType: "insertReplacementText",
      data: newText,
    });
    const notCanceled = el.dispatchEvent(beforeEvt);

    if (notCanceled) {
      let inserted = false;
      try {
        if (typeof document.execCommand === "function") {
          inserted = document.execCommand("insertText", false, newText);
        }
      } catch {
        inserted = false;
      }
      if (!inserted || readEditorText(el).trim() !== newText.trim()) {
        el.textContent = newText;
      }
    }

    el.dispatchEvent(new InputEvent("input", {
      bubbles: true,
      cancelable: false,
      inputType: "insertReplacementText",
      data: newText,
    }));
    return true;
  }

  return false;
}

/**
 * Replaces the file(s) inside an <input type="file"> using DataTransfer
 * and marks a one-shot guard so MaskDock doesn't re-intercept its own clean file.
 */
export function injectCleanFiles(inputEl, cleanFiles) {
  if (!inputEl || !Array.isArray(cleanFiles)) return false;
  const dt = new DataTransfer();
  for (const f of cleanFiles) {
    dt.items.add(f);
  }
  inputEl.dataset.maskdockClean = "1";
  inputEl.files = dt.files;
  inputEl.dispatchEvent(new Event("change", { bubbles: true }));
  return true;
}
