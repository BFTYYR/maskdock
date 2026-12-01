// Overlap-free, format-preserving redactor and bidirectional rehydrator

import { SECRET_PATTERNS, buildCustomTermPatterns } from "./patterns.js";

export const MAX_CHUNK_CHARS = 250 * 1024; // 250 KB per chunk cap

/**
 * Finds all non-overlapping matches in `text`.
 */
export function scanMatches(text, options = {}) {
  if (typeof text !== "string" || text.length === 0) return [];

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

      const end = start + matchText.length;
      if (pat.validate && !pat.validate(matchText, text)) {
        continue;
      }

      candidates.push({
        id: pat.id,
        tokenType: pat.tokenType,
        priority: pat.priority,
        confidence: pat.confidence,
        start,
        end,
        value: matchText,
      });
    }
  }

  // Sort: highest priority first, then longest match, then earliest start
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

function formatToken(tokenType, indexNum, mode) {
  const padded = String(indexNum).padStart(2, "0");
  const core = `MD_${tokenType}_${padded}`;
  return mode === "code" ? core : `[[${core}]]`;
}

function redactSingleChunk(text, options, state) {
  const matches = scanMatches(text, options);
  if (matches.length === 0) {
    return { maskedText: text, findings: [] };
  }

  const mode = options.mode === "code" ? "code" : "standard";
  let out = "";
  let cursor = 0;
  const findings = [];

  for (let i = 0; i < matches.length; i++) {
    const m = matches[i];
    out += text.slice(cursor, m.start);

    let token = state.valueToToken[m.value];
    if (!token) {
      const nextCount = (state.counters[m.tokenType] || 0) + 1;
      state.counters[m.tokenType] = nextCount;
      token = formatToken(m.tokenType, nextCount, mode);
      state.valueToToken[m.value] = token;
      state.tokenToValue[token] = m.value;
    }

    out += token;
    cursor = m.end;
    findings.push({
      id: m.id,
      tokenType: m.tokenType,
      token,
      confidence: m.confidence,
      length: m.value.length,
    });
  }

  out += text.slice(cursor);
  return { maskedText: out, findings };
}

/**
 * Redacts sensitive data in `text`, splitting safely if > 250 KB.
 * Returns { maskedText, findings, vaultEntries, stats }.
 */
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
    const res = redactSingleChunk(text, options, state);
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
      const res = redactSingleChunk(chunk, options, state);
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

/**
 * Single-pass bidirectional rehydration: restores tokens in `text` back to original values.
 */
export function rehydrate(text, vaultMap) {
  if (typeof text !== "string" || !vaultMap || typeof vaultMap !== "object") {
    return text;
  }
  const tokens = Object.keys(vaultMap);
  if (tokens.length === 0) return text;

  // Sort longest first to avoid prefix collisions in code mode (e.g. MD_KEY_1 vs MD_KEY_10)
  tokens.sort((a, b) => b.length - a.length);
  const escaped = tokens.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(escaped.join("|"), "g");
  return text.replace(re, (match) => (
    Object.prototype.hasOwnProperty.call(vaultMap, match) ? vaultMap[match] : match
  ));
}
