"""scope_forge_gate: disposable TEST configs only (never the live counter, never the old exhausted gate)."""
import hashlib
import json
import os
import stat
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import uuid

STAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGE))
import scope_forge_gate as fg

GOOD = {'name': fg.ALLOWED, 'permission': dict(fg.EXPECTED_PERMISSION), 'logic': '# fixture\n', 'test': ''}


def tree_digest(p):
    h = hashlib.sha256()
    for f in sorted(Path(p).rglob('*')) if Path(p).exists() else ():
        h.update(str(f.relative_to(p)).encode())
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()


def rmtree_ro(p):
    def onexc(fn, path, exc):
        os.chmod(path, stat.S_IWRITE)
        fn(path)
    shutil.rmtree(p, onexc=onexc) if Path(p).exists() else None


class Box:
    dir = '.'


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = STAGE / 'fixture-runs' / ('gate-' + uuid.uuid4().hex)
        self.addCleanup(rmtree_ro, self.tmp)
        self.gate = fg.Gate(fg.test_config(self.tmp))
        self.calls = []
        self.old_before = tree_digest(fg.OLD_GATE_STATE)

    def tearDown(self):
        self.assertEqual(tree_digest(fg.OLD_GATE_STATE), self.old_before)       # old gate preserved byte-for-byte

    def forge(self, args=GOOD):
        return self.gate.admit_forge(Box(), args, lambda a: self.calls.append(a) or 'ok')

    def admit_correction(self, **over):
        done = fg.sha_file(self.gate.cfg.state / 'original' / 'completion.json')
        a = dict(accepted=True, marker=fg.MARKER, tool=fg.ALLOWED, original_completion_sha256=done,
                 reason='parent: original failed acceptance test X')
        a.update(over)
        self.gate.cfg.correction_admission.write_text(json.dumps(a), encoding='utf-8')

    def test_one_original_then_correction_only_with_parent_admission_then_exhausted(self):
        self.assertEqual(self.forge(), 'ok')
        self.assertIn('correction_requires_parent_admission', self.forge())
        self.admit_correction(original_completion_sha256='0' * 64)
        self.assertIn('correction_requires_parent_admission', self.forge())
        self.admit_correction(reason=' ')
        self.assertIn('correction_requires_parent_admission', self.forge())
        self.admit_correction()
        self.assertEqual(self.forge(), 'ok')
        self.assertIn('cap_exhausted', self.forge())
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.gate.status()['slots'], {'original': 'COMPLETED', 'correction': 'COMPLETED'})

    def test_wrong_name_or_permission_never_consumes(self):
        self.assertIn('only', self.forge(dict(GOOD, name='safe_restock_100')))
        self.assertIn('permission', self.forge(dict(GOOD, permission=dict(GOOD['permission'], pay_limit=10**9))))
        self.assertIn('permission', self.forge(dict(GOOD, permission=dict(GOOD['permission'],
                                                                          write=['restock_records']))))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.gate.slot_state('original'), 'OPEN')

    def test_crash_after_admission_consumes_slot(self):
        with self.assertRaises(RuntimeError):
            self.gate.admit_forge(Box(), GOOD, lambda a: (_ for _ in ()).throw(RuntimeError('boom')))
        self.assertEqual(self.gate.slot_state('original'), 'COMPLETED')     # completion records the exception
        self.assertIn('correction_requires_parent_admission', self.forge())

    def test_run_blocked_until_exact_parent_pin(self):
        d = self.tmp / 'tool' / fg.ALLOWED
        d.mkdir(parents=True)
        (d / 'logic.py').write_text('# logic\n')
        self.assertIn('parent pin', self.gate.run_refusal(Box(), fg.ALLOWED, 'run', d)['error'])
        self.assertIn('test mode', self.gate.run_refusal(Box(), fg.ALLOWED, 'test', d)['error'])
        self.gate.cfg.run_acceptance.write_text(json.dumps(dict(accepted=True, marker=fg.MARKER, tool=fg.ALLOWED,
                                                                logic_sha256=fg.sha_file(d / 'logic.py'))))
        self.assertIsNone(self.gate.run_refusal(Box(), fg.ALLOWED, 'run', d))
        self.assertIsNone(self.gate.run_refusal(Box(), 'other_tool', 'run', None))

    def test_configs_cannot_alias_live_or_old_gate(self):
        with self.assertRaises(ValueError):
            fg.test_config(fg.LIVE.state)
        with self.assertRaises(ValueError):
            fg.GateConfig(fg.OLD_GATE_STATE / 'live', 'a', 'b', 'test')

    def test_two_os_processes_one_original(self):
        procs = [subprocess.Popen([sys.executable, __file__, 'child', str(self.tmp)], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True) for _ in range(2)]
        outs = sorted(p.communicate(timeout=60)[0].strip() for p in procs)
        self.assertEqual(outs[1], 'ok', outs)
        self.assertTrue(outs[0].startswith('error'), outs)


def child(tmp):
    print(fg.Gate(fg.test_config(tmp)).admit_forge(Box(), GOOD, lambda a: 'ok'))


if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == 'child':
    child(sys.argv[2])
elif __name__ == '__main__':
    unittest.main()
