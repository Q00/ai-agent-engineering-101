"""Real full apply in an isolated ROOT/T fixture (no mocks of copy/write): the EXISTING apply_release.py (byte-equal
copy) copies the 4 candidate files, then migrate_activation rewrites the fixture PARENT_ACTIVATION_C.json, the
released candidate load_activation/status accept it with the SAME init/remaining/unresolved, and a parent-style
run pin passes the actual forge_gate.Gate.run_pin/run_refusal. Production files are hashed before/after (mutation 0).

Only deviation from production: PARENT_FROZEN.json stores ABSOLUTE real-ROOT keys, so the fixture copy is rebased
key-for-key onto the fixture root (identical sha values, asserted) and apply_release.FROZEN_FILE_SHA is set to the
rebased file's sha in the runner. Every other byte (apply_release.py, PARENT_LIVE_BEFORE.json, SOURCE_MANIFEST.json,
candidate, ledger, init, approvals, wrapper) is a raw copy. Fixture (incl. its .kit copies) is deleted afterwards."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

M = Path(__file__).resolve().parent
T = M.parent
ROOT = T.parents[2]
sys.path.insert(0, str(M))
import migrate_activation as mig  # noqa: E402

REL_T = mig.STAGE_REL
STAGE_FILES = ('apply_release.py', 'PARENT_LIVE_BEFORE.json', 'SOURCE_MANIFEST.json', 'forge_gate.py')
PROD_WATCH = [mig.ACTIVATION_REL, mig.OWNER_REL, '.kit/recurring_trade_100_v1.sqlite3',
              '.kit/recurring_trade_100_v1.sqlite3.init.json', 'recurring_trade_guard.py', *mig.FILES,
              REL_T + '/PARENT_RUN_ACCEPTANCE.json', 'tools/demand_quote_guard_100/logic.py']


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def prod_digest():
    return {r: sha(ROOT / r) for r in PROD_WATCH}


def run(argv, cwd):
    p = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, encoding='utf-8', timeout=300)
    return p.returncode, p.stdout, p.stderr


class FullApply(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prod_before = prod_digest()
        cls.fx = Path(tempfile.mkdtemp(prefix='mig-')).resolve()       # short path (Windows MAX_PATH); deleted after
        fx, ft = cls.fx, cls.fx / REL_T
        frozen = json.loads((T / 'PARENT_FROZEN.json').read_text(encoding='utf-8'))
        live = json.loads((T / 'PARENT_LIVE_BEFORE.json').read_text(encoding='utf-8'))['hashes']
        rels = {os.path.relpath(k, ROOT).replace('\\', '/') for k in frozen} | {k.replace('\\', '/') for k in live}
        rels |= set(m.split(':')[0] for m in []) | {'restock_price_integration.py', 'tools/demand_quote_guard_100/permission.yml',
                                                    'tools/demand_quote_guard_100/logic.py', 'tools/demand_quote_guard_100/forge.json',
                                                    'tools/demand_quote_guard_100/test.py', REL_T + '/logs/gate_marker.json'}
        rels |= {REL_T + '/' + f for f in STAGE_FILES} | {REL_T + '/candidate/' + f for f in mig.FILES}
        for r in sorted(rels):
            (fx / r).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / r, fx / r)
        cls.rebased = {str(fx / os.path.relpath(k, ROOT)): v for k, v in frozen.items()}
        raw = json.dumps(cls.rebased, indent=2).encode('utf-8')
        (ft / 'PARENT_FROZEN.json').write_bytes(raw)
        cls.runner = ft / 'run_release_fixture.py'
        cls.runner.write_text('import sys;sys.path.insert(0,%r);import apply_release as ar;ar.FROZEN_FILE_SHA=%r;'
                              'sys.exit(ar.main(sys.argv[1:]))\n' % (str(ft), hashlib.sha256(raw).hexdigest()), encoding='utf-8')
        cls.frozen, cls.live = frozen, live

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.fx, True)

    def test_full_release_then_migration_then_run_pin(self):
        fx, ft = self.fx, self.fx / REL_T
        # fixture provenance: byte-identical release program and snapshots, rebased keys only
        for f in ('apply_release.py', 'PARENT_LIVE_BEFORE.json', 'SOURCE_MANIFEST.json', 'forge_gate.py'):
            self.assertEqual(sha(ft / f), sha(T / f), f)
        self.assertEqual(sha(T / 'PARENT_FROZEN.json'), '2a2b1dfdb5ac8977bf4823183dd3a6cbb8ce042716913f4ec5c4938625bb93c3')
        self.assertEqual(sorted(self.rebased.values()), sorted(self.frozen.values()))
        self.assertEqual(len(self.rebased), len(self.frozen))
        ledger0, init0 = mig.ledger_view(fx), mig.init_id_of(fx)
        kit0 = {r: sha(fx / r) for r in ('.kit/recurring_trade_100_v1.sqlite3', '.kit/recurring_trade_100_v1.sqlite3.init.json', mig.OWNER_REL)}
        rc, out, err = run([sys.executable, '-I', str(self.runner), '--check-only'], fx)
        rep = json.loads(out)
        self.assertEqual((rc, rep['blockers'], rep['frozen']['frozen_ok']), (0, [], True), err)
        self.assertEqual(rep['frozen']['checked'], 89)
        # pre-release: migration blocked (release_not_applied), so it can never run first
        self.assertTrue(any(b.startswith('release_not_applied') for b in mig.check(fx)['blockers']))
        rel_ap = ft / 'RELEASE_APPROVAL.fixture.json'
        body = {'manifest_sha256': rep['manifest_sha256'], 'accepted_wrapper_logic_sha256': rep['wrapper_installed_sha256']}
        rel_ap.write_text(json.dumps(dict(body, accepted=False)), encoding='utf-8')
        rc, o = mig.release_apply(fx, rel_ap, runner=[sys.executable, '-I', str(self.runner)])
        self.assertEqual((rc, o.get('refused')), (3, 'release_approval_not_accepted_true'))
        self.assertIsNone(sha(fx / 'conditional_restock.py'))
        rel_ap.unlink()
        rel_ap.write_text(json.dumps(dict(body, accepted=True)), encoding='utf-8')
        rc, o = mig.release_apply(fx, rel_ap, runner=[sys.executable, '-I', str(self.runner)])
        self.assertEqual(rc, 0, o)
        for f in mig.FILES:                                           # REAL copy happened
            self.assertEqual(sha(fx / f), sha(T / 'candidate' / f), f)
        # migration: accepted:false template refused; approval generated by parent command; apply
        rep = mig.check(fx)
        self.assertEqual(rep['blockers'], [], rep['blockers'])
        self.assertEqual(rep['binding']['ledger'], ledger0)
        tpl, apr = ft / 'MIG_TEMPLATE.fixture.json', ft / 'MIG_APPROVAL.fixture.json'
        self.assertEqual(mig.main(['--root', str(fx), 'approval-template', '--out', str(tpl)]), 0)
        act_before = sha(fx / mig.ACTIVATION_REL)
        self.assertEqual(mig.apply(fx, tpl, attest_no_live_actor=True)[1]['refused'], 'approval_not_accepted_true')
        self.assertEqual(mig.main(['--root', str(fx), 'approve', '--confirm', '0' * 64, '--out', str(apr)]), 3)
        self.assertEqual(mig.main(['--root', str(fx), 'approve', '--confirm', rep['binding_sha256'], '--out', str(apr)]), 0)
        # copied real gate marker predates the release copy -> cached old actor -> refused
        self.assertEqual(mig.apply(fx, apr)[1].get('refused'), 'live_actor_started_before_release_reload_required')
        self.assertEqual(sha(fx / mig.ACTIVATION_REL), act_before)
        # old cached engine hazard: frozen OLD runtime bytes would accept the migrated file -> reload is mandatory
        old = fx / 'oldengine'
        old.mkdir()
        shutil.copyfile(ROOT / 'recurring_trade_runtime.py', old / 'recurring_trade_runtime.py')
        self.assertEqual(sha(old / 'recurring_trade_runtime.py'), '5ee5849733922a5bcb8c05805509cb4ef3b3c6111472ce971b04681c0991e899')
        marker = fx / mig.GATE_MARKER_REL                             # fixture-only simulated post-release actor start
        marker.write_text(json.dumps({'at': time.time() + 1}), encoding='utf-8')
        rc, o = mig.apply(fx, apr)
        self.assertEqual(rc, 0, o)
        self.assertTrue(o['applied'])
        p = o['post']['probe']
        self.assertEqual((p['loader_ok'], p['activated'], p['remaining_wei'], p['unresolved']),
                         (True, True, ledger0['remaining_wei'], ledger0['unresolved']))
        self.assertTrue(p['runtime_file'].lower().startswith(str(fx).lower()))
        self.assertEqual(mig.init_id_of(fx), init0)
        self.assertEqual(mig.ledger_view(fx), ledger0)
        self.assertEqual({r: sha(fx / r) for r in kit0}, kit0)          # SAME ledger/init/owner approval bytes
        act = json.loads((fx / mig.ACTIVATION_REL).read_text(encoding='utf-8'))
        for k, (rel, _) in {'conditional_sha256': mig.PROD['helper'], 'market_runtime_sha256': mig.PROD['market'],
                            'runtime_sha256': mig.PROD['runtime'], 'demand_facts_sha256': mig.PROD['demand_facts'],
                            'conditional_permission_sha256': mig.PROD['wrapper_permission'],
                            'executor_archive_logic_sha256': mig.PROD['archive']}.items():
            self.assertEqual(act[k], sha(fx / rel), k)
        self.assertEqual(act['conditional_logic_sha256'], [sha(fx / 'tools/demand_quote_guard_100/logic.py')])
        self.assertEqual(act['executor_logic_sha256'], [sha(fx / 'tools/safe_restock_100/logic.py')])
        self.assertEqual(act['init_id'], init0)
        self.assertEqual(act['previous_activation_sha256'], mig.LEGACY_ACTIVATION_SHA)
        self.assertTrue(mig.check(fx)['already_migrated'])
        applied_sha = sha(fx / mig.ACTIVATION_REL)                      # approval is single-use: bound to the
        self.assertEqual(mig.apply(fx, apr)[1].get('refused'), 'approval_binding_mismatch')   # pre-migration sha
        self.assertEqual(sha(fx / mig.ACTIVATION_REL), applied_sha)
        code = ('import sys;sys.path[:0]=[sys.argv[1],sys.argv[2]];import recurring_trade_runtime as rt;'
                'print(rt.__file__, rt.load_activation(sys.argv[2]) is not None)')
        rc, out, err = run([sys.executable, '-I', '-c', code, str(old), str(fx)], fx)
        self.assertEqual(rc, 0, err)
        self.assertTrue(out.strip().endswith('True'), out)              # documented hazard, see RESULT.md
        # run pin: template accepted:false rejected by the ACTUAL gate; parent approval passes it
        tplp = ft / 'RUN_PIN_TEMPLATE.fixture.json'
        self.assertEqual(mig.main(['--root', str(fx), 'run-pin-template', '--out', str(tplp)]), 0)
        self.assertEqual(mig.run_pin_approve(fx, '1' * 64)[0], 3)
        gate = ('import sys,json,types;sys.path.insert(0,sys.argv[1]);import forge_gate as fg;from pathlib import Path;'
                'g=fg.Gate(fg.GateConfig(Path(sys.argv[1])/"gate_state"/"fixture",Path(sys.argv[2]),"live"));'
                'tb=types.SimpleNamespace(dir=sys.argv[3]);'
                'print(json.dumps({"pin":g.run_pin(),"refusal":g.run_refusal(tb,fg.ALLOWED,"run",None)}))')
        rc, out, err = run([sys.executable, '-I', '-c', gate, str(ft), str(tplp), str(fx / 'tools')], fx)
        g = json.loads(out)
        self.assertIsNone(g['pin'])
        self.assertIn('run blocked', g['refusal']['error'])
        rc, o = mig.run_pin_approve(fx, mig.PROD['wrapper_logic'][1])
        self.assertEqual(rc, 0, o)
        self.assertEqual(mig.run_pin_approve(fx, mig.PROD['wrapper_logic'][1])[1]['refused'], 'run_pin_exists')
        rc, out, err = run([sys.executable, '-I', '-c', gate, str(ft), str(fx / mig.RUN_PIN_REL), str(fx / 'tools')], fx)
        g = json.loads(out)
        self.assertEqual((g['pin'], g['refusal']), (mig.PROD['wrapper_logic'][1], None), err)
        st = mig.status(fx)
        self.assertEqual((st['already_migrated'], st['probe']['activated'], st['run_pin']['contract_ok']), (True, True, True))
        print('FULL_APPLY_EVIDENCE', json.dumps({'fixture_release_files': {f: sha(fx / f) for f in mig.FILES},
                                                 'activation_sha256': sha(fx / mig.ACTIVATION_REL), 'probe': p,
                                                 'init_id': init0, 'ledger': ledger0, 'run_pin': g}), flush=True)

    def test_zz_production_mutation_zero(self):
        self.assertEqual(prod_digest(), self.prod_before)
        self.assertIsNone(self.prod_before[REL_T + '/PARENT_RUN_ACCEPTANCE.json'])
        self.assertEqual(self.prod_before['recurring_trade_runtime.py'], '5ee5849733922a5bcb8c05805509cb4ef3b3c6111472ce971b04681c0991e899')


if __name__ == '__main__':
    unittest.main(verbosity=2)
