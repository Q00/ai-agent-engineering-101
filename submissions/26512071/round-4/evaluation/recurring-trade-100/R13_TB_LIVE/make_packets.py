"""Read-only: fresh ledger status of the production sqlite (mode=ro, no writes), then stage packets. No HTTP."""
import json
from pathlib import Path
import sqlite3
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import owner_batch as ob  # noqa: E402

now = time.time()
db = ob.ROOT / ob.DB_REL
fin = dict(read_at=now, db=ob.DB_REL, mode='sqlite read-only uri (mode=ro); no wallet/RPC/market call made')
try:
    con = sqlite3.connect(f'file:{db.as_posix()}?mode=ro', uri=True)
    names = ob._tables(con)
    init_db = con.execute('select init_id from authority where id = 1').fetchone()[0]
    fin.update(ob.ledger_status(con), init_id_db=init_db,
               init_id_matches=init_db in (ob.ORIGINAL_INIT_ID, ob.ORIGINAL_INIT_ID.removeprefix('init')),
               scope_amendment_installed='scope_amendment' in names,
               batch_amendment_installed='batch_amendment' in names,
               rows={t: con.execute(f'select count(*) from {t}').fetchone()[0]
                     for t in ('intents', 'outcomes', 'amend_intents', 'amend_outcomes') if t in names},
               last_admission_created=max([con.execute(f'select max(created) from {t}').fetchone()[0] or 0
                                           for t in ('intents', 'amend_intents') if t in names]))
    fin['remaining_tokrw'] = fin['remaining_wei'] / 10**18
    fin['status'] = 'UNKNOWN_BLOCKS' if fin['unresolved'] else 'LEDGER_OK_WALLET_UNVERIFIED'
    con.close()
except Exception as e:
    fin.update(status='UNKNOWN', error=f'{type(e).__name__}: {e}')
fin['note'] = 'Ledger remaining read fresh now (not the historical 82.91118 assumption; it happens to match). Wallet balance NOT read (no RPC).'
ready = ob.native_price_readiness()
fin['native_price_readiness'] = {s: ready(s, {}) for s in ('Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6', 'G02f9f99c')}

PY = '.venv/Scripts/python.exe'
STAGE = 'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565'
operator_request = f"""[owner batch {ob.BATCH_ID}] MARKET AI decision request (operatorclient -> Mind).
Owner asked (msg 1575881874717548565): buy as many demand-backed units as possible WITHIN the existing lifetime
100 tOKRW cap (no new funding, no sale-proceeds recycling). You choose; code only rejects.
Bound inputs: lease_id=<LEASE_ID>, server_nonce=<NONCE> (TTL 600 s), catalog_snapshot_sha256=<CAT_SHA>,
demand_source_sha256=<DEM_SHA>, fresh remaining_wei=<REMAINING_WEI>, unresolved=0 required.
Only CURRENT customer requests count as demand (never purchase refusals, seller ads, past settlements).
If the customer stated a quantity, put it in customer_explicit_qty; otherwise null (do NOT invent 1).
Choose a finite proposed_purchase_qty (1..{ob.MAX_UNITS_PER_LEASE}) from demand, remaining cap and inventory risk;
it is an inventory estimate, not a customer order. Conditions (grade/max_credits/min_life_s) null unless explicit.
Reply with exactly one JSON object:
{json.dumps(dict(schema=ob.DECISION_SCHEMA, lease_id='<LEASE_ID>', server_nonce='<NONCE>',
                 catalog_snapshot_sha256='<CAT_SHA>', demand_source_sha256='<DEM_SHA>', demand_source_id='<id>',
                 demand_kind='customer_request', sku='<sku>', customer_explicit_qty=None,
                 customer_conditions=dict(grade=None, max_credits=None, min_life_s=None),
                 proposed_purchase_qty='<int>', proposed_purchase_qty_label=ob.QTY_LABEL,
                 resale_credits='<int>', rationale='<text>'), ensure_ascii=False)}
"""
(HERE / 'OPERATOR_REQUEST.txt').write_text(operator_request, encoding='utf-8')

prequote = ['fresh ledger: unresolved == 0 across intents/amend_intents/batch_units (UNKNOWN halts)',
            'fresh wallet/budget read by parent: remaining_wei int, fresh=True',
            'batch amendment installed on SAME db with init_id ' + str(fin.get('init_id_db')),
            'open lease (finite max_units, expiry) + owner nonce bound to catalog/demand snapshot sha256',
            'captured MARKET AI decision recorded via owner_batch.record_decision (provenance ' +
            ob.DECISION_PROVENANCE + ')',
            '>= 1800 s since last original/amend admission (last=' + str(fin.get('last_admission_created')) + ')',
            'native price floor exists for chosen SKU (adaptive_price_bounds.json) else HALT before quote',
            'max_gas_wei and gas_reserve_credits supplied by parent from native kit config']
proposal = dict(schema='owner-batch-first-facts-proposal-v1', is_ai_choice=False,
                note='Facts the MARKET AI needs; no SKU/qty/price chosen by Opus.',
                fresh_finance=fin, prequote_required_facts=prequote,
                candidate_skus_with_native_price_floor=[s for s, r in fin['native_price_readiness'].items()
                                                        if r is True])
(HERE / 'FIRST_BATCH_FACTS_PROPOSAL.json').write_text(json.dumps(proposal, indent=2), encoding='utf-8')

commands = dict(
    schema='owner-batch-parent-commands-v1', oneoff=True, actor_restart='NOT required; do not restart actors',
    order=[
        f'{PY} {STAGE}/test_owner_batch.py',
        f'{PY} -m unittest discover -s evaluation/recurring-trade-100 -p test_recurring_trade_guard.py',
        'parent: fresh read-only wallet balance + ledger (no recycling of proceeds); abort if UNKNOWN',
        'parent: backup .kit/recurring_trade_100_v1.sqlite3 then owner_batch.install(con, init_id, record, now)'
        ' ONLY after APPROVAL_TEMPLATE accepted=true',
        'parent: open_lease + issue_nonce, send OPERATOR_REQUEST.txt via existing operatorclient->Mind, '
        'record_decision(raw response text)',
        'parent: run_batch with REAL kit adapter (quote/pay/confirm) and native_price_readiness()'],
    next_parent_call=(f'{PY} {STAGE}/test_owner_batch.py  && review BLOCKERS in OWNER_BATCH_RECEIPT.json; '
                      'then write a kit adapter mapping native kit quote/pay/confirm fields to owner_batch.run_batch'),
)
(HERE / 'PARENT_COMMANDS.json').write_text(json.dumps(commands, indent=2), encoding='utf-8')

(HERE / 'APPROVAL_TEMPLATE.json').write_text(json.dumps(dict(
    schema='owner-batch-approval-v1', batch_id=ob.BATCH_ID, accepted=False, approver=None,
    init_id=fin.get('init_id_db'), db=ob.DB_REL, max_units_per_lease=None, lease_ttl_s=None,
    owner_bound='existing lifetime 100 tOKRW cap; no new funding; no sale-proceeds recycling',
    owner_batch_py_sha256=ob.sha((HERE / 'owner_batch.py').read_bytes())), indent=2), encoding='utf-8')

tests = (HERE / 'RUN_owner_batch_tests.txt').read_text(encoding='utf-8', errors='replace').strip().splitlines()[-3:]
receipt = dict(
    schema='owner-batch-receipt-v1', batch_id=ob.BATCH_ID, author_model='claude-opus-5-5', written_at=now,
    production_executed=False, production_financial_calls=0, db_written=False, full_completion_claimed=False,
    implemented=['owner_batch.py: additive versioned batch amendment (same DB, init check, no old object dropped), '
                 'added liability triggers on intents/amend_intents, finite lease, owner nonce/TTL decision writer, '
                 'reject-only run_batch (fresh budget, one quote, reused scope_quote_gate, same-qid pay/confirm, '
                 'actual-facts check, native price readiness, halt on UNKNOWN)'],
    tests=dict(owner_batch=tests, regress_scope_amendment=(HERE / 'RUN_regress_scope_amendment.txt').read_text().split(),
               regress_original_guard=(HERE / 'RUN_regress_original_guard.txt').read_text().split()),
    fresh_finance=fin,
    blockers=[
        'Pay path tested only with FakeKit (quote/pay/confirm), NOT the real SDK Signer/FakeRPC: run_batch is not yet '
        'composed with recurring_trade_guard.recurring_signer, so nonce/signature are not bound to a batch_units row '
        'by the signer. Needed: a batch signer analogous to owned_integration.composed_signer that matches the '
        'kit.pay tx against the presign batch_units row before signing.',
        'No real kit adapter: native kit quote/confirm field names (qid,total,deadline,unit,address,chain_id,nonce; '
        'confirm unit/sku/grade/expires_at/cost) are assumed and must be mapped by parent.',
        'New SKU readiness: native price producer is adaptive_price.sku_floor; SKUs without a floor in '
        'adaptive_price_bounds.json halt (see fresh_finance.native_price_readiness). Producer entry must be added by '
        'parent via the existing approved bounds flow; checkout producer wiring not implemented here.',
        'Wallet balance not read (no RPC permitted in this stage); ledger-only remaining is reported.'],
)
(HERE / 'OWNER_BATCH_RECEIPT.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
print(json.dumps(fin, indent=1))
