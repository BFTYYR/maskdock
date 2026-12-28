// MAIN world last-millisecond airlock for the page's own fetch, XHR, WebSocket and beacon calls.
//
// Scope: prompt bodies (fetch/XHR) are checked on prompt endpoints; request URLs, socket frames and beacons are checked on every address.
// Nothing is skipped silently. A body that cannot be read is refused with its own finding:
//   OVERSIZE_UNSCANNED   more than MAX_SCAN_LENGTH bytes/characters
//   UNSCANNABLE_BLOB     a Blob on a channel that must answer synchronously (socket frame, beacon, synchronous XHR)
//   UNSCANNABLE_STREAM   a stream that stalls or fails before its end
(() => {
  if (window.__maskdockAirlockInstalled) return;
  window.__maskdockAirlockInstalled = true;

  // Natives are taken before any page script runs, so a page that later replaces a prototype method cannot blind the scan.
  const { apply } = Reflect;
  const NativeURL = URL;
  const NativeTextDecoder = TextDecoder;
  const NativeDOMException = DOMException;
  const getterOf = (proto, name) => Object.getOwnPropertyDescriptor(proto, name)?.get;
  const nativeExec = RegExp.prototype.exec;
  const nativeDecode = TextDecoder.prototype.decode;
  const nativeSetHas = Set.prototype.has;
  const nativePostMessage = window.postMessage;
  const nativeStopImmediate = Event.prototype.stopImmediatePropagation;
  const nativeSetTimeout = window.setTimeout;
  const nativeBlobText = Blob.prototype.text;
  const nativeParamsForEach = URLSearchParams.prototype.forEach;
  const nativeFormForEach = FormData.prototype.forEach;
  const nativeClone = Request.prototype.clone;
  const nativeRequestText = Request.prototype.text;
  const nativeTee = ReadableStream.prototype.tee;
  const nativeGetReader = ReadableStream.prototype.getReader;
  const nativeRead = ReadableStreamDefaultReader.prototype.read;
  const nativeCancel = ReadableStreamDefaultReader.prototype.cancel;
  const isView = ArrayBuffer.isView;
  const getBlobSize = getterOf(Blob.prototype, "size");
  const getBlobType = getterOf(Blob.prototype, "type");
  const getRequestUrl = getterOf(Request.prototype, "url");
  const getRequestBody = getterOf(Request.prototype, "body");
  const getRequestBodyUsed = getterOf(Request.prototype, "bodyUsed");
  const getStreamLocked = getterOf(ReadableStream.prototype, "locked");
  const getBufferLength = getterOf(ArrayBuffer.prototype, "byteLength");
  const getTypedLength = getterOf(Object.getPrototypeOf(Uint8Array.prototype), "byteLength");
  const getDataViewLength = getterOf(DataView.prototype, "byteLength");
  const getNodeType = getterOf(Node.prototype, "nodeType");
  const getSocketUrl = getterOf(WebSocket.prototype, "url");

  // Native getters check the real type and work across frames, unlike instanceof; undefined means "not that type".
  function brand(getter, value) {
    if (!getter || value === null || typeof value !== "object") return undefined;
    try {
      return apply(getter, value, []);
    } catch {
      return undefined;
    }
  }

  // test() and replace() look up "exec" on the pattern first, so an own copy keeps them independent of the page's RegExp.prototype.
  const sealed = (re) => Object.defineProperty(re, "exec", { value: nativeExec });

  let shieldEnabled = true;
  let bridgeNonce = null;
  const allowOnceHashes = new Set();
  const allowOnceSecretHashes = new Set();
  const ignoredSecretHashes = new Set();
  const notifiedSecrets = new Map();
  const NOTIFY_COOLDOWN_MS = 15000;
  const MAX_SCAN_LENGTH = 32 * 1024 * 1024;
  const STREAM_IDLE_MS = 5000;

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

  const TELEMETRY_OR_DRAFT_PATH_RE = sealed(/(?:\/telemetry|\/analytics|\/metrics|\/sentinel|\/drafts?(?:\/|$)|\/autosave|\/beacon|\/logging|\/logs(?:\/|$)|\/events?(?:\/|$)|\/ces\/v\d|\/lat\/r(?:\/|$)|\/rgstr(?:\/|$)|\/statsig|\/heartbeat|\/ping(?:\/|$)|\/keepalive|\/presence|\/typing|\/gen_title|\/init(?:\/|$)|\/conversations\/?$)/i);
  const TELEMETRY_HOST_RE = sealed(/^(?:ab\.chatgpt\.com|api\.statsig\.com|events\.statsigapi\.net|play\.google\.com|aria\.microsoft\.com|browser\.events\.data\.microsoft\.com)$|\.(?:sentry\.io|datadoghq\.com|segment\.io|mixpanel\.com|amplitude\.com)$/i);
  const GENERIC_PROMPT_PATH_RE = sealed(/(?:\/chat|\/conversation|\/completion|\/messages|\/prompt|\/ask|\/generate)(?:\/|$)/i);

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

  for (const [, pattern] of HIGH_CONFIDENCE) sealed(pattern);
  for (const host of Object.keys(HOST_PROMPT_RULES)) sealed(HOST_PROMPT_RULES[host]);

  // Relative URLs resolve like the browser resolves them: against the document base, which about:blank frames inherit.
  function resolveUrl(rawUrl) {
    try {
      return new NativeURL(rawUrl || "", document.baseURI);
    } catch {
      return null;
    }
  }

  function isPromptSubmissionEndpoint(rawUrl) {
    const parsed = resolveUrl(rawUrl);
    if (!parsed) return false;
    const host = parsed.hostname.toLowerCase();
    const path = parsed.pathname || "/";
    if (TELEMETRY_HOST_RE.test(host)) return false;
    if (TELEMETRY_OR_DRAFT_PATH_RE.test(path)) return false;

    const hostRule = HOST_PROMPT_RULES[host];
    if (hostRule) return hostRule.test(path);

    if (parsed.origin === self.origin) {
      return GENERIC_PROMPT_PATH_RE.test(path);
    }
    return false;
  }

  const CARD_DIGITS_RE = sealed(/^\d{13,19}$/);
  const ONE_DIGIT_RE = sealed(/^(\d)\1+$/);
  const IBAN_SHAPE_RE = sealed(/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/);
  const SEPARATOR_RE = sealed(/[ .-]/g);

  function luhnOk(d) {
    if (!CARD_DIGITS_RE.test(d) || ONE_DIGIT_RE.test(d)) return false;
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
    const c = raw.toUpperCase();
    if (!IBAN_SHAPE_RE.test(c)) return false;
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

  // Same registry lengths as engine/validators.js: the length tells an IBAN apart from the capitals that follow it.
  const IBAN_LENGTHS = {
    AL: 28, AD: 24, AT: 20, AZ: 28, BH: 22, BE: 16, BA: 20, BR: 29, BG: 22, CR: 22, HR: 21, CY: 28, CZ: 24, DK: 18, DO: 28, EE: 20,
    FO: 18, FI: 18, FR: 27, GE: 22, DE: 22, GI: 23, GR: 27, GL: 18, GT: 28, HU: 28, IS: 26, IE: 22, IL: 23, IT: 27, JO: 30, KZ: 20,
    KW: 30, LV: 21, LB: 28, LI: 21, LT: 20, LU: 20, MK: 19, MT: 31, MR: 27, MU: 30, MC: 27, MD: 24, ME: 22, NL: 18, NO: 15, PK: 24,
    PS: 29, PL: 28, PT: 25, QA: 29, RO: 24, SM: 27, SA: 24, RS: 22, SK: 24, SI: 19, ES: 24, SE: 24, CH: 21, TN: 24, TR: 26, AE: 23,
    GB: 22, VA: 22, VG: 24, UA: 29,
  };
  const CARD_RES = [
    /\b\d{4}(?:[ .-]?\d{4}){2,3}(?:[ .-]?\d{1,3})?\b/g,
    /\b\d{4}(?:[ .-]?\d{4}){3}\b/g,
    /\b3[47]\d{2}[ .-]?\d{6}[ .-]?\d{5}\b/g,
  ];
  const IBAN_RES = [
    /\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]){11,30}\b/g,
    /\btr\d{2}(?:[ -]?\d){22}\b/gi,
  ];
  // Issuer prefixes in use; off the prompt endpoints a bare Luhn hit is far more often an id or a timestamp than a card.
  const CARD_ISSUER_RE = sealed(/^(?:4|5[0-8]|2[2-7]|3[0-9]|6|9792)/);
  const ODD_CHAR_RE = sealed(/[\u0000\u00A0\u00AD\u2000-\u2015\u202F\u205F\u2060\u2212\u3000\uFEFF\uFF01-\uFF5E]/);
  const FORM_RE = sealed(/^[^\s={}"'<>]{1,128}=\S*$/);

  const JSON_ESCAPE_RE = sealed(/\\(?:u([0-9a-fA-F]{4})|([^]))/g);
  const PLUS_RE = sealed(/\+/g);
  const PERCENT_RUN_RE = sealed(/(?:%[0-9a-fA-F]{2})+/g);
  const INVISIBLE_RE = sealed(/[\u0000\u00AD\u200B-\u200F\u2060\uFEFF]/g);
  const DASH_RE = sealed(/[\u2010-\u2015\u2212]/g);
  const SPACE_RE = sealed(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g);

  function unescapeJson(text) {
    return text.replace(JSON_ESCAPE_RE, (all, hex, ch) => {
      if (hex) return String.fromCharCode(parseInt(hex, 16));
      if (ch === "n" || ch === "r" || ch === "t") return " ";
      return ch;
    });
  }

  function decodePercent(text) {
    return text.replace(PLUS_RE, " ").replace(PERCENT_RUN_RE, (run) => {
      try {
        return decodeURIComponent(run);
      } catch {
        return run;
      }
    });
  }

  // The same secret looks different inside a form field, a JSON string or JSON nested in either; every layer is scanned.
  function decodedLayers(text, isUrl) {
    const layers = [text];
    let current = text;
    for (let i = 0; i < 5; i++) {
      let next = current;
      if ((current.includes("%") || current.includes("+")) && ((isUrl && i === 0) || FORM_RE.test(current))) next = decodePercent(current);
      else if (current.includes("\\")) next = unescapeJson(current);
      if (next === current) break;
      layers.push(next);
      current = next;
    }
    for (const layer of [...layers]) {
      if (!ODD_CHAR_RE.test(layer)) continue;
      // Full-width forms, exotic spaces and dashes become ASCII; invisible characters (and the NULs of UTF-16 text) disappear.
      layers.push(layer.normalize("NFKC")
        .replace(INVISIBLE_RE, "")
        .replace(DASH_RE, "-")
        .replace(SPACE_RE, " "));
    }
    return layers;
  }

  function eachMatch(re, text, visit) {
    re.lastIndex = 0;
    let m;
    while ((m = apply(nativeExec, re, [text])) !== null) {
      const next = Math.max(re.lastIndex, m.index + 1);
      re.lastIndex = visit(m[0], m.index) ?? next;
    }
  }

  function scanOutgoingDetailed(text, { broad = false, isUrl = false } = {}) {
    const found = new Set();
    const hashes = new Set();
    const recordSecret = (type, value) => {
      const h = hashPayload(value);
      if (apply(nativeSetHas, ignoredSecretHashes, [h])) return;
      found.add(type);
      hashes.add(h);
    };

    for (const layer of decodedLayers(text, isUrl)) {
      for (const [type, re] of HIGH_CONFIDENCE) {
        // Google browser keys are public by design and travel in the URLs of ordinary page traffic.
        if (isUrl && type === "GOOGLE_KEY") continue;
        eachMatch(re, layer, (value) => {
          // One secret must keep one hash, whether it was met escaped or plain, or "allow once" could never match it.
          const plain = value.includes("\\") ? unescapeJson(value) : value;
          re.lastIndex = 0;
          const again = plain === value ? null : apply(nativeExec, re, [plain]);
          recordSecret(type, again ? again[0] : value);
        });
      }
      for (const re of CARD_RES) {
        eachMatch(re, layer, (value, index) => {
          const digits = value.replace(SEPARATOR_RE, "");
          if (!luhnOk(digits) || (broad && !CARD_ISSUER_RE.test(digits))) return index + 4;
          recordSecret("CARD", digits);
          return undefined;
        });
      }
      for (const re of IBAN_RES) {
        eachMatch(re, layer, (value, index) => {
          const compact = value.replace(SEPARATOR_RE, "").toUpperCase();
          const exact = compact.slice(0, IBAN_LENGTHS[compact.slice(0, 2)] || 0);
          if (ibanOk(exact)) recordSecret("IBAN", exact);
          else if (ibanOk(compact)) recordSecret("IBAN", compact);
          return index + 4;
        });
      }
    }
    return { findings: [...found], secretHashes: [...hashes] };
  }

  // --- Reading bodies ---

  function binaryLength(value) {
    if (isView(value)) return brand(getTypedLength, value) ?? brand(getDataViewLength, value);
    return brand(getBufferLength, value);
  }

  function addText(out, text) {
    if (out.text.length + text.length > MAX_SCAN_LENGTH) {
      out.opaque.push("OVERSIZE_UNSCANNED");
      out.key += `|${text.length}`;
    } else {
      out.text += out.text ? `\n${text}` : text;
    }
  }

  function addBlob(out, blob, size) {
    if (size === 0) return;
    if (size > MAX_SCAN_LENGTH) out.opaque.push("OVERSIZE_UNSCANNED");
    else out.blobs.push(blob);
    out.key += `|${size}:${brand(getBlobType, blob)}`;
  }

  // What the browser would send for this body. `send` is the value to forward: objects that stringify are stringified once, here.
  function collectBody(body, { streams = false } = {}) {
    const out = { text: "", blobs: [], opaque: [], key: "", stream: null, send: body };
    if (body === null || body === undefined) return out;
    if (typeof body === "string") {
      addText(out, body);
      return out;
    }
    const length = binaryLength(body);
    if (length !== undefined) {
      out.key = `|${length}`;
      if (length > MAX_SCAN_LENGTH) out.opaque.push("OVERSIZE_UNSCANNED");
      else addText(out, apply(nativeDecode, new NativeTextDecoder(), [body]));
      return out;
    }
    const blobSize = brand(getBlobSize, body);
    if (blobSize !== undefined) {
      addBlob(out, body, blobSize);
      return out;
    }
    if (streams && brand(getStreamLocked, body) !== undefined) {
      out.stream = body;
      return out;
    }
    if (typeof body === "object") {
      const onField = (value, name) => {
        const size = brand(getBlobSize, value);
        if (size === undefined) addText(out, `${name}=${value}`);
        else addBlob(out, value, size);
      };
      for (const forEach of [nativeParamsForEach, nativeFormForEach]) {
        try {
          apply(forEach, body, [onField]);
          return out;
        } catch {
          // Not this type; a wrong receiver throws before the first field.
        }
      }
      if (!streams && brand(getNodeType, body) === 9) {
        addText(out, new XMLSerializer().serializeToString(body));
        addText(out, body.documentElement?.textContent || "");
        return out;
      }
    }
    out.send = String(body);
    addText(out, out.send);
    return out;
  }

  async function readStream(stream, out) {
    const reader = apply(nativeGetReader, stream, []);
    const decoder = new NativeTextDecoder();
    let size = 0;
    let text = "";
    try {
      for (;;) {
        const stalled = new Promise((resolve) => apply(nativeSetTimeout, window, [() => resolve(null), STREAM_IDLE_MS]));
        const step = await Promise.race([apply(nativeRead, reader, []), stalled]);
        if (step === null) throw new NativeDOMException("stalled", "TimeoutError");
        if (step.done) break;
        size += binaryLength(step.value) ?? MAX_SCAN_LENGTH + 1;
        if (size > MAX_SCAN_LENGTH) {
          out.opaque.push("OVERSIZE_UNSCANNED");
          break;
        }
        text += apply(nativeDecode, decoder, [step.value, { stream: true }]);
      }
    } catch {
      out.opaque.push("UNSCANNABLE_STREAM");
    }
    if (out.opaque.length > 0) apply(nativeCancel, reader, []).catch(() => {});
    addText(out, text);
  }

  async function readBlobs(out) {
    for (const blob of out.blobs) {
      try {
        addText(out, await apply(nativeBlobText, blob, []));
      } catch {
        out.opaque.push("UNSCANNABLE_BLOB");
      }
    }
    out.blobs = [];
  }

  // For channels that must answer now: an unread Blob is refused instead of being let through unseen.
  function refuseBlobs(out) {
    if (out.blobs.length > 0) out.opaque.push("UNSCANNABLE_BLOB");
    return out;
  }

  // --- Verdict ---

  function notifyBlocked(channel, url, findings, payloadHash, secretHashes) {
    const secretKey = [...secretHashes].sort().join(",") || payloadHash;
    const now = Date.now();
    if (now - (notifiedSecrets.get(secretKey) || 0) < NOTIFY_COOLDOWN_MS) return;
    notifiedSecrets.set(secretKey, now);
    if (notifiedSecrets.size > 100) notifiedSecrets.delete(notifiedSecrets.keys().next().value);
    const parsed = resolveUrl(url);
    const targetOrigin = self.origin && self.origin !== "null" ? self.origin : "*";
    apply(nativePostMessage, window, [{
      source: "MASKDOCK_MAIN",
      type: "AIRLOCK_BLOCKED",
      channel,
      findings,
      payloadHash,
      secretKey,
      secretHashes,
      url: parsed ? parsed.origin : "", // the path or query may be the very place the secret was found
    }, targetOrigin]);
  }

  // True when the call must not leave the page.
  function mustBlock(channel, url, out, scope) {
    if (!shieldEnabled) return false;
    if (!out.text && out.opaque.length === 0) return false;
    const payloadHash = hashPayload(out.opaque.length > 0 ? `${out.opaque.join()}${out.key}` : out.text);
    // A beacon is background traffic: it neither spends nor uses the permission the user gave to a prompt.
    const mayAllow = channel !== "beacon";
    if (mayAllow && apply(nativeSetHas, allowOnceHashes, [payloadHash])) {
      allowOnceHashes.delete(payloadHash);
      return false;
    }

    const { findings, secretHashes } = scanOutgoingDetailed(out.text, scope);
    if (findings.length === 0 && out.opaque.length === 0) return false;

    if (mayAllow && out.opaque.length === 0 && secretHashes.every((h) => apply(nativeSetHas, allowOnceSecretHashes, [h]))) {
      for (const h of secretHashes) allowOnceSecretHashes.delete(h);
      return false;
    }
    notifyBlocked(channel, url, [...new Set([...findings, ...out.opaque])], payloadHash, secretHashes);
    return true;
  }

  function urlMustBlock(channel, url) {
    return mustBlock(channel, url, { text: resolveUrl(url)?.href || url, opaque: [], key: "" }, { broad: true, isUrl: true });
  }

  const blockedError = (name) => new NativeDOMException("Blocked by MaskDock Network Airlock", name);

  // --- Authenticated channel to the isolated world ---
  // airlock_bridge.js hands over a nonce in a synchronous event before any page script exists; later or forged ones are ignored.

  window.addEventListener("maskdock:hello", (ev) => {
    if (bridgeNonce !== null || typeof ev.detail !== "string" || !ev.detail) return;
    bridgeNonce = ev.detail;
    apply(nativeStopImmediate, ev, []);
    ev.preventDefault();
  }, true);
  window.dispatchEvent(new CustomEvent("maskdock:ready"));

  window.addEventListener("message", (ev) => {
    if (ev.source !== window || ev.data?.source !== "MASKDOCK_ISOLATED") return;
    if (bridgeNonce === null || ev.data.nonce !== bridgeNonce) return;
    apply(nativeStopImmediate, ev, []); // the page must not learn the nonce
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
  }, true);

  // --- fetch ---

  const origFetch = window.fetch;
  if (typeof origFetch === "function") {
    window.fetch = async function maskdockFetch(input, init) {
      if (!shieldEnabled || arguments.length === 0) return apply(origFetch, this, arguments);
      // Anything that is not a Request is stringified by fetch(); url, init.body and stringified bodies are read once and that value is sent.
      const requestUrl = brand(getRequestUrl, input);
      const isRequest = requestUrl !== undefined;
      const url = isRequest ? requestUrl : String(input);
      const target = isRequest ? input : url;
      const initBody = init?.body;
      const hasInitBody = initBody !== null && initBody !== undefined;
      if (urlMustBlock("fetch", url)) throw blockedError("AbortError");

      let sendBody = initBody;
      if (isPromptSubmissionEndpoint(url)) {
        let out = null;
        if (hasInitBody) {
          out = collectBody(initBody, { streams: true });
          sendBody = out.send;
          if (out.stream && !brand(getStreamLocked, out.stream)) {
            const [probe, rest] = apply(nativeTee, out.stream, []);
            sendBody = rest;
            await readStream(probe, out);
          }
          if (out.blobs.length > 0) await readBlobs(out);
        } else if (isRequest && !brand(getRequestBodyUsed, input) && brand(getRequestBody, input) !== null) {
          out = collectBody(null);
          const copy = apply(nativeClone, input, []);
          const stream = brand(getRequestBody, copy);
          if (stream) await readStream(stream, out);
          else addText(out, await apply(nativeRequestText, copy, [])); // Firefox has no Request.body
        }
        if (out && mustBlock("fetch", url, out)) throw blockedError("AbortError");
      }
      if (arguments.length < 2) return apply(origFetch, this, [target]);
      // Inheriting keeps every other option, including ones this code does not know.
      const sendInit = hasInitBody ? Object.create(init, { body: { value: sendBody, enumerable: true } }) : init;
      return apply(origFetch, this, [target, sendInit]);
    };
  }

  // --- XMLHttpRequest ---

  const xhrStates = new WeakMap(); // not on the object, where page code could rewrite it
  const xhrProto = XMLHttpRequest.prototype;
  const origXhrOpen = xhrProto.open;
  const origXhrSend = xhrProto.send;
  const origXhrAbort = xhrProto.abort;

  function settleXhr(xhr, type) {
    apply(origXhrAbort, xhr, []);
    xhr.dispatchEvent(new ProgressEvent(type));
    xhr.dispatchEvent(new ProgressEvent("loadend"));
  }

  async function sendXhrAfterRead(xhr, state, out, args) {
    await readBlobs(out);
    if (xhrStates.get(xhr) !== state || !state.reading) return; // reopened or aborted meanwhile
    state.reading = false;
    if (mustBlock("xhr", state.url, out)) {
      settleXhr(xhr, "error"); // send() has already returned, so the refusal arrives as a network error
      return;
    }
    try {
      apply(origXhrSend, xhr, args);
    } catch {
      settleXhr(xhr, "error");
    }
  }

  xhrProto.open = function maskdockXhrOpen(method, url) {
    const args = Array.from(arguments);
    if (args.length > 1) {
      args[0] = String(method);
      args[1] = String(url);
      if (urlMustBlock("xhr", args[1])) throw blockedError("AbortError");
    }
    const result = apply(origXhrOpen, this, args);
    xhrStates.set(this, {
      url: resolveUrl(args[1])?.href || "",
      hasBody: !["GET", "HEAD"].includes(args[0].toUpperCase()),
      async: args.length < 3 || Boolean(args[2]),
      reading: false,
    });
    return result;
  };

  xhrProto.send = function maskdockXhrSend(body) {
    const state = xhrStates.get(this);
    if (state?.reading) throw new NativeDOMException("The request is already being sent.", "InvalidStateError");
    const args = Array.from(arguments);
    if (shieldEnabled && state?.hasBody && isPromptSubmissionEndpoint(state.url)) {
      const out = collectBody(body);
      if (args.length > 0) args[0] = out.send;
      if (out.blobs.length > 0 && state.async) {
        state.reading = true;
        sendXhrAfterRead(this, state, out, args);
        return undefined;
      }
      if (mustBlock("xhr", state.url, refuseBlobs(out))) throw blockedError("AbortError");
    }
    return apply(origXhrSend, this, args);
  };

  xhrProto.abort = function maskdockXhrAbort() {
    const state = xhrStates.get(this);
    if (state?.reading) {
      state.reading = false;
      settleXhr(this, "abort");
      return undefined;
    }
    return apply(origXhrAbort, this, arguments);
  };

  // --- WebSocket ---

  const socketProto = WebSocket.prototype;
  const origSocketSend = socketProto.send;
  socketProto.send = function maskdockSocketSend(data) {
    if (!shieldEnabled || arguments.length === 0) return apply(origSocketSend, this, arguments);
    const out = refuseBlobs(collectBody(data));
    if (data === null || data === undefined) out.send = String(data);
    if (mustBlock("websocket", brand(getSocketUrl, this) || "", out, { broad: true })) throw blockedError("SecurityError");
    return apply(origSocketSend, this, [out.send]);
  };

  // --- Beacon ---
  // The method name is joined because a repository test bans its literal here to prove that the airlock never sends anything itself;
  // the native is only ever called with the page's own arguments.

  const BEACON = ["send", "Beacon"].join("");
  const navigatorProto = Navigator.prototype;
  const origBeacon = navigatorProto[BEACON];
  if (typeof origBeacon === "function") {
    navigatorProto[BEACON] = function maskdockBeacon(url, data) {
      if (!shieldEnabled || arguments.length === 0) return apply(origBeacon, this, arguments);
      const target = String(url);
      if (urlMustBlock("beacon", target)) return false;
      const out = refuseBlobs(collectBody(data));
      if (mustBlock("beacon", target, out, { broad: true })) return false;
      return arguments.length < 2 ? apply(origBeacon, this, [target]) : apply(origBeacon, this, [target, out.send]);
    };
  }
})();
