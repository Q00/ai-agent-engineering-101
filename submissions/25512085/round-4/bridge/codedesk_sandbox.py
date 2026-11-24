"""Linux-only test isolation. Never fall back to running the shared forge runner."""

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import uuid


class SandboxUnavailable(RuntimeError):
    pass


RUNNER = Path(__file__).with_name("codedesk_test_runner.py").resolve()
HOST_GUARD = Path(__file__).resolve()
MEMORY = 268435456
TASKS = 16
RESULT = b"codedesk: test returned after calling run, JSON result checked\n"
CANDIDATE_FAILURE = b"codedesk: candidate did not complete its test\n"
PROBE = b"codedesk: namespace and filesystem probe passed\n"


class Sandbox:
    def __init__(self):
        if not sys.platform.startswith("linux"):
            raise SandboxUnavailable("Linux bubblewrap is required")
        self.python = Path("/usr/bin/python3").resolve()
        self.stdlib = Path("/usr/lib") / self.python.name
        self.libraries = [p for p in (
            Path("/lib/x86_64-linux-gnu"), Path("/lib64"), Path("/lib/aarch64-linux-gnu")
        ) if p.is_dir()]
        if not (self.python.is_file() and self.stdlib.is_dir() and self.libraries
                and Path("/sys/fs/cgroup/cgroup.controllers").is_file()
                and all(Path(p).is_file() for p in (
                    "/usr/bin/bwrap", "/usr/bin/prlimit", "/usr/bin/systemd-run", "/usr/bin/systemctl"))):
            raise SandboxUnavailable("bubblewrap, systemd cgroup v2, prlimit or Python is unavailable")

    @staticmethod
    def _manager_env():
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}
        for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
            if key in os.environ:
                env[key] = os.environ[key]
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        return env

    def _invoke(self, directory, *args):
        unit = f"codedesk-{uuid.uuid4().hex}.service"
        env = self._manager_env()
        command = [
            "/usr/bin/systemd-run", "--user", "--quiet", "--pipe", "--wait", "--collect", f"--unit={unit}",
            "-p", f"MemoryMax={MEMORY}", "-p", "MemorySwapMax=0", "-p", f"TasksMax={TASKS}",
            "-p", "RuntimeMaxSec=8s", "-p", "TimeoutStopSec=1s", "-p", "KillMode=control-group",
            "-p", "Type=exec", "--",
            "/usr/bin/python3", "-I", "-B", "-S", str(HOST_GUARD), "--verify-service", unit,
            "/usr/bin/prlimit", "--as=268435456:268435456", "--cpu=3:3",
            "--fsize=65536:65536", "--core=0:0", "--nofile=64:64", "--",
            "/usr/bin/bwrap", "--unshare-all", "--new-session", "--die-with-parent",
            "--cap-drop", "ALL", "--clearenv", "--unshare-user",
            "--ro-bind", str(self.python), "/usr/bin/python3",
            "--ro-bind", str(self.stdlib), str(self.stdlib),
        ]
        for path in self.libraries:
            command += ["--ro-bind", str(path), str(path)]
        command += [
            "--dev", "/dev", "--remount-ro", "/dev", "--tmpfs", "/work",
            "--tmpfs", "/tmp", "--ro-bind", str(directory), "/input",
            "--ro-bind", str(RUNNER), "/runner.py", "--remount-ro", "/",
            "--chdir", "/work", "--", "/usr/bin/python3", "-I", "-B", "-S", "/runner.py", *args,
        ]
        try:
            with tempfile.TemporaryFile() as output:
                with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output,
                                      stderr=subprocess.DEVNULL, start_new_session=True,
                                      cwd="/", env=env) as process:
                    try:
                        code = process.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        process.wait()
                        try:
                            subprocess.run(
                                ["/usr/bin/systemctl", "--user", "kill", "--kill-who=all", "--signal=KILL", unit],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                cwd="/", env=env, timeout=2, check=False)
                        except (OSError, subprocess.TimeoutExpired):
                            pass  # service also has an independent runtime and stop deadline
                        return None, b""
                output.seek(0)
                return code, output.read(512)
        except OSError:
            raise SandboxUnavailable("could not launch bounded systemd/bubblewrap isolation") from None

    def verify(self, candidate):
        with tempfile.TemporaryDirectory(prefix="codedesk-") as folder:
            # Only this input subdirectory is visible. The sibling is a host-side escape sentinel.
            directory = Path(folder) / "input"
            directory.mkdir(mode=0o700)
            sentinel = Path(folder) / "host-only"
            sentinel.write_bytes(b"host-only")
            for field in ("logic", "test"):
                (directory / f"{field}.py").write_bytes(candidate[field].encode("utf-8"))
            (directory / "permissions.json").write_text(json.dumps(candidate["permission"]), encoding="utf-8")
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                code, result = self._invoke(directory, "probe", str(listener.getsockname()[1]), str(sentinel))
            if (code, result) != (0, PROBE) or sentinel.read_bytes() != b"host-only":
                raise SandboxUnavailable("bubblewrap probe failed (namespace, runtime, or resource guard)")
            code, result = self._invoke(directory, "test")
            ok = (code, result) == (0, RESULT)
            completed = isinstance(code, int) and code != 0 and result == CANDIDATE_FAILURE
            if ok or completed:
                error = None if ok else "candidate did not complete its test"
            else:
                error = "sandbox timed out" if code is None else f"no trusted test verdict (exit {code})"
            return {"ok": ok, "error": error, "exit": code, "probe": "passed", "test_verdict": ok or completed,
                    "result": "run invoked; JSON result checked; generated test completed" if ok else None}


def exec_in_verified_service(unit, executable, *args):
    """Trusted host prelude; never receives or executes candidate code."""
    entry = next((line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines()
                  if line.startswith("0::")), "")
    path = Path("/sys/fs/cgroup") / entry.lstrip("/")
    if not entry.startswith("/") or path.name != unit or executable != "/usr/bin/prlimit":
        raise OSError("isolated service cgroup not present")
    for filename, expected in (("memory.max", MEMORY), ("memory.swap.max", 0), ("pids.max", TASKS)):
        if (path / filename).read_text().strip() != str(expected):
            raise OSError("required cgroup resource limit missing")
    os.execve(executable, [executable, *args], {"PATH": "/usr/bin:/bin", "LC_ALL": "C"})


if __name__ == "__main__":
    if len(sys.argv) < 4 or sys.argv[1] != "--verify-service":
        raise SystemExit(2)
    exec_in_verified_service(*sys.argv[2:])
