"""Emit task-local, explicitly non-activation receipts from actual test results. No live DB/network access."""
import hashlib
import json
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import decision_transport_launch as dt

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def put(name, obj):
    (HERE / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def main():
    final = json.loads((HERE / 'HOLD_EXECUTION_TESTS_final2.txt').read_text(encoding='utf-8').splitlines()[0])
    legacy = json.loads((HERE / 'HOLD_EXECUTION_TESTS_legacy.txt').read_text(encoding='utf-8').splitlines()[0])
    evidence = json.loads((HERE / 'HOLD_EXECUTION_POSITIVE_EVIDENCE.json').read_text(encoding='utf-8'))
    assert final['ok'] and final['ran'] == 133 and legacy['ok'] and legacy['ran'] == 58
    assert len(evidence['receipts']) == len(evidence['broadcasts']) == 2
    assert all(r['ready'] is False and r['certificate_verified'] is True for r in evidence['receipts'])
    owner = json.loads((HERE / 'PARENT_HOLD_OWNER_AMENDMENT.json').read_bytes())
    assert owner['execution_accepted'] is False
    sources = dt.source_hashes()
    for name in ['test_owner_hold_transport.py', 'test_hold_run_approved_sdk.py', 'HOLD_EXECUTION_run_tests.py']:
        sources[name] = digest(HERE / name)
    # This manifest deliberately does NOT claim the separately owned maintenance closure was inspected.
    put('HOLD_EXECUTION_SOURCE_CLOSURE.json', {'accepted': False, 'source_closure': False,
        'verified_transport_source_manifest_sha256': dt.source_manifest_sha(), 'files': sources,
        'excluded_pending_parent_integration': ['hold_maintenance.py and its installed dependency closure'],
        'owner_amendment_sha256': digest(HERE / 'PARENT_HOLD_OWNER_AMENDMENT.json')})
    put('HOLD_EXECUTION_TEST_ARGV.json', {'cwd': str(HERE), 'integration_and_regression': final,
        'original_guard_and_scope': legacy,
        'integration_only_argv': [final['argv'][0], str(HERE / 'HOLD_EXECUTION_run_tests.py'), 'integration', 'test_hold_run_approved_sdk']})
    parent = json.loads((HERE / 'PARENT_BATCH_EXECUTE_COMMANDS.json').read_bytes())
    put('HOLD_EXECUTION_PARENT_COMMANDS.json', {'execution_accepted': False, 'quote_accepted': False,
        'pay_accepted': False, 'commands_not_executed': parent['parent_commands'],
        'gate': 'FIRST integrate and independently exercise the real maintenance hook, freeze its full source closure; THEN refresh source/capture/nonce/lease approvals through parent. Prior command document source digest is stale; these argv are proposal only.'})
    put('HOLD_EXECUTION_APPROVAL_TEMPLATE.false.json', {'schema': 'decision-execute-approval-v1',
        'execute_accepted': False, 'quote_accepted': False, 'pay_accepted': False,
        'source_manifest_sha256': dt.source_manifest_sha(), 'capture_sha256': None, 'server_nonce': None,
        'lease_id': None, 'max_units': 2, 'pay_limit_credits': None, 'gas_reserve_credits': None, 'max_gas_wei': None,
        'acquisition_mode': 'hold_pending_registration',
        'owner_hold_amendment_sha256': digest(HERE / 'PARENT_HOLD_OWNER_AMENDMENT.json'),
        'hold_owner_message_id': '1575912758547845241', 'hold_parent_message_id': '1575881874717548565',
        'hold_risk_acknowledged': False, 'install_batch_amendment': {'accepted': False, 'anchor': None},
        'install_hold': {'accepted': False, 'owner_message_id': '1575912758547845241',
            'init_id': '220c8154419839e0ba505ae653543794', 'lifetime_wei': 100000000000000000000,
            'source_sha256': {n: sources[n] for n in ['owner_batch.py','native_transport.py']}}})
    put('HOLD_EXECUTION_CLOSED.json', {
        'schema': 'hold-execution-offline-closure-v1', 'status': 'SDK_TWO_UNIT_POSITIVE_REAL_MAINTENANCE_HOOK_PENDING',
        'source_closure': False, 'execution_accepted': False, 'quote_accepted': False, 'pay_accepted': False,
        'production_trades_performed': 0,
        'raw_catalog_bridge_verified': True, 'decision_hash_rewritten': False,
        'raw_format': 'exact UTF-8 bytes SHA256; strict duplicate/nonfinite/overflow rejection; exact SKU membership',
        'legacy_format': 'explicit legacy_fixture_canonical_dict; never represented as raw digest',
        'same_db_batch_and_hold_migration_verified': True, 'original_init_id': '220c8154419839e0ba505ae653543794',
        'fixture_full_run_approved_two_units_verified': True,
        'positive_path': 'actual agent_kit.Model stage1+stage2 -> HMAC sealed capture -> fixed approval -> same DB batch/hold install + nonce/lease -> NativeKit -> actual imported agent_kit.Signer.do -> maroo.pay -> fake RPC real ephemeral transaction signatures -> authenticated fake quote/confirm q1,q2 -> authentic ephemeral market certs + actual inventory facts -> HELD ready=false -> capability revoke',
        'positive_maintenance_limitation': 'FixtureMaintenance explicitly injected at dt.hold_maintenance. Production pre/post maintenance verification was NOT completed or claimed.',
        'positive_evidence': 'HOLD_EXECUTION_POSITIVE_EVIDENCE.json',
        'verified_module_counts': final['module_counts'], 'final_test_count': final['ran'],
        'legacy_test_count': legacy['ran'], 'failures': 0, 'errors': 0,
        'negative_coverage': ['false money approvals', 'raw SHA mismatch', 'strict JSON and SKU case',
            'wrong cert', 'wrong grade', 'UNKNOWN after first confirmed unit', 'nonce replay',
            'wrong install owner/init/lifetime/source', 'missing maintenance pre-DB', 'maintenance exclusion false',
            'invented class with agent_kit.Signer namespace rejected by actual class identity'],
        'maintenance_hook': dict(dt.HOLD_MAINTENANCE_HOOK, pre_db_consumer='decision_transport_launch.py:840',
            post_install_consumer='decision_transport_launch.py:868 verify_hold_install(con, ROOT)'),
        'remaining_parent_action': 'Integrate actual maintenance interface and pinned installed closure; rerun positive without FixtureMaintenance. Do not remove fail-closed gate solely for an approval boolean.',
        'author': {'model': 'claude-opus-5-5', 'max_turns': 22, 'worker_subtype': 'error_max_turns',
            'reported_num_turns': 23, 'total_cost_usd': 1.6205316,
            'hermes_followup': 'schema column correction; install-before-nonce ordering; strict float overflow; actual SDK class-identity guard; isolated negatives and independent runtime verification'},
        'boundary_incidents': ['Initial broad baseline accidentally ran existing test_batch_cli read-only live DB/status/balance/catalog/inventory GET probes. It was not fixture-only; no production quote/pay or trading activation was performed. The suite had 218 tests and 2 pre-existing failures (legacy verify_capture expectation and stale CLI fail-closed reason). Do not rerun that suite for offline acceptance.',
            'Legacy guard suite includes MigrationOnRealLedgerCopy, which reads/copies the live ledger before migrating the fixture copy; no original ledger mutation was requested.',
            'Initial focused runner inherited system TMPDIR; subsequently corrected to an explicit task-local fixture directory.'],
        'files_modified': ['owner_batch.py','decision_transport_launch.py','test_owner_hold_transport.py'],
        'files_not_modified': ['hold_maintenance.py','batch_capture.py','PARENT_HOLD_OWNER_AMENDMENT.json'],
        'receipts': ['HOLD_EXECUTION_SOURCE_CLOSURE.json','HOLD_EXECUTION_TEST_ARGV.json',
            'HOLD_EXECUTION_PARENT_COMMANDS.json','HOLD_EXECUTION_APPROVAL_TEMPLATE.false.json',
            'HOLD_EXECUTION_TESTS_final2.txt','HOLD_EXECUTION_TESTS_legacy.txt']})
    print(json.dumps({'closure': False, 'fixture_two_unit_positive': True,
        'final_tests': final['ran'], 'legacy_tests': legacy['ran'], 'money_approval': False}))
if __name__ == '__main__':
    main()
