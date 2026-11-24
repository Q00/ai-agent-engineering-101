"""Linux-only test isolation. Never fall back to running the shared forge runner."""

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile


class SandboxUnavailable(RuntimeError):
    pass


RUNNER = Path(__file__).with_name("codedesk_test_runner.py").resolve()
RESULT = b"codedesk: test returned after calling run, JSON result checked\n"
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
                and all(Path(p).is_file() for p in ("/usr/bin/bwrap", "/usr/bin/prlimit"))):
            raise SandboxUnavailable("bubblewrap, prlimit or the system Python runtime is missing")

    def _invoke(self, directory, *args):
        command = [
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
                                      cwd="/", env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}) as process:
                    try:
                        code = process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        process.wait()
                        return None, b""
                output.seek(0)
                return code, output.read(512)
        except OSError:
            raise SandboxUnavailable("could not launch bubblewrap") from None

    def verify(self, candidate):
        with tempfile.TemporaryDirectory(prefix="codedesk-") as folder:
            # Only this input subdirectory is visible. The sibling is a host-side escape sentinel.
            directory = Path(folder) / "input"
            directory.mkdir(mode=0o700)
            sentinel = Path(folder) / "host-only"
            sentinel.write_bytes(b"host-only")
            for field in ("logic", "test"):
                (directory / f"{field}.py").write_bytes(candidate[field].encode("utf-8"))
            (directory / "policy.json").write_text(json.dumps({"mode": "balanced", "testing": True}),
                                                   encoding="utf-8")
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                code, result = self._invoke(directory, "probe", str(listener.getsockname()[1]), str(sentinel))
            if (code, result) != (0, PROBE) or sentinel.read_bytes() != b"host-only":
                raise SandboxUnavailable("bubblewrap probe failed (namespace, runtime, or resource guard)")
            code, result = self._invoke(directory, "test")
            ok = (code, result) == (0, RESULT)
            error = None if ok else (
                "sandbox timed out" if code is None else f"trusted test did not pass (exit {code})"
            )
            return {"ok": ok, "error": error, "exit": code, "probe": "passed",
                    "result": "run invoked; JSON result checked; generated test completed" if ok else None}
