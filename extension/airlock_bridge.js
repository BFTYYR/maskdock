// ISOLATED world, document_start: gives the MAIN-world airlock a nonce before page code exists and keeps its shield switch in sync.
// Page scripts share a window with the airlock, so without the nonce any of them could post "shield off".
(() => {
  if (globalThis.__maskdockPostToMain) return; // this global lives in the isolated world; the page cannot see it

  const nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  const offer = () => window.dispatchEvent(new CustomEvent("maskdock:hello", { detail: nonce, cancelable: true }));
  // Synchronous on purpose: a posted message would reach page code that registered first. The airlock answers with preventDefault().
  if (offer()) window.addEventListener("maskdock:ready", offer, { once: true });

  globalThis.__maskdockPostToMain = (payload) => {
    const targetOrigin = self.origin && self.origin !== "null" ? self.origin : "*";
    window.postMessage({ ...payload, source: "MASKDOCK_ISOLATED", nonce }, targetOrigin);
  };

  const applySettings = (settings) => {
    if (typeof settings?.shieldEnabled !== "boolean") return;
    globalThis.__maskdockPostToMain({ type: "SHIELD_STATE", enabled: settings.shieldEnabled });
  };

  // No answer (service worker gone, extension reloaded) leaves the shield on.
  const pull = () => chrome.runtime.sendMessage({ type: "GET_CONTENT_SETTINGS" }).then((res) => applySettings(res?.settings), () => {});
  pull();
  window.addEventListener("pageshow", (ev) => {
    if (ev.persisted) pull(); // changes made while the page sat in the back/forward cache were not delivered
  });
  chrome.runtime.onMessage.addListener((message, sender) => {
    if (sender?.id === chrome.runtime.id && message?.type === "CONTENT_SETTINGS_CHANGED") applySettings(message.settings);
  });
})();
