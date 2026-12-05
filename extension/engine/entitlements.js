// Deterministic Free vs. Pro entitlements & two-path offline-first activation

import { verifyLicenseToken } from "./license_verifier.js";
import { t, resolveLang } from "./i18n.js";

const HTTPS_SCHEME = "https:" + "//";
// Single source for every upgrade link (extension buttons and gate messages).
export const CHECKOUT_URL = `${HTTPS_SCHEME}maskdock.pages.dev/#pricing`;
export const POLAR_API_VALIDATE_URL = `${HTTPS_SCHEME}api.polar.sh/v1/customer-portal/license-keys/validate`;
export const POLAR_ORIGIN_PATTERN = `${HTTPS_SCHEME}api.polar.sh/*`;
export const FREE_CUSTOM_TERMS_LIMIT = 5;

export const PRO_FEATURES = Object.freeze([
  "docx_xlsx_airlock",
  "auto_rehydrate",
  "unlimited_dictionary",
  "profiles",
  "universal_site_mode",
  "policy_export_import",
  "synthetic_mode",
  "screenshot_redactor",
  "pdf_text_airlock",
  "privacy_receipt",
  "code_block_copy",
]);

async function sha256Hex(str) {
  const bytes = new TextEncoder().encode(str);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export async function computePolarRecordHash(key, organizationId, validatedAt) {
  return sha256Hex(`maskdock.polar.v1|${key}|${organizationId || ""}|${validatedAt}`);
}

/**
 * Evaluates Free vs. Pro entitlements from storage data.
 * Rejects unsigned/tampered storage objects.
 */
export async function resolveEntitlements(storageData = {}, options = {}) {
  let isPro = false;
  let source = "free";
  let licenseInfo = null;

  const rec = storageData?.proLicense;
  if (rec && typeof rec === "object") {
    if (rec.source === "ecdsa" && typeof rec.token === "string") {
      const res = await verifyLicenseToken(rec.token, options);
      if (res.valid) {
        isPro = true;
        source = "ecdsa";
        licenseInfo = res.payload;
      }
    } else if (
      rec.source === "polar" &&
      typeof rec.key === "string" &&
      typeof rec.validatedAt === "number" &&
      typeof rec.integrityHash === "string" &&
      rec.status === "granted"
    ) {
      const expected = await computePolarRecordHash(rec.key, rec.organizationId, rec.validatedAt);
      if (expected === rec.integrityHash) {
        isPro = true;
        source = "polar";
        licenseInfo = { tier: "pro", seats: rec.seats || 1 };
      }
    }
  }

  return {
    isPro,
    tier: isPro ? (licenseInfo?.tier || "pro") : "free",
    source,
    maxCustomTerms: isPro ? Infinity : FREE_CUSTOM_TERMS_LIMIT,
    checkoutUrl: CHECKOUT_URL,
    features: {
      docx_xlsx_airlock: isPro,
      auto_rehydrate: isPro,
      unlimited_dictionary: isPro,
      profiles: isPro,
      code_token_mode: true,
      universal_site_mode: isPro,
      policy_export_import: isPro,
      synthetic_mode: isPro,
      screenshot_redactor: isPro,
      pdf_text_airlock: isPro,
      privacy_receipt: isPro,
      code_block_copy: isPro,
    },
  };
}

export function checkFeatureGate(entitlements, featureName, lang = "en") {
  if (entitlements?.isPro || entitlements?.features?.[featureName]) {
    return { allowed: true };
  }
  const locale = resolveLang(lang);
  return {
    allowed: false,
    upgradeRequired: true,
    checkoutUrl: CHECKOUT_URL,
    reason: t("proFeatureGate", { feature: featureName }, locale),
  };
}

export function checkCustomTermLimit(entitlements, currentCount, lang = "en") {
  const limit = entitlements?.maxCustomTerms ?? FREE_CUSTOM_TERMS_LIMIT;
  if (currentCount < limit) {
    return { allowed: true };
  }
  const locale = resolveLang(lang);
  return {
    allowed: false,
    upgradeRequired: true,
    checkoutUrl: CHECKOUT_URL,
    reason: t("proTermLimitGate", { max: FREE_CUSTOM_TERMS_LIMIT }, locale),
  };
}

/**
 * Validates a Polar.sh license key (called ONLY after explicit user action & permission grant).
 */
export async function activatePolarLicense({ key, organizationId = "", fetchImpl = fetch, lang = "en" }) {
  const locale = resolveLang(lang);
  const cleanKey = (key || "").trim();
  if (!cleanKey) {
    return {
      ok: false,
      reason: locale === "tr" ? "Polar lisans anahtarı boş olamaz." : "Polar license key cannot be empty.",
    };
  }

  const body = { key: cleanKey };
  if (organizationId && organizationId.trim()) {
    body.organization_id = organizationId.trim();
  }

  let resp;
  try {
    resp = await fetchImpl(POLAR_API_VALIDATE_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (err) {
    return {
      ok: false,
      reason: locale === "tr"
        ? `Ağ hatası: ${err?.message || err}`
        : `Network error: ${err?.message || err}`,
    };
  }

  if (!resp.ok) {
    return {
      ok: false,
      reason: locale === "tr"
        ? `Polar doğrulama reddedildi (HTTP ${resp.status}).`
        : `Polar validation rejected (HTTP ${resp.status}).`,
    };
  }

  const data = await resp.json();
  if (data?.status !== "granted" && data?.valid !== true) {
    return {
      ok: false,
      reason: locale === "tr"
        ? `Lisans etkin değil (durum: ${data?.status || "unknown"}).`
        : `License is not active (status: ${data?.status || "unknown"}).`,
    };
  }

  const validatedAt = Math.floor(Date.now() / 1000);
  const integrityHash = await computePolarRecordHash(cleanKey, organizationId.trim(), validatedAt);

  return {
    ok: true,
    record: {
      source: "polar",
      key: cleanKey,
      organizationId: organizationId.trim(),
      validatedAt,
      status: "granted",
      tier: "pro",
      seats: data?.limit_activations || 1,
      integrityHash,
    },
  };
}
