// Offline ECDSA P-256 (SHA-256) license verifier using WebCrypto API.
// Contains ONLY public key material; never embeds any private key.

export const DEFAULT_PUBLIC_KEY_JWK = Object.freeze({
  kty: "EC",
  crv: "P-256",
  x: "f83OJ3D2xF1Bg8vub9tLe1gHMzV76e8Tus9uPHvRVEU",
  y: "x_FEzRu9m36HLN_tue659LNpXW6pCyStikYjKIWI5a0",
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

/**
 * Verifies an offline license token (`base64urlPayload.base64urlP1363Sig`).
 * @param {string} token
 * @param {object} [options] - Optional { publicKeyJwk, nowSeconds }
 */
export async function verifyLicenseToken(token, options = {}) {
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
