// CSS-isolated Shadow DOM action bar, alert toast, and response rehydration badges
import { t } from "../engine/i18n.js";
// Strict DOM safety: textContent + createElement + addEventListener only.

const BAR_STYLES = `
:host {
  all: initial;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
.md-bar {
  position: fixed;
  bottom: 20px;
  right: 20px;
  z-index: 2147483647;
  background: #0f172a;
  color: #f8fafc;
  border: 1px solid #1e293b;
  border-radius: 12px;
  padding: 12px 16px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-width: 420px;
  font-size: 13px;
  line-height: 1.4;
}
.md-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  color: #5eead4;
}
.md-detail {
  color: #cbd5e1;
  font-size: 12px;
}
.md-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.md-btn {
  border: none;
  border-radius: 8px;
  padding: 7px 12px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.15s ease;
}
.md-btn:hover {
  opacity: 0.9;
}
.md-btn-primary {
  background: #0d9488;
  color: #ffffff;
}
.md-btn-warn {
  background: #334155;
  color: #fde68a;
}
.md-btn-ghost {
  background: transparent;
  color: #94a3b8;
  border: 1px solid #334155;
}
`;

const BADGE_STYLES = `
:host {
  all: initial;
  display: inline-flex;
  margin-top: 8px;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
.md-badge-wrap {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: #0f172a;
  border: 1px solid #1e293b;
  border-radius: 8px;
  padding: 4px 8px;
}
.md-badge-btn {
  border: none;
  border-radius: 6px;
  padding: 4px 9px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  background: #0d9488;
  color: #ffffff;
}
.md-badge-btn.secondary {
  background: #334155;
  color: #e2e8f0;
}
`;

let activeHost = null;

export function dismissPromptBar() {
  if (activeHost && activeHost.parentNode) {
    activeHost.parentNode.removeChild(activeHost);
  }
  activeHost = null;
}

export function showPromptBar({ count, types = [], subtitle = "", lang, onMask, onAllowOnce, onIgnoreSession, onCancel }) {
  dismissPromptBar();

  const host = document.createElement("div");
  host.id = "maskdock-shadow-host";
  const shadow = host.attachShadow({ mode: "open" });

  const style = document.createElement("style");
  style.textContent = BAR_STYLES;
  shadow.appendChild(style);

  const bar = document.createElement("div");
  bar.className = "md-bar";

  const header = document.createElement("div");
  header.className = "md-header";
  header.textContent = t("airlockBlockedCount", { count }, lang);
  bar.appendChild(header);

  const detail = document.createElement("div");
  detail.className = "md-detail";
  const uniqueTypes = [...new Set(types)].join(", ");
  detail.textContent = subtitle || (uniqueTypes ? t("airlockTypesPrefix", { types: uniqueTypes }, lang) : t("airlockDefaultSubtitle", {}, lang));
  bar.appendChild(detail);

  const actions = document.createElement("div");
  actions.className = "md-actions";

  if (typeof onMask === "function") {
    const btnMask = document.createElement("button");
    btnMask.type = "button";
    btnMask.className = "md-btn md-btn-primary";
    btnMask.dataset.action = "mask";
    btnMask.textContent = t("btnMaskContinue", {}, lang);
    btnMask.addEventListener("click", () => {
      dismissPromptBar();
      onMask();
    });
    actions.appendChild(btnMask);
  }

  if (typeof onAllowOnce === "function") {
    const btnAllow = document.createElement("button");
    btnAllow.type = "button";
    btnAllow.className = "md-btn md-btn-warn";
    btnAllow.dataset.action = "allow-once";
    btnAllow.textContent = t("btnAllowOnce", {}, lang);
    btnAllow.addEventListener("click", () => {
      dismissPromptBar();
      onAllowOnce();
    });
    actions.appendChild(btnAllow);
  }

  if (typeof onIgnoreSession === "function") {
    const btnIgnore = document.createElement("button");
    btnIgnore.type = "button";
    btnIgnore.className = "md-btn md-btn-ghost";
    btnIgnore.dataset.action = "ignore-session";
    btnIgnore.textContent = t("btnIgnoreSession", {}, lang);
    btnIgnore.addEventListener("click", () => {
      dismissPromptBar();
      onIgnoreSession();
    });
    actions.appendChild(btnIgnore);
  }

  const btnCancel = document.createElement("button");
  btnCancel.type = "button";
  btnCancel.className = "md-btn md-btn-ghost";
  btnCancel.dataset.action = "cancel";
  btnCancel.textContent = t("btnCancel", {}, lang);
  btnCancel.addEventListener("click", () => {
    dismissPromptBar();
    if (typeof onCancel === "function") onCancel();
  });
  actions.appendChild(btnCancel);

  bar.appendChild(actions);
  shadow.appendChild(bar);
  document.documentElement.appendChild(host);
  activeHost = host;
  return host;
}

export function showAutoShieldToast({ count, lang, onUndo, onIgnore, durationMs = 5000 }) {
  dismissPromptBar();

  const host = document.createElement("div");
  host.id = "maskdock-shadow-host";
  const shadow = host.attachShadow({ mode: "open" });

  const style = document.createElement("style");
  style.textContent = BAR_STYLES;
  shadow.appendChild(style);

  const bar = document.createElement("div");
  bar.className = "md-bar";
  bar.dataset.toast = "auto-shield";

  const header = document.createElement("div");
  header.className = "md-header";
  header.textContent = t("autoShieldMasked", { count }, lang);
  bar.appendChild(header);

  const actions = document.createElement("div");
  actions.className = "md-actions";

  let timer = setTimeout(() => dismissPromptBar(), durationMs);

  if (typeof onUndo === "function") {
    const btnUndo = document.createElement("button");
    btnUndo.type = "button";
    btnUndo.className = "md-btn md-btn-warn";
    btnUndo.dataset.action = "undo";
    btnUndo.textContent = t("btnUndo", {}, lang);
    btnUndo.addEventListener("click", () => {
      clearTimeout(timer);
      dismissPromptBar();
      onUndo();
    });
    actions.appendChild(btnUndo);
  }

  if (typeof onIgnore === "function") {
    const btnIgnore = document.createElement("button");
    btnIgnore.type = "button";
    btnIgnore.className = "md-btn md-btn-ghost";
    btnIgnore.dataset.action = "ignore";
    btnIgnore.textContent = t("btnIgnore", {}, lang);
    btnIgnore.addEventListener("click", () => {
      clearTimeout(timer);
      dismissPromptBar();
      onIgnore();
    });
    actions.appendChild(btnIgnore);
  }

  bar.appendChild(actions);
  shadow.appendChild(bar);
  document.documentElement.appendChild(host);
  activeHost = host;
  return host;
}

export function showAlertToast(message, isWarning = true, lang) {
  dismissPromptBar();

  const host = document.createElement("div");
  host.id = "maskdock-shadow-host";
  const shadow = host.attachShadow({ mode: "open" });

  const style = document.createElement("style");
  style.textContent = BAR_STYLES;
  shadow.appendChild(style);

  const bar = document.createElement("div");
  bar.className = "md-bar";

  const header = document.createElement("div");
  header.className = "md-header";
  header.textContent = isWarning ? t("airlockAlertWarn", {}, lang) : t("airlockAlertOk", {}, lang);
  bar.appendChild(header);

  const detail = document.createElement("div");
  detail.className = "md-detail";
  detail.textContent = message;
  bar.appendChild(detail);

  const actions = document.createElement("div");
  actions.className = "md-actions";
  const btnClose = document.createElement("button");
  btnClose.type = "button";
  btnClose.className = "md-btn md-btn-ghost";
  btnClose.dataset.action = "close";
  btnClose.textContent = t("btnOk", {}, lang);
  btnClose.addEventListener("click", () => dismissPromptBar());
  actions.appendChild(btnClose);

  bar.appendChild(actions);
  shadow.appendChild(bar);
  document.documentElement.appendChild(host);
  activeHost = host;
  return host;
}

export function attachResponseBadge(containerEl, { lang, onRehydrate, onCopyOriginal }) {
  if (!containerEl || containerEl.querySelector(":scope > .maskdock-badge-host")) {
    return null;
  }

  const host = document.createElement("div");
  host.className = "maskdock-badge-host";
  const shadow = host.attachShadow({ mode: "open" });

  const style = document.createElement("style");
  style.textContent = BADGE_STYLES;
  shadow.appendChild(style);

  const wrap = document.createElement("div");
  wrap.className = "md-badge-wrap";

  const btnRehydrate = document.createElement("button");
  btnRehydrate.type = "button";
  btnRehydrate.className = "md-badge-btn";
  btnRehydrate.dataset.action = "rehydrate";
  btnRehydrate.textContent = t("btnRehydrate", {}, lang);
  btnRehydrate.addEventListener("click", () => {
    if (typeof onRehydrate === "function") onRehydrate(containerEl, btnRehydrate);
  });
  wrap.appendChild(btnRehydrate);

  const btnCopy = document.createElement("button");
  btnCopy.type = "button";
  btnCopy.className = "md-badge-btn secondary";
  btnCopy.dataset.action = "copy-original";
  btnCopy.textContent = t("btnCopyOriginal", {}, lang);
  btnCopy.addEventListener("click", () => {
    if (typeof onCopyOriginal === "function") onCopyOriginal(containerEl, btnCopy);
  });
  wrap.appendChild(btnCopy);

  shadow.appendChild(wrap);
  containerEl.appendChild(host);
  return host;
}
