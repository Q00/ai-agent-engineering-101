"""Host the official kit with a Windows missing-output compatibility guard."""

import importlib.util
from pathlib import Path
import subprocess
import sys


class CapturedProcesses:
    def __getattr__(self, name):
        return getattr(subprocess, name)

    @staticmethod
    def run(command, *args, **kwargs):
        if (isinstance(command, (list, tuple)) and command[:1] and command[0] == sys.executable
                and len(command) >= 3 and command[1] == "-I" and kwargs.get("encoding") == "utf-8"):
            # Isolated CPython ignores PYTHONIOENCODING. Keep isolation and select UTF-8 explicitly.
            command = [*command[:2], "-X", "utf8", *command[2:]]
        result = subprocess.run(command, *args, **kwargs)
        if kwargs.get("capture_output"):
            blank = "" if kwargs.get("text") or kwargs.get("encoding") or kwargs.get("universal_newlines") else b""
            if result.stdout is None:
                result.stdout = blank
            if result.stderr is None:
                result.stderr = blank
        return result


def main():
    kit = Path(sys.argv[1]).resolve()
    sys.argv = [str(kit), *sys.argv[2:]]
    spec = importlib.util.spec_from_file_location("_round4_official_kit", kit)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.subprocess = CapturedProcesses()
    module.main()


if __name__ == "__main__":
    main()
