"""Bubblewrap jail used for everything the meta agent does not fully trust: the codex process and the tests of
tool code taken from a goal draft.

Inside the jail the home directory is an empty tmpfs, so the shop folder (~/r4-v1/agent with the wallet keys,
secrets/claim_code, the kit) does not exist. /tmp, /mnt (Windows drives) and /run (user D-Bus, WSL interop) are
empty too, and the jail has its own PID namespace, so /proc shows no other process (the shop's environment holds
the claim code). Only the paths passed in are bound back.
"""

import os

HOME = os.path.expanduser("~")
ROOT = os.environ.get(
    "R4META_ROOT", HOME + "/r4-v1"
)  # tests point this at a fake shop tree
A = os.path.dirname(os.path.abspath(__file__))
BWRAP = A + "/bin/bwrap"
VENV = os.environ.get("R4META_VENV", ROOT + "/.venv")
RUNNER = os.environ.get("R4META_RUNNER", ROOT + "/market-kit/forge_runner.py")
PATH = A + "/bin:/usr/local/bin:/usr/bin:/bin"


def bwrap(rw=(), ro=(), net=False, cwd=None, over=()):
    """Command prefix for a jailed process. rw/ro: paths bound at the same place; over: (source, target) file
    binds; net: keep the network (needed by codex to reach its API)."""
    cmd = [
        BWRAP,
        "--ro-bind",
        "/",
        "/",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        "/mnt",
        "--tmpfs",
        "/run",
        "--tmpfs",
        HOME,
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--new-session",
        "--die-with-parent",
        "--setenv",
        "PATH",
        PATH,
        "--setenv",
        "HOME",
        HOME,
        "--unsetenv",
        "WSL_INTEROP",
        "--unsetenv",
        "WSLENV",
        "--unsetenv",
        "DBUS_SESSION_BUS_ADDRESS",
        "--unsetenv",
        "XDG_RUNTIME_DIR",
    ]
    if net:
        if os.path.exists(
            "/mnt/wsl/resolv.conf"
        ):  # WSL: /etc/resolv.conf is a link into /mnt/wsl
            cmd += ["--ro-bind", "/mnt/wsl/resolv.conf", "/mnt/wsl/resolv.conf"]
    else:
        cmd += ["--unshare-net"]
    for p in ro:
        if os.path.exists(p):
            cmd += ["--ro-bind", p, p]
    for p in rw:
        cmd += ["--bind", p, p]
    for src, dst in over:
        cmd += ["--ro-bind", src, dst]
    if cwd:
        cmd += ["--chdir", cwd]
    return cmd
