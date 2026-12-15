import json, hashlib, sys
from pathlib import Path
sys.path[:0] = ['.', '..']
import sale_native as sn
R = Path('completion_receipts/hold_identity_dispatch')
h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
before = dict((l.split()[1].lstrip('*'), l.split()[0]) for l in (R/'hashes_before.txt').read_text().splitlines())
db = Path(sn.ROOT) / '.kit/recurring_trade_100_v1.sqlite3'
rep = {
 'status': 'INCOMPLETE (partial): identity-preserving extension mode + offline proof of dispatch/negatives; full actual-HTTP->forge_runner->JWT chain under ACTUAL install NOT executed',
 'model': 'claude-opus-5-5',
 'red': {'file': 'RED_raw.txt', 'exit': 1, 'kind': 'AssertionError install_ready False after SaleRuntime.load (not import failure)'},
 'green': {'probe_real_hold_admission': 'GREEN_probe_real_hold_admission.txt exit 0',
           'test_hold_identity_dispatch': 'GREEN_test_hold_identity_dispatch.txt exit 0'},
 'regressions': {'suites': 8, 'tests': 40, 'all_ok': True, 'assertions_unchanged': True, 'files': 'REGRESSION_*.txt'},
 'acceptance': {
  'actual_install_identity_preserved_before_during_after_close': 'MET (install_ready True; _BOX_GUARDS funcs exact; rec.refs agent_app/Signer.do exact)',
  'original_sdk_pointer_from_INSTALL_originals': 'MET (chm.original_sdk_do() is rec[originals] Signer.do; restored by rollback)',
  'phase_registration_verified_not_callback': 'MET (exact sale_service.SaleRuntime class from known file, box in _BOX_GUARDS, runtime.is_open() = existing Parent HMAC/root/wallet/URL/source/generation readback)',
  'default_hold_no_phase': 'MET', 'wrong_authority_key_refused': 'MET',
  'other_tool_run_forge_still_denied': 'MET', 'sign_jwt_without_permit_refused': 'MET',
  'deleted_approval_refused': 'MET', 'after_close_and_after_rollback_no_phase': 'MET',
  'selected_unit_in_batch_hold_receipts_refuses': 'PARTIAL (read-only sqlite check implemented; test simulates via monkeypatched predicate, no real inserted-held-DB fixture)',
  'actual_agent_app_HTTP_POST_forge_runner_HTTP_Signer_ephemeral_JWT_under_actual_install': 'NOT MET (not executed in this bounded run; HoldBridge extension path to original SDK do is coded but unproven end-to-end)',
  'source_drift_foreign_grant_held_same_sku_zero_new_signatures_under_actual_install': 'NOT MET (covered only by pre-existing throwaway-subclass suites)',
  'prior_JWT_obligations_claims_journal_nonce_preserved': 'NOT VERIFIED in extension mode',
  'production_start_fresh_provider_sharedstate': 'OUT OF SCOPE / unfinished'},
 'source_manifest': {
  'candidate_hashes': {k: h(k) for k in ['candidate_hold_maintenance.py', 'sale_service.py', 'test_hold_identity_dispatch.py', 'probe_real_hold_admission.py']},
  'sale_service_before': before.get('sale_service.py'),
  'actual_hold_maintenance_before_after': [before.get('../hold_maintenance.py'), h('../hold_maintenance.py')],
  'observed_import_install_order': 'test imports actual hold_maintenance (unused for install; throwaway-subclass wrappers only) -> candidate_hold_maintenance.install(agent_kit) mutates agent_kit.Toolbox.__init__/Signer.do/agent_app + price_snapshot in place -> Toolbox instance gets HOLD guards -> SaleRuntime(hold_ext=candidate).load -> register_phase -> close -> _rollback',
  'shadowing': 'none: candidate module name distinct; HERE points to HOLD dir for REQUIRED_SOURCES/owner amendment; source_hash() hashes the candidate file'},
 'root': {'edits': 'none', 'original_hold_maintenance_unchanged': before.get('../hold_maintenance.py') == h('../hold_maintenance.py'),
          'root_db_path': str(db), 'root_db_sha256_now': h(db) if db.is_file() else None,
          'root_db_note': 'all DB access in tests is on temp-root byte copies; extension check opens DB mode=ro only'},
 'live': {'liveModel_jwt_sign_pay_quote_settle_join': 0, 'production_started': False, 'nativebootstrap_modified': False},
}
(R/'HOLD_IDENTITY_DISPATCH_REPORT.json').write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
print(json.dumps(rep['root']), rep['source_manifest']['actual_hold_maintenance_before_after'][0]==rep['source_manifest']['actual_hold_maintenance_before_after'][1])
