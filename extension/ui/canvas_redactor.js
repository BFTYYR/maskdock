// Shadow DOM Canvas Screenshot Redactor with 100% EXIF/GPS metadata stripping via canvas.toBlob("image/png")
import { t } from "../engine/i18n.js";

export function applyRedactionRegion(ctx, canvas, region, mode) {
  const x = Math.max(0, Math.round(Math.min(region.x, region.x + region.w)));
  const y = Math.max(0, Math.round(Math.min(region.y, region.y + region.h)));
  const w = Math.min(canvas.width - x, Math.round(Math.abs(region.w)));
  const h = Math.min(canvas.height - y, Math.round(Math.abs(region.h)));
  if (w < 2 || h < 2) return;

  if (mode === "blur") {
    const block = region.block || 10;
    const imgData = ctx.getImageData(x, y, w, h);
    const data = imgData.data;
    for (let by = 0; by < h; by += block) {
      for (let bx = 0; bx < w; bx += block) {
        const bw = Math.min(block, w - bx);
        const bh = Math.min(block, h - by);
        let r = 0, g = 0, b = 0, count = 0;
        for (let py = 0; py < bh; py++) {
          for (let px = 0; px < bw; px++) {
            const idx = ((by + py) * w + (bx + px)) * 4;
            r += data[idx];
            g += data[idx + 1];
            b += data[idx + 2];
            count++;
          }
        }
        r = Math.round(r / count);
        g = Math.round(g / count);
        b = Math.round(b / count);
        for (let py = 0; py < bh; py++) {
          for (let px = 0; px < bw; px++) {
            const idx = ((by + py) * w + (bx + px)) * 4;
            data[idx] = r;
            data[idx + 1] = g;
            data[idx + 2] = b;
            data[idx + 3] = 255;
          }
        }
      }
    }
    ctx.putImageData(imgData, x, y);
  } else {
    ctx.fillStyle = "#000000";
    ctx.fillRect(x, y, w, h);
  }
}

export async function loadFileToBitmapOrImage(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    await new Promise((resolve, reject) => {
      img.onload = () => resolve();
      img.onerror = (e) => reject(e);
      img.src = url;
    });
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

/**
 * Programmatic / UI-shared helper: draws `file` onto an offscreen canvas,
 * applies redaction regions (`{ x, y, w, h, mode }`), and exports a clean PNG File
 * with all EXIF/GPS/device metadata stripped.
 */
export async function exportRedactedPngFile(file, regions = [], defaultMode = "solid") {
  const img = await loadFileToBitmapOrImage(file);
  const canvas = document.createElement("canvas");
  canvas.width = img.naturalWidth || img.width || 1;
  canvas.height = img.naturalHeight || img.height || 1;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);

  for (const reg of regions) {
    applyRedactionRegion(ctx, canvas, reg, reg.mode || defaultMode);
  }

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  const baseName = (file?.name || "screenshot.png").replace(/\.[^.]+$/, "");
  return new File([blob], `${baseName}_clean.png`, {
    type: "image/png",
    lastModified: Date.now(),
  });
}

const CANVAS_CSS = `
:host { all: initial; position: fixed; inset: 0; z-index: 2147483647; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
.md-backdrop { position: fixed; inset: 0; background: rgba(15, 23, 42, 0.84); display: flex; align-items: center; justify-content: center; padding: 16px; }
.md-modal { background: #1E293B; color: #F8FAFC; border: 1px solid #334155; border-radius: 14px; padding: 16px; max-width: 920px; width: 100%; max-height: 92vh; display: flex; flex-direction: column; gap: 12px; box-shadow: 0 20px 50px rgba(0,0,0,0.5); }
.md-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.md-title { font-size: 15px; font-weight: 700; }
.md-sub { font-size: 12px; color: #94A3B8; }
.md-canvas-wrap { overflow: auto; background: #0F172A; border: 1px solid #334155; border-radius: 8px; display: flex; justify-content: center; align-items: center; max-height: 62vh; padding: 8px; }
canvas { max-width: 100%; height: auto; cursor: crosshair; display: block; border-radius: 4px; }
.md-toolbar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; justify-content: space-between; }
.md-group { display: flex; gap: 8px; flex-wrap: wrap; }
.md-btn { border: 1px solid #334155; border-radius: 8px; padding: 8px 12px; min-height: 36px; font-size: 12px; font-weight: 600; cursor: pointer; background: #0F172A; color: #F8FAFC; }
.md-btn.active { border-color: #34D399; color: #34D399; }
.md-btn-primary { background: #2563EB; border-color: #2563EB; color: #FFFFFF; }
.md-btn-warn { background: transparent; border-color: #F59E0B; color: #FBBF24; }
`;

/**
 * Opens the interactive Shadow DOM Canvas Redactor modal.
 * Resolves with `{ action: "apply", file }` | `{ action: "original", file }` | `{ action: "cancel" }`.
 */
export function openCanvasRedactor(file, options = {}) {
  const lang = options.lang;
  return new Promise(async (resolve) => {
    const img = await loadFileToBitmapOrImage(file);
    const hostId = "maskdock-canvas-host";
    const existing = document.getElementById(hostId);
    if (existing) existing.remove();

    const host = document.createElement("div");
    host.id = hostId;
    const shadow = host.attachShadow({ mode: "open" });

    const style = document.createElement("style");
    style.textContent = CANVAS_CSS;
    shadow.appendChild(style);

    const backdrop = document.createElement("div");
    backdrop.className = "md-backdrop";

    const modal = document.createElement("div");
    modal.className = "md-modal";

    const top = document.createElement("div");
    top.className = "md-top";
    const titleWrap = document.createElement("div");
    const title = document.createElement("div");
    title.className = "md-title";
    title.textContent = t("canvasTitle", {}, lang);
    const sub = document.createElement("div");
    sub.className = "md-sub";
    sub.textContent = t("canvasSub", {}, lang);
    titleWrap.appendChild(title);
    titleWrap.appendChild(sub);
    top.appendChild(titleWrap);

    const canvasWrap = document.createElement("div");
    canvasWrap.className = "md-canvas-wrap";
    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth || img.width || 640;
    canvas.height = img.naturalHeight || img.height || 360;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    canvasWrap.appendChild(canvas);

    let mode = "solid";
    const regions = [];
    let dragStart = null;
    let dragCurrent = null;

    function redraw() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0);
      for (const r of regions) {
        applyRedactionRegion(ctx, canvas, r, r.mode);
      }
      if (dragStart && dragCurrent) {
        ctx.save();
        ctx.strokeStyle = "#34D399";
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 4]);
        ctx.strokeRect(
          dragStart.x,
          dragStart.y,
          dragCurrent.x - dragStart.x,
          dragCurrent.y - dragStart.y
        );
        ctx.restore();
      }
    }

    function toCanvasCoords(ev) {
      const rect = canvas.getBoundingClientRect();
      const scaleX = canvas.width / (rect.width || 1);
      const scaleY = canvas.height / (rect.height || 1);
      return {
        x: (ev.clientX - rect.left) * scaleX,
        y: (ev.clientY - rect.top) * scaleY,
      };
    }

    canvas.addEventListener("pointerdown", (ev) => {
      dragStart = toCanvasCoords(ev);
      dragCurrent = { ...dragStart };
      canvas.setPointerCapture?.(ev.pointerId);
    });
    canvas.addEventListener("pointermove", (ev) => {
      if (!dragStart) return;
      dragCurrent = toCanvasCoords(ev);
      redraw();
    });
    canvas.addEventListener("pointerup", (ev) => {
      if (!dragStart) return;
      const end = toCanvasCoords(ev);
      const w = end.x - dragStart.x;
      const h = end.y - dragStart.y;
      if (Math.abs(w) >= 4 && Math.abs(h) >= 4) {
        regions.push({ x: dragStart.x, y: dragStart.y, w, h, mode });
      }
      dragStart = null;
      dragCurrent = null;
      redraw();
    });

    const toolbar = document.createElement("div");
    toolbar.className = "md-toolbar";
    const leftGroup = document.createElement("div");
    leftGroup.className = "md-group";
    const rightGroup = document.createElement("div");
    rightGroup.className = "md-group";

    const btnSolid = document.createElement("button");
    btnSolid.type = "button";
    btnSolid.className = "md-btn active";
    btnSolid.dataset.action = "mode-solid";
    btnSolid.textContent = t("canvasSolid", {}, lang);

    const btnBlur = document.createElement("button");
    btnBlur.type = "button";
    btnBlur.className = "md-btn";
    btnBlur.dataset.action = "mode-blur";
    btnBlur.textContent = t("canvasBlur", {}, lang);

    const btnUndo = document.createElement("button");
    btnUndo.type = "button";
    btnUndo.className = "md-btn";
    btnUndo.dataset.action = "undo";
    btnUndo.textContent = t("canvasUndo", {}, lang);

    const btnClear = document.createElement("button");
    btnClear.type = "button";
    btnClear.className = "md-btn";
    btnClear.dataset.action = "clear";
    btnClear.textContent = t("canvasClear", {}, lang);

    btnSolid.addEventListener("click", () => {
      mode = "solid";
      btnSolid.className = "md-btn active";
      btnBlur.className = "md-btn";
    });
    btnBlur.addEventListener("click", () => {
      mode = "blur";
      btnBlur.className = "md-btn active";
      btnSolid.className = "md-btn";
    });
    btnUndo.addEventListener("click", () => {
      regions.pop();
      redraw();
    });
    btnClear.addEventListener("click", () => {
      regions.length = 0;
      redraw();
    });

    leftGroup.appendChild(btnSolid);
    leftGroup.appendChild(btnBlur);
    leftGroup.appendChild(btnUndo);
    leftGroup.appendChild(btnClear);

    const btnApply = document.createElement("button");
    btnApply.type = "button";
    btnApply.className = "md-btn md-btn-primary";
    btnApply.dataset.action = "apply";
    btnApply.textContent = t("canvasApply", {}, lang);

    const btnOriginal = document.createElement("button");
    btnOriginal.type = "button";
    btnOriginal.className = "md-btn md-btn-warn";
    btnOriginal.dataset.action = "original";
    btnOriginal.textContent = t("canvasOriginal", {}, lang);

    const btnCancel = document.createElement("button");
    btnCancel.type = "button";
    btnCancel.className = "md-btn";
    btnCancel.dataset.action = "cancel";
    btnCancel.textContent = t("btnCancel", {}, lang);

    btnApply.addEventListener("click", async () => {
      redraw();
      const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
      const baseName = (file?.name || "screenshot.png").replace(/\.[^.]+$/, "");
      const cleanFile = new File([blob], `${baseName}_clean.png`, {
        type: "image/png",
        lastModified: Date.now(),
      });
      host.remove();
      resolve({ action: "apply", file: cleanFile });
    });

    btnOriginal.addEventListener("click", () => {
      host.remove();
      resolve({ action: "original", file });
    });

    btnCancel.addEventListener("click", () => {
      host.remove();
      resolve({ action: "cancel", file: null });
    });

    rightGroup.appendChild(btnApply);
    rightGroup.appendChild(btnOriginal);
    rightGroup.appendChild(btnCancel);

    toolbar.appendChild(leftGroup);
    toolbar.appendChild(rightGroup);

    modal.appendChild(top);
    modal.appendChild(canvasWrap);
    modal.appendChild(toolbar);
    backdrop.appendChild(modal);
    shadow.appendChild(backdrop);

    document.documentElement.appendChild(host);
    redraw();
  });
}
