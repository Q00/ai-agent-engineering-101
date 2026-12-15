"""Pinned, reversible changes to the installed Aquarium workers. Does not control services."""
from pathlib import Path
import ctypes
import hashlib
import os
import time
import uuid

R = Path(__file__).resolve().parent
CLIENT = R.parent
B = CLIENT.parent
P = B / "project"
W = CLIENT / "workers"
K = CLIENT / "round4"
A = P / "app"


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def change(source, before, after):
    if source.count(before) != 1:
        raise ValueError("unexpected anchor: " + before[:44])
    return source.replace(before, after, 1)


def between(source, left, right, new):
    if source.count(left) != 1:
        raise ValueError("ambiguous start: " + left)
    start = source.index(left)
    end = source.index(right, start)
    return source[:start] + new + source[end:]


def source(file, pin):
    raw = file.read_bytes()
    if len(pin) < 16 or not digest(raw).startswith(pin):
        raise ValueError(f"baseline mismatch {file.name}: {digest(raw)}")
    return raw.decode("utf-8-sig").replace("\r\n", "\n")


def write_once(path, blob):
    if not path.exists():
        with path.open("xb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
    if path.read_bytes() != blob:
        raise ValueError(f"backup mismatch: {path.name}")


def install(path, text, pin, *, apply=False):
    if not any(path.resolve().is_relative_to(base.resolve()) for base in (K, W, A)):
        raise ValueError("not a release target")
    data = text.encode("utf-8") if isinstance(text, str) else text
    if path.suffix == ".py":
        compile(data, path.name, "exec")
    original = path.read_bytes() if path.exists() else None
    if original == data:
        print("unchanged", path.name, digest(data)[:16])
        return
    if (original is None) != (pin is None) or (pin and (len(pin) < 16 or not digest(original).startswith(pin))):
        raise ValueError("release precondition: " + str(path))
    print("apply" if apply else "plan", path.name, pin, "->", digest(data), len(data))
    if not apply:
        return
    if original is not None:
        write_once(R / (path.name + "." + digest(original) + ".bak"), original)
    # Build outside the public document root, on the same volume. For existing
    # files ReplaceFileW retains the destination security descriptor.
    tmp = R / ("new-" + uuid.uuid4().hex + ".tmp")
    write_once(tmp, data)
    if original is None:
        if path.parent not in (K, W):
            raise ValueError("new files only in operator-controlled modules")
        os.rename(tmp, path)
    else:
        if path.read_bytes() != original:
            raise RuntimeError("changed during staging")
        if not ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW(
                str(path), str(tmp), None, 0, None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    if path.read_bytes() != data:
        raise RuntimeError("release verification")


def restore(file, previous, current):
    blob = (R / (file.name+"."+previous+".bak")).read_bytes()
    if digest(blob) != previous:
        raise ValueError("untrusted backup")
    install(file, blob, current, apply=True)
