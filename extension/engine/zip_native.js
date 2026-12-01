// Pure Vanilla JS ZIP reader/writer using Web Streams CompressionStream/DecompressionStream ('deflate-raw')

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) {
      c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    }
    table[i] = c >>> 0;
  }
  return table;
})();

export function crc32(bytes) {
  let crc = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) {
    crc = CRC_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

async function streamTransform(bytes, transformStream) {
  const ds = new Response(bytes).body.pipeThrough(transformStream);
  const buf = await new Response(ds).arrayBuffer();
  return new Uint8Array(buf);
}

async function inflateRaw(bytes) {
  if (bytes.length === 0) return new Uint8Array(0);
  return streamTransform(bytes, new DecompressionStream("deflate-raw"));
}

async function deflateRaw(bytes) {
  if (bytes.length === 0) return new Uint8Array(0);
  return streamTransform(bytes, new CompressionStream("deflate-raw"));
}

/**
 * Parses a ZIP archive (Uint8Array) into an array of { name, data: Uint8Array }.
 */
export async function readZip(zipBytes) {
  const bytes = zipBytes instanceof Uint8Array ? zipBytes : new Uint8Array(zipBytes);
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const decoder = new TextDecoder("utf-8");

  // Locate EOCD (0x06054b50)
  let eocdOffset = -1;
  const minOffset = Math.max(0, bytes.length - 65557);
  for (let i = bytes.length - 22; i >= minOffset; i--) {
    if (view.getUint32(i, true) === 0x06054b50) {
      eocdOffset = i;
      break;
    }
  }
  if (eocdOffset === -1) {
    throw new Error("Invalid ZIP archive: EOCD not found");
  }

  const totalEntries = view.getUint16(eocdOffset + 10, true);
  const cdOffset = view.getUint32(eocdOffset + 16, true);

  const entries = [];
  let pos = cdOffset;

  for (let idx = 0; idx < totalEntries; idx++) {
    if (view.getUint32(pos, true) !== 0x02014b50) {
      throw new Error("Invalid ZIP archive: bad Central Directory signature");
    }

    const method = view.getUint16(pos + 10, true);
    const compSize = view.getUint32(pos + 20, true);
    const nameLen = view.getUint16(pos + 28, true);
    const extraLen = view.getUint16(pos + 30, true);
    const commentLen = view.getUint16(pos + 32, true);
    const localHeaderOffset = view.getUint32(pos + 42, true);

    const nameBytes = bytes.subarray(pos + 46, pos + 46 + nameLen);
    const name = decoder.decode(nameBytes);

    if (view.getUint32(localHeaderOffset, true) !== 0x04034b50) {
      throw new Error(`Invalid ZIP archive: bad Local File Header for ${name}`);
    }
    const lNameLen = view.getUint16(localHeaderOffset + 26, true);
    const lExtraLen = view.getUint16(localHeaderOffset + 28, true);
    const dataStart = localHeaderOffset + 30 + lNameLen + lExtraLen;
    const compData = bytes.subarray(dataStart, dataStart + compSize);

    let data;
    if (method === 0) {
      data = new Uint8Array(compData);
    } else if (method === 8) {
      data = await inflateRaw(compData);
    } else {
      throw new Error(`Unsupported ZIP compression method ${method} for ${name}`);
    }

    entries.push({ name, data });
    pos += 46 + nameLen + extraLen + commentLen;
  }

  return entries;
}

/**
 * Builds a valid ZIP archive (Uint8Array) from [{ name, data: Uint8Array }].
 */
export async function writeZip(entries) {
  const encoder = new TextEncoder();
  const localParts = [];
  const cdParts = [];
  let offset = 0;

  for (let i = 0; i < entries.length; i++) {
    const entry = entries[i];
    const nameBytes = encoder.encode(entry.name);
    const rawData = entry.data instanceof Uint8Array ? entry.data : new Uint8Array(entry.data);
    const crc = crc32(rawData);

    const useDeflate = rawData.length > 0;
    const compData = useDeflate ? await deflateRaw(rawData) : rawData;
    const method = useDeflate ? 8 : 0;

    // Local File Header (30 bytes + name)
    const lfh = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(lfh.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true); // version needed: 2.0
    lv.setUint16(6, 0x0800, true); // UTF-8 filename flag
    lv.setUint16(8, method, true);
    lv.setUint16(10, 0, true); // mod time
    lv.setUint16(12, 0x5421, true); // mod date
    lv.setUint32(14, crc, true);
    lv.setUint32(18, compData.length, true);
    lv.setUint32(22, rawData.length, true);
    lv.setUint16(26, nameBytes.length, true);
    lv.setUint16(28, 0, true); // extra len
    lfh.set(nameBytes, 30);

    localParts.push(lfh, compData);

    // Central Directory Header (46 bytes + name)
    const cdh = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(cdh.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true); // version made by
    cv.setUint16(6, 20, true); // version needed
    cv.setUint16(8, 0x0800, true); // UTF-8 flag
    cv.setUint16(10, method, true);
    cv.setUint16(12, 0, true);
    cv.setUint16(14, 0x5421, true);
    cv.setUint32(16, crc, true);
    cv.setUint32(20, compData.length, true);
    cv.setUint32(24, rawData.length, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint16(30, 0, true);
    cv.setUint16(32, 0, true);
    cv.setUint16(34, 0, true);
    cv.setUint16(36, 0, true);
    cv.setUint32(38, 0, true);
    cv.setUint32(42, offset, true);
    cdh.set(nameBytes, 46);

    cdParts.push(cdh);
    offset += lfh.length + compData.length;
  }

  const cdOffset = offset;
  let cdSize = 0;
  for (let i = 0; i < cdParts.length; i++) cdSize += cdParts[i].length;

  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(4, 0, true);
  ev.setUint16(6, 0, true);
  ev.setUint16(8, entries.length, true);
  ev.setUint16(10, entries.length, true);
  ev.setUint32(12, cdSize, true);
  ev.setUint32(16, cdOffset, true);
  ev.setUint16(20, 0, true);

  const totalSize = cdOffset + cdSize + 22;
  const out = new Uint8Array(totalSize);
  let cursor = 0;
  for (let i = 0; i < localParts.length; i++) {
    out.set(localParts[i], cursor);
    cursor += localParts[i].length;
  }
  for (let i = 0; i < cdParts.length; i++) {
    out.set(cdParts[i], cursor);
    cursor += cdParts[i].length;
  }
  out.set(eocd, cursor);
  return out;
}
