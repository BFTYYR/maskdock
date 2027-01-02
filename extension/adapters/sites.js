// Modular selector registry for supported AI chat hosts + generic fallback

export const SITE_ADAPTERS = Object.freeze({
  "chatgpt.com": {
    editors: ["#prompt-textarea", "div.ProseMirror[contenteditable='true']", "textarea"],
    sendButtons: ["button[data-testid='send-button']", "button[aria-label*='Send']"],
    fileInputs: ["input[type='file']"],
    responses: ["[data-message-author-role='assistant']", ".markdown"],
  },
  "claude.ai": {
    editors: ["div.ProseMirror[contenteditable='true']", "[contenteditable='true']"],
    sendButtons: ["button[aria-label='Send Message']", "button[aria-label*='Send']"],
    fileInputs: ["input[type='file']"],
    responses: [".font-claude-message", "[data-is-streaming='false']"],
  },
  "gemini.google.com": {
    editors: ["rich-textarea .ql-editor[contenteditable='true']", "[contenteditable='true']", "textarea"],
    sendButtons: ["button.send-button", "button[aria-label*='Send']"],
    fileInputs: ["input[type='file']"],
    responses: ["message-content", ".model-response-text"],
  },
  "chat.deepseek.com": {
    editors: ["textarea#chat-input", "textarea"],
    sendButtons: ["div[role='button'][aria-disabled]", "button[type='submit']"],
    fileInputs: ["input[type='file']"],
    responses: [".ds-markdown", ".markdown-body"],
  },
  "perplexity.ai": {
    editors: ["textarea[placeholder]", "textarea"],
    sendButtons: ["button[aria-label='Submit']", "button[type='submit']"],
    fileInputs: ["input[type='file']"],
    responses: [".prose"],
  },
  "copilot.microsoft.com": {
    editors: ["textarea#userInput", "textarea", "[contenteditable='true']"],
    sendButtons: ["button[data-testid='submit-button']", "button[aria-label*='Submit']"],
    fileInputs: ["input[type='file']"],
    responses: ["[data-content='ai-message']", ".ac-textBlock"],
  },
  default: {
    editors: ["div.ProseMirror[contenteditable='true']", ".ql-editor[contenteditable='true']", "textarea", "[contenteditable='true']"],
    sendButtons: ["button[type='submit']", "button[data-testid='send-button']"],
    fileInputs: ["input[type='file']"],
    responses: ["[data-message-author-role='assistant']", ".ai-response", ".assistant-message"],
  },
});

export function getSiteAdapter(hostname = (typeof location !== "undefined" ? location.hostname : "")) {
  return SITE_ADAPTERS[hostname.replace(/^www\./, "")] || SITE_ADAPTERS.default;
}

export function findEditorElement(root = document, hostname) {
  const adapter = getSiteAdapter(hostname);
  for (const sel of adapter.editors) {
    const el = root.querySelector(sel);
    if (el) return el;
  }
  return null;
}

export function findResponseContainers(root = document, hostname) {
  const adapter = getSiteAdapter(hostname);
  const found = [];
  for (const sel of adapter.responses) {
    const els = root.querySelectorAll(sel);
    for (const el of els) {
      if (!found.includes(el)) found.push(el);
    }
  }
  return found;
}
