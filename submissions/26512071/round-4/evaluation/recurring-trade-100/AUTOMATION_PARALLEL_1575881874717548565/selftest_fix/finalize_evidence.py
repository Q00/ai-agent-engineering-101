"""Read-only source verification and task-local non-sensitive evidence finalizer."""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
import time

NS = Path(__file__).resolve().parent
STAGE = NS.parent
ROOT = STAGE.parents[2]
sys.path.insert(0, str(STAGE))
import scope_launch_candidate as L

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name, obj):
    (NS / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding='utf-8')

before = json.loads((NS / 'before_hashes.json').read_text())
changed = {p: {'before': h, 'after': sha(p)} for p, h in before.items() if sha(p) != h}
assert list(changed) == [str(STAGE / 'candidate/market_runtime.py')], changed
assert sha(STAGE / 'scope_launch_candidate.py') == '30184250b5f8c64e4b6cff59e5ccd5442b49913130da050f7ebd1b6eaea7bfa0'
base = json.loads((STAGE / 'SOURCE_BASELINE.json').read_text())
baseline_python = {p: sha(ROOT / p) == rec['sha256'] for p, rec in base['files'].items() if '/' not in p and p.endswith('.py')}
assert all(baseline_python.values())
closure = L.closure()
template = json.loads((NS / 'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json').read_text())
assert template['accepted'] is False and template['execution_accepted'] is False
assert all(template[k] == v for k, v in closure.items())
assert sha(NS / 'GENERATION_REQUEST.txt') == template['request_file_sha256']
assert L.final_sha(template['request_nonce'], (NS / 'GENERATION_REQUEST.txt').read_text()) == template['request_sha256']
paths = [STAGE / 'candidate/market_runtime.py', STAGE / 'candidate/recurring_trade_runtime.py', STAGE / 'scope_amendment_guard.py', STAGE / 'scope_forge_gate.py', STAGE / 'scope_launch_candidate.py', NS / 'test_sdk_forge_selftest.py', NS / 'launch_selftest_fix.py']
for p in paths:
    compile(p.read_bytes(), str(p), 'exec')

completion = STAGE / 'gate_state/live/original/completion.json'
admission = STAGE / 'gate_state/live/original/admission.json'
raws = []
for no, line in enumerate((ROOT / 'logs/react.jsonl').read_text(encoding='utf-8').splitlines(), 1):
    try:
        obj = json.loads(line)
    except ValueError:
        continue
    if obj.get('action') == 'forge_tool' and obj.get('args', {}).get('name') == 'scope_restock_100a':
        # Official logger emits source previews, not auth/prompt. Never include whole history/customer rows.
        assert not any(v in line for v in ['-----BEGIN', 'Bearer ', 'eyJhbGci'])
        raws.append({'source_line_1based': no, 'raw_line_sha256': hashlib.sha256(line.encode()).hexdigest(),
                     'raw_logged_action': obj,
                     'source_previews_truncated': {k: len(obj['args'][k]) == 303 and obj['args'][k].endswith('...') for k in ('logic', 'test')}})
save('ORIGINAL_FAILED_FORGE_EVIDENCE.json', {
    'completion_path': str(completion), 'completion_sha256': sha(completion),
    'completion': json.loads(completion.read_text()), 'admission': json.loads(admission.read_text()),
    'admission_sha256': sha(admission), 'logged_actions': raws,
    'logger_contract': 'agent_kit.Mind.run_once logs string args as v[:300]+... when length>300; previews are not full source',
    'recovery': 'Original failed source unavailable: SDK removes failed .new-name directory; completion installed_sha256 all null. Only original admission full-logic digest and truncated log previews survive. Do not reconstruct/claim full raw generated source.',
    'official_forge_log_rows': [json.loads(l) for l in (ROOT / 'logs/forge.jsonl').read_text().splitlines() if 'scope_restock_100a' in l],
})

events = [json.loads(x) for x in (NS / 'opus.stream.jsonl').read_text().splitlines() if x.strip()]
result = next(x for x in reversed(events) if x.get('type') == 'result')
models = sorted({x.get('message', {}).get('model') for x in events if x.get('type') == 'assistant' and x.get('message', {}).get('model')})
assert models == ['claude-opus-5-5'], models
reg = json.loads((NS / 'REGRESSIONS.json').read_text())
assert all(x['exit'] == 0 for x in reg)
counts = {x['test']: int(re.search(r'Ran (\d+) tests', x['tail']).group(1)) for x in reg}
assert counts == {'test_source_reader_dispatch': 9, 'test_wiring_candidate': 14, 'test_scope_forge_gate': 6}
log = (NS / 'RUN_sdk_final.log').read_text()
assert 'Ran 4 tests' in log and log.rstrip().endswith('OK')
proof = json.loads((NS / 'NATIVE_POSITIVE_PROOF.json').read_text())
assert proof['financial_intent_rows'] == 0 and proof['live_gate_unchanged']
assert not (STAGE / 'gate_state/live/correction/admission.json').exists()
assert not (STAGE / 'PARENT_CORRECTION_ADMISSION.json').exists()
source_hash = {str(p.relative_to(ROOT)): sha(p) for p in paths}
source_hash.update({str(NS.relative_to(ROOT)) + '/PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json': sha(NS / 'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json'), str(NS.relative_to(ROOT)) + '/GENERATION_REQUEST.txt': sha(NS / 'GENERATION_REQUEST.txt')})
save('SOURCE_HASH.json', dict(source_files=source_hash, current_launch_closure=closure, root_baseline_python=baseline_python, changed_existing_sources=changed))
receipt = dict(schema='sdk-forge-selftest-fix-v1', status='SOURCE_VERIFIED_PARENT_ACTIVATION_PENDING',
    at=time.time(), changed_existing_sources=changed, root_baseline_python_unchanged=baseline_python,
    scope_guard_unchanged=True, source_transport_301842_preserved=True, sdk_unchanged=True,
    model_authorship={'process': json.loads((NS / 'opus_process.json').read_text()), 'models': models,
        'subtype': result['subtype'], 'reported_num_turns': result['num_turns'],
        'configured_max_turns': 6, 'configured_budget_usd': 1.5, 'cost_usd': result['total_cost_usd'],
        'artifact_acceptance': 'saved candidate implementation compiled and independently exercised despite worker error_max_turns; no continuation launched',
        'hermes_fixture_edits': 'Corrected test signature run(args,kit), replaced HOLD dummy with successful echo, accounted denied_events, added real delegated signer observers/intent scan and closed SQLite handles; no parent substantive runtime edits'},
    tests={'new_sdk_forge_cases': 4, 'regressions': counts, 'prior_110': 'not reclassified as SDK native positive'},
    proof=proof, source_hash_file='selftest_fix/SOURCE_HASH.json',
    original_completion_sha256=sha(completion), original_failed_forge_evidence='selftest_fix/ORIGINAL_FAILED_FORGE_EVIDENCE.json',
    safety={'official_requests_sent': 0, 'live_forge_slots_consumed': 0, 'actor_stop_reload': False,
            'real_pay_or_jwt': False, 'correction_admitted': False, 'live_original': 'COMPLETED', 'live_correction': 'OPEN'},
    namespace={'template': str(NS / 'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json'), 'accepted': False,
               'request': str(NS / 'GENERATION_REQUEST.txt'), 'old_template_request_overwritten': False},
    limitations=['Native positive is harmless dummy SDK generation/runner test, NOT a generated procurement business-tool positive or trade.',
                 'Actor still holds old in-memory candidate; parent-only replacement and original-completion-bound correction admission required before exactly one correction.'])
save('SDK_FORGE_SELFTEST_FIX_RECEIPT.json', receipt)
print(json.dumps({'status': receipt['status'], 'changed': changed, 'counts': counts, 'sdk_cases': 4, 'completion_sha256': sha(completion)}, indent=2))
