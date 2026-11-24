"""Trusted harness, run only *inside* bubblewrap with isolated Python."""

import ctypes
import errno
import json
import os
from pathlib import Path
import resource
import socket
import sys
import types


def guard():
    # More than per-process rlimits: prohibit creating descendants, joining/creating
    # namespaces and changing mounts, including via newer async syscall interfaces.
    library = ctypes.CDLL("libseccomp.so.2")
    library.seccomp_init.argtypes = (ctypes.c_uint32,)
    library.seccomp_init.restype = ctypes.c_void_p
    library.seccomp_syscall_resolve_name.argtypes = (ctypes.c_char_p,)
    library.seccomp_rule_add.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint)
    library.seccomp_load.argtypes = (ctypes.c_void_p,)
    library.seccomp_release.argtypes = (ctypes.c_void_p,)
    ctx = library.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("seccomp init failed")
    try:
        for name in ("clone", "clone3", "fork", "vfork", "execve", "execveat", "unshare", "setns",
                     "mount", "umount2", "pivot_root", "chroot", "open_tree", "move_mount",
                     "fsopen", "fsconfig", "fsmount", "fspick", "mount_setattr", "io_uring_setup",
                     "bpf", "ptrace", "process_vm_writev", "process_vm_readv", "fallocate", "memfd_create"):
            nr = library.seccomp_syscall_resolve_name(name.encode("ascii"))
            if library.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, nr, 0) != 0:
                raise RuntimeError("seccomp rule failed")
        if library.seccomp_load(ctx) != 0:
            raise RuntimeError("seccomp load failed")
    finally:
        library.seccomp_release(ctx)


def no_write(path):
    try:
        with open(path, "wb") as f:
            f.write(b"unexpected")
    except OSError:
        return
    raise RuntimeError("unexpected write")


def probe(port, sentinel):
    if (set(os.environ) - {"PWD", "LC_CTYPE"} or Path(sentinel).exists()
            or any(Path(p).exists() for p in ("/home", "/root", "/etc", "/proc", "/.kit"))):
        raise RuntimeError("unexpected mount or inherited environment")
    for path in (sentinel, "/escape", "/input/policy.json", "/usr/bin/python3"):
        no_write(path)
    for path in ("/work/probe", "/tmp/probe"):
        Path(path).write_bytes(b"ok")
    # Probe the listener we know is listening on the host, not an arbitrary closed port.
    with socket.socket() as conn:
        conn.settimeout(0.5)
        if conn.connect_ex(("127.0.0.1", int(port))) == 0:
            raise RuntimeError("host loopback exposed")
    try:
        os.fork()
    except PermissionError:
        pass
    else:
        raise RuntimeError("fork guard failed")
    if resource.getrlimit(resource.RLIMIT_AS)[1] > 268435456:
        raise RuntimeError("memory guard missing")


class MockKit:
    testing = True
    market = "https://market.invalid"
    name = "codedesk-test"
    shop_url = "https://shop.invalid"
    root = Path("/work")

    def token(self, role):
        return f"test-only-{role}"

    def address(self, role):
        return "0x" + "0" * 40

    def canon(self, obj):
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

    def sign(self, obj, role):
        return f"test-signature-{role}"

    def sign_jwt(self, payload, role):
        return f"test-jwt-{role}"

    def pay(self, to, wei, data_hex, role="buyer"):
        return "0x" + "0" * 64


def load(name):
    path = f"/input/{name}.py"
    space = {"__name__": f"candidate_{name}", "__file__": path}
    exec(compile(Path(path).read_bytes(), path, "exec"), space)
    return space


def run_test():
    # Preserve import compatibility. Tests mock only the operations they use;
    # default HTTP operations raise and cannot contact even a fake remote host.
    httpx = types.ModuleType("httpx")

    def offline(*args, **kwargs):
        raise OSError("httpx is an offline test stub")

    for name in ("Client", "AsyncClient", "request", "get", "post", "put", "patch", "delete"):
        setattr(httpx, name, offline)
    sys.modules["httpx"] = httpx
    Path("/work/policy.json").write_bytes(Path("/input/policy.json").read_bytes())

    kit = MockKit()
    dumps = json.dumps
    run, test = load("logic")["run"], load("test")["test"]
    calls = 0

    def checked_run(args, supplied_kit):
        nonlocal calls
        if supplied_kit is not kit or not isinstance(args, dict):
            raise ValueError("test must call run with a dict and the supplied mock kit")
        result = run(args, kit)
        dumps(result, allow_nan=False)
        calls += 1
        return result

    result = test(checked_run, kit)
    if not calls or result is False:
        raise RuntimeError("test did not exercise a successful run or returned False")


def main():
    guard()
    if sys.argv[1] == "probe":
        probe(*sys.argv[2:])
        print("codedesk: namespace and filesystem probe passed")
        return
    if sys.argv[1:] != ["test"]:
        raise RuntimeError("unknown mode")
    # Candidate output is never a verdict, even when printed at FD level.
    write, exit_now = os.write, os._exit
    verdict_fd = os.dup(1)
    with open("/dev/null", "wb") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
    try:
        run_test()
    except BaseException:
        exit_now(20)
    write(verdict_fd, b"codedesk: test returned after calling run, JSON result checked\n")
    exit_now(0)


if __name__ == "__main__":
    main()
