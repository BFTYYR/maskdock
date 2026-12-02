// Overlap-free, format-preserving redactor (bracket, code, synthetic) and bidirectional rehydrator

import { SECRET_PATTERNS, buildCustomTermPatterns } from "./patterns.js";

export const MAX_CHUNK_CHARS = 250 * 1024; // 250 KB per chunk cap

/**
 * Deterministic classifier for smart `auto` token mode:
 * returns "structured" for JSON/YAML/TOML/.env/SQL/code, else "prose".
 */
export function detectContentKind(text) {
  if (typeof text !== "string" || !text.trim()) return "prose";
  const trimmed = text.trim();
  // JSON object/array with key-value
  if (/^[\[{]/.test(trimmed) && /"[^"\r\n]{1,64}"\s*:/.test(trimmed)) return "structured";
  // SQL statements
  if (/\b(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER)\b[\s\S]{1,200}\b(?:FROM|INTO|TABLE|WHERE|SET)\b/i.test(trimmed)) {
    return "structured";
  }
  // Code keywords / arrow / semicolons
  if (/\b(?:const|let|var|function|def|import|export|class|return)\b/.test(trimmed) || /=>/.test(trimmed)) {
    return "structured";
  }
  // .env / YAML / TOML key=value or key: value lines
  const kvLines = trimmed.split(/\r?\n/).filter((l) => /^\s*[A-Za-z0-9_.-]{2,48}\s*[:=]\s*\S+/.test(l));
  if (kvLines.length >= 1 && (trimmed.includes("=") || kvLines.length >= 2)) {
    return "structured";
  }
  return "prose";
}

export function hashValueSync(str) {
  let h1 = 2166136261;
  let h2 = 0x9e3779b9;
  for (let i = 0; i < str.length; i++) {
    const c = str.charCodeAt(i);
    h1 ^= c;
    h1 = Math.imul(h1, 16777619);
    h2 ^= c + i;
    h2 = Math.imul(h2, 2246822507);
  }
  return (h1 >>> 0).toString(16).padStart(8, "0") + (h2 >>> 0).toString(16).padStart(8, "0");
}

function buildSyntheticIban(indexNum) {
  const bban = "0006100519786457" + String(indexNum).padStart(6, "0"); // 22 digits
  const rearranged = bban + "TR00";
  let rem = 0;
  for (let i = 0; i < rearranged.length; i++) {
    const code = rearranged.charCodeAt(i);
    if (code >= 48 && code <= 57) {
      rem = (rem * 10 + (code - 48)) % 97;
    } else {
      const val = code - 55;
      rem = (rem * 10 + Math.floor(val / 10)) % 97;
      rem = (rem * 10 + (val % 10)) % 97;
    }
  }
  const checkDigits = String(98 - rem).padStart(2, "0");
  return `TR${checkDigits}${bban}`;
}

function buildSyntheticCard(indexNum) {
  const prefix = "411111" + String(indexNum).padStart(9, "0"); // 15 digits
  let sum = 0;
  let alt = true; // rightmost digit of 15-digit prefix is doubled for 16-digit Luhn
  for (let i = prefix.length - 1; i >= 0; i--) {
    let n = prefix.charCodeAt(i) - 48;
    if (alt) {
      n *= 2;
      if (n > 9) n -= 9;
    }
    sum += n;
    alt = !alt;
  }
  const checkDigit = (10 - (sum % 10)) % 10;
  return `${prefix}${checkDigit}`;
}

function buildSyntheticTckn(indexNum) {
  const base = String(100000000 + indexNum); // 9 digits
  const d = base.split("").map((c) => c.charCodeAt(0) - 48);
  const oddSum = d[0] + d[2] + d[4] + d[6] + d[8];
  const evenSum = d[1] + d[3] + d[5] + d[7];
  const d10 = (((oddSum * 7 - evenSum) % 10) + 10) % 10;
  d.push(d10);
  const d11 = d.reduce((a, b) => a + b, 0) % 10;
  return `${base}${d10}${d11}`;
}

function buildSyntheticAba(indexNum) {
  const base8 = "011000" + String(indexNum % 100).padStart(2, "0");
  const d = base8.split("").map((c) => c.charCodeAt(0) - 48);
  const partial = 3 * (d[0] + d[3] + d[6]) + 7 * (d[1] + d[4] + d[7]) + d[2] + d[5];
  const d8 = (10 - (partial % 10)) % 10;
  return `${base8}${d8}`;
}

function formatToken(tokenType, indexNum, mode) {
  const padded = String(indexNum).padStart(2, "0");
  if (mode === "synthetic") {
    switch (tokenType) {
      case "IBAN":
        return buildSyntheticIban(indexNum);
      case "CARD":
        return buildSyntheticCard(indexNum);
      case "EMAIL":
        return `redacted.${padded}@maskdock.invalid`;
      case "PRIVATE_IP":
        return `10.255.${Math.floor(indexNum / 254)}.${(indexNum % 254) + 1}`;
      case "PHONE":
        return `+1555010${String(indexNum).padStart(4, "0")}`;
      case "TCKN":
        return buildSyntheticTckn(indexNum);
      case "SSN":
        return `078-05-${String(1000 + (indexNum % 8999)).padStart(4, "0")}`;
      case "ABA_ROUTING":
        return buildSyntheticAba(indexNum);
      default:
        return `sk_test_maskdock_${String(indexNum).padStart(6, "0")}`;
    }
  }
  const core = `MD_${tokenType}_${padded}`;
  return mode === "code" ? core : `[[${core}]]`;
}

export function scanMatches(text, options = {}) {
  if (typeof text !== "string" || text.length === 0) return [];

  const ignoredSet = options.ignoredHashes instanceof Set
    ? options.ignoredHashes
    : new Set(Array.isArray(options.ignoredHashes) ? options.ignoredHashes : []);

  const customPatterns = buildCustomTermPatterns(options.customTerms);
  const allPatterns = customPatterns.length > 0
    ? SECRET_PATTERNS.concat(customPatterns)
    : SECRET_PATTERNS;

  const minConfidence = options.minConfidence || "medium";
  const candidates = [];

  for (let pIdx = 0; pIdx < allPatterns.length; pIdx++) {
    const pat = allPatterns[pIdx];
    if (minConfidence === "high" && pat.confidence !== "high") continue;

    const re = new RegExp(pat.regex.source, pat.regex.flags);
    let m;
    while ((m = re.exec(text)) !== null) {
      if (m[0].length === 0) {
        re.lastIndex++;
        continue;
      }

      let matchText = m[0];
      let start = m.index;
      if (pat.captureGroup && m[pat.captureGroup] !== undefined) {
        const groupVal = m[pat.captureGroup];
        const relIdx = m[0].indexOf(groupVal);
        if (relIdx === -1) continue;
        matchText = groupVal;
        start = m.index + relIdx;
      }

      if (ignoredSet.size > 0 && ignoredSet.has(hashValueSync(matchText))) {
        continue;
      }

      const end = start + matchText.length;
      if (pat.validate && !pat.validate(matchText, text)) {
        continue;
      }

      candidates.push({
        id: pat.id,
        category: pat.category || "api",
        tokenType: pat.tokenType,
        priority: pat.priority,
        confidence: pat.confidence,
        start,
        end,
        value: matchText,
      });
    }
  }

  candidates.sort((a, b) => {
    if (b.priority !== a.priority) return b.priority - a.priority;
    const lenDiff = (b.end - b.start) - (a.end - a.start);
    if (lenDiff !== 0) return lenDiff;
    return a.start - b.start;
  });

  const accepted = [];
  for (let i = 0; i < candidates.length; i++) {
    const c = candidates[i];
    let overlaps = false;
    for (let j = 0; j < accepted.length; j++) {
      const a = accepted[j];
      if (c.start < a.end && c.end > a.start) {
        overlaps = true;
        break;
      }
    }
    if (!overlaps) {
      accepted.push(c);
    }
  }

  accepted.sort((a, b) => a.start - b.start);
  return accepted;
}

function resolveEffectiveMode(text, options) {
  const req = options?.mode || "standard";
  if (req === "auto") {
    const kind = detectContentKind(text);
    if (kind === "structured") {
      return options?.allowSynthetic ? "synthetic" : "code";
    }
    return "standard";
  }
  if (req === "code" || req === "synthetic") return req;
  return "standard";
}

function redactSingleChunk(text, options, state, baseOffset = 0) {
  const matches = scanMatches(text, options);
  if (matches.length === 0) {
    return { maskedText: text, findings: [] };
  }

  const mode = resolveEffectiveMode(text, options);

  let out = "";
  let cursor = 0;
  const findings = [];

  for (let i = 0; i < matches.length; i++) {
    const m = matches[i];
    out += text.slice(cursor, m.start);

    let token = state.valueToToken[m.value];
    if (!token) {
      const synShared = new Set(["IBAN", "CARD", "EMAIL", "PRIVATE_IP", "PHONE", "TCKN", "SSN", "ABA_ROUTING"]);
      const counterKey = mode === "synthetic"
        ? (synShared.has(m.tokenType) ? `SYN_${m.tokenType}` : "SYN_SECRET")
        : m.tokenType;
      const nextCount = (state.counters[counterKey] || 0) + 1;
      state.counters[counterKey] = nextCount;
      token = formatToken(m.tokenType, nextCount, mode);
      state.valueToToken[m.value] = token;
      state.tokenToValue[token] = m.value;
    }

    out += token;
    cursor = m.end;
    findings.push({
      id: m.id,
      ruleId: m.id,
      category: m.category || "api",
      tokenType: m.tokenType,
      token,
      confidence: m.confidence,
      start: baseOffset + m.start,
      end: baseOffset + m.end,
      length: m.value.length,
    });
  }

  out += text.slice(cursor);
  return { maskedText: out, findings };
}

export function redact(text, options = {}) {
  const t0 = performance.now();
  if (typeof text !== "string" || text.length === 0) {
    return {
      maskedText: text || "",
      findings: [],
      vaultEntries: {},
      stats: { durationMs: 0, chunked: false, totalFindings: 0 },
    };
  }

  const state = options.sessionState || {
    valueToToken: Object.create(null),
    tokenToValue: Object.create(null),
    counters: Object.create(null),
  };

  let chunked = false;
  let maskedText = "";
  const allFindings = [];

  if (text.length <= MAX_CHUNK_CHARS) {
    const res = redactSingleChunk(text, options, state, 0);
    maskedText = res.maskedText;
    allFindings.push(...res.findings);
  } else {
    chunked = true;
    let offset = 0;
    while (offset < text.length) {
      let end = Math.min(offset + MAX_CHUNK_CHARS, text.length);
      if (end < text.length) {
        const nl = text.lastIndexOf("\n", end);
        if (nl > offset + Math.floor(MAX_CHUNK_CHARS * 0.5)) {
          end = nl + 1;
        }
      }
      const chunk = text.slice(offset, end);
      const res = redactSingleChunk(chunk, options, state, offset);
      maskedText += res.maskedText;
      allFindings.push(...res.findings);
      offset = end;
    }
  }

  const durationMs = Math.round((performance.now() - t0) * 100) / 100;
  return {
    maskedText,
    findings: allFindings,
    vaultEntries: { ...state.tokenToValue },
    stats: {
      durationMs,
      chunked,
      totalFindings: allFindings.length,
    },
  };
}

export function rehydrate(text, vaultMap) {
  if (typeof text !== "string" || !vaultMap || typeof vaultMap !== "object") {
    return text;
  }
  const tokens = Object.keys(vaultMap);
  if (tokens.length === 0) return text;

  tokens.sort((a, b) => b.length - a.length);
  const escaped = tokens.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(escaped.join("|"), "g");
  return text.replace(re, (match) => (
    Object.prototype.hasOwnProperty.call(vaultMap, match) ? vaultMap[match] : match
  ));
}
