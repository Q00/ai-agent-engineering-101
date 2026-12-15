"""One-shot owned patch: PRICE_POLICY_NOTE into market_runtime GuardMind context (repr-generated source)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
p = ROOT / 'market_runtime.py'
s = p.read_text(encoding='utf-8')


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b, 1)


rep("""'kind food, finite expires_at == 1795761495 and > now, grade letter; exactly one catalog sku G02f9f99c with int '
    'list_price > 0 and name. """,
    """'kind food, finite expires_at == 1795761495 and > now, grade letter; exactly one catalog sku G02f9f99c with a '
    'name; the price is the PRICE POLICY price (never the catalog list_price). """)
note = ('TRUSTED OWNER PRICE POLICY (owner message 1575176233401192449 "1,2 둘다 세팅해놔"): the sale price of '
        'G02f9f99c u-e5500db82f4b is 7500 credits, from kimchi_price_policy.json only. The catalog list_price 14500 is a '
        'reference, never the sale price. Already issued JWTs keep their own signed price; never re-sign or reprice them. '
        'POLICY READ (in every wrapper below, own code): open kimchi_price_policy.json; valid only if a dict with schema '
        '"kimchi-price-policy-v1", sku "G02f9f99c", currency "credits", int (not bool) price > 0 and non-empty str '
        'owner_request; missing/corrupt/invalid -> price None (no catalog fallback). '
        'SMALL WRAPPER RULE: never re-emit the big program. Read the frozen predecessor file in binary, check its sha256, '
        'turn CRLF into LF, apply each literal patch only if it occurs exactly once else fail, exec in a fresh globals '
        'dict, then set httpx/time/os (and P where used) from the wrapper module globals so tests can inject fakes, and '
        'call run(args,kit). Permissions unchanged. '
        "(1) kimchi_customer_checkout@10: frozen evaluation/price-and-demand-claude/frozen-checkout-v9.py sha256 "
        "f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7; one patch "
        "\"price=p.get('list_price') if p else None\" -> \"price=PRICE() if p else None\" (PRICE = policy read); "
        "mismatch -> {'state':'rejected','reason':'source_mismatch'}; k.testing rejection stays first. "
        "(2) forum_engagement@3: your v2 wrapper plus one more patch \"price=c.get('list_price')\" -> \"price=PRICE()\". "
        "Posting stays off until the owner audit file binds the new sha. "
        "(3) publish_shop_card next version: frozen evaluation/price-and-demand-claude/frozen-card-publisher.py sha256 "
        "3d37cf4592cecaf2f12ccf5a51f4d6742a96247c62285a38ce27177ad0d9fa9f; patches "
        "\"p=d.get('price',d.get('list_price'))\" -> \"p=PRICE()\" and \"d=dict(d); d.update({\" -> "
        "\"d=dict(d); d.pop('list_price',None); d.update({\"; mismatch -> {'ok':False,'error':'source_mismatch'}.")
chunks = [note[i:i + 110] for i in range(0, len(note), 110)]
src = 'PRICE_POLICY_NOTE = (\n' + '\n'.join('    ' + repr(c) for c in chunks) + '\n)\n\n\nFORUM_CLOSED_NOTE = ('
rep('FORUM_CLOSED_NOTE = (', src)
rep("+FORUM_ENGAGEMENT_NOTE+forum_repair_reference())", "+FORUM_ENGAGEMENT_NOTE+'\\n'+PRICE_POLICY_NOTE+forum_repair_reference())")
p.write_text(s, encoding='utf-8', newline='\n')
sys.path.insert(0, str(ROOT))
import market_runtime as m
assert m.PRICE_POLICY_NOTE == note
print(len(note), 'ok')
