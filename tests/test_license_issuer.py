import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import license_issuer as li  # noqa: E402


def test_keygen_issue_verify_and_extension_unlock(tmp_path, engine_page):
    verifier = tmp_path / "license_verifier.js"
    shutil.copy2(li.VERIFIER, verifier)
    key = tmp_path / "license.pem"
    jwk = li.keygen(key, verifier)
    assert li.embedded_jwk(verifier) == jwk
    assert "MATCHES" in li.status(key, verifier) and "UNSAFE" not in li.status(key, verifier)

    tokens = li.issue("pro", 3, key_path=key, verifier=verifier)
    payloads = [li.verify(token, verifier) for token in tokens]
    assert len({p["sub"] for p in payloads}) == 3 and all(p["tier"] == "pro" for p in payloads)
    _body, signature = tokens[0].split(".")
    assert li.verify(f"{tokens[1].split('.')[0]}.{signature}", verifier) is None
    assert li.verify(tokens[0], verifier, now=payloads[0]["exp"] + 1) is None

    result = engine_page.evaluate(
        """async ({ token, jwk }) => {
            const e = await import('/extension/engine/entitlements.js');
            const record = { proLicense: { source: 'ecdsa', token } };
            const mine = await e.resolveEntitlements(record, { publicKeyJwk: jwk });
            const other = await e.resolveEntitlements(record);
            return { mine: mine.isPro, source: mine.source, other: other.isPro };
        }""",
        {"token": tokens[0], "jwk": jwk},
    )
    assert result == {"mine": True, "source": "ecdsa", "other": False}


def test_keygen_never_overwrites_or_writes_into_tracked_folders(tmp_path):
    verifier = tmp_path / "license_verifier.js"
    shutil.copy2(li.VERIFIER, verifier)
    li.keygen(tmp_path / "license.pem", verifier)
    with pytest.raises(FileExistsError):
        li.keygen(tmp_path / "license.pem", verifier)
    with pytest.raises(ValueError):
        li.keygen(REPO_ROOT / "extension" / "license.pem", verifier)
    assert not (REPO_ROOT / "extension" / "license.pem").exists()


def test_issue_refuses_a_key_the_extension_would_reject(tmp_path):
    verifier = tmp_path / "license_verifier.js"
    shutil.copy2(li.VERIFIER, verifier)
    li.keygen(tmp_path / "a.pem", verifier)
    shutil.copy2(li.VERIFIER, verifier)
    with pytest.raises(ValueError) as refused:
        li.issue("pro", 1, key_path=tmp_path / "a.pem", verifier=verifier)
    assert str(refused.value)
