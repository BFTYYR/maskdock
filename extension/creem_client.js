// The only file of the extension that opens a network connection. It asks Creem about a license key the user typed in.
// Sent: the key, a fixed device label, and the activation id Creem returned. Never page text, files, findings or settings.
// These are Creem's public client endpoints; they take no API key, and this extension holds none.

import { checkCreemAnswer, evaluateCreemRecord, isCreemKey, recordFromAnswer } from "./engine/creem_record.js";

const CLIENT_ENDPOINT = "https://api.creem.io/v1/client/licenses";
const TIMEOUT_MS = 10000;
const DEVICE_LABEL = "MaskDock browser";

// {answer} on success, {code, retry} otherwise. retry is true when Creem did not decide (offline, 429, 5xx, timeout).
async function ask(action, body) {
  let response;
  try {
    response = await fetch(`${CLIENT_ENDPOINT}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      credentials: "omit",
      cache: "no-store",
      redirect: "error",
      referrerPolicy: "no-referrer",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { code: "CREEM_UNREACHABLE", retry: true };
  }
  if (response.status === 429 || response.status === 408 || response.status >= 500) {
    return { code: "CREEM_UNREACHABLE", retry: true };
  }
  if (!response.ok) {
    return { code: response.status === 404 ? "CREEM_NOT_FOUND" : "CREEM_REFUSED", retry: false };
  }
  try {
    return { answer: await response.json() };
  } catch {
    return { code: "CREEM_UNREACHABLE", retry: true }; // a proxy or captive portal answered, not Creem
  }
}

/**
 * Turns a typed key into a stored record. A key that is already active on this device is confirmed, not activated again,
 * so pressing the button twice does not use up a second device.
 * Returns {ok: true, record} or {ok: false, code}.
 */
export async function activateCreemKey(typedKey, current = null, nowMs = Date.now()) {
  const key = String(typedKey || "").trim();
  if (!isCreemKey(key)) return { ok: false, code: "MALFORMED" };
  if (current?.source === "creem" && current.key === key && current.instanceId) {
    const record = await confirmCreemRecord({ ...current, refused: "" }, nowMs);
    if (!record.refused) {
      const confirmed = record.validatedAt === nowMs;
      // Creem did not decide: a license in good standing stays, a refused or outdated one is not revived.
      const keeps = confirmed || (!current.refused && evaluateCreemRecord(record, nowMs).valid);
      return keeps ? { ok: true, record } : { ok: false, code: "CREEM_UNREACHABLE" };
    }
    if (record.refused !== "CREEM_DEVICE_INACTIVE") return { ok: false, code: record.refused };
  }
  const result = await ask("activate", { key, instance_name: DEVICE_LABEL });
  if (!result.answer) return { ok: false, code: result.code };
  const code = checkCreemAnswer(result.answer, { nowMs });
  if (code !== "VALID") {
    const instanceId = result.answer?.instance?.id;
    if (instanceId) await ask("deactivate", { key, instance_id: instanceId }); // give the other product its device back
    return { ok: false, code };
  }
  return { ok: true, record: recordFromAnswer(key, result.answer, nowMs) };
}

/** The record after asking Creem again. When Creem did not decide, only triedAt moves and the grace period keeps running. */
export async function confirmCreemRecord(record, nowMs = Date.now()) {
  const result = await ask("validate", { key: record.key, instance_id: record.instanceId });
  if (result.retry) return { ...record, triedAt: nowMs };
  const code = result.answer ? checkCreemAnswer(result.answer, { nowMs, instanceId: record.instanceId }) : result.code;
  if (code !== "VALID") return { ...record, triedAt: nowMs, refused: code };
  return recordFromAnswer(record.key, result.answer, nowMs);
}

/** Frees this device at Creem. False when Creem could not be reached or refused. */
export async function releaseCreemRecord(record) {
  const result = await ask("deactivate", { key: record.key, instance_id: record.instanceId });
  return Boolean(result.answer);
}
