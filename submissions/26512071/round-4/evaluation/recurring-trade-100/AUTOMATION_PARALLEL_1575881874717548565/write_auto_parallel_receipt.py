"""Runs the isolated tests + mutants, checks root/oldstage against PARALLEL_BASELINE.json, and writes (STAGE only):
AUTO_PARALLEL_RECEIPT.json, PARENT_COMMANDS.json, FOLLOWUP_REQUEST_scope_restock_100b.json,
FORUM_FACTS_CORRECTION_REQUEST.json. No HTTP, no git, no root writes."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
OLDSTAGE = STAGE.parent / 'SCOPE_EXPANSION_1575830041672032368'
PY = str(ROOT / '.venv' / 'Scripts' / 'python.exe')
TEST = 'test_automation_parallel.py'
SOURCES = ['automation_parallel.py', 'forum_facts_adapter.py', TEST, 'write_auto_parallel_receipt.py']
MUTANTS = {
    'drop_oneoff_meta_refusal': ('automation_parallel.py', "if route != 'oneoff' and set(meta) & ONEOFF_META_KEYS:",
                                 'if False:'),
    'drop_cost_basis_same_quote': ('automation_parallel.py',
                                   "if reg.get('cost_basis_quote_id') != quote['quote_id']", 'if False'),
    'drop_testing_first_branch': ('automation_parallel.py', "if getattr(kit, 'testing', False) and not args:",
                                  'if False:'),
    'drop_unknown_halts_all': ('automation_parallel.py', "        if s['unknown']:\n            raise Hold",
                               "        if False:\n            raise Hold"),
    'drop_cadence': ('automation_parallel.py', 'now - last < CADENCE_S', 'False'),
    'drop_provenance_check': ('automation_parallel.py', 'not OFFICIAL_PROVENANCE.fullmatch(provenance)', 'False'),
    'adapter_expired_promotional': ('forum_facts_adapter.py', "elif _num(exp) and exp <= now:", 'elif False:'),
    'adapter_ambiguous_ignored': ('forum_facts_adapter.py', "if unit_ids[u['unit']] != 1:", 'if False:'),
}


def _h(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(argv, cwd):
    r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, env={'PYTHONDONTWRITEBYTECODE': '1',
                       'SYSTEMROOT': __import__('os').environ.get('SYSTEMROOT', '')})
    tail = (r.stdout + r.stderr)[-1500:]
    ran = [ln for ln in tail.splitlines() if ln.startswith('Ran ')]
    return dict(argv=argv, cwd=str(cwd), exit=r.returncode, ran=ran[-1] if ran else None, tail=tail[-600:])


def baseline_check():
    b = json.loads((STAGE / 'PARALLEL_BASELINE.json').read_text(encoding='utf-8'))
    root_diff = {k: 'missing' if not (ROOT / k).is_file() else _h(ROOT / k)
                 for k, v in b['root_sources'].items() if not (ROOT / k).is_file() or _h(ROOT / k) != v}
    old_diff = {k: 'missing' if not (OLDSTAGE / k).is_file() else _h(OLDSTAGE / k)
                for k, v in b['old_stage_sources'].items() if not (OLDSTAGE / k).is_file() or _h(OLDSTAGE / k) != v}
    return dict(root_checked=len(b['root_sources']), root_changed=root_diff, oldstage=str(OLDSTAGE),
                oldstage_checked=len(b['old_stage_sources']), oldstage_changed=old_diff,
                stage_launcher_sha_preserved=_h(STAGE / 'scope_launch_candidate.py') == b['source_transport_original_sha'])


def mutants():
    out = {}
    for name, (f, old, new) in MUTANTS.items():
        with tempfile.TemporaryDirectory() as d:
            for s in ('automation_parallel.py', 'forum_facts_adapter.py', TEST, 'PARALLEL_BASELINE.json',
                      'scope_routing.py', 'scope_amendment_guard.py', 'scope_quote_gate.py'):
                shutil.copy(STAGE / s, Path(d) / s)
            src = (Path(d) / f).read_text(encoding='utf-8')
            assert src.count(old) == 1, name
            (Path(d) / f).write_text(src.replace(old, new), encoding='utf-8')
            r = subprocess.run([PY, '-I', str(Path(d) / TEST)], cwd=d, capture_output=True, text=True,
                               env={'PYTHONDONTWRITEBYTECODE': '1', 'AP_ROOT': str(ROOT),
                                    'SYSTEMROOT': __import__('os').environ.get('SYSTEMROOT', '')})
            fails = [ln for ln in r.stderr.splitlines() if ln.startswith(('FAIL:', 'ERROR:'))
                     and 'test_tested_modules_are_stage_files' not in ln]
            out[name] = dict(killed=r.returncode != 0 and bool(fails), failing=fails[:4])
    return out


def main():
    before = baseline_check()
    t = run([PY, '-I', TEST], STAGE)
    m = mutants()
    after = baseline_check()
    hashes = {s: _h(STAGE / s) for s in SOURCES if s != 'write_auto_parallel_receipt.py'}
    hashes['write_auto_parallel_receipt.py'] = _h(STAGE / 'write_auto_parallel_receipt.py')
    followup = dict(
        schema='followup-request-v1', tool='scope_restock_100b', admitted=False, sent=False, generation_gate=None,
        reason='scope_restock_100a original+correction both exhausted FAILED (no Tool); no official business artifact',
        requires_from_official_market_ai=[
            'RAW executable artifact bytes + sha256 (frozen; parent stores before any test)',
            'tools/<tool>/permission.yml write list incl. demand_checkout_records/<market-AI-SKU>.json',
            'named positive source contract: final reply carries exactly one {"scope_decision":{sku,obs,resale_credits,'
            'conditions}} (owned_integration.parse_decision compatible, unknown keys refused)',
            f'run(args, kit) returns automation_parallel.EXEC_SCHEMA={json.dumps(list(__import__("automation_parallel").EXEC_KEYS))}',
            'SDK forge testing: run({}, kit)/run(None, kit) with kit.testing -> status test_ok, inert, never invalid_args',
            'live args: shared admission only via automation_parallel.admission_tx semantics (one transaction, '
            'global100 across original/amendment/oneoff, unknown -> hold, cadence>=1800, unsold/SKU<=1, '
            'oneoff metadata refused on recurring)'],
        engineering_does_not_provide=['SKU', 'resale price', 'demand interpretation'],
        acceptance_test=f'{PY} -I {TEST} + parent SDK/FakeRPC run of the raw artifact (positive schema check)')
    forum = dict(
        schema='forum-facts-correction-request-v1', admitted=False, sent=False, frozen_source_rewritten=False,
        defect='frozen-v1-source.py:66 len(us)!=1 or len(cs)!=1 pins unit u-e5500db82f4b/SKU G02f9f99c '
               '(expires 1795761495, already past at 2026-11-27): missing/expired target -> whole facts unavailable '
               'even when another SKU is valid',
        instructions_for_official_market_ai=[
            'replace single-unit facts with per-unit join on unit.sku (see forum_facts_adapter.facts_adapter)',
            'never drop valid other SKUs; zero stock is a normal fact', 'expired units never promotional',
            'duplicate unit/SKU -> per-unit ambiguous, overall complete=False',
            'stock is not checkout eligibility/reservation: checkout_eligible unknown, held units not promoted',
            'trusted now injected, captured inventory/catalog only; promotional copy remains market AI choice'],
        fixture='test_automation_parallel.py::ForumFacts (legacy run of literal frozen source vs adapter)',
        official_doc_captures='none supplied to this stage; parent collects current official docs separately')
    (STAGE / 'FOLLOWUP_REQUEST_scope_restock_100b.json').write_text(json.dumps(followup, indent=1), encoding='utf-8')
    (STAGE / 'FORUM_FACTS_CORRECTION_REQUEST.json').write_text(json.dumps(forum, indent=1), encoding='utf-8')
    cmds = dict(
        check_only=[
            dict(argv=[PY, '-I', TEST], cwd=str(STAGE), expect='exit 0, Ran 19'),
            dict(argv=[PY, '-I', 'write_auto_parallel_receipt.py'], cwd=str(STAGE),
                 expect='rewrites stage receipts only; reruns tests+mutants'),
            dict(argv=[PY, '-I', '-c', "import sys; sys.path[:0]=[r'%s', r'%s']; import automation_parallel as a, "
                       "json; print(json.dumps(a.db_check_only(r'%s')))" % (STAGE, ROOT, ROOT / '.kit/recurring_trade_100_v1.sqlite3')],
                 cwd=str(STAGE), expect='ok true, unchanged true, init 220c8154...')],
        parent_migration=dict(explicit_approval=False, note='no migration performed or requested by this stage; '
                              'any future migration must pass automation_parallel.migration_check(before, after)'),
        not_done=['no install into root', 'no live executor', 'followup not admitted/sent', 'no business tool'])
    (STAGE / 'PARENT_COMMANDS.json').write_text(json.dumps(cmds, indent=1), encoding='utf-8')
    rec = dict(
        schema='auto-parallel-receipt-v1', model='claude-opus-5-5', test_run=t, mutants=m,
        mutants_killed=sum(v['killed'] for v in m.values()), mutants_total=len(m),
        source_sha256=hashes, baseline_before=before, baseline_after=after,
        root_unchanged=not before['root_changed'] and not after['root_changed'],
        oldstage_unchanged=not before['oldstage_changed'] and not after['oldstage_changed'],
        engineering_ready=dict(newsku_readiness=True, same_db_check_only=True, shared_admission_tx=True,
                               exec_schema=True, sdk_testing_seam=True, forum_facts_adapter=True,
                               scope='stage fixtures only; not installed'),
        missing=['official market AI RAW executable artifact (scope_restock_100a exhausted FAILED, no Tool)',
                 'deployment/install into root (parent)', 'owner-batch executor integration (other agent)',
                 'official forum facts correction by market AI'],
        business_success=False,
        fixture_executor_note='fixture_executor_run uses fixture DB schema + FakeRPC; NOT the business tool',
        parent_migration_explicit_approval=False,
        artifacts=['AUTO_PARALLEL_RECEIPT.json', 'PARENT_COMMANDS.json', 'FOLLOWUP_REQUEST_scope_restock_100b.json',
                   'FORUM_FACTS_CORRECTION_REQUEST.json'])
    (STAGE / 'AUTO_PARALLEL_RECEIPT.json').write_text(json.dumps(rec, indent=1, sort_keys=True), encoding='utf-8')
    print(json.dumps({k: rec[k] for k in ('mutants_killed', 'mutants_total', 'root_unchanged', 'oldstage_unchanged')}
                     | {'test': t['exit'], 'ran': t['ran'], 'launcher': after['stage_launcher_sha_preserved'],
                        'root_changed': after['root_changed'], 'old_changed': list(after['oldstage_changed'])[:5]}))
    return 0 if t['exit'] == 0 else 1


if __name__ == '__main__':
    sys.path[:0] = [str(STAGE), str(ROOT)]
    sys.dont_write_bytecode = True
    raise SystemExit(main())
