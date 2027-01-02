"""Package the Manifest V3 extension for a GitHub Release: one deterministic zip plus SHA256SUMS.txt.

  python scripts/package_release_zip.py [--out-dir dist/release]

Standard library only. Entries are sorted, carry fixed timestamps and LF line endings, so a Windows checkout and a Linux
runner package the same content. The manifest and source checks are the store packager's own (tools/build_store_zip.py).
"""
import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_store_zip as store

FIXED_TIME = (1980, 1, 1, 0, 0, 0)
TEXT_SUFFIXES = {".css", ".html", ".js", ".json", ".svg"}
BINARY_SUFFIXES = {".png"}
SKIPPED_DIRS = {"tests", "__pycache__"}


def extension_entries(ext_dir: Path) -> list[tuple[str, bytes]]:
    """Sorted (archive name, bytes) pairs; tests and VCS leftovers are skipped, any other unexpected file is refused."""
    entries = []
    for path in ext_dir.rglob("*"):
        rel = path.relative_to(ext_dir)
        if not path.is_file() or any(part in SKIPPED_DIRS or part.startswith(".git") for part in rel.parts):
            continue
        suffix = path.suffix.lower()
        if suffix not in TEXT_SUFFIXES | BINARY_SUFFIXES:
            raise ValueError(f"unexpected file in extension/: {rel.as_posix()}")
        data = path.read_bytes()
        entries.append((rel.as_posix(), data.replace(b"\r\n", b"\n") if suffix in TEXT_SUFFIXES else data))
    return sorted(entries)


def package(out_dir: Path) -> Path:
    """Write maskdock-v<version>.zip and SHA256SUMS.txt into out_dir and return the zip path."""
    manifest = store.validate_extension()
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"maskdock-v{manifest['version']}.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for name, data in extension_entries(store.EXT_DIR):
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.create_system = 3
            info.external_attr = 0o644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    store.assert_clean_zip(zip_path)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (out_dir / "SHA256SUMS.txt").write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8", newline="\n")
    return zip_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Package the MaskDock extension for a GitHub Release.")
    parser.add_argument("--out-dir", type=Path, default=store.DIST_DIR / "release")
    args = parser.parse_args(argv)
    try:
        zip_path = package(args.out_dir)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print((zip_path.parent / "SHA256SUMS.txt").read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
