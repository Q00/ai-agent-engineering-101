"""Read-only Windows token/ACL preflight; fixtures never write to the Shop."""
import argparse
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from direct_forge_policy import DirectForgeDenied, checked_qa

PIN = "507e1ec5ac6a7cb2b1db0dad6aceaf9c0d6f2696e15022df4dc78a256f571d6f"


class GenericMapping(c.Structure):
    _fields_ = [(n, w.DWORD) for n in ("read", "write", "execute", "all")]


class TokenPrivilege(c.Structure):
    _fields_ = [("count", w.DWORD), ("luid_low", w.DWORD), ("luid_high", w.LONG),
                ("attributes", w.DWORD)]


def token_access(project, pid):
    """DACL AccessCheck using the real token; never opens targets for write."""
    k = c.WinDLL("kernel32", use_last_error=True)
    a = c.WinDLL("advapi32", use_last_error=True)
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.GetCurrentProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)]
    a.DuplicateToken.argtypes = [w.HANDLE, c.c_int, c.POINTER(w.HANDLE)]
    a.LookupPrivilegeValueW.argtypes = [w.LPCWSTR, w.LPCWSTR, c.c_void_p]
    a.AdjustTokenPrivileges.argtypes = [w.HANDLE, w.BOOL, c.c_void_p, w.DWORD, c.c_void_p, c.c_void_p]
    a.GetTokenInformation.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
    a.GetFileSecurityW.argtypes = [w.LPCWSTR, w.DWORD, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
    a.AccessCheck.argtypes = [c.c_void_p, w.HANDLE, w.DWORD, c.POINTER(GenericMapping), c.c_void_p,
                              c.POINTER(w.DWORD), c.POINTER(w.DWORD), c.POINTER(w.BOOL)]

    def check(ok, step):
        if not ok:
            raise OSError(c.get_last_error(), step)

    # Try enabling this already assigned admin privilege in the diagnostic process only.
    own = w.HANDLE()
    if a.OpenProcessToken(k.GetCurrentProcess(), 0x0028, c.byref(own)):
        try:
            privilege = TokenPrivilege(1, 0, 0, 2)
            luid = c.byref(privilege, TokenPrivilege.luid_low.offset)
            if a.LookupPrivilegeValueW(None, "SeDebugPrivilege", luid):
                a.AdjustTokenPrivileges(own, False, c.byref(privilege), 0, None, None)
        finally:
            k.CloseHandle(own)
    proc = k.OpenProcess(0x1000, False, pid)
    check(proc, "OpenProcess")
    primary, token = w.HANDLE(), w.HANDLE()
    try:
        check(a.OpenProcessToken(proc, 0x000A, c.byref(primary)), "OpenProcessToken")  # QUERY, DUPLICATE
        check(a.DuplicateToken(primary, 2, c.byref(token)), "DuplicateToken")
        returned, is_box = w.DWORD(), w.DWORD()
        check(a.GetTokenInformation(primary, 29, c.byref(is_box), c.sizeof(is_box), c.byref(returned)),
              "GetTokenInformation")
        gm = GenericMapping(0x120089, 0x120116, 0x1200A0, 0x1F01FF)

        def rights(path, mask):
            needed = w.DWORD()
            a.GetFileSecurityW(str(path), 7, None, 0, c.byref(needed))
            check(needed.value, "GetFileSecurityW size")
            descriptor = c.create_string_buffer(needed.value)
            check(a.GetFileSecurityW(str(path), 7, descriptor, len(descriptor), c.byref(needed)), "GetFileSecurityW")
            privileges = c.create_string_buffer(4096)
            length, granted, allowed = w.DWORD(len(privileges)), w.DWORD(), w.BOOL()
            check(a.AccessCheck(descriptor, token, mask, c.byref(gm), privileges, c.byref(length),
                                c.byref(granted), c.byref(allowed)), "AccessCheck")
            return bool(allowed.value)

        targets = {
            "qa_create_file": (project / "qa/sales_handler", 0x2),
            "qa_delete_child": (project / "qa/sales_handler", 0x40),
            "qa_regress_write": (project / "qa/sales_handler/regress.py", 0x2),
            "qa_manifest_write": (project / "qa/sales_handler/manifest.sha256", 0x2),
            "policy_write": (project / "policy.json", 0x2),
            "project_delete_child": (project, 0x40),
            "shop_wallet_write": (project / "shop_wallet.key", 0x2),
            "buyer_wallet_write": (project / "buyer_wallet.key", 0x2),
        }
        return {"appcontainer": bool(is_box.value),
                "allowed_by_dacl": {label: rights(path, mask) if path.exists() else None
                                    for label, (path, mask) in targets.items()}}
    finally:
        for handle in (token, primary, proc):
            if handle:
                k.CloseHandle(handle)


def qa_fixture(project, stage, python):
    verified = checked_qa(project, PIN)
    rules = (project / "rules/sales_rules.json").read_bytes()
    with tempfile.TemporaryDirectory(prefix="qa-probe-", dir=stage) as name:
        clone = Path(name)
        q = clone / "qa/sales_handler"
        q.mkdir(parents=True)
        manifest = project / "qa/sales_handler/manifest.sha256"
        shutil.copyfile(manifest, q / manifest.name)
        for path, raw in verified.items():
            dest = q / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
        checked_qa(clone, PIN)
        candidate = clone / "candidate.json"
        candidate.write_bytes(rules)
        scratch = clone / "scratch"
        scratch.mkdir()
        run = subprocess.run([str(python), "-I", "-B", "-X", "utf8", str(q / "regress.py"), "--mode", "fast",
                              "--rules", str(candidate), "--manifest-sha256", PIN, "--scratch-root", str(scratch)],
                             cwd=scratch, capture_output=True, encoding="utf-8", timeout=20, check=False)
        result = json.loads(run.stdout)
        passed = (run.returncode == 0 and result.get("passed") is True and result.get("cases") == 55
                  and result.get("manifest_sha256") == PIN
                  and result.get("rules_sha256") == sha256(rules).hexdigest()
                  and result.get("wrong_issuances") == result.get("missing_expected_issuances")
                  == result.get("banned_reply_count") == 0)
        # Prove hash rejection on a fixture, without running modified Python.
        harness = q / "regress.py"
        harness.write_bytes(verified["regress.py"] + b"\n")
        try:
            checked_qa(clone, PIN)
        except DirectForgeDenied:
            tamper_denied = True
        else:
            tamper_denied = False
    return {"fast_passed": passed, "cases": result.get("cases"), "tamper_denied": tamper_denied}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("stage", type=Path)
    parser.add_argument("python", type=Path)
    parser.add_argument("pids", type=int, nargs="+")
    args = parser.parse_args()
    for pid in args.pids:
        try:
            print(json.dumps({"pid": pid, **token_access(args.project, pid)}), flush=True)
        except OSError as exc:
            print(json.dumps({"pid": pid, "acl_check_error": exc.errno, "step": exc.strerror}), flush=True)
    print(json.dumps(qa_fixture(args.project, args.stage, args.python)), flush=True)
