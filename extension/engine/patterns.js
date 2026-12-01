// Linear-time (ReDoS-safe) secret, PII, and context-trigger pattern registry

import {
  luhnCheck,
  ibanCheck,
  tcknCheck,
  ssnCheck,
  shannonEntropy,
  isFalsePositiveToken,
} from "./validators.js";

/**
 * Each pattern uses strictly linear-time regexes (no nested quantifiers).
 * priority: higher wins on overlap.
 * confidence: "high" (safe for MAIN-world network airlock) or "medium".
 * captureGroup: optional 1-based group index to redact instead of full match.
 */
export const SECRET_PATTERNS = [
  {
    id: "pem_private_key",
    tokenType: "PEM_KEY",
    priority: 100,
    confidence: "high",
    regex: /-----BEGIN (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----[\s\S]{10,16384}?-----END (?:[A-Z0-9 ]{1,32} )?PRIVATE KEY-----/g,
  },
  {
    id: "db_uri",
    tokenType: "DB_URI",
    priority: 95,
    confidence: "high",
    regex: /\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis(?:s)?|amqp(?:s)?):\/\/[^\s"'`<>]{6,256}/gi,
  },
  {
    id: "azure_conn_str",
    tokenType: "AZURE_CONN",
    priority: 94,
    confidence: "high",
    regex: /\bDefaultEndpointsProtocol=https?;AccountName=[A-Za-z0-9]{3,32};AccountKey=[A-Za-z0-9+/=]{20,128}/g,
  },
  {
    id: "aws_access_key",
    tokenType: "AWS_KEY",
    priority: 90,
    confidence: "high",
    regex: /\b(?:AKIA|ASIA|AROA|AIDA)[0-9A-Z]{16}\b/g,
  },
  {
    id: "openai_key",
    tokenType: "OPENAI_KEY",
    priority: 90,
    confidence: "high",
    regex: /\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,128}\b/g,
  },
  {
    id: "anthropic_key",
    tokenType: "ANTHROPIC_KEY",
    priority: 90,
    confidence: "high",
    regex: /\bsk-ant-(?:api\d{2}-)?[A-Za-z0-9_-]{20,128}\b/g,
  },
  {
    id: "github_pat_fine",
    tokenType: "GITHUB_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\bgithub_pat_[A-Za-z0-9_]{22,100}\b/g,
  },
  {
    id: "github_token",
    tokenType: "GITHUB_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,64}\b/g,
  },
  {
    id: "stripe_key",
    tokenType: "STRIPE_KEY",
    priority: 90,
    confidence: "high",
    regex: /\b(?:sk|rk)_live_[0-9a-zA-Z]{16,99}\b/g,
  },
  {
    id: "google_api_key",
    tokenType: "GOOGLE_KEY",
    priority: 90,
    confidence: "high",
    regex: /\bAIza[0-9A-Za-z_-]{34,40}\b/g,
  },
  {
    id: "slack_token",
    tokenType: "SLACK_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\bxox[baprs]-[0-9]{8,16}-[0-9A-Za-z-]{10,64}\b/g,
  },
  {
    id: "slack_webhook",
    tokenType: "SLACK_WEBHOOK",
    priority: 90,
    confidence: "high",
    regex: /https:\/\/hooks\.slack\.com\/services\/T[A-Z0-9]{8,12}\/B[A-Z0-9]{8,12}\/[A-Za-z0-9]{20,32}/g,
  },
  {
    id: "telegram_bot_token",
    tokenType: "TELEGRAM_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\b[0-9]{8,12}:AA[0-9A-Za-z_-]{32,38}\b/g,
  },
  {
    id: "discord_webhook",
    tokenType: "DISCORD_WEBHOOK",
    priority: 90,
    confidence: "high",
    regex: /https:\/\/(?:ptb\.|canary\.)?discord(?:app)?\.com\/api\/webhooks\/\d{17,20}\/[A-Za-z0-9_-]{50,80}/g,
  },
  {
    id: "sendgrid_key",
    tokenType: "SENDGRID_KEY",
    priority: 90,
    confidence: "high",
    regex: /\bSG\.[A-Za-z0-9_-]{16,32}\.[A-Za-z0-9_-]{20,64}\b/g,
  },
  {
    id: "twilio_key",
    tokenType: "TWILIO_KEY",
    priority: 88,
    confidence: "high",
    regex: /\bSK[0-9a-fA-F]{32}\b/g,
  },
  {
    id: "mailgun_key",
    tokenType: "MAILGUN_KEY",
    priority: 88,
    confidence: "high",
    regex: /\bkey-[0-9a-zA-Z]{32}\b/g,
  },
  {
    id: "npm_token",
    tokenType: "NPM_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\bnpm_[A-Za-z0-9]{30,48}\b/g,
  },
  {
    id: "pypi_token",
    tokenType: "PYPI_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\bpypi-[A-Za-z0-9_-]{40,120}\b/g,
  },
  {
    id: "huggingface_token",
    tokenType: "HF_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\bhf_[A-Za-z0-9]{30,48}\b/g,
  },
  {
    id: "gitlab_pat",
    tokenType: "GITLAB_TOKEN",
    priority: 90,
    confidence: "high",
    regex: /\bglpat-[A-Za-z0-9_-]{20,40}\b/g,
  },
  {
    id: "jwt_token",
    tokenType: "JWT",
    priority: 85,
    confidence: "high",
    regex: /\beyJ[A-Za-z0-9_-]{6,512}\.eyJ[A-Za-z0-9_-]{6,1024}\.[A-Za-z0-9_-]{10,512}\b/g,
  },
  {
    id: "bearer_token",
    tokenType: "BEARER_TOKEN",
    priority: 82,
    confidence: "high",
    captureGroup: 1,
    regex: /\bBearer\s+([A-Za-z0-9._~+/=-]{20,256})/g,
  },
  {
    id: "env_secret_assignment",
    tokenType: "APIKEY",
    priority: 80,
    confidence: "medium",
    captureGroup: 1,
    regex: /\b[A-Z0-9_]{0,32}(?:API_KEY|SECRET_KEY|SECRET|PASSWORD|PASSWD|TOKEN|PRIVATE_KEY|ACCESS_KEY|AUTH_TOKEN)\s*=\s*["']?([^\s"'`#;\r\n]{8,256})["']?/gi,
    validate: (val) => !isFalsePositiveToken(val) && !val.startsWith("[[MD_"),
  },
  {
    id: "iban",
    tokenType: "IBAN",
    priority: 85,
    confidence: "high",
    regex: /\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b/g,
    validate: (val) => ibanCheck(val),
  },
  {
    id: "credit_card",
    tokenType: "CARD",
    priority: 84,
    confidence: "high",
    regex: /\b\d{4}(?:[ -]?\d{4}){2,3}(?:[ -]?\d{1,3})?\b/g,
    validate: (val) => luhnCheck(val),
  },
  {
    id: "tckn",
    tokenType: "TCKN",
    priority: 75,
    confidence: "medium",
    regex: /\b[1-9]\d{10}\b/g,
    validate: (val) => tcknCheck(val),
  },
  {
    id: "us_ssn",
    tokenType: "SSN",
    priority: 80,
    confidence: "high",
    regex: /\b\d{3}-\d{2}-\d{4}\b/g,
    validate: (val) => ssnCheck(val),
  },
  {
    id: "email",
    tokenType: "EMAIL",
    priority: 70,
    confidence: "medium",
    regex: /\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,128}\.[A-Za-z]{2,16}\b/g,
  },
  {
    id: "e164_phone",
    tokenType: "PHONE",
    priority: 65,
    confidence: "medium",
    regex: /(?:^|[\s(:>])(\+[1-9]\d{7,14})\b/g,
    captureGroup: 1,
  },
  {
    id: "private_ipv4",
    tokenType: "PRIVATE_IP",
    priority: 60,
    confidence: "medium",
    regex: /\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?:\/\d{1,2})?\b/g,
  },
  {
    id: "context_entity",
    tokenType: "ENTITY",
    priority: 68,
    confidence: "medium",
    captureGroup: 1,
    regex: /\b(?:Client|Customer|Müşteri|Invoice to|Patient)\s*:\s*([^\r\n,;]{2,80})/gi,
    validate: (val) => !val.trim().startsWith("[[MD_"),
  },
  {
    id: "high_entropy_quoted_secret",
    tokenType: "SECRET",
    priority: 50,
    confidence: "medium",
    captureGroup: 1,
    regex: /["']([A-Za-z0-9+/=_-]{24,128})["']/g,
    validate: (val) =>
      !isFalsePositiveToken(val) &&
      /[a-z]/.test(val) &&
      /[A-Z0-9]/.test(val) &&
      shannonEntropy(val) >= 3.8,
  },
];

/**
 * Escapes literal user blocklist terms for safe linear regex matching.
 */
export function buildCustomTermPatterns(customTerms = []) {
  if (!Array.isArray(customTerms) || customTerms.length === 0) return [];
  const cleaned = customTerms
    .map((t) => (typeof t === "string" ? t.trim() : ""))
    .filter((t) => t.length >= 2);
  if (cleaned.length === 0) return [];

  return cleaned.map((term, idx) => {
    const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return {
      id: `custom_term_${idx}`,
      tokenType: "CUSTOM",
      priority: 78,
      confidence: "medium",
      regex: new RegExp(`\\b${escaped}\\b`, "gi"),
    };
  });
}
