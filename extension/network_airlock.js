// MAIN world last-millisecond fetch (Request/URLSearchParams/FormData) & XHR airlock
(() => {
  if (window.__maskdockAirlockInstalled) return;
  window.__maskdockAirlockInstalled = true;

  let shieldEnabled = true;
  const allowOnceHashes = new Set();
  const allowOnceSecretHashes = new Set();
  const ignoredSecretHashes = new Set();
  const notifiedSecrets = new Map();
  const NOTIFY_COOLDOWN_MS = 15000;

  const HIGH_CONFIDENCE = [
    ["AWS_KEY", /\b(?:AKIA|ASIA|AROA|AIDA)[0-9A-Z]{16}\b/g],
    ["OPENAI_KEY", /\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,128}\b/g],
    ["ANTHROPIC_KEY", /\bsk-ant-(?:api\d{2}-)?[A-Za-z0-9_-]{20,128}\b/g],
    ["GITHUB_TOKEN", /\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,64}\b|\bgithub_pat_[A-Za-z0-9_]{22,100}\b/g],
    ["STRIPE_KEY", /\b(?:sk|rk)_live_[0-9a-zA-Z]{16,99}\b/g],
    ["GOOGLE_KEY", /\bAIza[0-9A-Za-z_-]{34,40}\b/g],
    ["SLACK_TOKEN", /\bxox[baprs]-[0-9]{8,16}-[0-9A-Za-z-]{10,64}\b/g],
    ["TELEGRAM_TOKEN", /\b[0-9]{8,12}:AA[0-9A-Za-z_-]{32,38}\b/g],
    ["PEM_KEY", /-----BEGIN (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----/g],
    ["DB_URI", /\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis(?:s)?):\/\/[^\s"'`<>]{6,256}/gi],
  ];

  const TELEMETRY_OR_DRAFT_PATH_RE = /(?:\/telemetry|\/analytics|\/metrics|\/sentinel|\/drafts?(?:\/|$)|\/autosave|\/beacon|\/logging|\/logs(?:\/|$)|\/events?(?:\/|$)|\/ces\/v\d|\/lat\/r(?:\/|$)|\/rgstr(?:\/|$)|\/statsig|\/heartbeat|\/ping(?:\/|$)|\/keepalive|\/presence|\/typing|\/gen_title|\/init(?:\/|$)|\/conversations\/?$)/i;
  const TELEMETRY_HOST_RE = /^(?:ab\.chatgpt\.com|api\.statsig\.com|events\.statsigapi\.net|play\.google\.com|aria\.microsoft\.com|browser\.events\.data\.microsoft\.com)$|\.(?:sentry\.io|datadoghq\.com|segment\.io|mixpanel\.com|amplitude\.com)$/i;
  const GENERIC_PROMPT_PATH_RE = /(?:\/chat|\/conversation|\/completion|\/messages|\/prompt|\/ask|\/generate)(?:\/|$)/i;

  const HOST_PROMPT_RULES = {
    "chatgpt.com": /^\/(?:backend-api\/(?:f\/)?conversation|public-api\/conversation|api\/chat|v1\/(?:chat\/)?completions)(?:\/|$)/i,
    "chat.openai.com": /^\/(?:backend-api\/(?:f\/)?conversation|public-api\/conversation|api\/chat|v1\/(?:chat\/)?completions)(?:\/|$)/i,
    "claude.ai": /^\/(?:api\/organizations\/[^/]+\/chat_conversations\/[^/]+\/completion|api\/append_message|api\/chat|v1\/messages)(?:\/|$)/i,
    "gemini.google.com": /(?:\/_\/BardChatUi\/data\/assistant\.lamda\.BardFrontendService\/StreamGenerate|\/v1(?:beta)?\/models\/[^/]+:(?:stream)?generateContent|^\/api\/chat(?:\/|$))/i,
    "chat.deepseek.com": /^\/(?:api\/v0\/chat\/completion|api\/chat)(?:\/|$)/i,
    "perplexity.ai": /^\/(?:rest\/sse\/perplexity_ask|api\/(?:ask|chat|search))(?:\/|$)/i,
    "www.perplexity.ai": /^\/(?:rest\/sse\/perplexity_ask|api\/(?:ask|chat|search))(?:\/|$)/i,
    "copilot.microsoft.com": /^\/(?:c\/api\/conversations\/[^/]+\/messages|turing\/conversation\/create|api\/chat)(?:\/|$)/i,
  };

  function isPromptSubmissionEndpoint(rawUrl) {
    let parsed;
    try {
      parsed = new URL(rawUrl || "", location.href);
    } catch {
      return false;
    }
    const host = parsed.hostname.toLowerCase();
    const path = parsed.pathname || "/";
    if (TELEMETRY_HOST_RE.test(host)) return false;
    if (TELEMETRY_OR_DRAFT_PATH_RE.test(path)) return false;

    const hostRule = HOST_PROMPT_RULES[host];
    if (hostRule) return hostRule.test(path);

    if (parsed.origin === location.origin) {
      return GENERIC_PROMPT_PATH_RE.test(path);
    }
    return false;
  }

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

  function scanOutgoingDetailed(text) {
    if (!text || typeof text !== "string") return { findings: [], secretHashes: [] };
    const found = new Set();
    const hashes = new Set();

    const recordSecret = (type, value) => {
      const h = hashPayload(value);
      if (ignoredSecretHashes.has(h)) return;
      found.add(type);
      hashes.add(h);
    };

    for (const [type, pat] of HIGH_CONFIDENCE) {
      const re = new RegExp(pat.source, pat.flags);
      let m;
      while ((m = re.exec(text)) !== null) {
        if (!m[0]) {
          re.lastIndex++;
          continue;
        }
        recordSecret(type, m[0]);
      }
    }

    const cc = text.match(/\b\d{4}(?:[ -]?\d{4}){2,3}(?:[ -]?\d{1,3})?\b/g);
    if (cc) {
      for (const candidate of cc) {
        if (luhnOk(candidate)) {
          recordSecret("CARD", candidate.replace(/[\s-]/g, ""));
        }
      }
    }

    const ib = text.match(/\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b/g);
    if (ib) {
      for (const candidate of ib) {
        if (ibanOk(candidate)) {
          recordSecret("IBAN", candidate.replace(/[\s-]/g, "").toUpperCase());
        }
      }
    }

    return { findings: [...found], secretHashes: [...hashes] };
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
    if (!shieldEnabled || !bodyText) return;
    if (!isPromptSubmissionEndpoint(url)) return;

    const payloadHash = hashPayload(bodyText);
    if (allowOnceHashes.has(payloadHash)) {
      allowOnceHashes.delete(payloadHash);
      return;
    }

    const { findings, secretHashes } = scanOutgoingDetailed(bodyText);
    if (findings.length === 0) return;

    if (secretHashes.length > 0 && secretHashes.every((h) => allowOnceSecretHashes.has(h))) {
      for (const h of secretHashes) allowOnceSecretHashes.delete(h);
      return;
    }

    const secretKey = [...secretHashes].sort().join(",") || payloadHash;
    const now = Date.now();
    const lastNotified = notifiedSecrets.get(secretKey) || 0;

    if (now - lastNotified >= NOTIFY_COOLDOWN_MS) {
      notifiedSecrets.set(secretKey, now);
      if (notifiedSecrets.size > 100) {
        const oldestKey = notifiedSecrets.keys().next().value;
        notifiedSecrets.delete(oldestKey);
      }
      const targetOrigin = (window.location?.origin && window.location.origin !== "null")
        ? window.location.origin
        : "*";
      window.postMessage({
        source: "MASKDOCK_MAIN",
        type: "AIRLOCK_BLOCKED",
        findings,
        payloadHash,
        secretKey,
        secretHashes,
        url: url || "",
      }, targetOrigin);
    }

    throw new DOMException("Blocked by MaskDock Network Airlock", "AbortError");
  }

  window.addEventListener("message", (ev) => {
    if (ev.source !== window || ev.data?.source !== "MASKDOCK_ISOLATED") return;
    if (ev.data.type === "ALLOW_ONCE_HASH") {
      if (ev.data.hash) allowOnceHashes.add(String(ev.data.hash));
      notifiedSecrets.clear();
    } else if (ev.data.type === "ALLOW_ONCE_SECRET_HASHES") {
      for (const h of ev.data.hashes || []) allowOnceSecretHashes.add(String(h));
      notifiedSecrets.clear();
    } else if (ev.data.type === "IGNORE_SECRET_HASHES") {
      for (const h of ev.data.hashes || []) ignoredSecretHashes.add(String(h));
      notifiedSecrets.clear();
    } else if (ev.data.type === "SHIELD_STATE") {
      shieldEnabled = Boolean(ev.data.enabled);
    }
  });

  const origFetch = window.fetch;
  if (typeof origFetch === "function") {
    window.fetch = async function maskdockFetch(input, init) {
      if (!shieldEnabled) return origFetch.apply(this, arguments);
      const method = (init?.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
      if (method === "POST" || method === "PUT" || method === "PATCH") {
        // fetch() stringifies anything that is not a Request, so a URL object must be read the same way (String(url) === url.href)
        const url = typeof input === "string" ? input : (input?.url ?? String(input));
        if (isPromptSubmissionEndpoint(url)) {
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
    if (shieldEnabled && (this._mdMethod === "POST" || this._mdMethod === "PUT" || this._mdMethod === "PATCH")) {
      if (isPromptSubmissionEndpoint(this._mdUrl)) {
        const bodyText = extractSyncBodyText(body);
        checkAndBlockSync(bodyText, this._mdUrl);
      }
    }
    return origXhrSend.apply(this, arguments);
  };
})();
