// Rules for a Creem license: which answers count as Pro and how long a stored one is trusted. Pure code, no network.

// Public identifiers of the one product this extension unlocks; they are printed on the checkout page and are not secrets.
export const EXPECTED_PRODUCT_ID = "prod_vUQWqGqpHPacgpO5H5FbM";
export const EXPECTED_STORE_ID = "sto_atqZKqRbbA7qXMHbjG8Oh";

const DAY_MS = 24 * 60 * 60 * 1000;
export const REVALIDATE_AFTER_MS = 7 * DAY_MS;
export const RETRY_AFTER_MS = DAY_MS;
export const GRACE_MS = 30 * DAY_MS;
const CLOCK_SKEW_MS = 5 * 60 * 1000;

const CREEM_KEY = /^[A-Za-z0-9]{4,12}(-[A-Za-z0-9]{4,12}){2,7}$/;

export function isCreemKey(text) {
  return typeof text === "string" && CREEM_KEY.test(text.trim());
}

function expiryMs(value) {
  if (value === null || value === undefined) return null;
  const ms = Date.parse(value);
  return Number.isNaN(ms) ? 0 : ms; // an unreadable date counts as expired
}

/**
 * The four-way lock on a Creem answer: license active, this device's instance active, our product, our store.
 * A valid key of another store or product is refused here, because the public endpoint answers for every store.
 * Returns "VALID" or a stable refusal code.
 */
export function checkCreemAnswer(answer, options = {}) {
  const nowMs = options.nowMs ?? Date.now();
  if (!answer || typeof answer !== "object" || Array.isArray(answer)) return "CREEM_BAD_ANSWER";
  if (answer.product_id !== EXPECTED_PRODUCT_ID || answer.store_id !== EXPECTED_STORE_ID) return "CREEM_WRONG_PRODUCT";
  if (answer.status === "expired") return "EXPIRED";
  if (answer.status !== "active") return "CREEM_INACTIVE";
  const instance = answer.instance;
  if (!instance || typeof instance.id !== "string" || !instance.id || instance.status !== "active") return "CREEM_DEVICE_INACTIVE";
  if (options.instanceId && instance.id !== options.instanceId) return "CREEM_DEVICE_INACTIVE";
  const expires = expiryMs(answer.expires_at);
  if (expires !== null && expires <= nowMs) return "EXPIRED";
  return "VALID";
}

export function recordFromAnswer(key, answer, nowMs) {
  return {
    source: "creem",
    key,
    instanceId: answer.instance.id,
    productId: answer.product_id,
    storeId: answer.store_id,
    seats: Number.isInteger(answer.activation_limit) && answer.activation_limit > 0 ? answer.activation_limit : 1,
    expiresAt: answer.expires_at ?? null,
    validatedAt: nowMs,
    triedAt: nowMs,
    refused: "",
  };
}

/** What a stored record is worth now, without asking anyone. */
export function evaluateCreemRecord(record, nowMs = Date.now()) {
  const fail = (code) => ({ valid: false, code });
  if (!record || record.source !== "creem" || !isCreemKey(record.key) || typeof record.instanceId !== "string" || !record.instanceId) {
    return fail("INVALID");
  }
  if (record.productId !== EXPECTED_PRODUCT_ID || record.storeId !== EXPECTED_STORE_ID) return fail("CREEM_WRONG_PRODUCT");
  if (record.refused) return fail(String(record.refused));
  const expires = expiryMs(record.expiresAt);
  if (expires !== null && expires <= nowMs) return fail("EXPIRED");
  if (!Number.isFinite(record.validatedAt) || record.validatedAt > nowMs + CLOCK_SKEW_MS || nowMs - record.validatedAt > GRACE_MS) {
    return fail("CREEM_STALE");
  }
  return {
    valid: true,
    code: "VALID",
    payload: { tier: "pro", seats: record.seats, exp: expires === null ? null : Math.floor(expires / 1000), sub: "" },
  };
}

/** True when the stored record should be confirmed with Creem again. */
export function isCheckDue(record, nowMs = Date.now()) {
  if (!record || record.source !== "creem") return false;
  const since = (stamp) => (Number.isFinite(stamp) && stamp <= nowMs + CLOCK_SKEW_MS ? nowMs - stamp : Infinity);
  if (since(record.triedAt) < RETRY_AFTER_MS) return false;
  return Boolean(record.refused) || since(record.validatedAt) >= REVALIDATE_AFTER_MS;
}
