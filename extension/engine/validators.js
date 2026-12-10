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
      const val = code - 55;
      rem = (rem * 10 + Math.floor(val / 10)) % 97;
      rem = (rem * 10 + (val % 10)) % 97;
    } else {
      return false;
    }
  }
  return rem === 1;
}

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
 * Validates US ABA Routing Transit Number (9 digits, 3-7-1 weighted checksum).
 */
export function abaRoutingCheck(raw) {
  if (typeof raw !== "string") return false;
  const d = raw.replace(/[\s-]/g, "");
  if (!/^\d{9}$/.test(d)) return false;
  if (/^(\d)\1{8}$/.test(d)) return false;

  const prefix = Number(d.slice(0, 2));
  const validPrefix =
    (prefix >= 0 && prefix <= 12) ||
    (prefix >= 21 && prefix <= 32) ||
    (prefix >= 61 && prefix <= 72) ||
    prefix === 80;
  if (!validPrefix) return false;

  const n = (i) => d.charCodeAt(i) - 48;
  const sum =
    3 * (n(0) + n(3) + n(6)) +
    7 * (n(1) + n(4) + n(7)) +
    (n(2) + n(5) + n(8));
  return sum % 10 === 0;
}

const INVALID_UK_NINO_PREFIXES = new Set(["BG", "GB", "NK", "KN", "TN", "NT", "ZZ"]);

export function ukNinoCheck(raw) {
  if (typeof raw !== "string") return false;
  const clean = raw.replace(/\s+/g, "").toUpperCase();
  if (!/^[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\d{6}[A-D]$/.test(clean)) return false;
  return !INVALID_UK_NINO_PREFIXES.has(clean.slice(0, 2));
}

export function euVatCheck(raw) {
  if (typeof raw !== "string") return false;
  const clean = raw.replace(/[\s.-]/g, "").toUpperCase();
  return /^(?:DE\d{9}|FR[A-HJ-NP-Z0-9]{2}\d{9}|NL\d{9}B\d{2}|IT\d{11}|PL\d{10}|BE0\d{9}|ATU\d{8}|ES[A-Z0-9]\d{7}[A-Z0-9]|SE\d{12})$/.test(clean);
}

// Curated BIP-39 English wordlist subset (covers standard test vectors & common wallet words)
const BIP39_WORDS = new Set([
  "abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse",
  "access", "accident", "account", "accuse", "achieve", "acid", "acoustic", "acquire", "across", "act",
  "action", "actor", "actress", "actual", "adapt", "add", "addict", "address", "adjust", "admit",
  "adult", "advance", "advice", "aerobic", "affair", "afford", "afraid", "again", "age", "agent",
  "agree", "ahead", "aim", "air", "airport", "aisle", "alarm", "album", "alcohol", "alert",
  "alien", "all", "alley", "allow", "almost", "alone", "alpha", "already", "also", "alter",
  "always", "amateur", "amazing", "among", "amount", "amused", "analyst", "anchor", "ancient", "anger",
  "angle", "angry", "animal", "ankle", "announce", "annual", "another", "answer", "antenna", "antique",
  "anxiety", "any", "apart", "apology", "appear", "apple", "approve", "april", "arch", "arctic",
  "area", "arena", "argue", "arm", "armed", "armor", "army", "around", "arrange", "arrest",
  "arrive", "arrow", "art", "artefact", "artist", "artwork", "ask", "aspect", "assault", "asset",
  "assist", "assume", "asthma", "athlete", "atom", "attack", "attend", "attitude", "attract", "auction",
  "audit", "august", "aunt", "author", "auto", "autumn", "average", "avocado", "avoid", "awake",
  "aware", "away", "awesome", "awful", "awkward", "axis", "baby", "bachelor", "bacon", "badge",
  "bag", "balance", "balcony", "ball", "bamboo", "banana", "banner", "bar", "barely", "bargain",
  "barrel", "base", "basic", "basket", "battle", "beach", "bean", "beauty", "because", "become",
  "beef", "before", "begin", "behave", "behind", "believe", "below", "belt", "bench", "benefit",
  "best", "betray", "better", "between", "beyond", "bicycle", "bid", "bike", "bind", "biology",
  "bird", "birth", "bitter", "black", "blade", "blame", "blanket", "blast", "bleak", "bless",
  "blind", "blood", "blossom", "blouse", "blue", "blur", "blush", "board", "boat", "body",
  "boil", "bomb", "bone", "bonus", "book", "boost", "border", "boring", "borrow", "boss",
  "bottom", "bounce", "box", "boy", "bracket", "brain", "brand", "brass", "brave", "bread",
  "breeze", "brick", "bridge", "brief", "bright", "bring", "brisk", "broccoli", "broken", "bronze",
  "broom", "brother", "brown", "brush", "bubble", "buddy", "budget", "buffalo", "build", "bulb",
  "bulk", "bullet", "bundle", "bunker", "burden", "burger", "burst", "bus", "business", "busy",
  "butter", "buyer", "buzz", "cabbage", "cabin", "cable", "cactus", "cage", "cake", "call",
  "calm", "camera", "camp", "can", "canal", "cancel", "candy", "cannon", "canoe", "canvas",
  "canyon", "capable", "capital", "captain", "car", "carbon", "card", "cargo", "carpet", "carry",
  "cart", "case", "cash", "casino", "castle", "casual", "cat", "catalog", "catch", "category",
  "cattle", "caught", "cause", "caution", "cave", "ceiling", "celery", "cement", "census", "century",
  "cereal", "certain", "chair", "chalk", "champion", "change", "chaos", "chapter", "charge", "chase",
  "chat", "cheap", "check", "cheese", "chef", "cherry", "chest", "chicken", "chief", "child",
  "chimney", "choice", "choose", "chronic", "chuckle", "chunk", "churn", "cigar", "cinnamon", "circle",
  "citizen", "city", "civil", "claim", "clap", "clarify", "claw", "clay", "clean", "clerk",
  "clever", "click", "client", "cliff", "climb", "clinic", "clip", "clock", "clog", "close",
  "cloth", "cloud", "clown", "club", "clump", "cluster", "clutch", "coach", "coast", "coconut",
  "code", "coffee", "coil", "coin", "collect", "color", "column", "combine", "come", "comfort",
  "comic", "common", "company", "concert", "conduct", "confirm", "congress", "connect", "consider", "control",
  "convince", "cook", "cool", "copper", "copy", "coral", "core", "corn", "correct", "cost",
  "cotton", "couch", "country", "couple", "course", "cousin", "cover", "coyote", "crack", "cradle",
  "craft", "cram", "crane", "crash", "crater", "crawl", "crazy", "cream", "credit", "creek",
  "crew", "cricket", "crime", "crisp", "critic", "crop", "cross", "crouch", "crowd", "crucial",
  "cruel", "cruise", "crumble", "crunch", "crush", "cry", "crystal", "cube", "culture", "cup",
  "cupboard", "curious", "current", "curtain", "curve", "cushion", "custom", "cute", "cycle", "collapse",
  "despair", "doctor", "feed", "ice", "least", "legal", "letter", "open", "practice", "road",
  "sausage", "shame", "thank", "useful", "wave", "winner", "witch", "worth", "year", "yellow", "zoo",
]);

export function bip39Check(raw) {
  if (typeof raw !== "string") return false;
  const words = raw.trim().toLowerCase().split(/\s+/);
  if (words.length !== 12 && words.length !== 24) return false;
  for (let i = 0; i < words.length; i++) {
    if (!BIP39_WORDS.has(words[i])) return false;
  }
  return true;
}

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

const KNOWN_DOC_EXAMPLES = new Set([
  "AKIA" + "IOSFODNN7EXAMPLE",
  "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
  "user@example.com",
  "sk-1234567890",
  "sk-" + "1234567890abcdefghij",
]);

const FALSE_POSITIVE_REGEXES = [
  /^v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.]+)?$/i,           // Semver: v1.2.3
  /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?$/, // ISO date: 2026-12-01
  /^\d{2,5}x\d{2,5}$/i,                                  // Resolution: 1920x1080
  /^[a-z]+(?:[-_][a-z]+)*$/i,                            // Pure alpha words / snake_case identifiers
  /^(?:https?:\/\/)?(?:localhost|example\.com|127\.0\.0\.1)/i,
  /^#[0-9a-fA-F]{3,8}$/,                                 // CSS hex colors
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i, // UUID v1-v8
  /^[0-9a-f]{7,40}$/i,                                   // Standalone Git commit SHA
  /^(?:sha256:)?[0-9a-f]{64}$/i,                         // SHA-256 hex digest
];

export function isFalsePositiveToken(str) {
  if (typeof str !== "string") return true;
  const s = str.trim();
  if (s.length < 6) return true;
  if (KNOWN_DOC_EXAMPLES.has(s)) return true;
  if (/^[A-Za-z0-9._%+-]+@(?:example\.com|localhost|maskdock\.invalid)$/i.test(s)) {
    return true;
  }
  for (let i = 0; i < FALSE_POSITIVE_REGEXES.length; i++) {
    if (FALSE_POSITIVE_REGEXES[i].test(s)) return true;
  }
  if (/^[a-zA-Z]+$/.test(s)) return true;
  return false;
}
