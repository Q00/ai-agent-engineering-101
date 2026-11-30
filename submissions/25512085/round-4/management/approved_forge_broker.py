"""Operations-side approval and one-shot publication in a provisioned clone.

Only an operator may call approve(). No model process gets write access to
approvals, work items, journal, versions, pointers or evidence logs.
"""
import json
import os
from pathlib import Path
import shutil
import time
from uuid import uuid4

from approved_forge import FILES, PILOT, RID, SHA, TOOL, canonical, digest, non_a2a, switch_enabled, validate


def under(root, *names):
    p = root.joinpath(*names)
    if not p.is_relative_to(root) or p.resolve() != p:
        raise ValueError("redirected path")
    for item in (p, *p.parents):
        if item == root.parent:
            break
        if item.is_symlink() or getattr(item, "is_junction", lambda: False)():
            raise ValueError("redirected path")
    return p


def read(path, max_bytes=200_000):
    with path.open("rb") as f:
        raw = f.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("input limit")
    return raw


def create(path, raw):
    with path.open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def stage_directory(parent, prefix):
    # These parents already enforce the required ACL. Windows mkdir(0700)
    # from mkdtemp creates a protected DACL and drops reader inheritance.
    directory = under(parent, prefix + uuid4().hex)
    directory.mkdir()
    return directory


def append(path, row):
    with path.open("ab") as f:
        f.write(canonical(row) + b"\n")
        f.flush()
        os.fsync(f.fileno())


def append_windows_only(path, row):
    """Write through FILE_APPEND_DATA, without granting overwrite/truncate."""
    import ctypes
    import msvcrt
    from ctypes import wintypes

    win = ctypes.WinDLL("kernel32", use_last_error=True)
    open_file = win.CreateFileW
    open_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                          ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    open_file.restype = wintypes.HANDLE
    h = open_file(str(path), 4, 7, None, 3, 0x80, None)  # append, share all, existing only
    if h == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(h, os.O_BINARY | os.O_WRONLY)
    except OSError:
        win.CloseHandle(wintypes.HANDLE(h))
        raise
    with os.fdopen(fd, "wb") as stream:
        stream.write(canonical(row) + b"\n")


class Broker:
    def __init__(self, root, gate, sandbox, clock=time.time, *, parse_permission=None):
        self.root = Path(root).resolve(strict=True)
        # Keep this build fail-closed for deployment into a live project.
        if not under(self.root, ".approved-forge-clone").is_file():
            raise ValueError("clone marker required")
        self._configure(gate, sandbox, clock, parse_permission, under(self.root, "tools"),
                        under(self.root, "logs", "forge.jsonl"))

    @classmethod
    def live(cls, gate, sandbox):
        project = Path(r"C:\ProgramData\AquariumMarketApproval\project")
        root = project.parent / "tool-forge" / "approved-forge"
        service = cls.__new__(cls)
        service.root = root.resolve(strict=True)
        if service.root != root or not under(root, ".installed").is_file():
            raise ValueError("protected installation required")
        service._configure(gate, sandbox, time.time, None, under(project, "tools"),
                           under(project, "logs", "forge.jsonl"))
        service.append_log = append_windows_only
        return service

    def _configure(self, gate, sandbox, clock, parse_permission, tools, log):
        self.gate, self.sandbox, self.clock = gate, sandbox, clock
        self.parse_permission = parse_permission
        self.inbox = under(self.root, "inbox")
        self.approvals = under(self.root, "approvals")
        self.requests = under(self.root, "requests")
        self.results = under(self.root, "results")
        self.tools, self.log = tools, log
        self.append_log = append
        self.pointer = under(self.tools, ".active", f"{PILOT}.json")
        self.switch = under(self.root, "switch.json")
        self.publish_lock = under(self.results, ".publisher.lock")

    def enabled(self):
        return switch_enabled(self.switch)

    def _validate_publishable(self, meta, files):
        pack = validate(meta, files, self.clock())
        parser = self.parse_permission
        if parser is None:
            # Use the same parser as Toolbox._refresh; do not maintain a second YAML dialect.
            from forge_runner import parse_permission
            parser = parse_permission
        return non_a2a(pack, parser)

    def _pointer(self, tool):
        return under(self.tools, ".active", f"{tool}.json")

    def _pointer_bytes(self, tool):
        try:
            return read(self._pointer(tool), 4096)
        except FileNotFoundError:
            return None

    def _base(self, pack):
        from tool_versions import read_version
        raw = self._pointer_bytes(pack.tool)
        if raw is None and not under(self.tools, pack.tool).exists():
            return pack.base_bundle_sha is None, raw, None
        snap = read_version(self.tools, pack.tool)
        parser = self.parse_permission
        if parser is None:
            from forge_runner import parse_permission as parser
        current = parser(snap.files[0].decode("utf-8"))
        perm = current.get("permission", {})
        handles = perm.get("handles", [])
        if not isinstance(handles, list) or any(not isinstance(h, str) or h.strip().casefold() == "a2a"
                                                 for h in handles):
            return False, raw, snap.version
        return (pack.base_bundle_sha == snap.bundle_sha and pack.version > snap.version,
                raw, snap.version)

    def approve(self, request_id, meta, evidence, *, reviewed_bundle):
        """Operator entry point; no IPC verb exposes it to the Shop."""
        if not self.enabled():
            raise ValueError("approved forge disabled")
        if not RID.fullmatch(request_id) or meta.get("request_id") != request_id:
            raise ValueError("invalid request")
        if (not isinstance(evidence, dict) or type(evidence.get("replay_turns")) is not int
                or evidence["replay_turns"] < 300 or evidence.get("real_utterances") is not True
                or type(evidence.get("wrong_issuances")) is not int or evidence["wrong_issuances"] != 0
                or digest(canonical(evidence)) != meta.get("review_sha")):
            raise ValueError("review evidence incomplete")
        source = under(self.inbox, request_id)
        files = {f: read(under(source, f)) for f in FILES}
        pack = self._validate_publishable(meta, files)
        if pack.bundle_sha != reviewed_bundle:
            raise ValueError("reviewed bundle changed")
        target = under(self.approvals, request_id)
        temp = stage_directory(self.approvals, ".approve-")
        try:
            for f, raw in files.items():
                create(temp / f, raw)
            create(temp / "approval.json", canonical(meta))
            create(temp / "review.json", canonical(evidence))
            if not self.enabled():
                raise ValueError("approved forge disabled")
            temp.rename(target)  # Directory publication; populated existing targets are never replaced.
        finally:
            if temp.exists():
                shutil.rmtree(temp)
        return pack

    def _load(self, request_id):
        if not isinstance(request_id, str) or not RID.fullmatch(request_id):
            raise ValueError("invalid request")
        path = under(self.approvals, request_id)
        meta = json.loads(read(under(path, "approval.json"), 8192))
        if meta.get("request_id") != request_id:
            raise ValueError("request path mismatch")
        evidence = json.loads(read(under(path, "review.json"), 8192))
        if digest(canonical(evidence)) != meta["review_sha"]:
            raise ValueError("review changed")
        return self._validate_publishable(meta, {f: read(under(path, f)) for f in FILES})

    def offer(self):
        if not self.enabled():
            return None
        for row in sorted(self.approvals.iterdir()):
            if not RID.fullmatch(row.name) or under(self.requests, f"{row.name}.json").exists():
                continue
            try:
                return self._load(row.name)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return None

    def submit(self, pack):
        if not self.enabled():
            return {"ok": False, "status": "approved_forge_disabled"}
        if not self.gate():
            return {"ok": False, "status": "deferred_customer_or_restock"}
        if pack != self._load(pack.request_id):
            return {"ok": False, "status": "approval_mismatch"}
        path = under(self.requests, f"{pack.request_id}.json")
        try:
            create(path, canonical({"request_id": pack.request_id, "approval_digest": pack.approval_digest}))
        except FileExistsError:
            return {"ok": False, "status": "duplicate"}
        return {"ok": True, "status": "queued_for_isolated_test"}

    def tick(self, request_id):
        """Dedicated operations loop calls tick; the model never waits for sandbox work."""
        if not isinstance(request_id, str) or not RID.fullmatch(request_id):
            raise ValueError("invalid request")
        if not self.enabled():
            return "disabled"
        request = json.loads(read(under(self.requests, f"{request_id}.json"), 4096))
        result = under(self.results, f"{request_id}.json")
        if result.exists() or under(self.results, f"{request_id}.publishing").exists():
            return "duplicate_or_reconcile"
        if not self.gate():
            return "deferred"
        lock = under(self.results, f"{request_id}.testing")
        try:
            create(lock, b"")
        except FileExistsError:
            return "busy_or_reconcile"
        try:
            pack = self._load(request_id)
            if request != {"request_id": pack.request_id, "approval_digest": pack.approval_digest}:
                raise ValueError("tampered request")
            valid_base, previous, previous_version = self._base(pack)
            if not valid_base:
                return "base_conflict"
            report = self.sandbox(pack)
            if not (report.get("passed") is True and report.get("paid") == 0 and
                    report.get("bundle_sha") == pack.bundle_sha):
                failure = {"request_id": request_id, "tool": pack.tool, "version": pack.version,
                           "passed": False, "status": "sandbox_rejected", "ts": int(self.clock())}
                create(result, canonical(failure))
                self.append_log(self.log, failure)
                return "sandbox_rejected"
            if not self.enabled() or not self.gate():
                return "deferred"
            if pack != self._load(request_id):
                raise ValueError("approval changed during test")
            versions = under(self.tools, ".versions", pack.tool)
            versions.mkdir(exist_ok=True)
            version = under(versions, pack.bundle_sha)
            stage = stage_directory(versions, ".publish-")
            try:
                for name, data in zip(FILES, pack.files):
                    create(stage / name, data)
                forge = {"tool": pack.tool, "version": pack.version,
                         "sha256": {f: digest(b) for f, b in zip(FILES, pack.files)}}
                create(stage / "forge.json", canonical(forge))
                try:
                    stage.rename(version)
                except FileExistsError:
                    if any(read(under(version, f)) != b for f, b in zip(FILES, pack.files)):
                        raise ValueError("staged bytes changed")
                    if json.loads(read(under(version, "forge.json"), 4096)) != forge:
                        raise ValueError("staged manifest changed")
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
            # This clone does not claim the production idle handoff is atomic.
            try:
                create(self.publish_lock, b"")
            except FileExistsError:
                return "busy_or_reconcile"
            try:
                if not self.enabled() or not self.gate():
                    return "deferred"
                if self._base(pack) != (True, previous, previous_version):
                    return "base_conflict"
                marker = under(self.results, f"{request_id}.publishing")
                create(marker, canonical({"request_id": request_id, "tool": pack.tool, "version": pack.version,
                       "bundle_sha": pack.bundle_sha, "base_bundle_sha": pack.base_bundle_sha,
                       "base_version": previous_version,
                       "previous_pointer_hex": previous.hex() if previous is not None else None}))
                pointer = self._pointer(pack.tool)
                temp = under(self.tools, ".active", f".{request_id}.tmp")
                create(temp, canonical({"schema": 1, "name": pack.tool, "version": pack.version,
                                        "bundle_sha": pack.bundle_sha}))
                if not self.enabled() or not self.gate() or self._base(pack) != (True, previous, previous_version):
                    temp.unlink()
                    marker.unlink()
                    return "deferred"
                if previous is None:
                    os.link(temp, pointer)  # Never overwrite a concurrently created pointer.
                    temp.unlink()
                else:
                    os.replace(temp, pointer)  # Dedicated publisher, guarded by expected baseline.
            finally:
                self.publish_lock.unlink()
            row = {"request_id": request_id, "tool": pack.tool, "version": pack.version, "ts": int(self.clock()),
                   "bundle_sha": pack.bundle_sha, "passed": True,
                   "status": "published" if (self.root / ".installed").is_file() else "fixture_published"}
            self.append_log(self.log, row)
            create(result, canonical(row))
            return "published"
        finally:
            lock.unlink()

    def work_once(self):
        """Operations worker drains validated Shop requests, then runs its queue."""
        if not self.enabled():
            return {}
        drop = under(self.root, "shop-inbox")
        for entry in sorted(drop.glob("*.json")):
            ident = entry.stem
            if not RID.fullmatch(ident):
                continue
            if under(self.requests, entry.name).exists():
                continue
            try:
                data = json.loads(read(under(drop, entry.name), 4096))
                pack = self._load(ident)
                if data == {"request_id": ident, "approval_digest": pack.approval_digest}:
                    self.submit(pack)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        statuses = {}
        for path in sorted(self.requests.glob("*.json")):
            if RID.fullmatch(path.stem):
                try:
                    statuses[path.stem] = self.tick(path.stem)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    print(f"approved-forge request={path.stem} error={type(exc).__name__}: {exc}", flush=True)
                    statuses[path.stem] = "rejected_or_reconcile"
        return statuses

    def rollback_new_pilot(self, request_id, expected_bundle):
        """Restore the saved pointer or legacy fallback; preserve versions and logs."""
        if not RID.fullmatch(request_id) or not SHA.fullmatch(expected_bundle):
            raise ValueError("invalid rollback selector")
        create(self.publish_lock, b"")
        try:
            # Unlike enabled(), this rejects a broken/missing switch.
            if json.loads(read(self.switch, 256), object_pairs_hook=list) != [("enabled", False)]:
                raise ValueError("explicit disabled switch required")
            result = json.loads(read(under(self.results, f"{request_id}.json"), 4096))
            tool, version = result.get("tool"), result.get("version")
            if not isinstance(tool, str) or not TOOL.fullmatch(tool) or type(version) is not int:
                raise ValueError("invalid saved target")
            target = {"schema": 1, "name": tool, "version": version, "bundle_sha": expected_bundle}
            pointer = self._pointer(tool)
            if (result.get("request_id") != request_id or result.get("passed") is not True
                    or result.get("bundle_sha") != expected_bundle or json.loads(read(pointer, 4096)) != target):
                raise ValueError("rollback baseline changed")
            marker = json.loads(read(under(self.results, f"{request_id}.publishing"), 12288))
            if any(marker.get(k) != v for k, v in dict(request_id=request_id, tool=tool, version=version,
                                                      bundle_sha=expected_bundle).items()):
                raise ValueError("missing replacement evidence")
            old = marker.get("previous_pointer_hex")
            base, base_ver = marker.get("base_bundle_sha"), marker.get("base_version")
            if base is not None:
                prior = bytes.fromhex(old) if old is not None else None
                if prior is not None and json.loads(prior) != {
                        "schema": 1, "name": tool, "version": base_ver, "bundle_sha": base}:
                    raise ValueError("previous pointer integrity mismatch")
                folder = under(self.tools, ".versions", tool, base) if prior is not None else under(self.tools, tool)
                hashes = {f: digest(read(under(folder, f))) for f in FILES}
                if (digest(canonical({"name": tool, "version": base_ver, "sha256": hashes})) != base
                        or json.loads(read(under(folder, "forge.json"), 16384))
                        .get("sha256") != hashes):
                    raise ValueError("previous version changed")
            elif old is not None or under(self.tools, tool).exists():
                raise ValueError("previous absence changed")
            # Same-volume no-overwrite archival is provided by the publish lock
            # and an exclusive evidence marker.
            out = under(self.results, f"{request_id}.rolled-back.json")
            create(out, canonical(target))
            if old is None:
                pointer.unlink()
            else:
                tmp = under(self.tools, ".active", f".{request_id}.restore")
                create(tmp, bytes.fromhex(old))
                os.replace(tmp, pointer)
        finally:
            self.publish_lock.unlink()


class ShopClient:
    """Shop side: read approved bytes, write small references to a dropbox."""
    def __init__(self, root, clock=time.time, *, report=lambda *_args, **_fields: None):
        self.root = Path(root).resolve(strict=True)
        self.clock = clock
        self.report = report
        self.approvals = under(self.root, "approvals")
        self.drop = under(self.root, "shop-inbox")
        self.switch = under(self.root, "switch.json")

    def offer(self):
        if not switch_enabled(self.switch):
            self.report("poll", result="disabled")
            return None
        approvals = [path for path in sorted(self.approvals.iterdir()) if RID.fullmatch(path.name)]
        counts = dict(approvals=len(approvals), shop_inbox_seen=0, expired=0, invalid=0)
        for path in approvals:
            ident = path.name
            if under(self.drop, f"{ident}.json").exists():
                counts["shop_inbox_seen"] += 1
                continue
            try:
                root = under(self.approvals, ident)
                meta = json.loads(read(under(root, "approval.json"), 8192))
                if meta.get("request_id") != ident:
                    counts["invalid"] += 1
                    continue
                now = self.clock()
                if type(meta.get("expires_at")) is int and meta["expires_at"] <= now:
                    counts["expired"] += 1
                    continue
                result = validate(meta, {f: read(under(root, f)) for f in FILES}, now)
                from forge_runner import parse_permission
                non_a2a(result, parse_permission)
                self.report("poll", result="offered", **counts)
                return result
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                counts["invalid"] += 1
                continue
        self.report("poll", result="none", **counts)
        return None

    def submit(self, pack):
        if not switch_enabled(self.switch):
            return {"ok": False, "status": "approved_forge_disabled"}
        target = under(self.drop, f"{pack.request_id}.json")
        try:
            create(target, canonical({"request_id": pack.request_id, "approval_digest": pack.approval_digest}))
        except FileExistsError:
            return {"ok": False, "status": "duplicate"}
        return {"ok": True, "status": "queued_for_isolated_test"}
