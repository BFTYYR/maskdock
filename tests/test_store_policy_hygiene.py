import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"


def test_manifest_mv3_schema_and_minimal_permissions():
    manifest_path = EXT_DIR / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert data["manifest_version"] == 3
    name = data["name"]
    if name == "__MSG_extName__":
        en_messages = json.loads((EXT_DIR / "_locales" / "en" / "messages.json").read_text(encoding="utf-8"))
        name = en_messages["extName"]["message"]
    assert name == "MaskDock — Local AI Privacy Airlock"
    assert set(data["permissions"]) == {"storage", "activeTab"}

    forbidden_perms = {"<all_urls>", "tabs", "cookies", "history", "webRequest", "declarativeNetRequest"}
    assert forbidden_perms.isdisjoint(set(data["permissions"]))
    assert "<all_urls>" not in data.get("host_permissions", [])
    assert len(data["host_permissions"]) == 7


def test_icons_exist_and_valid_png():
    manifest_path = EXT_DIR / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    for size, rel_path in data["icons"].items():
        icon_file = EXT_DIR / rel_path
        assert icon_file.exists(), f"Missing icon {size}: {rel_path}"
        raw = icon_file.read_bytes()
        assert raw.startswith(b"\x89PNG\r\n\x1a\n")


def test_zero_unsafe_dom_and_eval_in_extension_js():
    js_files = sorted(EXT_DIR.rglob("*.js"))
    assert len(js_files) >= 10

    forbidden = [
        ("innerHTML", re.compile(r"\binnerHTML\b")),
        ("outerHTML", re.compile(r"\bouterHTML\b")),
        ("eval(", re.compile(r"\beval\s*\(")),
        ("new Function", re.compile(r"\bnew\s+Function\s*\(")),
        ("inline onclick", re.compile(r"""\bonclick\s*=""", re.IGNORECASE)),
    ]

    for js_file in js_files:
        text = js_file.read_text(encoding="utf-8")
        for label, pattern in forbidden:
            assert not pattern.search(text), f"Forbidden '{label}' found in {js_file}"


def test_zero_external_network_or_cdn_calls_in_extension():
    js_files = sorted(EXT_DIR.rglob("*.js"))
    # patterns.js contains regexes that match Slack/Discord webhook strings; creem_client.js names the license endpoint, once
    for js_file in js_files:
        if js_file.name == "patterns.js":
            continue
        text = js_file.read_text(encoding="utf-8")
        if js_file.name == "creem_client.js":
            assert text.count("https://") == text.count("https://api.creem.io/v1/client/licenses") == 1
            continue
        assert "https://" not in text, f"External https:// URL found in {js_file}"
        assert "http://" not in text, f"External http:// URL found in {js_file}"
