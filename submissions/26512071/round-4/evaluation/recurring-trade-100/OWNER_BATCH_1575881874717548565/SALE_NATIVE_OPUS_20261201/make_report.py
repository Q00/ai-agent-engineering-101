"""Builds SALE_NATIVE_RESULT.json/.md from private/readback.json and executed receipts (safe fields only)."""
import hashlib
import json
from pathlib import Path

O = Path(__file__).resolve().parent
REL = 'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201'
P = '.venv/Scripts/python.exe'


def h(f):
    return hashlib.sha256((O / f).read_bytes()).hexdigest()


rb = json.loads((O / 'private' / 'readback.json').read_text(encoding='utf-8'))
units = {}
PK = ('reader_mode', 'reader_price', 'proposal_price', 'proposal_unit', 'proposal_grade', 'proposal_generated_at',
      'ttl_expires_at', 'ttl_expired', 'registry_price', 'bound_unit', 'all_in_cost', 'cost_upper', 'acq_tx', 'floor', 'ceiling')
for u in rb['units']:
    units[u['sku']] = {k: u[k] for k in ('unit', 'grade', 'expires_at', 'cert_crypto_verified', 'cert_grade',
                                         'cert_grade_consistent', 'cert_shop', 'gate')}
    units[u['sku']]['price_cost'] = {k: u['price'].get(k) for k in PK}
units['Ge7c7a1f6']['price_cost']['supply_settle_tx'] = (
    '0x85d1756a6e930dd3196febd07f2ac2fffda276b7f351be217a6ef2144e571adc '
    '(demand_supply_records/demand_supply_intent_Ge7c7a1f6.json, state SETTLED, unit cost 7742)')
units['Ge7c7a1f6'].update(
    sandbox_signer='PASS: 1 sign_jwt through unchanged Signer.do (ephemeral key); JWT verified by market_kit.jwt_payload; '
                   'payload unit/item/price/claim = u-dd53f4c44960/Ge7c7a1f6/9692/C; cert re-verified',
    identical_retry='PASS: same jwt_sha256, signature count stays 1',
    negatives='3/3 PASS, 0 signatures',
    verdict='SANDBOX_READY; LIVE_BLOCKED (native price TTL expired at real clock; needs a fresh parent market-AI proposal)')
units['Gfb75cab6'].update(
    sandbox_signer='not run (gate refuses at fresh clock: reader_price_unavailable)',
    verdict='BLOCKED: proposal grade A != held grade B so reader rejects even at fresh clock; registry 9900 vs proposal 7523 '
            '(registry price is legacy, used only in reader staging mode); needs fresh proposal for the grade B unit')
units['G0026722f'].update(
    sandbox_signer='not run (gate refuses: cert_grade_vs_inventory_grade_mismatch)',
    verdict='BLOCKED: no checkout_registry entry, cost bound, proposal price or permission.write path; '
            'signed cert grade A != inventory grade C')

res = {
    'schema': 'sale-native-opus-20261201-v1', 'production_deployed': False, 'paid_trade': False,
    'live_signatures': 0, 'payments_sent': 0,
    'scope': 'staged sale-only gate around the immutable native generic_sku_checkout v9 -> .deprecated v6 -> '
             'frozen-checkout-v9 (route of sealed sales seq14103/14108)',
    'changed_existing_files': [],
    'preimages': 'none: no existing file was edited; protected sha256 in PROTECTED_BEFORE.json re-verified unchanged',
    'new_files': {f: h(f) for f in ('sale_native.py', 'test_sale_native.py', 'make_report.py', 'PROTECTED_BEFORE.json')},
    'market_pubkey_anchor': {
        'pin': '0x1230f5E026d62cA6435D586B10E276d65A937270',
        'derivation': 'EIP-191 recovery over market_kit.canon(cert) of all 3 real certs in immutable '
                      'demand_checkout_records journals incl. Gee21123c (sealed settled seq14103); single signer == pin',
        'live_certs_recovered_to_pin': '3/3'},
    'cert_projection_finding': 'decision_transport_launch.INV_CERT_KEYS covers every real cert body key, so the readonly '
                               'projection stays cryptographically verifiable; live Ge7c7a1f6 cert == immutable supply cert',
    'executed': [
        {'argv': f'{P} {REL}/sale_native.py readback --release Ge7c7a1f6:u-dd53f4c44960 --out {REL}/private/readback.json',
         'exit': 0, 'receipt': 'RECEIPT_readback.txt',
         'network': "authenticated readonly batch_cli._rpc('GET','inventory'), no extra args"},
        {'argv': f'{P} {REL}/test_sale_native.py', 'exit': 0, 'result': 'Ran 6 tests OK', 'receipt': 'RECEIPT_tests.txt'},
        {'argv': f'{P} {REL}/sale_native.py start --release Ge7c7a1f6:u-dd53f4c44960 --task parent-sale-0001',
         'exit': 2, 'result': 'refused:price_ttl_expired, signatures 0', 'receipt': 'RECEIPT_start_preflight.txt'},
        {'argv': f'{P} {REL}/sale_native.py rollback', 'exit': 0, 'result': 'protected_changed []',
         'receipt': 'RECEIPT_rollback_check.txt'}],
    'negatives': {
        'held_same_sku_outside_release': 'PASS, 0 signatures (release names another unit; and 2 same-SKU units where native '
                                         'would sign the first)',
        'arbitrary_jwt_on_allowed_tool': 'PASS, 0 signatures (JWT in args -> helper refuses; arbitrary bearer JWT straight '
                                         'into native Toolbox.call -> mock 401 -> native price_unavailable)',
        'expired_native_price_ttl': 'PASS, 0 signatures (helper price_ttl_expired; native through Toolbox at the real '
                                    'clock -> price_unavailable)'},
    'sandbox_clock_note': 'positives run the forge_runner subprocess with a test-only time offset to '
                          'proposal.generated_at+600; SDK/Toolbox/Signer/native code unchanged. Sandbox readiness, '
                          'NOT live freshness.',
    'units': units,
    'blockers': [
        'fresh market-AI proposal required (adaptive_price_proposal.json TTL expired at 1795803591); producing it is a '
        'parent-only write',
        'Gfb75cab6: proposal grade A != held grade B',
        'G0026722f: no registry/cost bound/price/permission.write',
        'TOCTOU: native re-fetches inventory and signs the first unit of the SKU; pre-gate + post_verify refuse to deliver '
        'a mismatched JWT, but a signed journal reservation would remain (parent journal cleanup)',
        'public HOLD true / maintenance: nothing can sell live until the parent releases'],
    'parent_integration_patch_proposal': [
        '1. Parent runs the existing price snapshot producer to refresh adaptive_price_proposal.json (parent-only write)',
        f'2. Parent: {P} {REL}/sale_native.py start --release Ge7c7a1f6:u-dd53f4c44960 --task <id>  -> gate must be pass',
        '3. In the live runtime process (where Toolbox and ctx exist), route the sale through '
        'sale_native.native_sale(toolbox, ROOT, inventory_from_rpc, {"Ge7c7a1f6": "u-dd53f4c44960"}, args, shop_name, '
        'shop_address, time.time()) instead of a bare toolbox.call; deliver the JWT only on success',
        f'4. Rollback: nothing is installed; {P} {REL}/sale_native.py rollback must print protected_changed []; '
        'remove the integration call to revert'],
}
(O / 'SALE_NATIVE_RESULT.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
md = ['# SALE_NATIVE_OPUS_20261201', '',
      '**Production not deployed. No paid trade. Live signatures 0, payments 0.** This shows sandbox readiness only.', '',
      '## Built',
      '- `sale_native.py`: staged gate around the immutable native generic_sku_checkout route. It does real cert crypto verify '
      'against the market pubkey anchored on sealed-sale certs, enforces the explicitly released unit, consumes the real price_reader '
      '(TTL, cost floor, ceiling), requires strict args, and verifies the JWT after signing.',
      '- `test_sale_native.py`: unchanged SDK Toolbox, Signer and forge_runner guard, ephemeral key, only the market HTTP '
      'mocked. 6/6 OK.', '', '## Per unit']
for s, u in units.items():
    pc = u['price_cost']
    md.append(f"- **{s} {u['unit']} {u['grade']}**: cert_crypto={u['cert_crypto_verified']} "
              f"grade_consistent={u['cert_grade_consistent']} reader_now={pc['reader_price']} proposal={pc['proposal_price']} "
              f"registry={pc['registry_price']} floor={pc['floor']} ceiling={pc['ceiling']} -> {u['verdict']}")
md += ['', '## Executed argv'] + [f"- `{e['argv']}` exit {e['exit']} ({e['receipt']})" for e in res['executed']]
md += ['', '## Negatives'] + [f'- {k}: {v}' for k, v in res['negatives'].items()]
md += ['', '## Blockers'] + ['- ' + b for b in res['blockers']]
md += ['', '## Parent integration (proposal only)'] + ['- ' + x for x in res['parent_integration_patch_proposal']]
(O / 'SALE_NATIVE_RESULT.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
print('written')
