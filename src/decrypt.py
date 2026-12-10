"""Decrypt the SQLCipher v4 database tree into a plaintext mirror."""
from __future__ import annotations

import glob
import hashlib
import os
import tempfile

try:
    from Crypto.Cipher import AES
except ImportError:  # pragma: no cover
    AES = None

PAGE_SIZE = 4096
RESERVE = 80
SALT_SIZE = 16
ITERATIONS = 256000


class DecryptError(RuntimeError):
    pass


def _derive(raw: bytes, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha512", raw, salt, ITERATIONS, 32)


def decrypt_db(raw: bytes, src: str, dst: str) -> bool:
    """Decrypt one database. False means key/format mismatch or empty file."""
    if AES is None:
        raise DecryptError("pycryptodome missing: pip install pycryptodome")
    with open(src, "rb") as f:
        data = f.read()
    if len(data) < PAGE_SIZE or len(data) % PAGE_SIZE:
        return False

    salt = data[:SALT_SIZE]
    enc = _derive(raw, salt)
    rstart = PAGE_SIZE - RESERVE

    iv0 = data[rstart:rstart + 16]
    pt0 = AES.new(enc, AES.MODE_CBC, iv0).decrypt(data[SALT_SIZE:rstart])
    if not (pt0[0] == 0x10 and pt0[1] == 0x00 and pt0[4] == 0x50
            and pt0[5] == 0x40 and pt0[7] == 0x20):
        return False

    out = bytearray(b"SQLite format 3\x00")
    out += pt0 + data[rstart:PAGE_SIZE]
    for i in range(1, len(data) // PAGE_SIZE):
        page = data[i * PAGE_SIZE:(i + 1) * PAGE_SIZE]
        iv = page[rstart:rstart + 16]
        out += AES.new(enc, AES.MODE_CBC, iv).decrypt(page[:rstart]) + page[rstart:]

    parent = os.path.dirname(dst)
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(dst) + ".", dir=parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(out)
        os.replace(tmp, dst)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return True


def decrypt_tree(key_hex: str, db_storage: str, out_dir: str,
                 resume: bool = False, verbose: bool = True) -> dict:
    """Decrypt every *.db under `db_storage` into `out_dir`, keeping subpaths."""
    raw = bytes.fromhex(key_hex)
    if len(raw) != 32:
        raise DecryptError("raw key must be 32 bytes (64 hex chars)")

    ok = skipped = skipped_resume = 0
    failures: list[tuple[str, str]] = []
    sources = sorted(glob.glob(os.path.join(db_storage, "**", "*.db"), recursive=True))

    for src in sources:
        rel = os.path.relpath(src, db_storage)
        dst = os.path.join(out_dir, rel)
        if resume and os.path.isfile(dst):
            try:
                if os.path.getmtime(dst) >= os.path.getmtime(src):
                    skipped_resume += 1
                    continue
            except OSError:
                pass
        try:
            if decrypt_db(raw, src, dst):
                ok += 1
                if verbose:
                    print(f"  OK   {rel}")
            else:
                skipped += 1
                if verbose:
                    print(f"  skip {rel} (key/format mismatch)")
                failures.append((rel, "key/format mismatch"))
        except Exception as exc:
            skipped += 1
            failures.append((rel, str(exc)))
            if verbose:
                print(f"  ERR  {rel}: {exc}")

    return {
        "total": len(sources),
        "decrypted": ok,
        "skipped": skipped,
        "resumed": skipped_resume,
        "failures": failures,
        "out_dir": out_dir,
    }
