"""Offline MaskDock license issuer (ECDSA P-256, same format the extension verifies).

  python tools/license_issuer.py keygen --out-dir <folder outside the repo> [--embed]   # once: private key + public JWK
  python tools/license_issuer.py issue --key <that pem> --plan pro --count 5            # MDK1.<payload>.<signature>
  python tools/license_issuer.py verify <token>
  python tools/license_issuer.py status --key <that pem>

The private key is never printed, never written inside the repository (keygen refuses) and never packaged.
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
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sign_license_dev import _b64u, sign_license_payload

REPO_ROOT = Path(__file__).resolve().parent.parent
VERIFIER = REPO_ROOT / "extension" / "engine" / "license_verifier.js"
DEFAULT_KEY = REPO_ROOT / "secrets" / "maskdock_license_p256.pem"
# Public half of the example key printed (with its private half) in RFC 7515, appendix A.3.
RFC7515_EXAMPLE_X = "f83OJ3D2xF1Bg8vub9tLe1gHMzV76e8Tus9uPHvRVEU"
_JWK_RE = re.compile(r'(DEFAULT_PUBLIC_KEY_JWK = Object\.freeze\(\{.*?\bx: ")([^"]+)(",\s*y: ")([^"]+)(")', re.DOTALL)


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
    if key_path.is_relative_to(REPO_ROOT):
        raise ValueError("refusing to write a private key inside the repository; pick a folder outside it")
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


MDK1_PREFIX = "MDK1."
MDK1_KEY_NAME = "maskdock_license_p256.pem"
MDK1_JWK_NAME = "public_key.jwk.json"


def key_id(jwk: dict) -> str:
    """The `kid` of a public key: the first 16 hex digits of SHA-256(x || y), computed the same way in the extension."""
    return fingerprint(jwk)


def keygen_to_dir(out_dir: Path, *, embed: bool = False, verifier: Path = VERIFIER) -> dict:
    """Write a fresh private key (PEM) and its public JWK into `out_dir`, a folder outside the repository.

    With `embed` the public half also replaces the key the extension trusts.
    """
    out_dir = Path(out_dir).resolve()
    if out_dir == REPO_ROOT or out_dir.is_relative_to(REPO_ROOT):
        raise ValueError("refusing to write a private key inside the repository; pass an --out-dir outside it")
    key_path, jwk_path = out_dir / MDK1_KEY_NAME, out_dir / MDK1_JWK_NAME
    if key_path.exists() or jwk_path.exists():
        raise FileExistsError(f"{out_dir} already holds a license key; refusing to overwrite it")
    if embed:
        embedded_jwk(verifier)  # fail before writing anything
    private_key = ec.generate_private_key(ec.SECP256R1())
    out_dir.mkdir(parents=True, exist_ok=True)
    pem = private_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    handle = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "wb") as out:
        out.write(pem)
    jwk = public_jwk(private_key)
    jwk_path.write_text(json.dumps(jwk, indent=2) + "\n", encoding="utf-8")
    if embed:
        raw = Path(verifier).read_bytes().decode("utf-8")
        updated = _JWK_RE.sub(lambda m: m.group(1) + jwk["x"] + m.group(3) + jwk["y"] + m.group(5), raw, count=1)
        Path(verifier).write_bytes(updated.encode("utf-8"))
    return jwk


def issue_mdk1(plan: str, *, sub: str | None = None, seats: int = 1, days: int | None = 365, key_path: Path = DEFAULT_KEY,
               verifier: Path = VERIFIER, now: int | None = None) -> str:
    """One `MDK1.<payload>.<signature>` license; `days=None` issues a license without an expiry."""
    if plan not in ("pro", "team"):
        raise ValueError("plan must be pro or team")
    if seats < 1 or (days is not None and days < 1):
        raise ValueError("seats and days must be at least 1")
    private_key = load_key(key_path)
    jwk = public_jwk(private_key)
    if fingerprint(jwk) != fingerprint(embedded_jwk(verifier)):
        raise ValueError("this private key does not match the public key embedded in the extension")
    issued = int(time.time()) if now is None else now
    payload = {"v": 1, "plan": plan, "kid": key_id(jwk), "sub": sub or f"MD-{uuid.uuid4().hex}", "iat": issued,
               "exp": None if days is None else issued + days * 86400, "seats": seats}
    body = _b64u(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    der = private_key.sign(f"MDK1.{body}".encode("ascii"), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    return f"MDK1.{body}.{_b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def verify_mdk1(token: str, verifier: Path = VERIFIER, now: int | None = None) -> dict | None:
    """The payload of a live, correctly signed MDK1 license for the embedded key, else None."""
    jwk = embedded_jwk(verifier)
    key = ec.EllipticCurvePublicNumbers(int.from_bytes(_unb64u(jwk["x"]), "big"), int.from_bytes(_unb64u(jwk["y"]), "big"),
                                        ec.SECP256R1()).public_key()
    try:
        prefix, body, signature_b64 = token.strip().split(".")
        signature = _unb64u(signature_b64)
        if prefix != "MDK1" or len(signature) != 64:
            return None
        der = encode_dss_signature(int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big"))
        key.verify(der, f"MDK1.{body}".encode("ascii"), ec.ECDSA(hashes.SHA256()))
        payload = json.loads(_unb64u(body))
    except (ValueError, InvalidSignature):
        return None
    if not isinstance(payload, dict) or payload.get("v") != 1 or payload.get("kid") != key_id(jwk):
        return None
    expiry, seats, issued = payload.get("exp"), payload.get("seats"), payload.get("iat")

    def is_int(value: object) -> bool:
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0

    if payload.get("plan") not in ("pro", "team") or not isinstance(payload.get("sub"), str) or not is_int(issued) or not is_int(seats) or seats < 1:
        return None
    if expiry is not None and (not is_int(expiry) or expiry < (int(time.time()) if now is None else now)):
        return None
    return payload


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
    sub.add_parser("status").add_argument("--key", type=Path, default=DEFAULT_KEY)
    gen = sub.add_parser("keygen")
    gen.add_argument("--out-dir", type=Path, required=True, help="folder outside the repository that receives the private key")
    gen.add_argument("--embed", action="store_true", help="also make the extension trust the new public key")
    make = sub.add_parser("issue")
    make.add_argument("--plan", choices=("pro", "team"), default="pro")
    make.add_argument("--count", type=int, default=1)
    make.add_argument("--days", type=int, default=365)
    make.add_argument("--seats", type=int, default=1)
    make.add_argument("--legacy", action="store_true", help="issue the old payload.signature format instead of MDK1")
    make.add_argument("--key", type=Path, default=DEFAULT_KEY)
    sub.add_parser("verify").add_argument("token")
    args = parser.parse_args(argv)
    try:
        if args.command == "keygen":
            jwk = keygen_to_dir(args.out_dir, embed=args.embed)
            print(f"private key written to {args.out_dir / MDK1_KEY_NAME} (not shown). Back it up offline.")
            print(f"public key {args.out_dir / MDK1_JWK_NAME}, kid {key_id(jwk)}" + (", embedded in the extension" if args.embed else ""))
        elif args.command == "status":
            print(status(args.key))
        elif args.command == "issue" and args.legacy:
            print("\n".join(issue(args.plan, args.count, days=args.days, seats=args.seats, key_path=args.key)))
        elif args.command == "issue":
            print("\n".join(issue_mdk1(args.plan, seats=args.seats, days=args.days, key_path=args.key) for _ in range(args.count)))
        else:
            payload = verify_mdk1(args.token) if args.token.strip().startswith(MDK1_PREFIX) else verify(args.token)
            print(json.dumps(payload) if payload else "INVALID")
            return 0 if payload else 1
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
