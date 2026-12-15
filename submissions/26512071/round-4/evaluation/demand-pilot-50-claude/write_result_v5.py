"""Writes RESULT-v5.json and updates CHECKPOINT.json from current bytes (run from the project root)."""
import hashlib
import json
import time

O = 'evaluation/demand-pilot-50-claude/'
PY = '../../.venv/Scripts/python.exe'


def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


old = {p: h(p) for p in ['gas_budget_guard.py', '.kit/gas_budget_guard.sqlite3', '.kit/kimchi_one_unit_20261125.sqlite3',
                         'checkout_state_v3.json', 'kimchi_price_policy.json']}
src = {p: h(p) for p in [
    'customer_desk.py', 'demand_pilot_guard.py', 'demand_pilot.py', 'market_runtime.py', O + 'activate_demand.py',
    O + 'PARENT_ACTIVATION.json', 'tools/safe_supply_demand/logic.py', 'tools/generic_sku_checkout/logic.py',
    'tools/demand_read/logic.py', O + 'test_market_tools.py', O + 'test_desk_route.py', O + 'test_demand_read.py',
    O + 'test_demand_guard.py', O + 'test_demand_pilot.py', O + 'customer_desk.before-route.py']}
r = {
    'schema': 'demand-pilot-result-v5', 'at': int(time.time()), 'supersedes': 'RESULT-v4.json',
    'mandate_id': 'demand-led-small-lot-50-v1',
    'authorship': {
        'claude_owned': ['customer_desk.py routes()/reserved_units/snapshot/verify_issued/production_desk wiring',
                         'demand_pilot_guard.py signing-boundary economics (ask_price)',
                         'demand_pilot.py passes registry price_credits to the signer',
                         'tests: test_desk_route.py, test_demand_read.py, test_market_tools.py rebinding'],
        'market_ai': ['safe_supply_demand@3 (parent-initiated official repair)', 'generic_sku_checkout@3 (unchanged)',
                      'demand_read@1 -> @2 (re-forged by the operating model during the live read)'],
        'business_logic_hand_edited': False},
    'gates': {
        'A_desk_route': {'status': 'SOURCE_READY, tested; inert until PARENT_ACTIVATION accepted',
                         'what': 'routes(root): G02 fixed (kimchi_customer_checkout, kimchi journal, 7500 policy); demand '
                                 'SKUs only from dp.load_activation + checkout_ready hash + valid own journal; prices from '
                                 'registry price_credits; reservations from demand journals; generic tool called via '
                                 'toolbox; journal lookup across routes (ambiguous -> withhold); goods null expiry '
                                 'deliverable. Regression fixed during work: empty policy no longer falls back to '
                                 'catalog 14500 for G02.'},
        'C_economics_at_signing': {'status': 'SOURCE_READY, tested; inert until activation',
                                   'what': 'DemandLedger.sign rejects unless ask - (ceil 1% + 210) - intent.credits '
                                           '(fresh execute-time quote q2 bound to tx value) - ceil(padded gas bound) > 0. '
                                           'A pre-sign refusal leaves the executor PAYMENT_PENDING record, which HOLDS all '
                                           'further admissions (never auto-released; parent reconciliation).',
                                   'not_done': 'kind/grade/life of q2 vs candidate evidence is not checked at the guard '
                                               '(intent has no quote_raw); executor checks kind/expiry, issuer checks '
                                               'grade/kind at sale.'},
        'B_publisher': {'status': 'NOT FORGED (2 bounded attempts)',
                        'blocker': 'b1: model could not verify existing publisher + new checkout branches; b2: '
                                   'read_checkout_source and local_offer_read REFUSED PARENT_ACTIVATION.json for the '
                                   'model (read_tool read generic v3). Parent: fix the reader allow-list for '
                                   'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json, then resend '
                                   'forge-request-publisher-b2.txt once.',
                        'consequence': 'new SKUs would be sellable via desk A2A but NOT advertised on the public card.'},
        'D_reader': {'status': 'demand_read@2 actual, read-only (wallet [], write [], identity [shop]); audited',
                     'finding_R2': 'v2 dropped the requested bounds (5-item cap, truncation flag, 4000-char cut); a broad '
                                   'query can exceed the 6000-char observation again. Minimal repair recommended.',
                     'finding_R3': 'post mode uses GET /api/forum?since=post_id-1&limit=100 with the shop token '
                                   '(not role=buyer); replies_complete is always false.'}},
    'fresh_demand_readout': {
        'source': O + 'fresh-demand-read-d2-response.json (actual operating model via demand_read, read-only)',
        '4373': 'free-range eggs, egg #1, 20-pack, food; A-grade guarantee requested; no budget; 6 exact-name SKUs '
                '(G258cb2ec 17900, G48275165 14900, G845321cb 10900, G8b1459bb 13400, Gab7c8b3d 12900, Gc630f41e 12500 list).',
        '4360': 'Kleenex 3-ply Deco&Soft wide 35m x 24 rolls, goods; competitor offered 20670 and payment failed; '
                'exact SKU Ge7c7a1f6 (list 26500).',
        'outcome': 'NO QUALIFIED CANDIDATE YET: no supply quote (cost/grade/expiry) observed, no registered ask price; '
                   'egg A-grade guarantee is not verifiable before supply. Ge7c7a1f6 is the closest exact fit (goods, '
                   'no spoilage) but needs a quote-only read and a parent-chosen ask before registration.',
        'no_buy': True},
    'tool_sha256': {k.split('/')[1]: src[k] for k in src if k.startswith('tools/')},
    'sources_sha256': src, 'old_financial_unchanged_sha256': old,
    'tests': [
        {'cmd': 'cd ' + O + ' && ' + PY + ' -m unittest test_market_tools', 'result': '16 OK',
         'new_ids': ['SupplierTests.test_execute_without_accepted_activation_does_no_io',
                     'SupplierTests.test_server_ttl_never_extended (F1 floor positive + expired float)',
                     'SupplierTests.test_profitable_q1_unprofitable_q2_at_signing_is_refused (HOLD evidence)',
                     'SupplierTests.test_profit_positive_admission_at_signing']},
        {'cmd': 'cd ' + O + ' && ' + PY + ' -m unittest test_desk_route', 'result': '5 OK',
         'ids': ['test_routes_from_accepted_registry_and_g02_unchanged',
                 'test_genuine_buyer_gets_real_jws_from_generic_tool',
                 'test_nonpurchase_and_unconfirmed_terms_sign_nothing',
                 'test_grade_change_after_sign_holds_delivery',
                 'test_no_activation_or_bad_journal_or_hash_drift_means_g02_only']},
        {'cmd': 'cd ' + O + ' && ' + PY + ' -m unittest test_demand_read', 'result': '3 OK (v2 bytes; one test documents finding R2)'},
        {'cmd': 'cd ' + O + ' && ' + PY + ' -m unittest test_demand_pilot', 'result': '31 OK'},
        {'cmd': 'price FINISH.md manifest: test_market_runtime, gas-guard slices, 6 diagnostics, ai-led customer desk, '
                'grade-consistency, price-and-demand test_price_policy', 'result': 'all OK after the desk change'},
        {'cmd': '.venv/Scripts/python.exe ' + O + 'activate_demand.py', 'result': 'exit 0 read-only'}],
    'production_state': 'unchanged: PARENT_ACTIVATION schema-only accepted=false; no demand DB/marker/journals/records; '
                        'no JWT, reservation, quote, payment. Live actor not restarted; the desk change loads only at '
                        'the next controlled restart (inert without activation).',
    'pending_parent': [
        'Review customer_desk.py diff vs ' + O + 'customer_desk.before-route.py and the guard economics.',
        'Fix reader allow-list for PARENT_ACTIVATION.json; resend publisher b2 once; audit publisher.',
        'Optional minimal repair of demand_read R2.',
        'Choose candidate(s) after a quote-only read (e.g. Ge7c7a1f6) and set an ask; pin REVIEWED_TOOL_SHA; '
        'permission-only upgrades (executor wallet [pay] pay_limit 50000, issuer wallet [sign_jwt]).',
        'activate_demand.py --init; --apply; --accept safe_supply_demand generic_sku_checkout SKU:kind:PRICE; controlled '
        'restart; disable the temporary full-reference flag.'],
    'notify': 'parent'}
json.dump(r, open(O + 'RESULT-v5.json', 'w', encoding='utf8'), indent=1, ensure_ascii=False)
cp = json.load(open(O + 'CHECKPOINT.json', encoding='utf8'))
cp.update(at=int(time.time()), result='RESULT-v5.json',
          status='A desk route + C signing economics SOURCE_READY tested; B publisher blocked (reader allow-list); '
                 'D demand_read@2 audited with finding; no qualified candidate; not active')
json.dump(cp, open(O + 'CHECKPOINT.json', 'w', encoding='utf8'), indent=1)
print(json.dumps(old, indent=0))
print(src['customer_desk.py'], src['demand_pilot_guard.py'], src['demand_pilot.py'])
