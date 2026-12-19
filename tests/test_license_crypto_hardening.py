"""Phase 2: multi-kid key rotation, clock-skew, base64/DoS, and crypto hardening for MaskDock WebCrypto verifier."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import license_issuer as li  # noqa: E402
from sign_license_dev import _b64u  # noqa: E402

NOW = 1_800_000_000
VERIFY_JS = """async ({ token, options }) => {
    const m = await import('/extension/engine/license_verifier.js');
    const r = await m.verifyLicenseToken(token, options);
    return { valid: r.valid, code: r.code || null, tier: r.payload ? r.payload.tier : null };
}"""


def _ephemeral_key():
    key = ec.generate_private_key(ec.SECP256R1())
    nums = key.public_key().public_numbers()
    jwk = {
        "kty": "EC",
        "crv": "P-256",
        "x": _b64u(nums.x.to_bytes(32, "big")),
        "y": _b64u(nums.y.to_bytes(32, "big")),
        "ext": True,
    }
    return key, jwk, li.key_id(jwk)


def _sign_mdk1(key, payload: dict) -> str:
    body = _b64u(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    r, s = decode_dss_signature(key.sign(f"MDK1.{body}".encode("ascii"), ec.ECDSA(hashes.SHA256())))
    return f"MDK1.{body}.{_b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def _payload(kid: str, **over) -> dict:
    data = {"v": 1, "plan": "pro", "sub": "acme-user", "seats": 5, "iat": NOW - 10, "exp": NOW + 3600, "kid": kid}
    data.update(over)
    return data


def _der_sig(r: int, s: int) -> bytes:
    def _enc(val: int) -> bytes:
        raw = val.to_bytes((val.bit_length() + 8) // 8, "big")
        return bytes([0x02, len(raw)]) + raw

    body = _enc(r) + _enc(s)
    return bytes([0x30, len(body)]) + body


def test_multi_kid_rotation_in_chromium_webcrypto(engine_page) -> None:
    k_old, jwk_old, kid_old = _ephemeral_key()
    k_new, jwk_new, kid_new = _ephemeral_key()
    k_rogue, _jwk_rogue, kid_rogue = _ephemeral_key()

    tok_old = _sign_mdk1(k_old, _payload(kid_old))
    tok_new = _sign_mdk1(k_new, _payload(kid_new, plan="team"))
    tok_rogue = _sign_mdk1(k_rogue, _payload(kid_rogue))

    both = {"publicKeys": [jwk_old, jwk_new], "nowSeconds": NOW}
    assert engine_page.evaluate(VERIFY_JS, {"token": tok_old, "options": both}) == {"valid": True, "code": "VALID", "tier": "pro"}
    assert engine_page.evaluate(VERIFY_JS, {"token": tok_new, "options": both}) == {"valid": True, "code": "VALID", "tier": "team"}
    assert engine_page.evaluate(VERIFY_JS, {"token": tok_rogue, "options": both})["code"] == "BAD_SIGNATURE"

    only_new = {"publicKeys": [jwk_new], "nowSeconds": NOW}
    assert engine_page.evaluate(VERIFY_JS, {"token": tok_old, "options": only_new})["code"] == "BAD_SIGNATURE"
    assert engine_page.evaluate(VERIFY_JS, {"token": tok_new, "options": only_new})["code"] == "VALID"


def test_clock_skew_expiry_and_payload_type_matrix(engine_page) -> None:
    key, jwk, kid = _ephemeral_key()
    opts = {"publicKeyJwk": jwk, "nowSeconds": NOW}

    # Exact 1-second expiry boundary.
    exp_tok = _sign_mdk1(key, _payload(kid, iat=NOW - 10, exp=NOW + 5))
    assert engine_page.evaluate(VERIFY_JS, {"token": exp_tok, "options": {**opts, "nowSeconds": NOW + 5}})["code"] == "VALID"
    assert engine_page.evaluate(VERIFY_JS, {"token": exp_tok, "options": {**opts, "nowSeconds": NOW + 6}})["code"] == "EXPIRED"

    # Clock skew: +60s accepted, +3600s rejected as FUTURE_IAT.
    within = _sign_mdk1(key, _payload(kid, iat=NOW + 60, exp=NOW + 3600))
    assert engine_page.evaluate(VERIFY_JS, {"token": within, "options": opts})["code"] == "VALID"
    future = _sign_mdk1(key, _payload(kid, iat=NOW + 3600, exp=NOW + 7200))
    assert engine_page.evaluate(VERIFY_JS, {"token": future, "options": opts})["code"] == "FUTURE_IAT"

    bad_payloads = [
        _payload(kid, exp=NOW - 10),
        _payload(kid, exp=NOW - 11),
        _payload(kid, plan=["pro"]),
        _payload(kid, exp="never"),
        _payload(kid, seats=-1),
        _payload(kid, seats=10**9),
        _payload(kid, sub="user\x00evil"),
        _payload(kid, sub="x" * 300),
    ]
    for bad in bad_payloads:
        res = engine_page.evaluate(VERIFY_JS, {"token": _sign_mdk1(key, bad), "options": opts})
        assert not res["valid"] and res["code"] == "BAD_PAYLOAD", bad


def test_base64_len_mod4_1_der_sig_wrong_curve_and_dos(engine_page) -> None:
    key, jwk, kid = _ephemeral_key()
    opts = {"publicKeyJwk": jwk, "nowSeconds": NOW}

    # Previously threw uncaught DOMException on len % 4 === 1!
    res_mod1 = engine_page.evaluate(VERIFY_JS, {"token": "MDK1.a.b", "options": opts})
    assert res_mod1 == {"valid": False, "code": "BAD_BASE64", "tier": None}

    # Invalid UTF-8 payload signed by valid key.
    bad_utf8_body = _b64u(b"\xff\xfe\x80")
    r, s = decode_dss_signature(key.sign(f"MDK1.{bad_utf8_body}".encode("ascii"), ec.ECDSA(hashes.SHA256())))
    res_utf8 = engine_page.evaluate(
        VERIFY_JS,
        {"token": f"MDK1.{bad_utf8_body}.{_b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}", "options": opts},
    )
    assert res_utf8["code"] == "BAD_PAYLOAD"

    # Truncated, oversized, and DER-encoded signatures.
    tok = _sign_mdk1(key, _payload(kid))
    head, _dot, sig_b64 = tok.rpartition(".")
    raw = li._unb64u(sig_b64)
    ri, si = int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")
    for bad_sig in (raw[:32], raw[:63], raw + b"\x00", _der_sig(ri, si)):
        assert engine_page.evaluate(VERIFY_JS, {"token": f"{head}.{_b64u(bad_sig)}", "options": opts})["code"] == "BAD_SIGNATURE_LENGTH"

    # Bit-flipped signature.
    flipped = bytearray(raw)
    flipped[5] ^= 0x04
    assert engine_page.evaluate(VERIFY_JS, {"token": f"{head}.{_b64u(bytes(flipped))}", "options": opts})["code"] == "BAD_SIGNATURE"

    # Wrong curve (P-384) and RSA JWK rejected cleanly.
    p384_key = ec.generate_private_key(ec.SECP384R1()).public_key().public_numbers()
    p384_jwk = {"kty": "EC", "crv": "P-384", "x": _b64u(p384_key.x.to_bytes(48, "big")), "y": _b64u(p384_key.y.to_bytes(48, "big"))}
    assert engine_page.evaluate(VERIFY_JS, {"token": tok, "options": {"publicKeyJwk": p384_jwk, "nowSeconds": NOW}})["code"] == "KEY_IMPORT_FAILED"
    rsa_jwk = {"kty": "RSA", "n": "AQAB", "e": "AQAB"}
    assert engine_page.evaluate(VERIFY_JS, {"token": tok, "options": {"publicKeyJwk": rsa_jwk, "nowSeconds": NOW}})["code"] == "KEY_IMPORT_FAILED"

    # 256 KB oversized token DoS rejected quickly.
    huge = "MDK1." + ("A" * 262_144) + "." + ("B" * 86)
    t0 = time.perf_counter()
    res_huge = engine_page.evaluate(VERIFY_JS, {"token": huge, "options": opts})
    assert res_huge["code"] == "MALFORMED" and (time.perf_counter() - t0) < 2.0

    # Legacy 2-part token with JSON `null` payload rejected cleanly instead of crashing.
    null_body = _b64u(b"null")
    rn, sn = decode_dss_signature(key.sign(null_body.encode("ascii"), ec.ECDSA(hashes.SHA256())))
    legacy_null = f"{null_body}.{_b64u(rn.to_bytes(32, 'big') + sn.to_bytes(32, 'big'))}"
    assert engine_page.evaluate(VERIFY_JS, {"token": legacy_null, "options": opts})["valid"] is False
