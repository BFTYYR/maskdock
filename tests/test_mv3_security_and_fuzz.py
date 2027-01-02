"""Phase 3: MV3 least-privilege/trust-boundary audit and 100-case deterministic fuzz suite."""
from __future__ import annotations

import json
import random
import re
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"


def _make_tckn(rng: random.Random) -> str:
    digits = [rng.randint(1, 9)] + [rng.randint(0, 9) for _ in range(8)]
    odd = sum(digits[0:9:2])
    even = sum(digits[1:8:2])
    d10 = ((odd * 7 - even) % 10 + 10) % 10
    d11 = (sum(digits) + d10) % 10
    return "".join(str(x) for x in (*digits, d10, d11))


def _make_tr_iban(rng: random.Random) -> str:
    bban = "000610051978" + "".join(str(rng.randint(0, 9)) for _ in range(10))
    rearranged = bban + "TR00"
    rem = 0
    for ch in rearranged:
        if ch.isdigit():
            rem = (rem * 10 + (ord(ch) - 48)) % 97
        else:
            val = ord(ch) - 55
            rem = (rem * 10 + val // 10) % 97
            rem = (rem * 10 + val % 10) % 97
    return f"TR{98 - rem:02d}{bban}"


def test_mv3_manifest_csp_and_static_script_hygiene() -> None:
    manifest = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 3
    assert set(manifest["permissions"]) <= {"storage", "activeTab"}
    csp = manifest["content_security_policy"]["extension_pages"]
    for required in ("script-src 'self'", "style-src 'self'", "connect-src https://api.creem.io", "object-src 'none'", "base-uri 'none'"):
        assert required in csp, required
    assert "unsafe-eval" not in csp and "unsafe-inline" not in csp

    forbidden = (
        re.compile(r"\binnerHTML\b"),
        re.compile(r"\bouterHTML\b"),
        re.compile(r"\beval\s*\("),
        re.compile(r"\bnew\s+Function\s*\("),
        re.compile(r"\bdocument\.write\s*\("),
    )
    for js_file in sorted(EXT_DIR.rglob("*.js")):
        text = js_file.read_text(encoding="utf-8")
        for pat in forbidden:
            assert not pat.search(text), f"{pat.pattern} in {js_file}"

    # Wildcard postMessage("*", ...) removed from direct window.postMessage calls.
    for name in ("content.js", "network_airlock.js"):
        src = (EXT_DIR / name).read_text(encoding="utf-8")
        assert '}, "*");' not in src, name


def test_background_on_message_trust_boundary(engine_page) -> None:
    result = engine_page.evaluate(
        """async () => {
            const listeners = [];
            const sessionData = {};
            globalThis.chrome = {
                runtime: {
                    id: "trusted-ext-id",
                    onInstalled: { addListener() {} },
                    onMessage: { addListener(fn) { listeners.push(fn); } },
                    getManifest() { return { version: "1.2.1" }; },
                },
                storage: {
                    session: {
                        setAccessLevel() { return Promise.resolve(); },
                        get(k) { return Promise.resolve({ [k]: sessionData[k] }); },
                        set(obj) { Object.assign(sessionData, obj); return Promise.resolve(); },
                        remove(k) { delete sessionData[k]; return Promise.resolve(); },
                    },
                    local: { get() { return Promise.resolve({}); }, set() { return Promise.resolve(); } },
                },
                tabs: { onRemoved: { addListener() {} } },
                action: { setBadgeText() { return Promise.resolve(); }, setBadgeBackgroundColor() { return Promise.resolve(); } },
            };
            await import('/extension/background.js');
            const dispatch = (msg, sender) => new Promise((resolve) => {
                const keepOpen = listeners[0](msg, sender, resolve);
                if (keepOpen === false) return;
            });

            // 1) Untrusted extension sender.id rejected.
            const badSender = await dispatch({ type: "GET_STATS" }, { id: "evil-ext-id" });

            // 2) Content script sender cannot call privileged actions.
            const privChecks = {};
            for (const act of ["SAVE_ECDSA_LICENSE", "LIST_VAULT_TOKENS", "REVEAL_SINGLE_TOKEN", "CLEAR_VAULT", "GET_RECEIPT_DATA"]) {
                privChecks[act] = await dispatch({ type: act, tabId: 99 }, { id: "trusted-ext-id", tab: { id: 1 } });
            }

            // 3) Content script cannot spoof message.tabId to pollute or read another tab's vault.
            const maskTab1 = await dispatch(
                { type: "MASK_TEXT", tabId: 2, text: "KEY=" + "sk-" + "proj-" + "AbCdEfGhIjKlMnOpQrStUvWxYz1234" },
                { id: "trusted-ext-id", tab: { id: 1 } },
            );
            const tab1Stats = await dispatch({ type: "GET_STATS", tabId: 1 }, { id: "trusted-ext-id" });
            const tab2Stats = await dispatch({ type: "GET_STATS", tabId: 2 }, { id: "trusted-ext-id" });

            return { badSender, privChecks, maskOk: maskTab1.ok, tab1Stats, tab2Stats };
        }"""
    )
    assert result["badSender"]["ok"] is False and "Untrusted" in result["badSender"]["error"]
    for act, res in result["privChecks"].items():
        assert res["ok"] is False and "Privileged" in res["error"], (act, res)
    assert result["maskOk"] is True
    assert result["tab1Stats"]["tokenCount"] >= 1
    assert result["tab2Stats"]["tokenCount"] == 0


def test_seeded_100_case_roundtrip_fuzz_with_tr_diacritics_rtl_and_emoji(engine_page) -> None:
    rng = random.Random(20261219)
    diacritics = "ğüşıöçĞÜŞİÖÇ"
    rtl_marks = ["\u200f", "\u202b", "\u202c"]
    emojis = ["🛡️", "🔒", "🚀", "🇹🇷"]
    cases: list[str] = []

    for i in range(100):
        tckn = _make_tckn(rng)
        iban = _make_tr_iban(rng)
        phone = f"+90 5{rng.randint(30, 59)} {rng.randint(100, 999)} {rng.randint(10, 99)} {rng.randint(10, 99)}"
        email = f"musteri.{i}@ornek-kurum.com.tr"
        api_tok = "sk-" + "proj-" + "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789") for _ in range(28))
        aws_tok = "AKIA" + "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(16))
        deco = f"{rng.choice(emojis)} {diacritics} {rng.choice(rtl_marks)}"
        style = i % 4
        if style == 0:
            text = f'{{"user":"{diacritics}","tckn":"{tckn}","iban":"{iban}","phone":"{phone}","email":"{email}","key":"{api_tok}"}} {deco}'
        elif style == 1:
            text = f"user: {diacritics}\ntckn: {tckn}\niban: {iban}\nTEL={phone}\nmail: {email}\naws: {aws_tok}\nnote: {deco}\n"
        elif style == 2:
            text = f"SELECT * FROM musteriler WHERE tckn='{tckn}' AND email='{email}'; -- {deco} {iban} {phone} {api_tok}"
        else:
            text = f"```markdown\n# Rapor {i} {deco}\n- IBAN: {iban}\n- Tel: {phone}\n- Mail: {email}\n- Token: {aws_tok}\n- TCKN: {tckn}\n```"
        cases.append(text)

    t0 = time.perf_counter()
    report = engine_page.evaluate(
        """async (cases) => {
            const { redact, rehydrate } = await import('/extension/engine/redactor.js');
            const failures = [];
            for (let i = 0; i < cases.length; i++) {
                const input = cases[i];
                const state = { valueToToken: {}, tokenToValue: {}, counters: {} };
                const res = redact(input, { mode: "standard", sessionState: state });
                const restored = rehydrate(res.maskedText, state.tokenToValue);
                if (restored !== input) {
                    failures.push({ index: i, lenIn: input.length, lenOut: restored.length, findings: res.findings.length });
                }
            }
            return { total: cases.length, failures };
        }""",
        cases,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert report["total"] == 100
    assert report["failures"] == [], report["failures"][:5]
    assert elapsed_ms < 10_000, f"fuzz too slow: {elapsed_ms:.1f}ms"
