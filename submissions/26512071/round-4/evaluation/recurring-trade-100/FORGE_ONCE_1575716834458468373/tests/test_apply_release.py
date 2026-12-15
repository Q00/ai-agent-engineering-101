"""apply_release.py (TASK): actual frozen-bytes equality before any candidate consideration; tamper refusal with
in-memory read patches only; mutation-0 proof (no writes, copyfile never called). Never applies anything."""
import builtins
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

T = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(T))
import apply_release as ar  # noqa: E402

REAL_READ = ar.read_bytes


def digest_all():
    paths = sorted(set(json.loads(ar.FROZEN_FILE.read_text(encoding='utf-8'))) | set(live_targets()) |
                   {str(ar.ROOT / f) for f in ar.FILES} | {str(ar.ROOT / p) for p in ar.PROTECTED})
    return {p: (hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None) for p in paths}


def live_targets():
    live = json.loads(ar.LIVE_BEFORE_FILE.read_text(encoding='utf-8'))['hashes']
    return [str(ar.ROOT / k) for k in live if k.replace(chr(92), '/') not in ar.LIVE_BEFORE_EXCLUDED]


class NoWrites:
    """Any write-mode open / Path write / copy raises and is counted."""
    def __enter__(self):
        self.calls = []
        real_open, real_os_open = builtins.open, os.open

        def guard_open(f, mode='r', *a, **k):
            if any(c in mode for c in 'wax+'):
                self.calls.append(('open', str(f), mode))
                raise AssertionError('write attempted: %s' % f)
            return real_open(f, mode, *a, **k)

        def guard_os_open(f, flags, *a, **k):
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
                self.calls.append(('os.open', str(f)))
                raise AssertionError('write attempted: %s' % f)
            return real_os_open(f, flags, *a, **k)

        def boom(name):
            def f(*a, **k):
                self.calls.append((name, a[:2]))
                raise AssertionError(name)
            return f
        self.ps = [patch.object(builtins, 'open', guard_open), patch.object(os, 'open', guard_os_open),
                   patch.object(shutil, 'copyfile', boom('copyfile')), patch.object(shutil, 'copy', boom('copy')),
                   patch.object(Path, 'write_bytes', boom('write_bytes')), patch.object(Path, 'write_text', boom('write_text'))]
        for p in self.ps:
            p.start()
        return self

    def __exit__(self, *a):
        for p in self.ps:
            p.stop()


def tampered(target, mode):
    target = str(Path(target).resolve()).lower()

    def rb(p):
        if str(Path(p).resolve()).lower() == target:
            if mode == 'missing':
                raise FileNotFoundError(p)
            return REAL_READ(p) + b'\n#tamper'
        return REAL_READ(p)
    return rb


class Release(unittest.TestCase):
    def setUp(self):
        self.before = digest_all()
        (T / 'tmp').mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(dir=T / 'tmp', prefix='release-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.approval = self.tmp / 'approval.json'
        rep = ar.check()
        self.approval.write_text(json.dumps({'manifest_sha256': rep.get('manifest_sha256'),
                                             'accepted_wrapper_logic_sha256': rep.get('wrapper_installed_sha256')}))

    def tearDown(self):
        self.assertEqual(digest_all(), self.before)                   # mutation 0 on every protected/candidate target

    def test_actual_frozen_equality_then_only_wrapper_blocker(self):
        with NoWrites() as nw:
            rep = ar.check()
        self.assertEqual(nw.calls, [])
        self.assertTrue(rep['frozen']['frozen_ok'], rep['frozen'])
        self.assertEqual(rep['frozen']['checked'], len(ar.frozen_snapshot()))
        self.assertGreaterEqual(rep['frozen']['checked'], len(json.loads(ar.FROZEN_FILE.read_text(encoding='utf-8'))) + 2)
        for t in live_targets():                                       # ledger/init/checkout/restock_records covered
            self.assertIn(str(Path(t).resolve()).lower(), ar.frozen_snapshot())
        self.assertTrue(rep['candidate_considered'])
        self.assertEqual(rep['blockers'], ['official_wrapper_demand_quote_guard_100_not_forged'])

    def test_every_protected_and_frozen_file_tamper_or_missing_refused(self):
        targets = sorted(set(json.loads(ar.FROZEN_FILE.read_text(encoding='utf-8'))) | set(live_targets()) |
                         {str(ar.ROOT / k) for k in ar.NATIVE_PINS})
        n = 0
        with patch.object(shutil, 'copyfile') as cp:
            for t in targets:
                for mode in ('bytes', 'missing'):
                    with self.subTest(t=t, mode=mode), patch.object(ar, 'read_bytes', tampered(t, mode)):
                        with NoWrites() as nw:
                            rep = ar.check()
                        self.assertEqual(nw.calls, [])
                        self.assertFalse(rep['frozen']['frozen_ok'])
                        self.assertFalse(rep['candidate_considered'])
                        self.assertNotIn('candidate', rep)
                        self.assertTrue(any(b.startswith('protected_drift:') for b in rep['blockers']), rep['blockers'])
                        self.assertEqual(ar.main(['--apply', '--approval', str(self.approval)]), 3)
                        n += 1
            self.assertEqual(cp.call_count, 0)
        self.assertEqual(n, 2 * len(targets))

    def test_frozen_snapshot_file_tamper_refused(self):
        with patch.object(ar, 'read_bytes', tampered(ar.FROZEN_FILE, 'bytes')), patch.object(shutil, 'copyfile') as cp:
            rep = ar.check()
            self.assertEqual(rep['blockers'], ['frozen_snapshot_unavailable:frozen_snapshot_file_tampered'])
            self.assertEqual(ar.main(['--apply', '--approval', str(self.approval)]), 3)
            self.assertEqual(cp.call_count, 0)

    def test_live_before_snapshot_file_tamper_refused(self):
        with patch.object(ar, 'read_bytes', tampered(ar.LIVE_BEFORE_FILE, 'bytes')), patch.object(shutil, 'copyfile') as cp:
            rep = ar.check()
            self.assertEqual(rep['blockers'], ['frozen_snapshot_unavailable:live_before_snapshot_file_tampered'])
            self.assertFalse(rep['candidate_considered'])
            self.assertEqual(ar.main(['--apply', '--approval', str(self.approval)]), 3)
            self.assertEqual(cp.call_count, 0)

    def test_generation_json_is_the_only_live_exclusion(self):
        gen = str((ar.ROOT / ar.LIVE_BEFORE_EXCLUDED[0]).resolve()).lower()
        self.assertNotIn(gen, ar.frozen_snapshot())
        with patch.object(ar, 'read_bytes', tampered(ar.ROOT / ar.LIVE_BEFORE_EXCLUDED[0], 'bytes')):
            self.assertTrue(ar.check()['frozen']['frozen_ok'])

    def test_protected_list_must_be_covered_by_snapshot(self):
        with patch.object(ar, 'PROTECTED', ar.PROTECTED + ('customer_desk_not_frozen.py',)):
            rep = ar.check()
        self.assertIn('protected_not_in_frozen_snapshot:customer_desk_not_frozen.py', rep['blockers'])
        self.assertFalse(rep['candidate_considered'])

    def test_checkonly_process_is_inert(self):
        p = subprocess.run([sys.executable, '-I', str(T / 'apply_release.py'), '--check-only'], cwd=str(T),
                           capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(p.returncode, 2, p.stderr)
        rep = json.loads(p.stdout)
        self.assertTrue(rep['frozen']['frozen_ok'])
        self.assertEqual(rep['blockers'], ['official_wrapper_demand_quote_guard_100_not_forged'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
