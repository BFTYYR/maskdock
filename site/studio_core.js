// Web workbench core: the local custom dictionary and the screenshot redaction canvas. No network, no libraries.
import { applyRedactionRegion, loadFileToBitmapOrImage } from "./ui/canvas_redactor.js";

export const TERMS_KEY = "maskdock.customTerms";
export const MAX_TERMS = 100;

export function loadTerms(storage) {
  try {
    const list = JSON.parse(storage?.getItem(TERMS_KEY) || "[]");
    return Array.isArray(list) ? list.filter((x) => typeof x === "string" && x.trim().length >= 2) : [];
  } catch {
    return [];
  }
}

export function saveTerms(storage, terms) {
  storage?.setItem(TERMS_KEY, JSON.stringify(terms.slice(0, MAX_TERMS)));
}

export function addTerm(storage, value) {
  const term = String(value || "").trim();
  const terms = loadTerms(storage);
  if (term.length < 2 || terms.length >= MAX_TERMS || terms.some((x) => x.toLowerCase() === term.toLowerCase())) return false;
  saveTerms(storage, terms.concat(term));
  return true;
}

export function clearTerms(storage) {
  storage?.removeItem(TERMS_KEY);
}

/** Two drag corners -> a rectangle clamped to the image, or null when it is too small to hide anything. */
export function normalizeRect(a, b, width, height) {
  const clamp = (v, max) => Math.max(0, Math.min(max, Math.round(v)));
  const x1 = clamp(Math.min(a.x, b.x), width);
  const y1 = clamp(Math.min(a.y, b.y), height);
  const w = clamp(Math.max(a.x, b.x), width) - x1;
  const h = clamp(Math.max(a.y, b.y), height) - y1;
  return w >= 4 && h >= 4 ? { x: x1, y: y1, w, h } : null;
}

export async function drawSampleLeak() {
  const canvas = document.createElement("canvas");
  canvas.width = 560;
  canvas.height = 240;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#0F172A";
  ctx.fillRect(0, 0, 560, 240);
  ctx.fillStyle = "#34D399";
  ctx.font = "bold 18px monospace";
  ctx.fillText("CONFIDENTIAL PROD ENV (sample)", 24, 48);
  ctx.fillStyle = "#FCA5A5";
  ctx.font = "16px monospace";
  ctx.fillText("AWS_KEY=AKIA" + "9X7K2M4P8Q1R5T3V", 24, 100);
  ctx.fillText("IBAN=TR330006100519786457841326", 24, 140);
  ctx.fillStyle = "#94A3B8";
  ctx.font = "13px sans-serif";
  ctx.fillText("Drag a box over the red lines.", 24, 196);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  return new File([blob], "sample_leak_screenshot.png", { type: "image/png" });
}

export function createStudio(canvas, onChange = () => {}) {
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  let image = null;
  let name = "screenshot";
  let regions = [];
  let mode = "solid";
  let start = null;

  function paint(draft) {
    if (!image) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(image, 0, 0);
    for (const region of regions) applyRedactionRegion(ctx, canvas, region, region.mode);
    if (draft) {
      ctx.strokeStyle = "#2563EB";
      ctx.lineWidth = Math.max(2, canvas.width / 300);
      ctx.strokeRect(draft.x, draft.y, draft.w, draft.h);
    }
  }
  const notify = () => onChange({ width: canvas.width, height: canvas.height, count: regions.length });

  function point(event) {
    const box = canvas.getBoundingClientRect();
    return { x: (event.clientX - box.left) * (canvas.width / box.width), y: (event.clientY - box.top) * (canvas.height / box.height) };
  }
  function add(a, b) {
    const rect = normalizeRect(a, b, canvas.width, canvas.height);
    if (rect) regions.push({ ...rect, mode, block: Math.max(12, Math.round(Math.min(rect.w, rect.h) / 2)) });
    paint();
    notify();
    return Boolean(rect);
  }

  canvas.addEventListener("pointerdown", (e) => {
    if (!image || e.button > 0) return;
    start = point(e);
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (start) paint(normalizeRect(start, point(e), canvas.width, canvas.height));
  });
  canvas.addEventListener("pointerup", (e) => {
    if (!start) return;
    const from = start;
    start = null;
    add(from, point(e));
  });
  canvas.addEventListener("pointercancel", () => { start = null; paint(); });

  async function loadFile(file) {
    const next = await loadFileToBitmapOrImage(file);
    image = next;
    name = (file.name || "screenshot").replace(/\.[^.]+$/, "");
    regions = [];
    canvas.width = image.naturalWidth || image.width || 1;
    canvas.height = image.naturalHeight || image.height || 1;
    paint();
    notify();
  }

  return {
    loadFile,
    loadSample: async () => loadFile(await drawSampleLeak()),
    setMode: (value) => { mode = value === "blur" ? "blur" : "solid"; },
    addRegion: add,
    undo: () => { regions.pop(); paint(); notify(); },
    reset: () => { regions = []; paint(); notify(); },
    count: () => regions.length,
    fileName: () => `${name}_clean.png`,
    // Re-encoding the canvas keeps pixels only: EXIF, GPS and device metadata cannot survive.
    exportPng: () => { paint(); return new Promise((resolve) => canvas.toBlob(resolve, "image/png")); },
    notify,
  };
}
