// Lightweight EN/TR i18n helper for MV3 extension (chrome.i18n) and Web Playground

const DICT = Object.freeze({
  en: {
    extName: "MaskDock — Local AI Privacy Airlock",
    extDesc: "Zero-cloud bidirectional AI data-leakage shield & native file airlock.",
    airlockTitle: "MaskDock Airlock",
    airlockBlockedCount: "{count} sensitive item(s) detected locally",
    btnMaskContinue: "Mask & Continue",
    btnAllowOnce: "Allow Once",
    btnIgnoreSession: "Ignore for Session",
    btnCancel: "Cancel",
    btnRehydrate: "Rehydrate Locally",
    btnCopyOriginal: "Copy Original",
    btnCopied: "Copied",
    btnRehydrated: "Rehydrated",
    proRequiredMsg: "This feature requires MaskDock Pro.",
  },
  tr: {
    extName: "MaskDock — Yerel AI Gizlilik Hava Kilidi",
    extDesc: "Sıfır-bulut çift yönlü AI veri sızıntısı kalkanı ve yerel dosya hava kilidi.",
    airlockTitle: "MaskDock Hava Kilidi",
    airlockBlockedCount: "Yerel olarak {count} hassas öğe saptandı",
    btnMaskContinue: "Maskele & Devam Et",
    btnAllowOnce: "Bir Kez İzin Ver",
    btnIgnoreSession: "Bu Oturum Yoksay",
    btnCancel: "İptal",
    btnRehydrate: "Yerel Geri Aç",
    btnCopyOriginal: "Gerçek Değerle Kopyala",
    btnCopied: "Kopyalandı",
    btnRehydrated: "Geri Açıldı",
    proRequiredMsg: "Bu özellik MaskDock Pro gerektirir.",
  },
});

export function resolveLang(preferred) {
  if (preferred === "tr" || preferred === "en") return preferred;
  if (typeof navigator !== "undefined" && typeof navigator.language === "string") {
    return navigator.language.toLowerCase().startsWith("tr") ? "tr" : "en";
  }
  return "en";
}

export function t(key, vars = {}, lang) {
  if (!lang && typeof chrome !== "undefined" && chrome.i18n?.getMessage) {
    const subs = vars && typeof vars === "object" ? Object.values(vars).map(String) : [];
    const chromeMsg = chrome.i18n.getMessage(key, subs);
    if (chromeMsg) return chromeMsg;
  }

  const locale = resolveLang(lang);
  const table = DICT[locale] || DICT.en;
  let template = table[key] ?? DICT.en[key] ?? key;

  if (vars && typeof vars === "object") {
    for (const [k, v] of Object.entries(vars)) {
      template = template.replace(new RegExp(`\\{${k}\\}`, "g"), String(v));
    }
  }
  return template;
}
