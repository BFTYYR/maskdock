// Pure-JS PDF text stream extractor using Web Streams DecompressionStream('deflate') for /FlateDecode

import { redact } from "./redactor.js";

async function decompressDeflateBytes(compressedBytes) {
  for (const format of ["deflate", "deflate-raw"]) {
    try {
      const ds = new DecompressionStream(format);
      const writer = ds.writable.getWriter();
      writer.write(compressedBytes);
      writer.close();
      const buf = await new Response(ds.readable).arrayBuffer();
      return new Uint8Array(buf);
    } catch {
      // Try next format
    }
  }
  return null;
}

function unescapePdfLiteral(str) {
  return str
    .replace(/\\n/g, "\n")
    .replace(/\\r/g, "\r")
    .replace(/\\t/g, "\t")
    .replace(/\\b/g, "\b")
    .replace(/\\f/g, "\f")
    .replace(/\\\(/g, "(")
    .replace(/\\\)/g, ")")
    .replace(/\\\\/g, "\\");
}

function extractTextFromPdfContent(contentStr) {
  const parts = [];
  // Match BT ... ET blocks or standalone Tj/TJ operators
  const tjRe = /\(((?:\\.|[^\\()])*)\)\s*(?:Tj|')/g;
  let m;
  while ((m = tjRe.exec(contentStr)) !== null) {
    const decoded = unescapePdfLiteral(m[1]);
    if (decoded) parts.push(decoded);
  }

  // Match [...] TJ arrays
  const tjArrRe = /\[((?:[^\[\]]|\([^)]*\))*)\]\s*TJ/g;
  while ((m = tjArrRe.exec(contentStr)) !== null) {
    const inner = m[1];
    const litRe = /\(((?:\\.|[^\\()])*)\)/g;
    let lm;
    let joined = "";
    while ((lm = litRe.exec(inner)) !== null) {
      joined += unescapePdfLiteral(lm[1]);
    }
    if (joined) parts.push(joined);
  }

  return parts.join("\n");
}

/**
 * Inspects a PDF byte buffer:
 * - Decompresses /FlateDecode streams via DecompressionStream('deflate')
 * - Extracts BT...ET / Tj / TJ text
 * - Returns masked .txt summary + category report, or honest SCANNED_PDF_UNSAFE
 */
export async function inspectPdfNative(bytes, redactOptions = {}) {
  const decoder = new TextDecoder("latin1");
  const slice = bytes.length > 2 * 1024 * 1024 ? bytes.subarray(0, 2 * 1024 * 1024) : bytes;
  const raw = decoder.decode(slice);

  const extractedChunks = [];

  // 1. Extract from uncompressed PDF text operators
  const rawText = extractTextFromPdfContent(raw);
  if (rawText.trim()) {
    extractedChunks.push(rawText);
  }

  // 2. Find and decompress /FlateDecode streams
  const streamRe = /<<([^>]{0,2048}?\/FlateDecode[^>]*)>>\s*stream\r?\n/g;
  let sm;
  while ((sm = streamRe.exec(raw)) !== null) {
    const streamStart = sm.index + sm[0].length;
    const endIdx = raw.indexOf("endstream", streamStart);
    if (endIdx === -1) continue;

    let streamEnd = endIdx;
    if (raw[streamEnd - 1] === "\n") streamEnd--;
    if (raw[streamEnd - 1] === "\r") streamEnd--;
    if (streamEnd <= streamStart) continue;

    const compressed = slice.subarray(streamStart, streamEnd);
    const decompressed = await decompressDeflateBytes(compressed);
    if (decompressed && decompressed.byteLength > 0) {
      const decStr = decoder.decode(decompressed);
      const streamText = extractTextFromPdfContent(decStr);
      if (streamText.trim()) {
        extractedChunks.push(streamText);
      }
    }
  }

  const combinedText = extractedChunks.join("\n").trim();
  const hasFont = /\/Font\b/.test(raw);
  const hasTextOps = /\bBT\b[\s\S]{0,2048}?\b(?:Tj|TJ)\b/.test(raw);

  if (!combinedText && !hasFont && !hasTextOps) {
    return {
      status: "SCANNED_PDF_UNSAFE",
      safeToUpload: false,
      cleanBytes: null,
      summaryText: null,
      summaryBytes: null,
      categoryCounts: {},
      findings: [],
      vaultEntries: {},
      message: "SCANNED_PDF_UNSAFE: Taranmış veya yalnızca görsel içeren PDF saptandı; metin katmanı olmadığı için temizlenemedi.",
    };
  }

  const scanRes = combinedText
    ? redact(combinedText, { ...redactOptions, minConfidence: redactOptions.minConfidence || "medium" })
    : { maskedText: "", findings: [], vaultEntries: {} };

  const categoryCounts = {};
  for (const f of scanRes.findings) {
    const cat = f.category || f.tokenType || "other";
    categoryCounts[cat] = (categoryCounts[cat] || 0) + 1;
  }

  const summaryHeader = [
    "# MaskDock PDF Text Airlock — Masked Summary (.txt)",
    `# Findings: ${scanRes.findings.length} | Categories: ${JSON.stringify(categoryCounts)}`,
    "",
  ].join("\n");
  const summaryText = combinedText ? `${summaryHeader}${scanRes.maskedText}\n` : "";
  const summaryBytes = summaryText ? new TextEncoder().encode(summaryText) : null;

  return {
    status: "PDF_TEXT_WARNING",
    safeToUpload: false,
    cleanBytes: null,
    summaryText,
    summaryBytes,
    categoryCounts,
    findings: scanRes.findings,
    vaultEntries: scanRes.vaultEntries,
    message: scanRes.findings.length > 0
      ? `PDF metin akışında ${scanRes.findings.length} hassas öğe tespit edildi. Orijinal PDF yerine maskelenmiş .txt özeti indirilebilir.`
      : "PDF metin katmanı tarandı; çıkarılan metinde hassas öğe bulunamadı.",
  };
}
