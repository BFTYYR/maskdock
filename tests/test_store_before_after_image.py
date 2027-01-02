"""First store image (before / after): real engine output, exact store size, opaque, readable at half size, nothing overflows."""
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import generate_store_assets as assets  # noqa: E402

IMAGE = ROOT / "docs" / "store_assets" / "maskdock_v1.2.1_before_after_1280x800.png"

GEOMETRY = """() => {
  const boxes = [...document.querySelectorAll('.brand, h1, .sub, h2, pre, footer span')].map((el) => {
    const range = document.createRange(); range.selectNodeContents(el);
    const r = range.getBoundingClientRect(), home = el.closest('header, section, footer').getBoundingClientRect();
    return { text: el.textContent.slice(0, 40), l: r.left, t: r.top, r: r.right, b: r.bottom, size: parseFloat(getComputedStyle(el).fontSize),
             inside: r.left >= home.left + 24 && r.right <= home.right - 24 && r.top >= home.top && r.bottom <= home.bottom };
  });
  const lines = [...document.querySelectorAll('pre')].map((p) => Math.round(p.getBoundingClientRect().height / parseFloat(getComputedStyle(p).lineHeight)));
  return { boxes, lines, scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight] };
}"""


@pytest.fixture(scope="module")
def slide(playwright_browser):
    html = assets.before_after_html(playwright_browser)
    page = playwright_browser.new_page(viewport={"width": 1280, "height": 800})
    page.set_content(html, wait_until="load")
    yield html, page.evaluate(GEOMETRY)
    page.close()


def test_right_panel_is_what_the_shipped_engine_returns(playwright_browser, slide):
    result = assets.mask_with_engine(playwright_browser, assets.SAMPLE_PROMPT)
    kinds = sorted(token.strip("[]") for token in result["vaultEntries"])
    assert kinds == ["MD_EMAIL_01", "MD_IBAN_01", "MD_OPENAI_KEY_01"]
    after = slide[0].split('class="after"')[1]
    for token, value in result["vaultEntries"].items():
        assert token in after
        assert value not in after


def test_text_is_large_and_neither_overflows_nor_overlaps(slide):
    layout = slide[1]
    assert layout["scroll"] == [1280, 800]
    assert layout["lines"] == [4, 4]
    assert [b["text"] for b in layout["boxes"] if not b["inside"]] == []
    headline = next(b for b in layout["boxes"] if b["text"].startswith("Stop Leaking"))
    assert headline["size"] >= 42
    assert min(b["size"] for b in layout["boxes"]) >= 24  # still 12 px when the store shows the image at 640x400
    boxes = layout["boxes"]
    crossing = [(a["text"], b["text"]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
                if a["l"] < b["r"] and b["l"] < a["r"] and a["t"] < b["b"] - 1 and b["t"] < a["b"] - 1]
    assert crossing == []


def test_committed_image_is_opaque_full_bleed_with_two_different_panels():
    with Image.open(IMAGE) as image:
        assert image.format == "PNG"
        assert image.size == (1280, 800)
        assert image.convert("RGBA").getchannel("A").getextrema() == (255, 255)
        rgb = image.convert("RGB")
    left, right = (ImageStat.Stat(rgb.crop(box)).mean for box in ((0, 250, 640, 700), (640, 250, 1280, 700)))
    grey = [0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2] for p in (left, right)]
    assert abs(grey[0] - grey[1]) >= 12
    assert left[0] > left[1] + 12  # red accent
    assert right[1] > right[0]  # green accent
    for corner in ((0, 0), (1279, 0), (0, 799), (1279, 799)):
        assert rgb.getpixel(corner) == (11, 17, 32)  # page colour reaches every edge
