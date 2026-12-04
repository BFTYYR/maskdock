"""Offline MaskDock license issuer (ECDSA P-256, same format the extension verifies).

  python tools/license_issuer.py keygen              # once: private key to secrets/, public key into the extension
  python tools/license_issuer.py issue --plan pro --count 5
  python tools/license_issuer.py verify <token>
  python tools/license_issuer.py status

The private key is never printed, never committed (secrets/ is git-ignored) and never packaged.
Back the key file up offline: without it no further license can be signed for released builds.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sign_license_dev import _b64u, sign_license_payload  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
VERIFIER = REPO_ROOT / "extension" / "engine" / "license_verifier.js"
DEFAULT_KEY = REPO_ROOT / "secrets" / "maskdock_license_p256.pem"
# Public half of the example key printed (with its private half) in RFC 7515, appendix A.3.
RFC7515_EXAMPLE_X = "f83OJ3D2xF1Bg8vub9tLe1gHMzV76e8Tus9uPHvRVEU"
_JWK_RE = re.compile(r'(DEFAULT_PUBLIC_KEY_JWK = Object\.freeze\(\{.*?\bx: ")([^"]+)(",\s*y: ")([^"]+)(")', re.S)


def _unb64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def embedded_jwk(verifier: Path = VERIFIER) -> dict:
    match = _JWK_RE.search(verifier.read_text(encoding="utf-8"))
    if not match:
        raise ValueError(f"DEFAULT_PUBLIC_KEY_JWK not found in {verifier}")
    return {"kty": "EC", "crv": "P-256", "x": match.group(2), "y": match.group(4), "ext": True}


def fingerprint(jwk: dict) -> str:
    return hashlib.sha256(_unb64u(jwk["x"]) + _unb64u(jwk["y"])).hexdigest()[:16]


def public_jwk(private_key) -> dict:
    numbers = private_key.public_key().public_numbers()
    return {"kty": "EC", "crv": "P-256", "x": _b64u(numbers.x.to_bytes(32, "big")),
            "y": _b64u(numbers.y.to_bytes(32, "big")), "ext": True}


def load_key(path: Path):
    return serialization.load_pem_private_key(Path(path).read_bytes(), password=None)


def keygen(key_path: Path = DEFAULT_KEY, verifier: Path = VERIFIER) -> dict:
    key_path = Path(key_path).resolve()
    if key_path.is_relative_to(REPO_ROOT) and not key_path.is_relative_to(REPO_ROOT / "secrets"):
        raise ValueError("inside the repository the private key may only live under secrets/")
    if key_path.exists():
        raise FileExistsError(f"{key_path} exists; refusing to overwrite a license key")
    embedded_jwk(verifier)  # fail before writing anything
    private_key = ec.generate_private_key(ec.SECP256R1())
    pem = private_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
    key_path.parent.mkdir(parents=True, exist_ok=True)
    handle = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "wb") as out:
        out.write(pem)
    jwk = public_jwk(private_key)
    raw = verifier.read_bytes().decode("utf-8")
    updated = _JWK_RE.sub(lambda m: m.group(1) + jwk["x"] + m.group(3) + jwk["y"] + m.group(5), raw, count=1)
    verifier.write_bytes(updated.encode("utf-8"))
    return jwk


def issue(plan: str, count: int, *, days: int = 36500, seats: int = 1,
          key_path: Path = DEFAULT_KEY, verifier: Path = VERIFIER, now: int | None = None) -> list[str]:
    if count < 1 or seats < 1 or days < 1:
        raise ValueError("count, seats and days must be at least 1")
    private_key = load_key(key_path)
    if fingerprint(public_jwk(private_key)) != fingerprint(embedded_jwk(verifier)):
        raise ValueError("this private key does not match the public key embedded in the extension")
    issued = int(time.time()) if now is None else now
    return [sign_license_payload(private_key, {"tier": plan, "seats": seats, "iat": issued,
                                               "exp": issued + days * 86400, "sub": f"MD-{uuid.uuid4().hex}"})
            for _ in range(count)]


def verify(token: str, verifier: Path = VERIFIER, now: int | None = None) -> dict | None:
    """The payload when the signature matches the embedded key and the license is live, else None."""
    jwk = embedded_jwk(verifier)
    key = ec.EllipticCurvePublicNumbers(int.from_bytes(_unb64u(jwk["x"]), "big"),
                                        int.from_bytes(_unb64u(jwk["y"]), "big"), ec.SECP256R1()).public_key()
    try:
        payload_b64, signature_b64 = token.strip().split(".")
        signature = _unb64u(signature_b64)
        if len(signature) != 64:
            return None
        der = encode_dss_signature(int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big"))
        key.verify(der, payload_b64.encode("ascii"), ec.ECDSA(hashes.SHA256()))
        payload = json.loads(_unb64u(payload_b64))
    except (ValueError, InvalidSignature):
        return None
    return payload if payload.get("exp", 0) > (int(time.time()) if now is None else now) else None


def status(key_path: Path = DEFAULT_KEY, verifier: Path = VERIFIER) -> str:
    jwk = embedded_jwk(verifier)
    lines = [f"embedded public key fingerprint: {fingerprint(jwk)}"]
    if jwk["x"] == RFC7515_EXAMPLE_X:
        lines.append("UNSAFE: this is the public RFC 7515 example key; anyone can sign licenses. Run keygen.")
    if not Path(key_path).exists():
        lines.append(f"no private key at {key_path}")
    else:
        same = fingerprint(public_jwk(load_key(key_path))) == fingerprint(jwk)
        lines.append("local private key MATCHES the extension" if same else "local private key does NOT match")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MaskDock offline license issuer")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("keygen", "status"):
        sub.add_parser(name).add_argument("--key", type=Path, default=DEFAULT_KEY)
    make = sub.add_parser("issue")
    make.add_argument("--plan", choices=("pro", "team"), default="pro")
    make.add_argument("--count", type=int, default=1)
    make.add_argument("--days", type=int, default=36500)
    make.add_argument("--seats", type=int, default=1)
    make.add_argument("--key", type=Path, default=DEFAULT_KEY)
    sub.add_parser("verify").add_argument("token")
    args = parser.parse_args(argv)
    try:
        if args.command == "keygen":
            jwk = keygen(args.key)
            print(f"private key written to {args.key} (not shown). Back it up offline.")
            print(f"extension public key updated, fingerprint {fingerprint(jwk)}")
        elif args.command == "status":
            print(status(args.key))
        elif args.command == "issue":
            print("\n".join(issue(args.plan, args.count, days=args.days, seats=args.seats, key_path=args.key)))
        else:
            payload = verify(args.token)
            print(json.dumps(payload) if payload else "INVALID")
            return 0 if payload else 1
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
