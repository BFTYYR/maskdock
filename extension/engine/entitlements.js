// Deterministic Free vs. Pro entitlements & two-path offline-first activation

import { verifyLicenseToken } from "./license_verifier.js";
import { evaluateCreemRecord } from "./creem_record.js";
import { t, resolveLang } from "./i18n.js";

const HTTPS_SCHEME = "https:" + "//";
// Single source for every upgrade link (extension buttons and gate messages).
export const CHECKOUT_URL = `${HTTPS_SCHEME}maskdock.pages.dev/#pricing`;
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

/**
 * Evaluates Free vs. Pro entitlements from storage data.
 * Two license sources: an offline signed token (MDK1.<payload>.<signature>) verified in the browser, and a Creem key whose last
 * confirmed answer is stored. Neither path opens a connection here; creem_client.js does that.
 * `licenseCode` is VALID, NONE (nothing stored) or the stable error code of the verifier.
 */
export async function resolveEntitlements(storageData = {}, options = {}) {
  let isPro = false;
  let source = "free";
  let licenseInfo = null;
  let licenseCode = "NONE";

  const rec = storageData?.proLicense;
  if (rec && typeof rec === "object" && rec.source === "ecdsa" && typeof rec.token === "string") {
    const res = await verifyLicenseToken(rec.token, options);
    licenseCode = res.valid ? "VALID" : (res.code || "INVALID");
    if (res.valid) {
      isPro = true;
      source = "ecdsa";
      licenseInfo = res.payload;
    }
  } else if (rec && typeof rec === "object" && rec.source === "creem") {
    const res = evaluateCreemRecord(rec, options.nowMs);
    licenseCode = res.code;
    if (res.valid) {
      isPro = true;
      source = "creem";
      licenseInfo = res.payload;
    }
  }

  return {
    licenseCode,
    license: licenseInfo ? { plan: licenseInfo.tier, seats: licenseInfo.seats, exp: licenseInfo.exp ?? null, sub: licenseInfo.sub || "" } : null,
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
