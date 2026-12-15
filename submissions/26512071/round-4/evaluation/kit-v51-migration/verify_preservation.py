"""Read-only audit of this migration against its frozen pre-update byte manifest.
Run with the Round4 venv; stdout is a manifest, never credentials or file contents.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = ROOT.parents[2]
PIN = '48195af332f3a4d35cc8b43782b993483a627bb0'
ALLOWED = {
    'terra_runtime.py', 'launch_round4.py', 'evaluation/test_terra_runtime.py',
    'evaluation/run_terra_regressions.py', 'evaluation/run_offline.py',
    'audit_scope.py', 'verify_offline.py', 'SETUP.md', 'TUNING_SETUP.md',
    'evaluation/TERRA_INTEGRATION.md',
}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=REPO)


def main():
    before = json.loads((HERE/'before.json').read_text(encoding='utf-8'))
    changed, removed, preserved = [], [], []
    current_hashes = {}
    for rel, digest in before['hashes'].items():
        path = REPO/rel
        if not path.exists():
            removed.append(rel)
            continue
        now = hashlib.sha256(path.read_bytes()).hexdigest()
        current_hashes[rel] = now
        (preserved if now == digest else changed).append(rel)
    changed_owned = {str((REPO/p).relative_to(ROOT)).replace('\\', '/') for p in changed}
    assert not removed, removed
    assert changed_owned == ALLOWED, sorted(changed_owned ^ ALLOWED)
    official = {}
    for name in ('agent_kit.py', 'cli_model.py', 'maroo.py', 'miniapp.py'):
        rel = 'scripts/round4/'+name
        blob, raw = git('show', PIN+':'+rel), (REPO/rel).read_bytes()
        assert raw.replace(b'\r\n', b'\n') == blob, rel
        blob_id = git('rev-parse', PIN+':'+rel).decode().strip()
        assert git('hash-object', '--path', rel, rel).decode().strip() == blob_id
        official[rel] = dict(upstream_blob=blob_id, canonical_sha256=hashlib.sha256(blob).hexdigest(),
                             working_sha256=hashlib.sha256(raw).hexdigest(), raw_bytes_equal=(raw == blob))
    authored_tracked = git('diff', '--name-only', PIN).decode().splitlines()
    assert all(p.startswith('submissions/26512071/round-4/') for p in authored_tracked)
    status = git('status', '--porcelain=v1', '-uall').decode()
    assert all(line[3:].startswith('submissions/26512071/round-4/') for line in status.splitlines())
    assert all(line in status.splitlines() for line in before['status'].splitlines()), 'preexisting dirty state changed'
    git('merge-base', '--is-ancestor', PIN, 'HEAD')
    git('merge-base', '--is-ancestor', before['head'], 'HEAD')
    forbidden = ['shop_wallet.key', 'buyer_wallet.key', '.kit', 'notes.md', 'card.json',
                 'logs/forge.jsonl', 'logs/react.jsonl', 'logs/agent-kit.log', 'logs/app.jsonl']
    assert not any((ROOT/p).exists() for p in forbidden)
    assert not list((ROOT/'tools').glob('*/logic.py'))
    # Source-only scan; never print a candidate secret or scan private environments.
    import re
    secret = re.compile(r'sk-(?:proj-)?[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}')
    authored = [ROOT/p for p in sorted(ALLOWED)] + [ROOT/'evaluation/test_kit_v51.py', Path(__file__)]
    assert not any(secret.search(p.read_text(encoding='utf-8')) for p in authored)
    report = dict(status='PASS', observed_utc=datetime.now(timezone.utc).isoformat(),
        official_pin=PIN, prior_pin='3dd6116ba5ac73ea9a34f31e6afc811389b3cb37',
        invoked_version='v5.1', official_import=official,
        preexisting_file_count=len(before['hashes']), preserved_preexisting_file_count=len(preserved),
        intentional_changed_preexisting_files=sorted(changed), removed_preexisting_files=removed,
        intentional_source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in authored},
        preserved_preexisting_sha256={p:current_hashes[p] for p in preserved},
        original_dirty_entries_preserved=True, upstream_and_student_history_preserved=True,
        authored_tracked_paths=authored_tracked, authored_scope='only submissions/26512071/round-4',
        source_secret_scan='PASS', production_artifacts_absent=forbidden,
        model_calls=0, live_startup=False, registration=False, signing=False, payments=False)
    print(json.dumps(report, indent=2))


if __name__ == '__main__': main()
