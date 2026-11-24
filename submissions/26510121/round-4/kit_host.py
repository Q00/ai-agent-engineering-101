"""Host the official kit with a Windows missing-output compatibility guard."""

import importlib.util
from pathlib import Path
import subprocess
import sys


class CapturedProcesses:
    def __getattr__(self, name):
        return getattr(subprocess, name)

    @staticmethod
    def run(*args, **kwargs):
        result = subprocess.run(*args, **kwargs)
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
