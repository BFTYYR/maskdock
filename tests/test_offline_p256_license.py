"""MDK1 offline licenses: signed by tools/license_issuer.py with a throwaway key, verified by the extension's WebCrypto code in Chromium."""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import license_issuer as li  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature  # noqa: E402
from sign_license_dev import _b64u  # noqa: E402

VERIFY_JS = """async ({ token, jwk, now }) => {
    const m = await import('/extension/engine/license_verifier.js');
    const r = await m.verifyLicenseToken(token, { publicKeyJwk: jwk, nowSeconds: now });
    return { valid: r.valid, code: r.code || null, tier: r.payload ? r.payload.tier : null };
}"""


@pytest.fixture()
def ephemeral(tmp_path):
    """(verifier copy that trusts a throwaway key, that key's PEM path, its public JWK); nothing here is inside the repository."""
    verifier = tmp_path / "license_verifier.js"
    shutil.copy2(li.VERIFIER, verifier)
    jwk = li.keygen_to_dir(tmp_path / "keys", embed=True, verifier=verifier)
    return verifier, tmp_path / "keys" / li.MDK1_KEY_NAME, jwk


def _flip_bit(text: str) -> str:
    raw = bytearray(li._unb64u(text))
    raw[len(raw) // 2] ^= 0x01
    return _b64u(bytes(raw))


def _resign(pem: Path, payload: dict) -> str:
    key = li.load_key(pem)
    body = _b64u(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    r, s = decode_dss_signature(key.sign(f"MDK1.{body}".encode("ascii"), ec.ECDSA(hashes.SHA256())))
    return f"MDK1.{body}.{_b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def test_python_issued_license_is_valid_in_chromium_webcrypto(ephemeral, engine_page):
    verifier, pem, jwk = ephemeral
    token = li.issue_mdk1("pro", seats=3, key_path=pem, verifier=verifier)
    assert token.startswith("MDK1.") and token.count(".") == 2
    payload = li.verify_mdk1(token, verifier)
    assert payload["v"] == 1 and payload["plan"] == "pro" and payload["seats"] == 3 and payload["kid"] == li.key_id(jwk)
    assert engine_page.evaluate(VERIFY_JS, {"token": token, "jwk": jwk, "now": None}) == {"valid": True, "code": "VALID", "tier": "pro"}
    team = li.issue_mdk1("team", days=None, key_path=pem, verifier=verifier)
    assert li.verify_mdk1(team, verifier)["exp"] is None
    assert engine_page.evaluate(VERIFY_JS, {"token": team, "jwk": jwk, "now": None}) == {"valid": True, "code": "VALID", "tier": "team"}


def test_five_attacks_are_rejected_with_stable_codes_in_both_languages(ephemeral, engine_page, tmp_path):
    verifier, pem, jwk = ephemeral
    now = int(time.time())
    token = li.issue_mdk1("pro", key_path=pem, verifier=verifier, now=now)
    prefix, body, signature = token.split(".")
    other_verifier = tmp_path / "other_verifier.js"
    shutil.copy2(li.VERIFIER, other_verifier)
    other_jwk = li.keygen_to_dir(tmp_path / "other_keys", embed=True, verifier=other_verifier)
    expired = li.issue_mdk1("pro", days=1, key_path=pem, verifier=verifier, now=now - 10 * 86400)
    cases = {
        "payload_bit": (f"{prefix}.{_flip_bit(body)}.{signature}", jwk, "BAD_SIGNATURE"),
        "signature_bit": (f"{prefix}.{body}.{_flip_bit(signature)}", jwk, "BAD_SIGNATURE"),
        "expired": (expired, jwk, "EXPIRED"),
        "wrong_public_key": (token, other_jwk, "BAD_SIGNATURE"),
        "malformed": (f"{prefix}.{body}", jwk, "MALFORMED"),
        "not_base64": (f"{prefix}.{body}.@@@", jwk, "BAD_BASE64"),
        "short_signature": (f"{prefix}.{body}.{signature[:20]}", jwk, "BAD_SIGNATURE_LENGTH"),
        "wrong_kid": (_resign(pem, {**json.loads(li._unb64u(body)), "kid": "0" * 16}), jwk, "KID_MISMATCH"),
        "bad_plan": (_resign(pem, {**json.loads(li._unb64u(body)), "plan": "root"}), jwk, "BAD_PAYLOAD"),
    }
    for name, (candidate, key, code) in cases.items():
        verdict = engine_page.evaluate(VERIFY_JS, {"token": candidate, "jwk": key, "now": None})
        assert verdict == {"valid": False, "code": code, "tier": None}, name
        if key is jwk:
            assert li.verify_mdk1(candidate, verifier) is None, name
    assert li.verify_mdk1(token, other_verifier) is None


def test_mdk1_license_unlocks_pro_entitlements(ephemeral, engine_page):
    verifier, pem, jwk = ephemeral
    token = li.issue_mdk1("team", key_path=pem, verifier=verifier)
    result = engine_page.evaluate(
        """async ({ token, jwk }) => {
            const e = await import('/extension/engine/entitlements.js');
            const record = { proLicense: { source: 'ecdsa', token } };
            const mine = await e.resolveEntitlements(record, { publicKeyJwk: jwk });
            const other = await e.resolveEntitlements(record);
            return { mine: mine.isPro, tier: mine.tier, other: other.isPro };
        }""",
        {"token": token, "jwk": jwk},
    )
    assert result == {"mine": True, "tier": "team", "other": False}


def test_keygen_refuses_every_location_inside_the_repository(tmp_path, capsys):
    for inside in (REPO_ROOT / "extension" / "keys", REPO_ROOT / "secrets" / "keys", REPO_ROOT / "keys", REPO_ROOT):
        with pytest.raises(ValueError, match="inside the repository"):
            li.keygen_to_dir(inside)
        assert li.main(["keygen", "--out-dir", str(inside)]) == 1
    assert "inside the repository" in capsys.readouterr().err
    with pytest.raises(ValueError, match="inside the repository"):
        li.keygen(REPO_ROOT / "secrets" / "license.pem", tmp_path / "license_verifier.js")
    outside = li.keygen_to_dir(tmp_path / "keys")
    assert outside["kty"] == "EC"
    with pytest.raises(FileExistsError):
        li.keygen_to_dir(tmp_path / "keys")
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True, check=True, timeout=30).stdout.splitlines()
    assert not [name for name in tracked if name.endswith((".pem", ".key", ".p8"))]
