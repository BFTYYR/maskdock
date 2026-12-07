"""Deterministic icon rasterizer: renders extension/icons/logo.svg -> icon{16,32,48,128}.png."""
import base64
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
ICONS_DIR = REPO_ROOT / "extension" / "icons"
SVG_PATH = ICONS_DIR / "logo.svg"
SIZES = (16, 32, 48, 128)


def generate_icons(svg_path: Path = SVG_PATH, out_dir: Path = ICONS_DIR) -> list[Path]:
    svg_bytes = svg_path.read_bytes()
    b64_svg = base64.b64encode(svg_bytes).decode("ascii")
    data_uri = f"data:image/svg+xml;base64,{b64_svg}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 512, "height": 512})
        page.set_content(
            """<!doctype html><html><body style="margin:0;background:transparent">
            <canvas id="c" width="512" height="512"></canvas></body></html>"""
        )
        png_b64 = page.evaluate(
            """async (src) => {
                const img = new Image();
                await new Promise((resolve, reject) => {
                    img.onload = resolve;
                    img.onerror = reject;
                    img.src = src;
                });
                const c = document.getElementById('c');
                const ctx = c.getContext('2d');
                ctx.clearRect(0, 0, 512, 512);
                ctx.drawImage(img, 0, 0, 512, 512);
                return c.toDataURL('image/png').split(',')[1];
            }""",
            data_uri,
        )
        browser.close()

    master = Image.open(io.BytesIO(base64.b64decode(png_b64))).convert("RGBA")
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for size in SIZES:
        resized = master.resize((size, size), Image.Resampling.LANCZOS)
        target = out_dir / f"icon{size}.png"
        resized.save(target, format="PNG", optimize=True)
        written.append(target)
    return written


if __name__ == "__main__":
    try:
        paths = generate_icons()
        for p in paths:
            with Image.open(p) as im:
                print(f"OK {p} size={im.size} bytes={p.stat().st_size}")
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
