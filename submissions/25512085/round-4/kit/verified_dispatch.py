# ONJONGIL: Verify the Shop snapshot in the kit, not in the unchanged upstream runner.
"""Materialize a verified, run-local tool bundle for the official positional CLI."""
from contextlib import contextmanager
from pathlib import Path
import tempfile

import tool_versions as versions


@contextmanager
def runner_input(project, selected):
    """Re-read the authentic forge record and preserve exact verified source bytes."""
    current = versions.read_version(project / "tools", selected.name)
    if current != selected:
        raise ValueError("tool bundle changed after selection")
    # Prefer OS temp dir (always writable under strict project-root ACLs), fallback to project dir.
    try:
        tmp_cm = tempfile.TemporaryDirectory(prefix="onj-kit-call-")
    except OSError:
        scratch = versions.safe_path(project, project)
        tmp_cm = tempfile.TemporaryDirectory(prefix=".kit-call-", dir=scratch)
    with tmp_cm as directory:
        folder = Path(directory)
        for name, raw in current.as_bytes().items():
            with (folder / name).open("xb") as stream:
                stream.write(raw)
        # This is a runner input, not a new forge record or tool publication.
        if tuple(versions.bounded(folder / name, versions.FILE_MAX)
                 for name in versions.FILES) != selected.files:
            raise ValueError("runner input changed")
        yield folder
