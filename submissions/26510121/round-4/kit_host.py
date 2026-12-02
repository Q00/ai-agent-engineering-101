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


DATA_ARTIFACT = "shop-data"


def single_data_artifact():
    """One data artifact per A2A task: each new answer's data replaces the previous one.

    The official household buyer pays the FIRST checkout_jwt among all of a task's artifacts, and the kit adds a new
    artifact for every answer. So a customer who declined the first item and accepted a second one paid the first
    (12/3: 서선아 paid the egg instead of the vegetables, 최옥숙 the tofu twice instead of the tea), and no second
    checkout in a conversation was ever paid in 24 h (0 of 17). With a fixed artifact id the a2a task store replaces
    the artifact, so the task only ever carries the latest checkout (or the withdrawal note after a decline)."""
    try:
        from a2a.server.tasks.task_updater import TaskUpdater
    except ImportError:
        return False
    original = TaskUpdater.add_artifact
    if getattr(original, "_single_data", False):
        return True

    async def add_artifact(self, parts, artifact_id=None, name=None, *args, **kwargs):
        if artifact_id is None and name == "data":
            artifact_id = DATA_ARTIFACT
        return await original(self, parts, artifact_id, name, *args, **kwargs)

    add_artifact._single_data = True
    TaskUpdater.add_artifact = add_artifact
    return True


def main():
    single_data_artifact()
    kit = Path(sys.argv[1]).resolve()
    sys.argv = [str(kit), *sys.argv[2:]]
    spec = importlib.util.spec_from_file_location("_round4_official_kit", kit)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.subprocess = CapturedProcesses()
    module.main()


if __name__ == "__main__":
    main()
