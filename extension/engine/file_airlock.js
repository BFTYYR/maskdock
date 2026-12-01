// Native-ZIP File Airlock for plaintext, .docx, .xlsx, and honest .pdf inspection

import { redact, scanMatches } from "./redactor.js";
import { readZip, writeZip } from "./zip_native.js";
import { inspectPdfNative } from "./pdf_native.js";

export const MAX_FILE_BYTES = 5 * 1024 * 1024; // 5 MB

const PLAINTEXT_EXTS = new Set([
  "env", "json", "csv", "tsv", "yaml", "yml", "sql", "log", "txt", "md", "xml",
]);

function getExtension(fileName) {
  const base = (fileName || "").split(/[\\/]/).pop() || "";
  const lower = base.toLowerCase();
  if (lower === ".env" || lower.startsWith(".env.")) return "env";
  const dot = lower.lastIndexOf(".");
  if (dot <= 0) return "";
  return lower.slice(dot + 1);
}

function unescapeXml(str) {
  return str
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&amp;/g, "&");
}

function escapeXml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

/**
 * Redacts only XML text nodes (`>text<`) without altering XML tags or attributes.
 */
function redactXmlTextNodes(xmlString, redactOptions, findingsOut) {
  return xmlString.replace(/>([^<]+)</g, (full, rawText) => {
    if (!rawText || !rawText.trim()) return full;
    const decoded = unescapeXml(rawText);
    const res = redact(decoded, redactOptions);
    if (res.findings.length === 0) return full;
    findingsOut.push(...res.findings);
    return `>${escapeXml(res.maskedText)}<`;
  });
}

function formatTokenForState(tokenType, state, mode) {
  const nextCount = (state.counters[tokenType] || 0) + 1;
  state.counters[tokenType] = nextCount;
  const padded = String(nextCount).padStart(2, "0");
  const core = `MD_${tokenType}_${padded}`;
  return mode === "code" ? core : `[[${core}]]`;
}

/**
 * Redacts a single <w:p> paragraph across split <w:t> runs while preserving XML tags.
 */
function redactDocxParagraph(paraXml, redactOptions, findingsOut) {
  const wtRe = /(<w:t(?:\s[^>]*)?>)([^<]*)(<\/w:t>)/g;
  const segments = [];
  let m;
  let offset = 0;
  let fullText = "";

  while ((m = wtRe.exec(paraXml)) !== null) {
    const decoded = unescapeXml(m[2]);
    segments.push({
      matchStart: m.index,
      matchEnd: m.index + m[0].length,
      openTag: m[1],
      closeTag: m[3],
      text: decoded,
      charStart: offset,
      charEnd: offset + decoded.length,
    });
    fullText += decoded;
    offset += decoded.length;
  }

  if (segments.length === 0 || !fullText.trim()) return paraXml;

  const matches = scanMatches(fullText, redactOptions);
  if (matches.length === 0) return paraXml;

  const state = redactOptions.sessionState;
  const mode = redactOptions.mode === "code" ? "code" : "standard";

  // Apply matches from right to left on segment text arrays
  const segTexts = segments.map((s) => s.text);
  for (let i = matches.length - 1; i >= 0; i--) {
    const match = matches[i];
    let token = state.valueToToken[match.value];
    if (!token) {
      token = formatTokenForState(match.tokenType, state, mode);
      state.valueToToken[match.value] = token;
      state.tokenToValue[token] = match.value;
    }
    findingsOut.push({
      id: match.id,
      tokenType: match.tokenType,
      token,
      confidence: match.confidence,
      length: match.value.length,
    });

    let tokenInserted = false;
    for (let sIdx = 0; sIdx < segments.length; sIdx++) {
      const seg = segments[sIdx];
      if (match.end <= seg.charStart || match.start >= seg.charEnd) continue;

      const localStart = Math.max(0, match.start - seg.charStart);
      const localEnd = Math.min(seg.text.length, match.end - seg.charStart);
      const cur = segTexts[sIdx];

      if (!tokenInserted) {
        segTexts[sIdx] = cur.slice(0, localStart) + token + cur.slice(localEnd);
        tokenInserted = true;
      } else {
        segTexts[sIdx] = cur.slice(0, localStart) + cur.slice(localEnd);
      }
    }
  }

  // Reassemble paragraph XML
  let out = "";
  let cursor = 0;
  for (let sIdx = 0; sIdx < segments.length; sIdx++) {
    const seg = segments[sIdx];
    out += paraXml.slice(cursor, seg.matchStart);
    out += `${seg.openTag}${escapeXml(segTexts[sIdx])}${seg.closeTag}`;
    cursor = seg.matchEnd;
  }
  out += paraXml.slice(cursor);
  return out;
}

function redactDocxXml(xmlString, redactOptions, findingsOut) {
  return xmlString.replace(/<w:p\b[^>]*>[\s\S]*?<\/w:p>/g, (paraXml) =>
    redactDocxParagraph(paraXml, redactOptions, findingsOut)
  );
}

/**
 * Redacts <is><t> inline strings and numeric <v> cells (converting sensitive <v> to inlineStr).
 */
function redactXlsxSheetXml(xmlString, redactOptions, findingsOut) {
  // 1. Inspect each <c ...>...</c> cell individually (never crossing </c> boundaries)
  //    and convert sensitive <v> cells to t="inlineStr" <is><t>...</t></is>.
  const withCells = xmlString.replace(
    /<c\b([^>]*)>((?:(?!<\/c>)[\s\S])*?)<\/c>/g,
    (full, attrs, inner) => {
      // Skip shared string index cells (t="s")
      if (/\bt\s*=\s*["']s["']/i.test(attrs)) return full;
      const vMatch = /<v>([^<]+)<\/v>/.exec(inner);
      if (!vMatch) return full;

      const decoded = unescapeXml(vMatch[1]);
      const res = redact(decoded, redactOptions);
      if (res.findings.length === 0) return full;
      findingsOut.push(...res.findings);

      const cleanAttrs = /\bt\s*=\s*["'][^"']*["']/i.test(attrs)
        ? attrs.replace(/\bt\s*=\s*["'][^"']*["']/i, 't="inlineStr"')
        : `${attrs} t="inlineStr"`;

      const beforeV = inner.slice(0, vMatch.index);
      const afterV = inner.slice(vMatch.index + vMatch[0].length);
      const stripFormula = (s) => s
        .replace(/<f(?:\s[^>]*)?>[\s\S]*?<\/f>/gi, "")
        .replace(/<f\b[^>]*\/>/gi, "");

      return `<c${cleanAttrs}>${stripFormula(beforeV)}<is><t>${escapeXml(res.maskedText)}</t></is>${stripFormula(afterV)}</c>`;
    }
  );
  // 2. Redact any existing inline string <is><t>...</t></is> nodes
  return redactXmlTextNodes(withCells, redactOptions, findingsOut);
}

function inspectPdf(bytes) {
  const decoder = new TextDecoder("latin1");
  // Inspect up to 512 KB for PDF structure markers
  const slice = bytes.length > 512 * 1024 ? bytes.subarray(0, 512 * 1024) : bytes;
  const raw = decoder.decode(slice);

  const hasFont = /\/Font\b/.test(raw);
  const hasTextOps = /\bBT\b[\s\S]{0,2048}?\b(?:Tj|TJ)\b/.test(raw);

  if (!hasFont && !hasTextOps) {
    return {
      status: "SCANNED_PDF_UNSAFE",
      safeToUpload: false,
      cleanBytes: null,
      findings: [],
      vaultEntries: {},
      message: "SCANNED_PDF_UNSAFE: Taranmış veya yalnızca görsel içeren PDF saptandı; metin katmanı olmadığı için temizlenemedi.",
    };
  }

  // Extract simple literal strings inside (...) before Tj/TJ for honest warning
  const textSnippets = [];
  const litRe = /\(([^()\\]{4,200})\)\s*(?:Tj|')/g;
  let m;
  while ((m = litRe.exec(raw)) !== null) {
    textSnippets.push(m[1]);
    if (textSnippets.length >= 200) break;
  }
  const combined = textSnippets.join("\n");
  const scanRes = combined ? redact(combined, { minConfidence: "medium" }) : { findings: [], vaultEntries: {} };

  return {
    status: "PDF_TEXT_WARNING",
    safeToUpload: false,
    cleanBytes: null,
    findings: scanRes.findings,
    vaultEntries: scanRes.vaultEntries,
    message: scanRes.findings.length > 0
      ? `PDF metin katmanında ${scanRes.findings.length} olası hassas öğe tespit edildi. PDF doğrudan yeniden paketlenmez; lütfen metni kopyalayıp sohbet kutusunda maskeleyin.`
      : "PDF metin katmanı içeriyor ancak sıkıştırılmış akışlar tam doğrulanamadı; lütfen yüklemeden önce içeriği kontrol edin.",
  };
}

/**
 * Processes a file's raw bytes and returns a sanitized byte array (or honest PDF/size rejection).
 * @param {Uint8Array|ArrayBuffer} inputBytes
 * @param {string} fileName
 * @param {object} options
 */
export async function processFileBytes(inputBytes, fileName, options = {}) {
  const bytes = inputBytes instanceof Uint8Array ? inputBytes : new Uint8Array(inputBytes);

  if (bytes.byteLength > MAX_FILE_BYTES) {
    return {
      status: "TOO_LARGE",
      safeToUpload: false,
      cleanBytes: null,
      findings: [],
      vaultEntries: {},
      message: `Dosya boyutu 5 MB sınırını aşıyor (${(bytes.byteLength / (1024 * 1024)).toFixed(2)} MB).`,
    };
  }

  const ext = getExtension(fileName);
  const sessionState = options.sessionState || {
    valueToToken: Object.create(null),
    tokenToValue: Object.create(null),
    counters: Object.create(null),
  };
  const redactOptions = {
    mode: options.mode || "standard",
    customTerms: options.customTerms,
    minConfidence: options.minConfidence || "medium",
    sessionState,
  };

  if (PLAINTEXT_EXTS.has(ext)) {
    const text = new TextDecoder("utf-8").decode(bytes);
    const res = redact(text, redactOptions);
    const cleanBytes = new TextEncoder().encode(res.maskedText);
    return {
      status: res.findings.length > 0 ? "REDACTED" : "CLEAN",
      safeToUpload: true,
      cleanBytes,
      findings: res.findings,
      vaultEntries: res.vaultEntries,
      mimeType: "text/plain",
      message: res.findings.length > 0
        ? `${res.findings.length} hassas öğe maskelendi.`
        : "Hassas öğe bulunmadı.",
    };
  }

  if (ext === "docx" || ext === "xlsx") {
    const entries = await readZip(bytes);
    const decoder = new TextDecoder("utf-8");
    const encoder = new TextEncoder();
    const allFindings = [];

    const isTargetXml = (name) => {
      if (ext === "docx") {
        return name === "word/document.xml" ||
          /^word\/(?:header|footer)\d*\.xml$/.test(name) ||
          name === "word/footnotes.xml" ||
          name === "word/comments.xml";
      }
      return name === "xl/sharedStrings.xml" ||
        /^xl\/worksheets\/sheet\d+\.xml$/.test(name);
    };

    const updatedEntries = entries.map((entry) => {
      if (!isTargetXml(entry.name)) return entry;
      const xmlStr = decoder.decode(entry.data);
      let maskedXml;
      if (ext === "docx") {
        maskedXml = redactDocxXml(xmlStr, redactOptions, allFindings);
      } else if (/^xl\/worksheets\/sheet\d+\.xml$/.test(entry.name)) {
        maskedXml = redactXlsxSheetXml(xmlStr, redactOptions, allFindings);
      } else {
        maskedXml = redactXmlTextNodes(xmlStr, redactOptions, allFindings);
      }
      return {
        name: entry.name,
        data: encoder.encode(maskedXml),
      };
    });

    const cleanBytes = await writeZip(updatedEntries);
    return {
      status: allFindings.length > 0 ? "REDACTED" : "CLEAN",
      safeToUpload: true,
      cleanBytes,
      findings: allFindings,
      vaultEntries: { ...sessionState.tokenToValue },
      mimeType: ext === "docx"
        ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      message: allFindings.length > 0
        ? `${ext.toUpperCase()} içinde ${allFindings.length} hassas öğe maskelendi.`
        : `${ext.toUpperCase()} dosyası temiz.`,
    };
  }

  if (ext === "pdf") {
    return await inspectPdfNative(bytes, redactOptions);
  }

  return {
    status: "UNSUPPORTED_FORMAT",
    safeToUpload: false,
    cleanBytes: null,
    findings: [],
    vaultEntries: {},
    message: `Desteklenmeyen dosya türü (.${ext || "?"}).`,
  };
}

/**
 * Convenience wrapper for browser `File` objects.
 */
export async function processBrowserFile(file, options = {}) {
  const buf = await file.arrayBuffer();
  const result = await processFileBytes(new Uint8Array(buf), file.name, options);
  if (result.cleanBytes) {
    result.cleanFile = new File([result.cleanBytes], file.name, {
      type: file.type || result.mimeType || "application/octet-stream",
      lastModified: Date.now(),
    });
  }
  return result;
}
