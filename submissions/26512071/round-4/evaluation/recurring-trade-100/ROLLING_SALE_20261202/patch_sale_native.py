import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from patchlib import patch

patch(Path(__file__).resolve().parent / 'staged' / 'sale_native.py', [
("""def gate(root, inv, released, args, shop, now, clearance=None):""",
 """def gate(root, inv, released, args, shop, now, clearance=None, held=None):"""),
("""    pf = price_facts(root, sku, u['unit'], u['grade'], now)
    if pf['registry_tool'] != TOOL:
        raise Refuse('registry_missing')
    if pf['bound_unit'] != u['unit']:""",
 """    pf = price_facts(root, sku, u['unit'], u['grade'], now)
    if pf['registry_tool'] != TOOL:
        raise Refuse('registry_missing')
    if held is not None:
        # ROLLING_SALE_20261202 (owner chat 2026-12-02): a unit bought by the verified owner-buy route and registered
        # by a Parent-HMAC v2 activation offer. Price = the official Market AI resale decision recorded at purchase;
        # the issuer's ACTUAL price source is the original reader in STAGING mode returning the Parent registry price.
        # The native adaptive bounds (another SKU's cost data) do not apply; the floor is the unit's own ledger
        # acquisition (paid credits + actual gas), checked by SaleRuntime from the ledger and again here.
        if not (isinstance(held, dict) and type(held.get('price')) is int and type(held.get('floor')) is int
                and isinstance(held.get('not_after'), (int, float))):
            raise Refuse('held_terms_invalid')
        if pf['reader_mode'] != 'staging':
            raise Refuse('held_reader_not_staging')
        issued = load_reader(root)['price_for'](str(root), sku, legacy=pf['registry_price'], now=now,
                                                grades={u['unit']: u['grade']})
        if type(issued) is not int or issued != pf['registry_price'] or issued != held['price']:
            raise Refuse('held_issuer_price_mismatch')
        if not issued - maroo.fees(issued)['shop'] > held['floor']:
            raise Refuse('held_price_not_above_acquisition')
        if not now < held['not_after']:
            raise Refuse('held_offer_expired')
        exp = [held['not_after']] + ([u['expires_at']] if isinstance(u.get('expires_at'), (int, float)) else [])
        return {'sku': sku, 'unit': u['unit'], 'grade': u['grade'], 'price': issued, 'logic_sha256': own,
                'registry_price': pf['registry_price'], 'task': args['task_id'], 'cert': u['cert'],
                'deadline': min(exp)}
    if pf['bound_unit'] != u['unit']:"""),
("""def native_sale(toolbox, root, inv, released, args, shop, shop_address, now, clearance=None):""",
 """def native_sale(toolbox, root, inv, released, args, shop, shop_address, now, clearance=None, held=None):"""),
("""    g = gate(root, inv, released, args, shop, now, clearance=clearance)
    signer.open_scope(""",
 """    g = gate(root, inv, released, args, shop, now, clearance=clearance, held=held)
    signer.open_scope("""),
])
