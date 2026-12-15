#!/usr/bin/env python3
"""Archive and verify older, completed run folders under the same lock as run_cycle.sh."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

RUN = re.compile(r"\d{8}-\d{4}(?:\d{2}-\d+)?")


def sha(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def original_manifest(root):
    out = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root.parent).as_posix()
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"unsupported archive entry: {name}")
        if path.is_file():
            with path.open("rb") as stream:
                out[name] = (path.stat().st_size, sha(stream))
    return out


def verified_manifest(path, root_name):
    subprocess.run(["tar", "-tzf", str(path)], check=True, stdout=subprocess.DEVNULL)
    out = {}
    with tarfile.open(path, "r:gz") as archive:
        for item in archive:
            parts = Path(item.name).parts
            if not parts or parts[0] != root_name or ".." in parts or item.name.startswith("/"):
                raise ValueError(f"archive contains an unexpected path: {item.name}")
            if item.isdir():
                continue
            if not item.isfile() or item.name in out:
                raise ValueError(f"archive contains an unsupported or duplicated member: {item.name}")
            with archive.extractfile(item) as stream:
                out[item.name] = (item.size, sha(stream))
    return out


def archive_cycle(run, output):
    original = original_manifest(run)
    if not original:
        raise ValueError("the original run is empty")
    output.mkdir(exist_ok=True, parents=True)
    target = output / f"{run.name}.tar.gz"
    if target.exists():
        if target.is_symlink() or verified_manifest(target, run.name) != original:
            raise ValueError("existing archive does not match the source")
    else:
        fd, name = tempfile.mkstemp(prefix=run.name + "-", suffix=".tar.gz.partial", dir=output)
        temp = Path(name)
        with open(fd, "wb") as stream:
            subprocess.run(["tar", "-czf", "-", "-C", str(run.parent), run.name], check=True, stdout=stream)
            stream.flush()
            os.fsync(stream.fileno())
        archived = verified_manifest(temp, run.name)
        if set(archived) != set(original) or archived != original:
            raise ValueError("archive names, file count, sizes or bytes differ")
        temp.replace(target)
    fd = os.open(output, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    if original_manifest(run) != original:
        raise ValueError("the original changed after the archive was verified")
    shutil.rmtree(run)
    return {"run": run.name, "archive": str(target), "files": len(original),
            "bytes": sum(size for size, _ in original.values())}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    state = Path(__file__).resolve().parent
    runs = state / "runs"
    cutoff = time.time() - 3 * 86400
    if not runs.is_dir():
        return
    for run in sorted(runs.iterdir()):
        if (not RUN.fullmatch(run.name) or run.is_symlink() or not run.is_dir()
                or run.stat().st_mtime >= cutoff):
            continue
        try:
            result = {"eligible": run.name} if args.dry_run else archive_cycle(run, state / "run-archives")
        except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as exc:
            result = {"run": run.name, "error": str(exc)}
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
