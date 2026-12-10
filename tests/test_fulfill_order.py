"""tools/fulfill_order.py: one Creem order in, one signed license and a TR + EN delivery message out, all offline."""
import json
import re
import shutil
import socket
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import fulfill_order as fo  # noqa: E402
import license_issuer as li  # noqa: E402

TOKEN = re.compile(r"MDK1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
BUYER = "buyer.name@example.com"


@pytest.fixture()
def ephemeral(tmp_path):
    verifier = tmp_path / "license_verifier.js"
    shutil.copy2(li.VERIFIER, verifier)
    jwk = li.keygen_to_dir(tmp_path / "keys", embed=True, verifier=verifier)
    return verifier, tmp_path / "keys" / li.MDK1_KEY_NAME, jwk


def test_fulfilled_license_is_valid_in_chromium_and_message_is_bilingual(ephemeral, engine_page, tmp_path, monkeypatch):
    verifier, pem, jwk = ephemeral

    def no_network(*_args, **_kwargs):
        raise AssertionError("fulfill_order must not open a network connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    message_file = fo.fulfill(key_path=pem, email=BUYER, plan="team", order_id="ord_2026-0001", seats=5, out_dir=tmp_path / "out", verifier=verifier)
    text = message_file.read_text(encoding="utf-8")
    assert "=== TÜRKÇE ===" in text and "=== ENGLISH ===" in text
    assert "Lisans ve Pro" in text and "License & Pro" in text and "ord_2026-0001" in text
    tokens = TOKEN.findall(text)
    assert len(tokens) == 2 and tokens[0] == tokens[1]
    payload = json.loads(li._unb64u(tokens[0].split(".")[1]))
    assert payload["plan"] == "team" and payload["seats"] == 5 and payload["sub"] == "creem-ord_2026-0001" and payload["exp"] is None
    assert BUYER not in text and "buyer" not in json.dumps(payload)
    verdict = engine_page.evaluate(
        """async ({ token, jwk }) => {
            const m = await import('/extension/engine/license_verifier.js');
            const r = await m.verifyLicenseToken(token, { publicKeyJwk: jwk });
            return { valid: r.valid, code: r.code, plan: r.payload.plan, seats: r.payload.seats };
        }""",
        {"token": tokens[0], "jwk": jwk},
    )
    assert verdict == {"valid": True, "code": "VALID", "plan": "team", "seats": 5}


def test_a_finite_license_says_so_and_expires(ephemeral, tmp_path):
    verifier, pem, _jwk = ephemeral
    target = fo.fulfill(key_path=pem, email=BUYER, plan="pro", order_id="ord_yearly", seats=1, out_dir=tmp_path / "out", days=365, verifier=verifier)
    text = target.read_text(encoding="utf-8")
    assert "365 gün geçerli" in text and "valid 365 days" in text
    token = TOKEN.search(text).group(0)
    payload = li.verify_mdk1(token, verifier)
    assert payload["exp"] - payload["iat"] == 365 * 86400
    assert li.verify_mdk1(token, verifier, now=payload["exp"] + 1) is None


def test_repo_paths_are_refused_for_the_key_and_for_the_output(ephemeral, tmp_path, capsys):
    verifier, pem, _jwk = ephemeral
    common = {"email": BUYER, "plan": "pro", "order_id": "ord_refused", "seats": 1}
    with pytest.raises(ValueError, match="private key path"):
        fo.fulfill(key_path=REPO_ROOT / "secrets" / "maskdock_license_p256.pem", out_dir=tmp_path / "out", verifier=verifier, **common)
    with pytest.raises(ValueError, match="output folder"):
        fo.fulfill(key_path=pem, out_dir=REPO_ROOT / "dist" / "orders", verifier=verifier, **common)
    assert not (REPO_ROOT / "dist" / "orders").exists()
    for flag_args in (["--key-path", str(REPO_ROOT / "keys" / "a.pem"), "--out-dir", str(tmp_path / "o")],
                      ["--key-path", str(pem), "--out-dir", str(REPO_ROOT / "orders")]):
        assert fo.main([*flag_args, "--email", BUYER, "--order-id", "ord_cli"]) == 1
    assert "inside the repository" in capsys.readouterr().err
    assert not (REPO_ROOT / "orders").exists()


def test_bad_input_and_foreign_keys_are_refused_and_nothing_is_overwritten(ephemeral, tmp_path):
    verifier, pem, _jwk = ephemeral
    base = {"key_path": pem, "plan": "pro", "seats": 1, "out_dir": tmp_path / "out", "verifier": verifier}
    with pytest.raises(ValueError, match="--email"):
        fo.fulfill(email="not-an-email", order_id="ord_ok", **base)
    with pytest.raises(ValueError, match="--order-id"):
        fo.fulfill(email=BUYER, order_id="../../escape", **base)
    first = fo.fulfill(email=BUYER, order_id="ord_once", **base)
    with pytest.raises(FileExistsError):
        fo.fulfill(email=BUYER, order_id="ord_once", **base)
    assert first.is_file()
    stranger = tmp_path / "stranger"
    li.keygen_to_dir(stranger)
    with pytest.raises(ValueError, match="does not match"):
        fo.fulfill(key_path=stranger / li.MDK1_KEY_NAME, email=BUYER, order_id="ord_wrong_key", plan="pro", seats=1, out_dir=tmp_path / "out", verifier=verifier)
    assert not (tmp_path / "out" / "maskdock_order_ord_wrong_key.txt").exists()


def test_store_kit_explains_every_permission_host_and_the_exact_csp():
    kit = (REPO_ROOT / "docs" / "STORE_SUBMISSION_KIT.md").read_text(encoding="utf-8")
    manifest = json.loads((REPO_ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    for permission in manifest["permissions"]:
        assert f"`{permission}`" in kit, permission
    for host in manifest["host_permissions"]:
        assert re.sub(r"^https://|/\*$", "", host) in kit, host
    assert "optional_host_permissions" in kit and manifest["content_security_policy"]["extension_pages"] in kit
    for command in ("build_store_bundles.py", "maskdock_chrome_mv3.zip", "maskdock_edge_mv3.zip", "maskdock_firefox_mv3.zip", "SHA256SUMS.txt"):
        assert command in kit, command
    assert "## Short description" in kit and "### Türkçe" in kit and "### English" in kit
