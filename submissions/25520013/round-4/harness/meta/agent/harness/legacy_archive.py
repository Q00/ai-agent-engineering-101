"""Archive only retired shop inputs and restore them when reverting that release."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import toolsource


DATA = (
    "notes.md", "data/plan.json", "data/score.json", "data/status.jsonl",
    "data/policy_view.json", "data/policy_log.jsonl", "data/lessons.json",
    "data/playbook.json", "data/playbook_verification.json",
)
ARCHIVE_INDEX = "legacy_inputs_archive.json"


def paths():
    tools = [f"tools/.internal/{name}" for name in sorted(toolsource.ARCHIVED_INTERNAL)]
    source = [f"toolsrc/{name}" for name in sorted(toolsource.ARCHIVED_INTERNAL)]
    return tools + source + list(DATA)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def move(agent, meta, previous_snap, moved):
    """Record archival paths before later deployment steps can fail."""
    archive = Path(tempfile.mkdtemp(prefix="legacy-inputs-", dir=meta / "snap"))
    manifest = {}
    for name in paths():
        source = agent / name
        if not source.exists():
            continue
        if source.is_symlink():
            raise ValueError(f"refusing to archive a symlink: {name}")
        entries = [source] if source.is_file() else sorted(source.iterdir())
        if any(path.is_symlink() or not path.is_file() for path in entries):
            raise ValueError(f"unexpected archival layout: {name}")
        manifest[name] = {entry.name: digest(entry) for entry in entries}
        destination = archive / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.rename(destination)
        moved.append((source, destination))
    record = {"archive": str(archive), "files": manifest}
    (archive / "manifest.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n")
    (previous_snap / ARCHIVE_INDEX).write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n")
    return record


def restore(snapshot, agent):
    marker = snapshot / ARCHIVE_INDEX
    if not marker.is_file():
        return
    record = json.loads(marker.read_text())
    archive = Path(record["archive"])
    if not archive.is_relative_to(snapshot.parent) or not archive.name.startswith("legacy-inputs-"):
        raise ValueError("invalid legacy archive reference")
    for name in DATA:
        expected = record["files"].get(name)
        source, destination = archive / name, agent / name
        if not expected or destination.exists():
            continue
        if source.is_symlink() or digest(source) != expected.get(source.name):
            raise ValueError(f"legacy archive bytes differ: {name}")
        shutil.copy2(source, destination)
