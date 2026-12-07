"""Developer/test-only ECDSA P-256 keypair generator and license token signer.

Does NOT store or commit any private keys to the repository.
"""
import base64
import json

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_ephemeral_keypair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    pub_nums = private_key.public_key().public_numbers()
    x_bytes = pub_nums.x.to_bytes(32, "big")
    y_bytes = pub_nums.y.to_bytes(32, "big")
    public_jwk = {
        "kty": "EC",
        "crv": "P-256",
        "x": _b64u(x_bytes),
        "y": _b64u(y_bytes),
        "ext": True,
    }
    return private_key, public_jwk


def sign_license_payload(private_key, payload: dict) -> str:
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64u(payload_bytes)
    der_sig = private_key.sign(payload_b64.encode("ascii"), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_sig)
    p1363_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"{payload_b64}.{_b64u(p1363_sig)}"
