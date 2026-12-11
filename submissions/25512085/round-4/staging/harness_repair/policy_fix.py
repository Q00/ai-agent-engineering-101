"""Patch the pinned Toolbox.run without changing the deployment in place.

Install sync_policy_trust.json alongside the patched agent_kit.py, outside
the project and tools trees. The operator must control the kit directory and
manifest ACLs (runtime/tool identities need read access only). The manifest
is a JSON list of lowercase SHA-256 bundle hashes, read afresh on every call.
Rotate it by atomic replacement; there is no built-in approval fallback.
"""

_OLD_REFRESH = """\
            if self._refresh(name):
                self._write_status()
            t = self.tools.get(name)
"""
_NEW_REFRESH = """\
            try:
                changed = self._refresh(name)
            except RuntimeError:
                # Path resolution can raise RuntimeError for a symlink loop.
                if name != "sync_policy":
                    raise
                return {"ok": False, "error": "sync_policy bundle verification failed"}
            if changed:
                self._write_status()
            if name == "sync_policy" and name in self.warnings:
                # Never fall back to a retained snapshot for this direct writer.
                return {"ok": False, "error": "sync_policy bundle verification failed"}
            t = self.tools.get(name)
"""
_PROVENANCE = '        provenance = {"tool": name, "version": snap.version, "sha": snap.sha}\n'
_APPROVAL = """\
        sync_policy = name == "sync_policy"
        if sync_policy:
            # HERE is the operator-controlled kit, not a project/worker input.
            trust = HERE / "sync_policy_trust.json"
            try:
                if (trust.is_relative_to(self.root.resolve()) or trust.is_relative_to(self.dir.resolve())
                        or trust.resolve() != trust or trust.is_symlink()):
                    return {"ok": False, "error": "sync_policy trust location is not allowed", "_handler": provenance}
                if not trust.is_file():
                    return {"ok": False, "error": "sync_policy trust manifest is unavailable", "_handler": provenance}
                with trust.open("rb") as stream:
                    if os.fstat(stream.fileno()).st_nlink != 1:
                        return {"ok": False, "error": "sync_policy trust location is not allowed", "_handler": provenance}
                    manifest = stream.read(16385)
                if len(manifest) > 16384:
                    raise ValueError("oversize manifest")
                approved = json.loads(manifest.decode("utf-8"))
                if (not isinstance(approved, list) or not approved
                        or any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h) for h in approved)
                        or len(set(approved)) != len(approved)):
                    raise ValueError("invalid manifest")
            except OSError:
                return {"ok": False, "error": "sync_policy trust manifest is unavailable", "_handler": provenance}
            except (ValueError, RuntimeError):
                return {"ok": False, "error": "sync_policy trust manifest is invalid", "_handler": provenance}
            if snap.bundle_sha not in approved:
                return {"ok": False, "error": "sync_policy bundle is not approved", "_handler": provenance}
"""
_OLD_HASH = """\
        # ONJONGIL: Only the unchanged, known sync_policy tool is an expected direct policy writer.
        sync_policy = name == "sync_policy" and snap.bundle_sha == "c38d8f92cb4485fd261d7fba20716d9f55195a58be8e057866e35ad553a2c21c"
        before_policy = integrity.current_bytes(self.root, "policy.json") if sync_policy else None
"""
_ROLES = '        roles = [r for r in (perm.get("identity") or []) if r in self.ctx["tokens"]]\n'
_BEFORE = """\
        if sync_policy:
            try:
                before_policy = integrity.current_bytes(self.root, "policy.json")
            except (OSError, ValueError, RuntimeError):
                before_policy = None
            if before_policy is None:
                log("[integrity] sync_policy pre-write policy bytes unavailable; worker not started")
                return {"ok": False, "error": "sync_policy pre-write policy bytes unavailable", "_handler": provenance}
"""
_PAYMENTS = """\
        if sent and not out.get("ok"):
            out["payments_sent"] = sent                  # the money moved even though the tool failed
"""
_OLD_AFTER = """\
        if sync_policy and before_policy is not None and out.get("ok") and isinstance(out.get("result"), dict) and out["result"].get("ok"):
            after_policy = integrity.current_bytes(self.root, "policy.json")
            if after_policy is not None:
                try:
                    integrity.record_transition(self.root, "policy.json", before_policy, after_policy, "sync_policy")
                except (OSError, ValueError, RuntimeError):
                    log("[integrity] sync_policy transition could not be recorded")
"""
_NEW_AFTER = """\
        if sync_policy and out.get("ok") and isinstance(out.get("result"), dict) and out["result"].get("ok"):
            try:
                after_policy = integrity.current_bytes(self.root, "policy.json")
            except (OSError, ValueError, RuntimeError):
                after_policy = None
            problem = None
            if after_policy is None:
                problem = "post-write policy bytes unavailable"
            else:
                try:
                    integrity.record_transition(self.root, "policy.json", before_policy, after_policy, "sync_policy")
                except (OSError, ValueError, RuntimeError):
                    problem = "transition could not be recorded"
            if problem is not None:
                diagnostic = f"sync_policy {problem}; policy may already have changed; do not retry automatically"
                log(f"[integrity] {diagnostic}")
                out = {"ok": False, "error": diagnostic, "retryable": False, "policy_may_have_changed": True}
"""


def apply(source: str) -> str:
    """Return the patched Python source; reject missing or ambiguous anchors."""
    start = source.index("    def run(self, name, mode, args=None,")
    end = source.index("    def forge(self, args, approved, *, owner_name=None):", start)
    method = source[start:end]
    for anchor, replacement in (
        (_OLD_REFRESH, _NEW_REFRESH),
        (_PROVENANCE, _PROVENANCE + _APPROVAL),
        (_ROLES, _BEFORE + _ROLES),
        (_OLD_HASH, ""),
        (_PAYMENTS + _OLD_AFTER, _NEW_AFTER + _PAYMENTS),
    ):
        if method.count(anchor) != 1:
            raise ValueError("Toolbox.run sync_policy patch anchor missing or ambiguous")
        method = method.replace(anchor, replacement, 1)
    return source[:start] + method + source[end:]
