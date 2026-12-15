"""Post-forge phase equivalent of tests/test_apply_release.py (original unchanged; its raw 5/7 is preserved in
logs/apply_release7.*). Two original assertions encode the PRE-forge phase ('official_wrapper_..._not_forged' is
the only blocker / check-only exit 2). The wrapper is now installed with the exact accepted logic sha, so the
equivalent asserts no blockers, exit 0, installed sha == c6f3..., and the other 5 tests are inherited verbatim
(same NoWrites / tamper / mutation-0 tearDown)."""
import json, subprocess, sys, unittest
from pathlib import Path

T = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(T / 'tests'), str(T)]
import test_apply_release as tar  # noqa: E402

WRAPPER = 'c6f3e58c7044668d6792ca376cbe2a3373a616d2863434463b899397dad98976'


class ReleasePostForge(tar.Release):
    def test_actual_frozen_equality_then_only_wrapper_blocker(self):
        with tar.NoWrites() as nw:
            rep = tar.ar.check()
        self.assertEqual(nw.calls, [])
        self.assertTrue(rep['frozen']['frozen_ok'], rep['frozen'])
        self.assertEqual(rep['frozen']['checked'], len(tar.ar.frozen_snapshot()))
        for t in tar.live_targets():
            self.assertIn(str(Path(t).resolve()).lower(), tar.ar.frozen_snapshot())
        self.assertTrue(rep['candidate_considered'])
        self.assertEqual(rep['blockers'], [])                                    # post-forge phase
        self.assertEqual(rep['wrapper_installed_sha256'], WRAPPER)
        self.assertTrue(all(v['sha256'] == v['manifest'] for v in rep['candidate'].values()))

    def test_checkonly_process_is_inert(self):
        p = subprocess.run([sys.executable, '-I', str(T / 'apply_release.py'), '--check-only'], cwd=str(T),
                           capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(p.returncode, 0, p.stderr)                              # post-forge phase
        rep = json.loads(p.stdout)
        self.assertTrue(rep['frozen']['frozen_ok'])
        self.assertEqual(rep['blockers'], [])
        self.assertEqual(rep['frozen']['checked'], 89)


if __name__ == '__main__':
    unittest.main(verbosity=2)
