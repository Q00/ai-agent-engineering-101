"""Bind verified native clearance pricing into existing read-only catalogue/card readers.

This HOST binds files and dependencies only. The forged native tool owns pricing;
the original producer owns stock observations and the classroom model owns SKUs.
"""
from pathlib import Path
from hashlib import sha256
import argparse
import importlib.util
import json
import os
import stat
import sys

HERE = Path(__file__).resolve().parent
OPERATOR = HERE.parent.parent
BASE_SHA = "8b5a25d66a3426cc789f6cd44c7c5e309501aad0ee3489e991452ad803224dd5"
DISPATCHER_SHA = "84e0eca3a0211e80772ed78f2ba3c166902ba0125577e7153b06cc5bb13de0cd"


def checked(path):
    path = Path(path)
    before = path.lstat()
    if (path.resolve(strict=True) != path or not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid() or before.st_nlink != 1 or before.st_mode & 0o022):
        raise ValueError("unprotected reader dependency")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        held = os.fstat(fd)
        if (held.st_dev, held.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError("reader dependency changed")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read()
        after = path.lstat()
        key = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        if key(before) != key(after):
            raise ValueError("reader dependency changed during read")
        return raw
    finally:
        os.close(fd)


def package(pin):
    raw = checked(HERE / "MANIFEST.json")
    if sha256(raw).hexdigest() != pin:
        raise ValueError("clearance reader manifest changed")
    files = json.loads(raw)["file_sha256"]
    if not {"price_context_bootstrap.py", "bindings.json"} <= set(files):
        raise ValueError("reader binding missing")
    for name, expected in files.items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts or sha256(checked(HERE / relative)).hexdigest() != expected:
            raise ValueError("reader source changed")
    return files, json.loads(checked(HERE / "bindings.json"))


def load_exact(name, path, pin):
    raw = checked(path)
    if sha256(raw).hexdigest() != pin or name in sys.modules:
        raise ValueError("unexpected reader module")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def native_binder(record):
    relative = Path(record["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("unexpected native binding path")
    folder = OPERATOR / relative
    raw = {leaf: checked(folder / leaf) for leaf in ("logic.py", "test.py", "permission.yml", "forge.json")}
    if any(sha256(raw[k]).hexdigest() != v for k, v in record["files"].items()):
        raise ValueError("native binding bytes changed")
    provenance = json.loads(raw["forge.json"])
    expected = {k: record["files"][k] for k in ("logic.py", "test.py", "permission.yml")}
    if (provenance["tool"], provenance["version"], provenance["sha256"]) != ("a2a_info", 16, expected):
        raise ValueError("native clearance provenance changed")
    return load_exact("_clearance_native_price_export", folder / "logic.py", expected["logic.py"])


def prepare(alias, package_pin):
    files, bindings = package(package_pin)
    if alias not in bindings["helpers"]:
        raise ValueError("reader target not allowlisted")
    base = load_exact("_price_context_original_v8a", OPERATOR / "deploy/price_context_runtime_v8a/price_context_bootstrap.py", BASE_SHA)
    if base.OPERATOR != OPERATOR:
        raise ValueError("unexpected operator")
    base.verify_target(alias)
    base.bind_policy()
    release, manifest_pin, helper_pin = bindings["helpers"][alias]
    folder = OPERATOR / "deploy" / release
    raw = checked(folder / "MANIFEST.json")
    if sha256(raw).hexdigest() != manifest_pin:
        raise ValueError("reader helper manifest changed")
    for name, expected in json.loads(raw)["file_sha256"].items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts or sha256(checked(folder / relative)).hexdigest() != expected:
            raise ValueError("reader helper dependency changed")
    sys.path[:0] = [str(folder), str(OPERATOR / "kit")]
    helper = load_exact("card_offer_producer_host", folder / "card_offer_producer_host.py", helper_pin)
    original = helper.verify_source
    binder = native_binder(bindings["pricing_native"])
    legacy_root = HERE / "legacy_root"

    def bound_source(root):
        if Path(root) != base.REGISTERED:
            raise ValueError("unexpected business root")
        for leaf in ("logic.py", "permission.yml", "test.py", "forge.json"):
            name = "legacy_root/tools/forum_marketing/" + leaf
            if sha256(checked(HERE / name)).hexdigest() != files[name]:
                raise ValueError("archived reader changed")
        legacy = original(legacy_root)
        source = base.REGISTERED / "codex-r4/dispatcher.py"
        module = sys.modules.get("dispatcher")
        if module is None:
            module = load_exact("dispatcher", source, DISPATCHER_SHA)
        elif Path(getattr(module, "__file__", "")) != source or sha256(checked(source)).hexdigest() != DISPATCHER_SHA:
            raise ValueError("unexpected preloaded stock dispatcher")
        binder.install_clearance_pricing(module.__dict__, root=base.REGISTERED)
        return legacy

    helper.verify_source = bound_source
    bound_source(base.REGISTERED)
    return base, helper


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-manifest-sha", required=True)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("target", choices=("catalogue", "card"))
    parser.add_argument("original_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    base, helper = prepare(args.target, args.package_manifest_sha)
    forwarded = args.original_args
    if forwarded[:1] == ["--"]:
        forwarded = forwarded[1:]
    result = base.run(args.target, forwarded, check=args.check)
    if args.check:
        result.update(binding="verified-native-c-liquidation-pricing", source_only=True,
                      helper_file_sha256=sha256(checked(Path(helper.__file__))).hexdigest())
        print(json.dumps(result))


if __name__ == "__main__":
    main()

