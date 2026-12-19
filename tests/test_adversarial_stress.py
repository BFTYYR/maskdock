"""Phase 5 adversarial stress, 260KB Turkish PII round-trip, ReDoS and ephemeral MDK1 license tests."""
from __future__ import annotations

import base64
import json
import random
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import license_issuer as li  # noqa: E402
from sign_license_dev import generate_ephemeral_keypair, sign_license_payload  # noqa: E402


def _build_260kb_payload() -> tuple[str, list[str]]:
    rng = random.Random(42)
    aws_key = "AKIA" + "IOSFODNN7EXAMPLZ"
    openai_key = "sk-" + "proj-Ab3dE5gH7jK9mN1pQ3rS5tU7vW9xY1zA3bC5dE7f"
    gh_token = "ghp_" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
    iban = "TR330006100519786457841326"
    tckn = "10000000146"
    phone = "+90 532 123 45 67"
    card = "4111 1111 1111 1111"
    secrets = [aws_key, openai_key, gh_token, iban, tckn, phone, card]

    head = (
        f'Müşteri raporu 🔒🚀🇹🇷 \u202e \u200b IBAN={iban} TCKN={tckn} TEL={phone}\n'
        f'JSON={{"card": "{card}", "nested": "{{\\"token\\": \\"{openai_key}\\"}}"}}\n'
        f'const cfg = {{ aws: "{aws_key}", gh: "{gh_token}" }};\n'
    )
    words = ["fatura", "rapor", "toplanti", "sunucu", "istemci", "kayit", "modul", "sistem", "deger"]
    lines = [head]
    size = len(head)
    while size < 260 * 1024:
        ln = " ".join(rng.choice(words) for _ in range(18)) + " 2026-12-19 12.500 TL\n"
        lines.append(ln)
        size += len(ln)
    lines.append(f"Son satir: {iban} ve {openai_key}\n")
    return "".join(lines), secrets


def test_260kb_turkish_pii_secret_chunked_roundtrip(engine_page):
    text, secrets = _build_260kb_payload()
    assert len(text) > 250 * 1024

    res = engine_page.evaluate(
        """async (payload) => {
            const r = await import('/extension/engine/redactor.js');
            const a = r.redact(payload, { tokenMode: 'bracket' });
            const b = r.redact(payload, { tokenMode: 'bracket' });
            const restored = r.rehydrate(a.maskedText, a.vaultEntries);
            return {
                chunked: a.stats.chunked,
                durationMs: a.stats.durationMs,
                findingsCount: a.findings.length,
                deterministic: a.maskedText === b.maskedText,
                roundTripExact: restored === payload,
                maskedText: a.maskedText,
            };
        }""",
        text,
    )
    print(f"[STRESS maskdock] 260KB redact: {res['durationMs']} ms (findings={res['findingsCount']})")
    assert res["chunked"] is True
    assert res["findingsCount"] >= 6
    assert res["deterministic"] is True
    assert res["roundTripExact"] is True
    assert res["durationMs"] < 5000, f"260KB redact too slow: {res['durationMs']} ms"
    for s in secrets:
        assert s not in res["maskedText"], f"Raw secret leaked in maskedText (len={len(s)})"


def test_100kb_redos_regex_traps_bounded(engine_page):
    traps = {
        "digits": "4111 " * 20_000,
        "sk_flood": "sk-" + "a" * 100_000,
        "email_dots": ("a." * 25_000) + "@b." + ("c." * 500),
        "json_quotes": ('{"k":"' + "v" * 20 + '"},') * 3_500,
    }
    worst_name = ""
    worst_ms = 0.0
    for name, payload in traps.items():
        res = engine_page.evaluate(
            """async (txt) => {
                const r = await import('/extension/engine/redactor.js');
                const out = r.redact(txt, { tokenMode: 'bracket' });
                return { durationMs: out.stats.durationMs, ok: typeof out.maskedText === 'string' };
            }""",
            payload,
        )
        assert res["ok"] is True
        if res["durationMs"] > worst_ms:
            worst_ms = res["durationMs"]
            worst_name = name
        assert res["durationMs"] < 500, f"MaskDock ReDoS trap {name}: {res['durationMs']} ms"
    print(f"[STRESS maskdock] 100KB ReDoS worst-case ({worst_name}): {worst_ms} ms")


def test_ephemeral_mdk1_license_lifecycle_and_negatives(engine_page):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        verifier_a = base / "verifier_a.js"
        verifier_b = base / "verifier_b.js"
        shutil.copy2(li.VERIFIER, verifier_a)
        shutil.copy2(li.VERIFIER, verifier_b)
        jwk_a = li.keygen_to_dir(base / "keys_a", embed=True, verifier=verifier_a)
        li.keygen_to_dir(base / "keys_b", embed=True, verifier=verifier_b)

        tok_a = li.issue_mdk1("pro", sub="stress-01", seats=2, days=30, key_path=base / "keys_a" / li.MDK1_KEY_NAME, verifier=verifier_a)
        tok_b = li.issue_mdk1("pro", sub="stress-02", seats=2, days=30, key_path=base / "keys_b" / li.MDK1_KEY_NAME, verifier=verifier_b)

        parts = tok_a.split(".")
        tampered_b64 = base64.urlsafe_b64encode(
            json.dumps({"plan": "team", "seats": 999, "sub": "stress-01", "iat": int(time.time()), "exp": None}).encode("utf-8")
        ).rstrip(b"=").decode("ascii")
        tampered = f"{parts[0]}.{tampered_b64}.{parts[2]}"

        priv_exp, pub_exp = generate_ephemeral_keypair()
        expired_tok = sign_license_payload(priv_exp, {"tier": "pro", "exp": int(time.time()) - 120, "seats": 1})

        checks = [
            (tok_a, jwk_a, True),
            ("", jwk_a, False),
            ("MDK1.broken", jwk_a, False),
            ("not-a-token", jwk_a, False),
            ("MDK1.!!!invalid!!!.!!!sig!!!", jwk_a, False),
            (tampered, jwk_a, False),
            (tok_b, jwk_a, False),
            (expired_tok, pub_exp, False),
        ]
        for token, pub_jwk, expected_valid in checks:
            res = engine_page.evaluate(
                """async ({ token, pub_jwk }) => {
                    const m = await import('/extension/engine/license_verifier.js');
                    const r = await m.verifyLicenseToken(token, { publicKeyJwk: pub_jwk });
                    return { valid: r.valid, code: r.code };
                }""",
                {"token": token, "pub_jwk": pub_jwk},
            )
            assert res["valid"] is expected_valid, (token[:16], expected_valid, res)
