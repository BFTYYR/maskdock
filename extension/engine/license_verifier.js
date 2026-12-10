// Offline ECDSA P-256 (SHA-256) license verifier using WebCrypto API.
// Contains ONLY public key material; never embeds any private key.

export const DEFAULT_PUBLIC_KEY_JWK = Object.freeze({
  kty: "EC",
  crv: "P-256",
  x: "LNrz46PSpC7LQ9Xs4au57-tk_cHycudJr1IiK60JkNQ",
  y: "xmMFmukq59p3BxAzfj8X963T_Chdn6EXcMG0TLYCiC0",
  ext: true,
});

function base64UrlToBytes(b64u) {
  const padded = b64u.replace(/-/g, "+").replace(/_/g, "/") +
    "=".repeat((4 - (b64u.length % 4)) % 4);
  const bin = atob(padded);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    out[i] = bin.charCodeAt(i);
  }
  return out;
}

const MDK1_PREFIX = "MDK1.";
const MDK1_PLANS = Object.freeze(["pro", "team"]);
const BASE64URL = /^[A-Za-z0-9_-]+$/;

function mdk1Failure(code, reason) {
  return { valid: false, code, reason };
}

async function publicKeyId(jwk) {
  const raw = new Uint8Array([...base64UrlToBytes(jwk.x), ...base64UrlToBytes(jwk.y)]);
  const digest = await crypto.subtle.digest("SHA-256", raw);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("")
    .slice(0, 16);
}

/**
 * Verifies `MDK1.<base64url(canonical json payload)>.<base64url(P-256 r||s signature)>` completely offline.
 * The signature covers the ASCII bytes of `MDK1.<payload>`. Failures carry a stable `code`:
 * MALFORMED, BAD_BASE64, BAD_SIGNATURE_LENGTH, KEY_IMPORT_FAILED, BAD_SIGNATURE, BAD_PAYLOAD, KID_MISMATCH, EXPIRED.
 * @param {string} token
 * @param {object} [options] - Optional { publicKeyJwk, nowSeconds }
 */
export async function verifyMdk1Token(token, options = {}) {
  const parts = typeof token === "string" ? token.trim().split(".") : [];
  if (parts.length !== 3 || parts[0] !== "MDK1" || !parts[1] || !parts[2]) {
    return mdk1Failure("MALFORMED", "Anahtar MDK1.<yük>.<imza> biçiminde olmalıdır.");
  }
  const [, payloadB64, sigB64] = parts;
  if (!BASE64URL.test(payloadB64) || !BASE64URL.test(sigB64)) {
    return mdk1Failure("BAD_BASE64", "Anahtar base64url değil.");
  }
  const sigBytes = base64UrlToBytes(sigB64);
  if (sigBytes.length !== 64) {
    return mdk1Failure("BAD_SIGNATURE_LENGTH", "ECDSA P-256 imza uzunluğu geçersiz.");
  }
  const jwk = options.publicKeyJwk || DEFAULT_PUBLIC_KEY_JWK;
  let cryptoKey;
  try {
    cryptoKey = await crypto.subtle.importKey("jwk", jwk, { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
  } catch {
    return mdk1Failure("KEY_IMPORT_FAILED", "Genel anahtar içe aktarılamadı.");
  }
  const signed = new TextEncoder().encode(`MDK1.${payloadB64}`);
  if (!(await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, cryptoKey, sigBytes, signed))) {
    return mdk1Failure("BAD_SIGNATURE", "İmza doğrulanamadı.");
  }
  let payload;
  try {
    payload = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(base64UrlToBytes(payloadB64)));
  } catch {
    return mdk1Failure("BAD_PAYLOAD", "Lisans yükü ayrıştırılamadı.");
  }
  const isInt = (value) => Number.isInteger(value) && value >= 0;
  if (!payload || payload.v !== 1 || !MDK1_PLANS.includes(payload.plan) || typeof payload.sub !== "string" ||
      !Number.isInteger(payload.seats) || payload.seats < 1 || !isInt(payload.iat) ||
      !(payload.exp === null || isInt(payload.exp)) || typeof payload.kid !== "string") {
    return mdk1Failure("BAD_PAYLOAD", "Lisans yükü alanları geçersiz.");
  }
  if (payload.kid !== (await publicKeyId(jwk))) {
    return mdk1Failure("KID_MISMATCH", "Lisans başka bir anahtar için üretilmiş.");
  }
  const nowSec = typeof options.nowSeconds === "number" ? options.nowSeconds : Math.floor(Date.now() / 1000);
  if (payload.exp !== null && payload.exp < nowSec) {
    return mdk1Failure("EXPIRED", "Lisans süresi dolmuş.");
  }
  return {
    valid: true,
    code: "VALID",
    payload: { tier: payload.plan, plan: payload.plan, exp: payload.exp, seats: payload.seats, sub: payload.sub, kid: payload.kid },
  };
}

/**
 * Verifies an offline license token (`base64urlPayload.base64urlP1363Sig`; `MDK1.` tokens go to verifyMdk1Token).
 * @param {string} token
 * @param {object} [options] - Optional { publicKeyJwk, nowSeconds }
 */
export async function verifyLicenseToken(token, options = {}) {
  if (typeof token === "string" && token.trim().startsWith(MDK1_PREFIX)) {
    return verifyMdk1Token(token, options);
  }
  if (typeof token !== "string" || !token.includes(".")) {
    return { valid: false, reason: "Token biçimi geçersiz." };
  }

  const parts = token.trim().split(".");
  if (parts.length !== 2 || !parts[0] || !parts[1]) {
    return { valid: false, reason: "Token payload.signature formatında olmalıdır." };
  }

  const [payloadB64, sigB64] = parts;
  let sigBytes;
  let payloadObj;

  try {
    sigBytes = base64UrlToBytes(sigB64);
    const payloadBytes = base64UrlToBytes(payloadB64);
    payloadObj = JSON.parse(new TextDecoder("utf-8").decode(payloadBytes));
  } catch {
    return { valid: false, reason: "Token base64url veya JSON ayrıştırılamadı." };
  }

  if (sigBytes.length !== 64) {
    return { valid: false, reason: "ECDSA P-256 imza uzunluğu geçersiz." };
  }

  const jwk = options.publicKeyJwk || DEFAULT_PUBLIC_KEY_JWK;
  let cryptoKey;
  try {
    cryptoKey = await crypto.subtle.importKey(
      "jwk",
      jwk,
      { name: "ECDSA", namedCurve: "P-256" },
      false,
      ["verify"]
    );
  } catch {
    return { valid: false, reason: "Genel anahtar içe aktarılamadı." };
  }

  const signedData = new TextEncoder().encode(payloadB64);
  const sigValid = await crypto.subtle.verify(
    { name: "ECDSA", hash: "SHA-256" },
    cryptoKey,
    sigBytes,
    signedData
  );

  if (!sigValid) {
    return { valid: false, reason: "İmza doğrulanamadı." };
  }

  const nowSec = typeof options.nowSeconds === "number"
    ? options.nowSeconds
    : Math.floor(Date.now() / 1000);

  if (typeof payloadObj.tier !== "string" || !payloadObj.tier) {
    return { valid: false, reason: "Lisans katmanı (tier) eksik." };
  }
  if (typeof payloadObj.exp !== "number" || payloadObj.exp <= nowSec) {
    return { valid: false, reason: "Lisans süresi dolmuş." };
  }
  if (typeof payloadObj.seats !== "number" || payloadObj.seats < 1) {
    return { valid: false, reason: "Geçersiz koltuk (seats) sayısı." };
  }

  return {
    valid: true,
    payload: {
      tier: payloadObj.tier,
      exp: payloadObj.exp,
      seats: payloadObj.seats,
      sub: payloadObj.sub || "",
    },
  };
}
