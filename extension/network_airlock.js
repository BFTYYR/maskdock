// MAIN world last-millisecond fetch (Request/URLSearchParams/FormData) & XHR airlock
(() => {
  if (window.__maskdockAirlockInstalled) return;
  window.__maskdockAirlockInstalled = true;

  const allowOnceHashes = new Set();
  const HIGH_CONFIDENCE = [
    ["AWS_KEY", /\b(?:AKIA|ASIA|AROA|AIDA)[0-9A-Z]{16}\b/],
    ["OPENAI_KEY", /\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,128}\b/],
    ["ANTHROPIC_KEY", /\bsk-ant-(?:api\d{2}-)?[A-Za-z0-9_-]{20,128}\b/],
    ["GITHUB_TOKEN", /\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,64}\b|\bgithub_pat_[A-Za-z0-9_]{22,100}\b/],
    ["STRIPE_KEY", /\b(?:sk|rk)_live_[0-9a-zA-Z]{16,99}\b/],
    ["GOOGLE_KEY", /\bAIza[0-9A-Za-z_-]{34,40}\b/],
    ["SLACK_TOKEN", /\bxox[baprs]-[0-9]{8,16}-[0-9A-Za-z-]{10,64}\b/],
    ["TELEGRAM_TOKEN", /\b[0-9]{8,12}:AA[0-9A-Za-z_-]{32,38}\b/],
    ["PEM_KEY", /-----BEGIN (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----/],
    ["DB_URI", /\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis(?:s)?):\/\/[^\s"'`<>]{6,256}/i],
  ];

  function luhnOk(raw) {
    const d = raw.replace(/[\s-]/g, "");
    if (!/^\d{13,19}$/.test(d) || /^(\d)\1+$/.test(d)) return false;
    let sum = 0, alt = false;
    for (let i = d.length - 1; i >= 0; i--) {
      let n = d.charCodeAt(i) - 48;
      if (alt && (n *= 2) > 9) n -= 9;
      sum += n;
      alt = !alt;
    }
    return sum % 10 === 0;
  }

  function ibanOk(raw) {
    const c = raw.replace(/[\s-]/g, "").toUpperCase();
    if (!/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(c)) return false;
    const r = c.slice(4) + c.slice(0, 4);
    let rem = 0;
    for (let i = 0; i < r.length; i++) {
      const ch = r.charCodeAt(i);
      if (ch >= 48 && ch <= 57) rem = (rem * 10 + (ch - 48)) % 97;
      else if (ch >= 65 && ch <= 90) {
        const v = ch - 55;
        rem = ((rem * 10 + Math.floor(v / 10)) % 97 * 10 + (v % 10)) % 97;
      } else return false;
    }
    return rem === 1;
  }

  function hashPayload(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(16);
  }

  function scanOutgoing(text) {
    if (!text || typeof text !== "string") return [];
    const found = [];
    for (const [type, re] of HIGH_CONFIDENCE) {
      if (re.test(text)) found.push(type);
    }
    const cc = text.match(/\b\d{4}(?:[ -]?\d{4}){2,3}(?:[ -]?\d{1,3})?\b/g);
    if (cc && cc.some(luhnOk)) found.push("CARD");
    const ib = text.match(/\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b/g);
    if (ib && ib.some(ibanOk)) found.push("IBAN");
    return found;
  }

  const MAX_AIRLOCK_BODY_BYTES = 512 * 1024;

  function decodeBinarySlice(bufOrView) {
    try {
      const view = bufOrView instanceof ArrayBuffer
        ? new Uint8Array(bufOrView)
        : new Uint8Array(bufOrView.buffer, bufOrView.byteOffset, bufOrView.byteLength);
      const sliced = view.byteLength > MAX_AIRLOCK_BODY_BYTES
        ? view.subarray(0, MAX_AIRLOCK_BODY_BYTES)
        : view;
      return new TextDecoder("utf-8").decode(sliced);
    } catch {
      return "";
    }
  }

  function extractSyncBodyText(body) {
    if (!body) return "";
    if (typeof body === "string") return body;
    if (body instanceof URLSearchParams) return body.toString();
    if (body instanceof FormData) {
      const parts = [];
      for (const [k, v] of body.entries()) {
        if (typeof v === "string") parts.push(`${k}=${v}`);
      }
      return parts.join("\n");
    }
    if (body instanceof ArrayBuffer || ArrayBuffer.isView(body)) {
      return decodeBinarySlice(body);
    }
    return "";
  }

  async function extractAsyncBodyText(body) {
    const syncText = extractSyncBodyText(body);
    if (syncText) return syncText;
    if (typeof Blob !== "undefined" && body instanceof Blob) {
      if (body.size <= MAX_AIRLOCK_BODY_BYTES) {
        try {
          return await body.text();
        } catch {
          return "";
        }
      }
      try {
        return await body.slice(0, MAX_AIRLOCK_BODY_BYTES).text();
      } catch {
        return "";
      }
    }
    return "";
  }

  function checkAndBlockSync(bodyText, url) {
    if (!bodyText) return;
    const payloadHash = hashPayload(bodyText);
    if (allowOnceHashes.has(payloadHash)) {
      allowOnceHashes.delete(payloadHash);
      return;
    }
    const findings = scanOutgoing(bodyText);
    if (findings.length > 0) {
      window.postMessage({
        source: "MASKDOCK_MAIN",
        type: "AIRLOCK_BLOCKED",
        findings,
        payloadHash,
        url: url || "",
      }, "*");
      throw new DOMException("Blocked by MaskDock Network Airlock", "AbortError");
    }
  }

  window.addEventListener("message", (ev) => {
    if (ev.source === window && ev.data?.source === "MASKDOCK_ISOLATED" && ev.data.type === "ALLOW_ONCE_HASH") {
      if (ev.data.hash) allowOnceHashes.add(String(ev.data.hash));
    }
  });

  const origFetch = window.fetch;
  if (typeof origFetch === "function") {
    window.fetch = async function maskdockFetch(input, init) {
      const method = (init?.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
      if (method === "POST" || method === "PUT" || method === "PATCH") {
        const url = typeof input === "string" ? input : (input?.url || "");
        let bodyText = await extractAsyncBodyText(init?.body);
        if (!bodyText && input instanceof Request && input.body !== null) {
          try {
            bodyText = await input.clone().text();
          } catch {
            bodyText = "";
          }
        }
        checkAndBlockSync(bodyText, url);
      }
      return origFetch.apply(this, arguments);
    };
  }

  const origXhrOpen = XMLHttpRequest.prototype.open;
  const origXhrSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function maskdockXhrOpen(method, url) {
    this._mdMethod = String(method || "GET").toUpperCase();
    this._mdUrl = String(url || "");
    return origXhrOpen.apply(this, arguments);
  };
  XMLHttpRequest.prototype.send = function maskdockXhrSend(body) {
    if (this._mdMethod === "POST" || this._mdMethod === "PUT" || this._mdMethod === "PATCH") {
      const bodyText = extractSyncBodyText(body);
      checkAndBlockSync(bodyText, this._mdUrl);
    }
    return origXhrSend.apply(this, arguments);
  };
})();
