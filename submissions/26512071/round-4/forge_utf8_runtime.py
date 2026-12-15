"""Approved owned UTF-8 boundary hook for the official isolated forge runner.
No secrets, model calls or tool edits; shared official source stays unchanged.
"""
from contextlib import contextmanager
from pathlib import Path


class _RunnerUtf8:
    def __init__(self, original, runner):
        self._original = original
        self._runner = Path(runner).resolve()

    def __getattr__(self, name):
        return getattr(self._original, name)

    def run(self, args, *positional, **kwargs):
        # Only official Toolbox.run's exact isolated-runner shape is changed.
        # Do not alter arbitrary commands or the process-wide subprocess module.
        if (isinstance(args, (list, tuple)) and len(args) >= 3 and args[1] == '-I'
                and Path(args[2]).resolve() == self._runner):
            args = [args[0], '-I', '-X', 'utf8', *args[2:]]
        return self._original.run(args, *positional, **kwargs)


@contextmanager
def installed(kit):
    original = kit.subprocess
    kit.subprocess = _RunnerUtf8(original, kit.RUNNER)
    try:
        yield
    finally:
        kit.subprocess = original
