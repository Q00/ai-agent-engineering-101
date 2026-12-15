"""Writes RESULT-v4.json and updates CHECKPOINT.json from current bytes (run from the project root)."""
import hashlib
import json
import time

O = 'evaluation/demand-pilot-50-claude/'
PY = '../../.venv/Scripts/python.exe'


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


old = {p: h(p) for p in ['gas_budget_guard.py', 'customer_desk.py', '.kit/gas_budget_guard.sqlite3',
                         '.kit/kimchi_one_unit_20261125.sqlite3', 'checkout_state_v3.json', 'kimchi_price_policy.json']}
src = {p: h(p) for p in ['demand_pilot_guard.py', 'demand_pilot.py', 'market_runtime.py', O + 'activate_demand.py',
                         O + 'test_market_tools.py', O + 'test_demand_guard.py', O + 'test_demand_pilot.py',
                         'tools/safe_supply_demand/logic.py', 'tools/generic_sku_checkout/logic.py',
                         'tools/safe_supply_demand/permission.yml', 'tools/generic_sku_checkout/permission.yml',
                         O + 'PARENT_ACTIVATION.json']}
r = {
    'schema': 'demand-pilot-result-v4', 'at': int(time.time()), 'mandate_id': 'demand-led-small-lot-50-v1',
    'supersedes': 'RESULT.json (v3)',
    'authorship': {
        'market_ai': ['tools/safe_supply_demand/logic.py (@2)', 'tools/generic_sku_checkout/logic.py (@3)'],
        'claude_owned_infrastructure': ['demand_pilot_guard.py', 'demand_pilot.py', O + 'activate_demand.py accept()',
                                        O + 'test_market_tools.py'],
        'business_code_changed_this_stage': False},
    'status': {
        'safe_supply_demand@2': 'SOURCE_READY, independently audited positive; NOT operational (installed wallet [] / pay_limit 0)',
        'generic_sku_checkout@3': 'SOURCE_READY, independently audited positive (real EIP191 JWT); NOT operational (installed wallet [])',
        'owned_initializer': 'SOURCE_READY: accept() binds reviewed tool hashes, kind/price/journal_id, exclusive journal '
                             'create; REVIEWED_TOOL_SHA is None so it refuses until the parent pins its reviewed hashes',
        'guard': 'unchanged, not active', 'PARENT_ACTIVATION': 'schema-only accepted=false (unchanged)',
        'desk_route_new_SKUs': 'NOT DONE: customer_desk.CHECKOUT_TOOLS still only G02f9f99c (7500 untouched)',
        'public_stock_publisher': 'NOT DONE: publish_demand_stock not requested/forged',
        'fresh_demand_candidates': 'NOT DONE: no read-only market/forum/catalog scan run; no candidate SKU or price chosen',
        'ACTUAL_BUY': 'BLOCKED',
        'permission_upgrade': 'DECLINED by market AI (finding F3); bodies and permissions byte-identical',
        'live_payment': 'NONE; no production ledger/marker/journal/record dir/JWT/reservation/payment'},
    'tool_sha256_audited': {'safe_supply_demand': src['tools/safe_supply_demand/logic.py'],
                            'generic_sku_checkout': src['tools/generic_sku_checkout/logic.py']},
    'sources_sha256': src, 'old_financial_unchanged_sha256': old,
    'tests': [
        {'cmd': 'cd ' + O + ' && ' + PY + ' -m unittest test_market_tools', 'result': '13 OK', 'new_unique_ids': [
            'SupplierTests.test_goods_positive_quote_pending_guard_pay_confirm_inventory_then_no_repay',
            'SupplierTests.test_food_float_expiry_positive_and_record_is_guard_contract',
            'SupplierTests.test_quote_only_never_pays',
            'SupplierTests.test_counterexamples_never_pay (12 subcases + 404 + bad sku)',
            'SupplierTests.test_server_ttl_never_extended',
            'SupplierTests.test_unknown_persists_across_calls_and_processes_and_blocks_other_skus',
            'SupplierTests.test_sku_without_accepted_checkout_is_refused_before_signing',
            'IssuerTests.test_goods_positive_real_jwt_current_grade_unmodified_cert_private_and_retry',
            'IssuerTests.test_food_finite_positive',
            'IssuerTests.test_rejections_sign_nothing (17 subcases)',
            'IssuerTests.test_testing_kit_and_wallet_empty_source_version_sign_nothing',
            'InitializerProducerConsumerTests.test_accept_feeds_issuer_and_loader_then_refuses_reaccept',
            'InitializerProducerConsumerTests.test_accept_refusals_write_nothing']},
        {'cmd': 'cd ' + O + ' && ' + PY + ' -m unittest test_demand_pilot', 'result': '31 OK (unchanged set: 22 guard + 9 pilot)'},
        {'cmd': '.venv/Scripts/python.exe ' + O + 'activate_demand.py', 'result': 'exit 0 read-only'}],
    'harness_contract': (
        'Exact installed logic.py bytes exec in a fixture root under ' + O + 'fixture-runs (removed after each test) with '
        'the full pinned dependency closure copied byte-identical; real forge_runner.Kit(testing=False) over HTTP to '
        'demand_signer(guarded_signer(agent_kit.Signer)) -> official Signer.do -> maroo.pay (fake RPC) and '
        'market_kit.jwt_sign; fake market HTTP; ephemeral wallets. Permissions = planned permission-only upgrade. '
        'SDK guarded_open mkdir-on-write (forge_runner lines 136-150) emulated by pre-creating permission.write dirs.'),
    'findings': [
        {'id': 'F1', 'severity': 'fail-closed, no money',
         'what': 'A FLOAT expires_at in the 402 quote makes safe_supply_demand write a float quote_expires_at; the guard '
                 'requires a strict int and refuses before admission, and the record stays PAYMENT_PENDING, so that SKU is '
                 'permanently unresolved_liability (no ledger intent, no tx). Reproduced in test_server_ttl_never_extended.',
         'fix_options': 'market-AI minimal repair (floor to int in its quote_expires_at line) or owned guard floors finite '
                        'non-bool floats. Not applied: the actual 402 expiry type is not observed in saved receipts.'},
        {'id': 'F2', 'severity': 'conservative by design',
         'what': 'Any guard refusal after the supplier writes PAYMENT_PENDING (e.g. SKU without accepted checkout) leaves that '
                 'SKU unresolved_liability for the executor; parent reconciliation is needed before reusing that SKU.'},
        {'id': 'F3', 'severity': 'contract',
         'what': 'The executor body does not read PARENT_ACTIVATION; its only live gate is the signer route (old '
                 'GasGuardedSigner refuses it; DemandGuardedSigner admits only the pinned logic sha and checkout_ready SKUs). '
                 'The market AI cited this when declining the permission upgrade; my request wrongly implied accepted=false '
                 'blocks the executor.'}],
    'parent_next': [
        '1 Review test_market_tools.py and the tool bytes; set activate_demand.REVIEWED_TOOL_SHA to the reviewed hashes.',
        '2 Decide F1/F3: accept signer-only gating and send a corrected permission-only request, or ask the market AI for '
        'a minimal body repair (activation check / int expiry) and rerun test_market_tools.',
        '3 Owned desk route for registry SKUs + market-forged publish_demand_stock; then a read-only fresh '
        'demand/catalog/quote scan through validate_candidate; abstain if nothing fits.',
        '4 activate_demand.py --init; --apply; --accept safe_supply_demand generic_sku_checkout SKU:goods|food:PRICE [...] '
        '(max 3); controlled restart.'],
    'notify': 'parent'}
json.dump(r, open(O + 'RESULT-v4.json', 'w', encoding='utf8'), indent=1, ensure_ascii=False)
cp = json.load(open(O + 'CHECKPOINT.json', encoding='utf8'))
cp.update(at=int(time.time()), result='RESULT-v4.json',
          status='actual market tools audited positive (13 OK); initializer accept() done; desk/publisher/candidates NOT '
                 'done; ACTUAL BUY BLOCKED; not active')
json.dump(cp, open(O + 'CHECKPOINT.json', 'w', encoding='utf8'), indent=1)
print(json.dumps(old, indent=0))
