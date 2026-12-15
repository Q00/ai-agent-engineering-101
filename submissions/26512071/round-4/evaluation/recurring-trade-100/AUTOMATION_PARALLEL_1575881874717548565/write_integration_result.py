"""Writes INTEGRATION_RESULT.json from saved run receipts (no tests are rerun here)."""
import hashlib
import json
import re
import time
from pathlib import Path

S = Path(__file__).resolve().parent
ROOT = S.parents[2]
REL = S.relative_to(ROOT).as_posix()
PY = (ROOT / '.venv/Scripts/python.exe').as_posix()
ENV = 'Git Bash: env -u PYTHONHOME -u PYTHONPATH PYTHONNOUSERSITE=1, interpreter flag -s, cwd ROOT'


def h(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tail(n):
    t = (S / n).read_text(encoding='utf-8', errors='replace')
    m = re.findall(r'Ran (\d+) tests? in [^\n]*\n\n(OK|FAILED[^\n]*)', t)
    return dict(file=n, sha256=h(S / n), ran=int(m[-1][0]) if m else None, result=m[-1][1] if m else 'unparsed')


def run(script, exit_code, receipt=None, extra=(), **kw):
    item = dict(argv=[PY, '-s', script, *extra], exit=exit_code)
    if receipt:
        item.update(tail(receipt))
    item.update(kw)
    return item


chk = json.loads((S / 'RUN_owned_scope_apply_check.json').read_text(encoding='utf-8'))
out = dict(
    schema='owned-integration-result-v1', at=time.strftime('%Y-%m-%dT%H:%M:%S%z'), author='claude-opus-5-5',
    stage='OWNED_RUNTIME_INTEGRATION_CANDIDATE', status='CANDIDATE_SAVED_TESTS_GREEN_NOT_INSTALLED',
    production_scope_expanded=False, official_market_tool_success=False,
    live_actions='none: no root install, DB migration, actor stop/start, pay/JWT/reservation, cron, credential '
                 'change, git commit or memory write',
    note='All positives are fixture-DB plumbing with the official fetchers PATCHED to fixture bytes; not an official '
         'market-tool success.',
    new_files={n: h(S / n) for n in ('owned_integration.py', 'test_owned_integration.py', 'OWNED_SOURCE_PINS.json',
                                    'OWNED_HANDOFF_PACKET.json', 'CHECKPOINT-OWNED-1.json',
                                    'write_integration_result.py')},
    changed_existing_staged_files={}, changed_root_files={},
    root_files_now={n: h(ROOT / n) for n in ('recurring_trade_runtime.py', 'market_runtime.py',
                                            'conditional_restock.py', 'recurring_trade_guard.py')},
    runs=dict(cwd=ROOT.as_posix(), interpreter=PY, env=ENV, items=[
        run(f'{REL}/test_owned_integration.py', 1, 'RUN_owned_integration_1.txt', ['-v'],
            genuine_failure='WinError32 unlinking a lease whose fd was still open; runtime.signer() factory class '
                            'lacks recurring_guard. Fixed: fd closed after write; compose inside __new__'),
        run(f'{REL}/test_owned_integration.py', 0, 'RUN_owned_integration_2.txt', ['-v']),
        run('evaluation/recurring-trade-100/test_recurring_trade_guard.py', 0, 'RUN_owned_regress_original27.txt'),
        run(f'{REL}/test_scope_amendment.py', 0, 'RUN_owned_regress_scope_amendment.txt'),
        run(f'{REL}/test_scope_routing.py', 0, 'RUN_owned_regress_scope_routing.txt'),
        run(f'{REL}/test_scope_forge_gate.py', 0, 'RUN_owned_regress_scope_forge_gate.txt'),
        run(f'{REL}/scope_apply.py', 0, None, ['--check'], file='RUN_owned_scope_apply_check.json', ok=chk['ok'],
            problems=chk['problems'], ledger_unchanged_since_baseline=chk.get('ledger_unchanged_since_baseline')),
        run(f'{REL}/parent_boundary_probes.py', 0, None, file='RUN_owned_parent_boundary_probes.json',
            sha256=h(S / 'RUN_owned_parent_boundary_probes.json')),
        run(f'{REL}/owned_integration.py', 0, None, ['--handoff'], env='PYTHONPATH=ROOT;scripts/round4',
            file='OWNED_HANDOFF_PACKET.json')]),
    design=dict(
        ordering='Two distinct stages in one OwnedReview: decision_stage(final_text) writes the official decision; '
                 'execute(args) runs only afterwards, only for that decision id/sha, with scope_routing.precheck and '
                 'condition verification BEFORE base_call; single use. Tested at oi.dispatch (the Toolbox boundary): '
                 'the executor call list stays empty on every refusal.',
        provenance='OwnedReview.begin creates the fixed-path lease itself (O_EXCL; identity = inode + exact bytes); '
                   'the session issues the nonce; an opaque non-picklable in-process token is minted per decision and '
                   'consumed once by OwnedLedger.record_official_decision. Refused: caller flags/objects/forged '
                   'tokens, customer text, pre-existing or swapped lease, snapshots older than 1800 s, replays. '
                   'Staged sa.AmendmentLedger.record_official_decision stays INERT (file unchanged).',
        db='Candidate migration 2 (OWNED_BINDING_DDL): immutable owned_invocations (unique nonce/final/decision sha) '
           'and trigger market_decisions_owned_binding replacing market_decisions_official_pending. Applied to '
           'fixture DBs only.',
        constraints='The model supplies sku/obs/resale/conditions only; snapshot bindings are server-owned; '
                    'unspecified conditions -> null; extra keys (budget, official, ...) refused; requested '
                    'grade/life/max_credits and unknown catalog kind must be verifiable from the official catalog '
                    'row or the call is refused.',
        status='status_global(): remaining/spent from AmendmentLedger.global_snapshot (both routes); error -> HOLD.',
        signer='runtime.signer() returns a factory class without recurring_guard, so runtime_signer_candidate '
               'composes sa.amendment_signer over the rg/cr chain inside __new__; with no amendment pins it delegates '
               'to the unchanged runtime.signer (tested).',
        registration='stage_registration writes registration_<sku>.json to a staging dir only, cost basis from the '
                     'accepted quote, native_business_ready=False always.'),
    known_limits=[
        'The in-process token defends against caller-supplied values, not against arbitrary code already running in '
        'the runtime process with raw DB write access (it could insert both binding and decision rows); the trigger '
        'only enforces that a binding row exists and the sha is not duplicated.',
        'The official catalog fetch and owned demand collector were patched in tests and not exercised live.'],
    blockers=[
        'Root wiring NOT installed: recurring_trade_runtime.review must use OwnedReview.begin instead of its own '
        'LEASE os.open (same fixed path), call snapshots()+issue_nonce() before the prompt and decision_stage on the '
        'nonce-bound final reply, then route the Mind tool call through dispatch(); call_hook / market_runtime '
        'DeskToolbox.call -> oi.dispatch for scope_restock_100a; status -> status_global; signer -> '
        'runtime_signer_candidate.',
        'Migration 2 is not in the scope_apply PLAN (scope_apply.py left byte-identical to avoid staged drift); the '
        'parent must add it and re-baseline SOURCE_BASELINE.json + scope_routing.DEPENDENCIES pins in one change.',
        'Official scope_restock_100a generation has not run (forge gate SCOPE_EXPANSION_1575830041672032368/'
        'scope_forge_gate/v1 unused); the two-stage decision prompt contract is not yet in GuardMind/review_context.',
        'Checkout/price registration stays HOLD (generic_checkout_unregistered) until the official tool and a real '
        'SDK fixture are verified and the parent installs the staged registration.'],
    next_gate=dict(
        owner='parent',
        step='independent acceptance of this candidate source',
        commands=[f'cd {ROOT.as_posix()}',
                  f'{PY} -s {REL}/test_owned_integration.py -v   (scrubbed env; expect 20 OK)',
                  f'{PY} -s {REL}/scope_apply.py --check   (expect ok=true, problems=[])',
                  f'PYTHONPATH=ROOT;scripts/round4 {PY} -s {REL}/owned_integration.py --handoff   '
                  '(compare with OWNED_HANDOFF_PACKET.json)'],
        then='parent feeds OWNED_HANDOFF_PACKET.json into the scope_launch_gated.py --run source transport (market '
             'generation of scope_restock_100a with decision_contract), then installs root wiring + migration 2 as '
             'one reviewed change; no production migration before both are accepted.'))
(S / 'INTEGRATION_RESULT.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
print(json.dumps(out['new_files'], indent=1))
for r in out['runs']['items']:
    print(r.get('file'), r['exit'], r.get('ran'), r.get('result', r.get('ok')))
