"""Load a watchdog for tests and reject operational entry points on live paths."""

import functools
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

WATCHDOG = Path(__file__).resolve().parents[2] / "watchdog.py"
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()
LIVE_ROOT = (Path.home() / "r4-v1").resolve()


def require_temporary(path):
    path = Path(path).resolve()
    if not path.is_relative_to(TEMP_ROOT) or path.is_relative_to(LIVE_ROOT):
        raise AssertionError(f"watchdog tests require a temporary path: {path}")


def guard(watchdog, method, paths, arguments, *, snapshot=False):
    @functools.wraps(method)
    def checked(*args, **kwargs):
        for name in paths:
            require_temporary(getattr(watchdog, name))
        for index, name in enumerate(arguments):
            require_temporary(args[index] if len(args) > index else kwargs[name])
        if snapshot:
            source = Path(args[0] if args else kwargs["snap"]).resolve()
            if not source.is_relative_to(Path(watchdog.MD, "snap").resolve()):
                raise AssertionError(f"snapshot outside the test meta directory: {source}")
        return method(*args, **kwargs)

    return checked


def forbid_processes(*args, **kwargs):
    raise AssertionError("watchdog tests must mock process launches")


def load_watchdog():
    spec = importlib.util.spec_from_file_location("watchdog", WATCHDOG)
    watchdog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(watchdog)
    watchdog.subprocess = SimpleNamespace(DEVNULL=watchdog.subprocess.DEVNULL, run=forbid_processes,
                                          Popen=forbid_processes)
    for name in ("judge", "check10", "pin_check", "watch_policy", "main"):
        setattr(watchdog, name, guard(watchdog, getattr(watchdog, name), ("AG", "MD"), ()))
    watchdog.restart_with = guard(watchdog, watchdog.restart_with, ("HOME", "AG", "MD"), ("snap",), snapshot=True)
    watchdog.rehydrate_archives = guard(watchdog, watchdog.rehydrate_archives, (), ("data",))
    watchdog.queue_tick_after_keep = guard(watchdog, watchdog.queue_tick_after_keep, ("MD",), ())
    return watchdog


def isolate_watchdog(case, watchdog):
    root = case.enterContext(tempfile.TemporaryDirectory())
    case.enterContext(patch.multiple(watchdog, HOME=root, AG=root, MD=root))
