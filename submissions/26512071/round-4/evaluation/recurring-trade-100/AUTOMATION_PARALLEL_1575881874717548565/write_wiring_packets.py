"""Writes WIRING_RESULT.json and NEXT_PARENT_PACKET.json from tmp/finalize_state.json (real subprocess exits)."""
import hashlib
import json
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
PY = str(ROOT / '.venv/Scripts/python.exe')
st = json.loads((STAGE / 'tmp/finalize_state.json').read_text(encoding='utf-8'))
old = json.loads((STAGE / 'PARENT_COMMAND_PACKET.json').read_text(encoding='utf-8'))
shape = json.loads((STAGE / 'OFFICIAL_CONTRACT_SHAPE.json').read_text(encoding='utf-8'))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
S = str(STAGE)

result = dict(
    schema='scope-wiring-result-v1', author='claude-opus-5-5', stage='CANDIDATE_WIRING_NOT_INSTALLED',
    status='CANDIDATE_COMPLETE_NOT_INSTALLED' if st['green'] else 'INCOMPLETE_TESTS_RED', incomplete_missing=[] if st['green'] else ['see runs'], launcher=dict(file='scope_launch_candidate.py', preflight_file='CANDIDATE_LAUNCH_PREFLIGHT.txt', template='PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json', request='GENERATION_REQUEST.txt', implements=['candidate preload + __file__/sha assert before activate.py runpy', 'ScopeSigner accepted only in candidate mode from candidate file', 'SourceTransport(GatedToolbox(DeskToolbox)) scope_source_read: 9-file sha-pinned allowlist, offset/limit<=16000, no glob/abs/traversal; call/run/listing delegate otherwise', 'GenerationMind: source index only for exact nonce-bound request in miniapp shape; a2a/customer/mixed/altered/raw-sender negatives; WORLD/FORMAT unchanged', 'acceptance binds launcher+gate+base launcher+all sources+request nonce/sha; template accepted=false; old gates untouched']), tests_green=st['green'], mro_fix='PARENT_REAL_MRO_RED fixed: DeskToolbox.call(scope_restock_100a) -> super().call (MemoryToolbox.call -> SDK Toolbox.call -> self.run) -> guarded DeskToolbox.run admits ONCE; regression RealMRO with only terminal SDK Toolbox.run spied (1 admission, 1 SDK run, .call/.run repeats refused, stats path ran); review outcome executed only when result ok is True else execution_failed; actor fixture no longer patches MemoryToolbox.call', final_correction_done={'3_no_keyword_sku_preselection': 'context carries catalog rows/sha only; model pages full official snapshot via actor-side scope_snapshot_read (exact bridge snapshot ids, sha re-check, offset/limit<=50)', '2_direct_run': 'DeskToolbox.run -> rt.scope_run -> scope_call with the original SDK run as single executor delegate; direct run before grant denied (cross-process test)', '4_sender': 'only kind=human, frm a person in your app (..), no data/task, exact nonce-bound text; a2a copy of prompt rejected (cross-process test)'}, official_fetch_disclosure='official catalog was read twice in the previous checkpoint (one saved sanitized shape, one unsaved sizing read); none in this checkpoint',
    production_scope_expanded=False, official_market_tool_success=False, live_activation=False,
    live_actions='none: no root write, DB migration on production, actor stop/start, pay/JWT/reservation, cron, '
                 'budget reset, auth rotation, git commit, memory write',
    root_sources_unchanged=st['root_unchanged'], root_now=st['root_now'], candidate_manifest=st['man'],
    staged_pins=st['pins'], runs=st['runs'],
    wiring=dict(
        recurring_trade_runtime=['signer->ScopeSigner (no anchor: _legacy_signer; anchor: '
                                 'oi.runtime_signer_candidate(original_signer=_legacy_signer))',
                                 'status -> oi.status_global (global both routes) ; active_note + SCOPE_NOTE',
                                 'call_hook: scope_restock_100a -> scope_call -> bridge_execute',
                                 'review: no anchor -> _legacy_review verbatim; anchor -> _scope_review (CLI, '
                                 'OwnedReview.begin = the one O_EXCL lease; bridge file; decision_stage; stage 2)',
                                 'review_context: legacy + scope_review_context (exact nonce-bound text sha, every '
                                 'event; sender string never trusted)',
                                 'scope_register: HOLD unless SETTLED + validated_quote same-quote proof; never READY'],
        market_runtime=['DeskToolbox.call: scope_restock_100a -> recurring_trade_runtime.scope_call (same class, MRO '
                        'unchanged); GuardMind.context unchanged (calls rt.review_context)'],
        conditional_restock=['scope_conditions / scope_quote_problem / customer_funds_problem / scope_eligible, '
                             'CALLED by rt.bridge_execute and rt.scope_register'],
        demand_facts=['scope_catalog_rows (human retail/cost-floor keys dropped)', 'scope_demand_obs (exact snapshot '
                      'refs, non-customer/secret dropped)', 'scope_context_packet (<=6000, demand-named rows when '
                      'catalog >30 rows, fail closed, never truncated)'],
        scope_apply=['migrate_owned_binding (migration 2: exact OWNED_BINDING_DDL, same DB/init, original rows + '
                     'global spent/remaining compared; never re-applied); migrate() runs it after migration 1',
                     'check(): overlays WIRING_STAGED_PINS.json for staged deltas; SOURCE_BASELINE root untouched'],
        owned_integration=['runtime_signer_candidate(original_signer=...) required; refuses rt.signer (recursion)']),
    cross_process=dict(
        design='CLI review process and live actor share ONLY the root filesystem + ledger DB: fixed lease bytes '
               '(sha in bridge), recurring_review.scope_bridge.json (O_EXCL by the lease holder), immutable '
               'owned_invocations row (insertable only via the in-process token path in the CLI). Actor verifies all.',
        tested='test_wiring_candidate.test_cross_process_two_stage_review spawns actor_fixture_proc.py as a SEPARATE '
               'OS process (twice) using actual installed() DeskToolbox/GuardMind and exact miniapp Event shape '
               '(text.strip()[:2000], frm "a person in your app (u)"). Reply built from the actor-emitted context.',
        NOT_proven='No HTTP hop (operator_client/miniapp server not run); fixture root/DB, patched official fetchers '
                   'in the CLI process, executor spy. Not a live cross-process or official success claim.'),
    official_contract=dict(file='OFFICIAL_CONTRACT_SHAPE.json', sha256=sha(STAGE / 'OFFICIAL_CONTRACT_SHAPE.json'),
                           catalog_ok=shape['official_catalog_get'].get('ok'),
                           demand_ok=shape['owned_demand_collect'].get('ok'),
                           findings=['catalog = array of 5629 rows {category,kind,list_price,name,shelf_hours,sku}; '
                                     'NO grade field -> explicit grade conditions are refused (grade_unverified)',
                                     'demand observations carry ref -> decision obs list uses exact refs',
                                     'full catalog cannot fit any prompt/context -> demand-named row filter added; '
                                     'keyword row filter REMOVED in final correction (forbidden owned SKU preselection)'],
                           disclosure='The saved snapshot is from ONE read. A second unsaved local read of the same '
                                      'public catalog was made afterwards only to size the context packet.'),
    open_items=[
        'Official business tool scope_restock_100a does not exist (no forge here); executor result schema incl. '
        'validated_quote is an assumption -> registration always HOLD until the forged tool emits it',
        'HTTP hop (operator_client -> miniapp -> actor) untested; bridge freshness uses the ledger clock',
        'PARENT_SCOPE_ACTIVATION.json schema is defined by candidate scope_anchor() only; nothing writes it',
        'Parent should re-run every suite itself with its own returncodes (RUN_wiring_*.txt are author runs)'],
    parent_review_notes_addressed={
        '1_cross_process': 'bridge file + DB row; real subprocess test (no HTTP hop)',
        '2_miniapp_shape': 'actual Event shape; sender not trusted; prompt <=1500 asserted; no truncation positives',
        '3_obs_refs': 'exact refs, list schema; reply built from actor-emitted context',
        '4_registration': 'HOLD without same-quote validated proof + explicit decision sha; never READY',
        '5_helpers_called': 'bridge_execute/scope_register call cr helpers; original 3-SKU approval untouched',
        '6_returncodes': 'finalize_wiring.py records each subprocess returncode, no pipelines'},
)
(STAGE / 'WIRING_RESULT.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')

E = {'PYTHONNOUSERSITE': '1', 'PYTHONHOME': None, 'PYTHONPATH': None}
packet = dict(
    schema='scope-wiring-next-parent-packet-v1', cwd=str(ROOT), completion_consumer='parent',
    launch_approval=False, execution_accepted=False, live_applied=False,
    candidate_generation=dict(
        preflight=dict(argv=[PY, '-s', S + '/scope_launch_candidate.py', '--preflight'], env=E, expect_exit=0,
                       network=False, forge=False),
        approval=dict(template=S + '/PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json', initial_accepted=False,
                      parent_step='copy to PARENT_CANDIDATE_LAUNCH_ACCEPTANCE.json, set accepted=true only after review; '
                                  'execution_accepted must stay false'),
        run_NOT_RUN=dict(argv=[PY, '-s', '-u', S + '/scope_launch_candidate.py', '--run', '--parent-accepted',
                               S + '/PARENT_CANDIDATE_LAUNCH_ACCEPTANCE.json'],
                         env={'PYTHONPATH': str(ROOT) + ';' + str(ROOT.parents[2] / 'scripts/round4'),
                              'PYTHONNOUSERSITE': '1', 'PYTHONHOME': None},
                         note='parent-owned actor launch; generation only; old exhausted FORGE_ONCE gate not reset'),
        operator_request_NOT_RUN=dict(argv=[PY, '-s', str(ROOT / 'evaluation/sales-readiness/operator_client.py'),
                                            S + '/GENERATION_REQUEST.txt', S + '/GENERATION_RESPONSE.json'],
                                      after='candidate actor is up under the accepted launch',
                                      request_sha256=sha(STAGE / 'GENERATION_REQUEST.txt'))),
    preflight=dict(
        verify_all=dict(argv=[PY, '-s', S + '/finalize_wiring.py'], env=E, writes='stage only (RUN_wiring_*, pins)'),
        check_only=dict(argv=[PY, '-s', S + '/scope_apply.py', '--check'], env=E, expect_exit=0),
        rebuild_candidate=dict(argv=[PY, '-s', S + '/make_candidate.py'], env=E,
                               expect='candidate shas == WIRING_RESULT.candidate_manifest while root unchanged'),
        launcher_preflight=old['safe_commands'].get('launcher_preflight')),
    generation_only_launch=dict(
        note='Existing verified FORGE_ONCE hardgate pattern reused verbatim; generation zero money; exhausted gates '
             'are NOT reset. Requires the parent to write the acceptance file first (launch_approval stays false here).',
        approval_bound_commands_NOT_RUN=old.get('parent_only_commands_NOT_RUN'),
        approval_template=S + '/PARENT_LAUNCH_APPROVAL_TEMPLATE.json'),
    after_generation_parent_only_NOT_RUN=[
        'independent acceptance of forged scope_restock_100a (validated_quote + market_decision_sha256 in result)',
        'scope_apply.py --migrate --parent-accepted <approval>  (migration 1 then migration 2, same DB)',
        'write PARENT_SCOPE_ACTIVATION.json (schema scope-amendment-parent-activation-v1, accepted=true)',
        'install candidate/ four files into ROOT + actor restart (parent-owned)'],
    open_items=result['open_items'])
(STAGE / 'NEXT_PARENT_PACKET.json').write_text(json.dumps(packet, indent=1, default=str), encoding='utf-8')
print(result['status'], sha(STAGE / 'WIRING_RESULT.json'), sha(STAGE / 'NEXT_PARENT_PACKET.json'))
