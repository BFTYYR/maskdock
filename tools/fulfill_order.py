"""Offline fulfillment for one Creem order: signs an MDK1 license and writes a customer-ready Turkish + English delivery message.

  python -B tools/fulfill_order.py --key-path <private key outside the repo> --email buyer@example.com --plan pro \\
      --order-id ord_123 --seats 1 --out-dir <folder outside the repo>

Nothing is sent anywhere: no network call, no mail. The private key is read from a file outside the repository and is never printed or
copied; the output folder must also be outside the repository. The license carries the order id, never the e-mail address.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import license_issuer as issuer

REPO_ROOT = issuer.REPO_ROOT
ORDER_ID = re.compile(r"[A-Za-z0-9_.-]{3,60}")
EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}")

MESSAGE = """\
=== TÜRKÇE ===
Merhaba,

MaskDock {plan_label} satın aldığınız için teşekkürler. Lisans anahtarınız aşağıdadır (sipariş: {order_id}, koltuk: {seats}, {validity_tr}):

{token}

Etkinleştirme (internet gerekmez):
1. MaskDock eklentisinin Ayarlar sayfasını açın.
2. "Lisans ve Pro" sekmesine gidin.
3. Anahtarı (MDK1. ile başlar) kutuya yapıştırın ve "Çevrimdışı Token Doğrula" düğmesine basın.

Anahtar tarayıcınızda yerel olarak doğrulanır; hiçbir yere gönderilmez. Anahtarı yedekleyin: aynı anahtar yeni bir cihazda da çalışır.
Bu e-postayı yanıtlayarak sipariş numaranızla bize ulaşabilirsiniz.

=== ENGLISH ===
Hello,

Thank you for buying MaskDock {plan_label}. Your license key is below (order: {order_id}, seats: {seats}, {validity_en}):

{token}

Activation (no internet needed):
1. Open the MaskDock extension's Settings page.
2. Go to the "License & Pro" tab.
3. Paste the key (it starts with MDK1.) into the box and press "Verify Offline Token".

The key is checked locally in your browser and is never sent anywhere. Keep a backup: the same key works on a new device.
Reply to this message with your order number if you need help.
"""


def _outside_repo(path: Path, what: str) -> Path:
    resolved = Path(path).resolve()
    if resolved == REPO_ROOT or resolved.is_relative_to(REPO_ROOT):
        raise ValueError(f"refusing a {what} inside the repository; use a folder outside it")
    return resolved


def fulfill(*, key_path: Path, email: str, plan: str, order_id: str, seats: int, out_dir: Path, days: int | None = None,
            verifier: Path = issuer.VERIFIER) -> Path:
    """Sign one license, check it offline against the embedded public key, and write the delivery message; returns the message file."""
    key_file = _outside_repo(key_path, "private key path")
    out_folder = _outside_repo(out_dir, "output folder")
    if not EMAIL.fullmatch(email):
        raise ValueError("--email must look like name@domain.tld")
    if not ORDER_ID.fullmatch(order_id):
        raise ValueError("--order-id may only hold letters, digits, '_', '.', '-' (3 to 60 characters)")
    if not key_file.is_file():
        raise ValueError(f"private key file not found: {key_file}")
    token = issuer.issue_mdk1(plan, sub=f"creem-{order_id}", seats=seats, days=days, key_path=key_file, verifier=verifier)
    checked = issuer.verify_mdk1(token, verifier)
    if checked is None or checked["sub"] != f"creem-{order_id}" or checked["plan"] != plan or checked["seats"] != seats:
        raise ValueError("self-check failed: the signed license does not verify against the key embedded in the extension")
    out_folder.mkdir(parents=True, exist_ok=True)
    target = out_folder / f"maskdock_order_{order_id}.txt"
    text = MESSAGE.format(
        plan_label="Pro" if plan == "pro" else "Team", order_id=order_id, seats=seats, token=token,
        validity_tr="süresiz" if days is None else f"{days} gün geçerli", validity_en="lifetime" if days is None else f"valid {days} days")
    with open(target, "x", encoding="utf-8", newline="\n") as out:  # "x": never overwrite an earlier delivery
        out.write(text)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sign one MaskDock license for a Creem order, offline.")
    parser.add_argument("--key-path", type=Path, required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--plan", choices=("pro", "team"), default="pro")
    parser.add_argument("--order-id", required=True)
    parser.add_argument("--seats", type=int, default=1)
    parser.add_argument("--days", type=int, default=0, help="validity in days; 0 (default) means the license never expires")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        target = fulfill(key_path=args.key_path, email=args.email, plan=args.plan, order_id=args.order_id, seats=args.seats,
                         out_dir=args.out_dir, days=args.days or None)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"delivery message written to {target}")
    print("self-check: license verified offline against the extension's embedded public key")
    print(f"send it to {args.email} yourself; this tool sends nothing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
