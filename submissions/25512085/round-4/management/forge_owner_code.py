"""Operator-only enrollment and offline verification; no live request is enabled."""
import argparse
import getpass
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sys


CODE = re.compile(r"[A-Za-z0-9_-]{24,128}")
HEX32 = re.compile(r"[0-9a-f]{32}")
HEX64 = re.compile(r"[0-9a-f]{64}")


def _derive(code, salt):
    return hashlib.scrypt(code.encode("ascii"), salt=salt, n=1 << 14, r=8, p=1, dklen=32)


def enroll(path, code):
    if not isinstance(code, str) or not CODE.fullmatch(code):
        raise ValueError("use a password-manager-generated 24+ character URL-safe code")
    if path.parent.resolve(strict=True) != path.parent.absolute():
        raise ValueError("verifier parent may not be redirected")
    salt = secrets.token_bytes(16)
    record = {"schema": 1, "salt": salt.hex(), "scrypt": _derive(code, salt).hex()}
    # The operator provides a separately access-controlled directory; no defaults.
    with path.open("x", encoding="ascii") as stream:
        json.dump(record, stream, separators=(",", ":"))
        stream.write("\n")


def matches(path, code):
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return False
    try:
        if path.resolve(strict=True) != path.absolute():
            return False
        with path.open("rb") as stream:
            raw = stream.read(513)
        if len(raw) > 512:
            return False
        data = json.loads(raw)
        if (not isinstance(data, dict) or set(data) != {"schema", "salt", "scrypt"}
                or type(data["schema"]) is not int or data["schema"] != 1
                or not HEX32.fullmatch(data["salt"]) or not HEX64.fullmatch(data["scrypt"])):
            return False
        return hmac.compare_digest(_derive(code, bytes.fromhex(data["salt"])), bytes.fromhex(data["scrypt"]))
    except (OSError, RuntimeError, TypeError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser(description="Store a local owner forge verifier (no activation).")
    parser.add_argument("new_verifier_file", type=Path)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("run from an interactive operator console")
    code = getpass.getpass("Owner forge confirmation code: ")
    repeat = getpass.getpass("Repeat the code: ")
    if not hmac.compare_digest(code.encode(), repeat.encode()):
        parser.error("codes do not match")
    enroll(args.new_verifier_file, code)
    print("Verifier saved; direct forge was not enabled.")


if __name__ == "__main__":
    main()
