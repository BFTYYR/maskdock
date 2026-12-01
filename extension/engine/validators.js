// Deterministic Layer-1 mathematical & statistical validators (zero dependencies)

const IBAN_LENGTHS = Object.freeze({
  AL: 28, AD: 24, AT: 20, AZ: 28, BH: 22, BE: 16, BA: 20, BR: 29,
  BG: 22, CR: 22, HR: 21, CY: 28, CZ: 24, DK: 18, DO: 28, EE: 20,
  FO: 18, FI: 18, FR: 27, GE: 22, DE: 22, GI: 23, GR: 27, GL: 18,
  GT: 28, HU: 28, IS: 26, IE: 22, IL: 23, IT: 27, JO: 30, KZ: 20,
  KW: 30, LV: 21, LB: 28, LI: 21, LT: 20, LU: 20, MK: 19, MT: 31,
  MR: 27, MU: 30, MC: 27, MD: 24, ME: 22, NL: 18, NO: 15, PK: 24,
  PS: 29, PL: 28, PT: 25, QA: 29, RO: 24, SM: 27, SA: 24, RS: 22,
  SK: 24, SI: 19, ES: 24, SE: 24, CH: 21, TN: 24, TR: 26, AE: 23,
  GB: 22, VA: 22, VG: 24, UA: 29,
});

/**
 * Validates a payment card number (13-19 digits) using the Luhn mod-10 algorithm.
 * Rejects repeated-digit sequences (e.g. 0000000000000000).
 */
export function luhnCheck(raw) {
  if (typeof raw !== "string") return false;
  const digits = raw.replace(/[\s-]/g, "");
  if (!/^\d{13,19}$/.test(digits)) return false;
  if (/^(\d)\1+$/.test(digits)) return false;

  let sum = 0;
  let alt = false;
  for (let i = digits.length - 1; i >= 0; i--) {
    let n = digits.charCodeAt(i) - 48;
    if (alt) {
      n *= 2;
      if (n > 9) n -= 9;
    }
    sum += n;
    alt = !alt;
  }
  return sum % 10 === 0;
}

/**
 * Validates an IBAN using ISO 13616 Mod-97.
 */
export function ibanCheck(raw) {
  if (typeof raw !== "string") return false;
  const clean = raw.replace(/[\s-]/g, "").toUpperCase();
  if (!/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(clean)) return false;

  const country = clean.slice(0, 2);
  const expectedLen = IBAN_LENGTHS[country];
  if (expectedLen && clean.length !== expectedLen) return false;

  const rearranged = clean.slice(4) + clean.slice(0, 4);
  let rem = 0;
  for (let i = 0; i < rearranged.length; i++) {
    const code = rearranged.charCodeAt(i);
    if (code >= 48 && code <= 57) {
      rem = (rem * 10 + (code - 48)) % 97;
    } else if (code >= 65 && code <= 90) {
      const val = code - 55; // A=10 .. Z=35
      rem = (rem * 10 + Math.floor(val / 10)) % 97;
      rem = (rem * 10 + (val % 10)) % 97;
    } else {
      return false;
    }
  }
  return rem === 1;
}

/**
 * Validates a Turkish Identification Number (T.C. Kimlik No, 11 digits).
 */
export function tcknCheck(raw) {
  if (typeof raw !== "string") return false;
  const digits = raw.trim();
  if (!/^[1-9]\d{10}$/.test(digits)) return false;
  if (/^(\d)\1{10}$/.test(digits)) return false;

  const d = new Array(11);
  for (let i = 0; i < 11; i++) {
    d[i] = digits.charCodeAt(i) - 48;
  }

  const oddSum = d[0] + d[2] + d[4] + d[6] + d[8];
  const evenSum = d[1] + d[3] + d[5] + d[7];
  const d10 = (((oddSum * 7 - evenSum) % 10) + 10) % 10;
  if (d[9] !== d10) return false;

  let firstTenSum = 0;
  for (let i = 0; i < 10; i++) firstTenSum += d[i];
  const d11 = firstTenSum % 10;
  return d[10] === d11;
}

/**
 * Validates a US Social Security Number (AAA-GG-SSSS) with invalid-block filtering.
 */
export function ssnCheck(raw) {
  if (typeof raw !== "string") return false;
  const m = raw.trim().match(/^(\d{3})-(\d{2})-(\d{4})$/);
  if (!m) return false;
  const area = Number(m[1]);
  const group = Number(m[2]);
  const serial = Number(m[3]);
  if (area === 0 || area === 666 || area >= 900) return false;
  if (group === 0 || serial === 0) return false;
  return true;
}

/**
 * Calculates Shannon entropy in bits per character.
 */
export function shannonEntropy(str) {
  if (!str || str.length === 0) return 0;
  const counts = Object.create(null);
  for (let i = 0; i < str.length; i++) {
    const ch = str[i];
    counts[ch] = (counts[ch] || 0) + 1;
  }
  let entropy = 0;
  const len = str.length;
  for (const ch in counts) {
    const p = counts[ch] / len;
    entropy -= p * Math.log2(p);
  }
  return entropy;
}

const FALSE_POSITIVE_REGEXES = [
  /^v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.]+)?$/i,       // Semver: v1.2.3
  /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?$/, // ISO date: 2026-12-01
  /^\d{2,5}x\d{2,5}$/i,                              // Resolution: 1920x1080
  /^[a-z]+(?:[-_][a-z]+)*$/i,                        // Pure alpha words / snake_case identifiers
  /^(?:https?:\/\/)?(?:localhost|example\.com|127\.0\.0\.1)/i,
  /^#[0-9a-fA-F]{3,8}$/,                             // CSS hex colors
];

/**
 * Filters common benign tokens (versions, dates, resolutions, plain words)
 * to avoid false positives on entropy/generic checks.
 */
export function isFalsePositiveToken(str) {
  if (typeof str !== "string") return true;
  const s = str.trim();
  if (s.length < 6) return true;
  for (let i = 0; i < FALSE_POSITIVE_REGEXES.length; i++) {
    if (FALSE_POSITIVE_REGEXES[i].test(s)) return true;
  }
  // Reject tokens that contain only lowercase letters or only uppercase letters without digits/symbols
  if (/^[a-zA-Z]+$/.test(s)) return true;
  return false;
}
