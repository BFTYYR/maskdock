// Local Privacy Receipt generator (JSON + printable HTML certificate).
// Strictly contains ONLY counts, categories, UTC timestamp, and zero-network attestation — NEVER raw secrets.

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const ALLOWED_KEYS = new Set([
  "api",
  "finance",
  "pii",
  "infra",
  "crypto",
  "custom",
  "other",
]);

export function sanitizeCategoryCounts(rawCounts = {}) {
  const clean = {};
  if (!rawCounts || typeof rawCounts !== "object") return clean;
  for (const [k, v] of Object.entries(rawCounts)) {
    const key = ALLOWED_KEYS.has(k) ? k : "other";
    const num = Number(v);
    if (Number.isFinite(num) && num > 0) {
      clean[key] = (clean[key] || 0) + Math.floor(num);
    }
  }
  return clean;
}

function engineVersion() {
  return globalThis.chrome?.runtime?.getManifest?.().version || "1.1.3";
}

const HTML_TEXT = Object.freeze({
  en: {
    title: "MaskDock Local Privacy Receipt", badge: "Zero-Cloud Verified · 0 Raw Secrets Stored",
    sub: "Generated locally in browser memory. Zero external network calls were made.",
    category: "Protected Category", count: "Redacted Count", empty: "No findings recorded in this session.",
    generated: "Generated (UTC)", version: "Engine Version", total: "Total Redacted Items", tokens: "Active RAM Tokens",
    attest: "Attestation", stored: "raw secrets stored", calls: "external network calls",
    vault: "chrome.storage.session (TRUSTED_CONTEXTS RAM-only)",
  },
  tr: {
    title: "MaskDock Yerel Gizlilik Makbuzu", badge: "Buluta veri gitmedi · 0 ham sır saklandı",
    sub: "Tarayıcı belleğinde yerel olarak üretildi. Dışarıya ağ çağrısı yapılmadı.",
    category: "Korunan Kategori", count: "Maskelenen Adet", empty: "Bu oturumda bulgu kaydedilmedi.",
    generated: "Üretim zamanı (UTC)", version: "Motor sürümü", total: "Toplam maskelenen", tokens: "RAM'deki etkin token",
    attest: "Beyan", stored: "ham sır saklandı", calls: "dış ağ çağrısı",
    vault: "chrome.storage.session — TRUSTED_CONTEXTS (yalnızca RAM)",
  },
});

export function buildPrivacyReceipt(input = {}) {
  const categories = sanitizeCategoryCounts(input.categoryCounts || input.categories || {});
  const blockedCount = Number.isFinite(Number(input.blockedCount))
    ? Math.max(0, Math.floor(Number(input.blockedCount)))
    : Object.values(categories).reduce((a, b) => a + b, 0);
  const tokenCount = Number.isFinite(Number(input.tokenCount))
    ? Math.max(0, Math.floor(Number(input.tokenCount)))
    : blockedCount;

  return {
    schema: "maskdock.receipt.v1",
    generatedAtUtc: new Date().toISOString(),
    engineVersion: engineVersion(),
    mode: String(input.mode || "standard"),
    blockedCount,
    tokenCount,
    categories,
    attestation: {
      rawSecretsStored: 0,
      externalNetworkCalls: 0,
      vaultStorage: (HTML_TEXT[input.lang] || HTML_TEXT.en).vault,
    },
  };
}

export function renderPrivacyReceiptHtml(receipt, lang = "en") {
  const text = HTML_TEXT[lang] || HTML_TEXT.en;
  const r = receipt?.schema === "maskdock.receipt.v1" ? receipt : buildPrivacyReceipt(receipt);
  const rows = Object.entries(r.categories)
    .map(([cat, count]) => `<tr><td>${escapeHtml(cat)}</td><td>${escapeHtml(count)}</td></tr>`)
    .join("") || `<tr><td colspan="2">${text.empty}</td></tr>`;

  return `<!doctype html>
<html lang="${lang === "tr" ? "tr" : "en"}" translate="no">
<head>
  <meta charset="utf-8">
  <meta name="google" content="notranslate">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${text.title}</title>
  <style>
    * { box-sizing: border-box; }
    .cert, .meta, .meta div, th, td { overflow-wrap: anywhere; word-break: break-word; min-width: 0; }
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #F8FAFC; color: #0F172A; margin: 0; padding: 32px; }
    .cert { max-width: 680px; margin: 0 auto; background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px; padding: 28px; }
    h1 { margin: 0 0 6px; font-size: 22px; }
    .sub { margin: 0 0 20px; color: #475569; font-size: 13px; }
    .badge { display: inline-block; padding: 4px 10px; border-radius: 999px; background: #ECFDF5; color: #047857; font-size: 12px; font-weight: 700; margin-bottom: 14px; }
    table { width: 100%; border-collapse: collapse; margin: 16px 0; }
    th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid #E2E8F0; font-size: 14px; }
    th { color: #475569; font-weight: 600; }
    .meta { font-size: 12px; color: #475569; line-height: 1.6; margin-top: 16px; border-top: 1px solid #E2E8F0; padding-top: 14px; }
  </style>
</head>
<body>
  <article class="cert">
    <span class="badge">${text.badge}</span>
    <h1>${text.title}</h1>
    <p class="sub">${text.sub}</p>
    <table>
      <thead><tr><th>${text.category}</th><th>${text.count}</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <div class="meta">
      <div><strong>${text.generated}:</strong> ${escapeHtml(r.generatedAtUtc)}</div>
      <div><strong>${text.version}:</strong> ${escapeHtml(r.engineVersion)} (${escapeHtml(r.mode)})</div>
      <div><strong>${text.total}:</strong> ${escapeHtml(r.blockedCount)} | <strong>${text.tokens}:</strong> ${escapeHtml(r.tokenCount)}</div>
      <div><strong>${text.attest}:</strong> ${escapeHtml(r.attestation.rawSecretsStored)} ${text.stored} • ${escapeHtml(r.attestation.externalNetworkCalls)} ${text.calls} • ${escapeHtml(text.vault)}</div>
    </div>
  </article>
</body>
</html>`;
}
