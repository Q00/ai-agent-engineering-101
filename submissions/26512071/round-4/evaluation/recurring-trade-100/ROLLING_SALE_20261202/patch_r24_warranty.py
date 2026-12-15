"""ROLLING_SALE round 24 (owner chat 2026-12-03 "Yes, 6-hour warranty"): honest 6 h warranty on goods, food stays 0.
Sale side (adopted in the SAME transition as forge_r24_warranty.py, which makes the checkout tool write
warranty_hours = 6 for goods registry entries):
 sale_native.py  gate(): warranty_hours = 6 if the released unit's inventory kind == 'goods' else 0, in all 3 returns.
                 Permit binds it (field 'warranty_hours', default 0 for old fixture gates); the signer guard 'want' uses
                 p.warranty_hours instead of the fixed 0; post_verify re-checks it in the signed JWT.
 sale_service.py chat facts: per offer, goods -> 6 h warranty text, food -> the old no-warranty text; fallback text too.
Refunds are NOT automated: a breakage of our sale is reported to the owner, who approves each refund.
Preimages == live: sale_native c9224ee141f6a381, sale_service 55e212f3a9c49451 (r22b)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
(HERE / 'preserved_r23').mkdir(exist_ok=True)
for n, pre in (('sale_native.py', 'c9224ee141f6a381'), ('sale_service.py', '55e212f3a9c49451')):
    assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(SALE / n, HERE / 'preserved_r23' / n)
    shutil.copyfile(SALE / n, HERE / 'staged' / n)

R3 = "        return {'sku': sku, 'unit': u['unit'], 'grade': u['grade'], "
src = (HERE / 'staged' / 'sale_native.py').read_text(encoding='utf-8')
assert src.count(R3) == 2 and src.count("    return {'sku': sku, 'unit': u['unit'], 'grade': u['grade'], 'price': pf['reader_price']") == 1
src = src.replace(R3, "        return {'warranty_hours': warranty_for(u), 'sku': sku, 'unit': u['unit'], 'grade': u['grade'], ")
src = src.replace("    return {'sku': sku, 'unit': u['unit'], 'grade': u['grade'], 'price': pf['reader_price']",
                  "    return {'warranty_hours': warranty_for(u), 'sku': sku, 'unit': u['unit'], 'grade': u['grade'], 'price': pf['reader_price']")
(HERE / 'staged' / 'sale_native.py').write_text(src, encoding='utf-8')

patch(HERE / 'staged' / 'sale_native.py', [
("""def gate(root, inv, released, args, shop, now, clearance=None, held=None):
""", """WARRANTY_GOODS_H = 6     # r24 owner chat "Yes, 6-hour warranty": goods only; == forge_r24 v12 checkout tool


def warranty_for(u):
    return WARRANTY_GOODS_H if u.get('kind') == 'goods' else 0


def gate(root, inv, released, args, shop, now, clearance=None, held=None):
"""),
("""    FIELDS = ('shop', 'sku', 'unit', 'grade', 'price', 'task', 'cert_canon', 'deadline', 'shop_url')""",
 """    FIELDS = ('shop', 'sku', 'unit', 'grade', 'price', 'task', 'cert_canon', 'deadline', 'shop_url', 'warranty_hours')"""),
("""                                     mk.canon(g['cert']), g['deadline'], shop_url))""",
 """                                     mk.canon(g['cert']), g['deadline'], shop_url, g.get('warranty_hours', 0)))"""),
("""                    'unit': p.unit, 'claim': p.grade, 'warranty_hours': 0, 'private': True}""",
 """                    'unit': p.unit, 'claim': p.grade, 'warranty_hours': p.warranty_hours, 'private': True}   # r24"""),
("""    if q.get('unit') != g['unit'] or q.get('item') != g['sku'] or q.get('price') != g['price'] or q.get('claim') != g['grade']:""",
 """    if q.get('unit') != g['unit'] or q.get('item') != g['sku'] or q.get('price') != g['price'] or q.get('claim') != g['grade'] \
            or q.get('warranty_hours') != g.get('warranty_hours', 0):                                  # r24"""),
])

patch(HERE / 'staged' / 'sale_service.py', [
("""        WARRANTY = '없음(소량 재판매 상품이라 보증은 못 드립니다. 대신 등급과 가격이 시장 서명 결제서에 그대로 적힙니다)'
""", """        WARRANTY = '없음(식품은 보증이 없습니다. 대신 등급과 기한이 시장 서명 결제서에 그대로 적힙니다)'
        WARRANTY_GOODS = ('6시간 보증(생활용품): 받으신 뒤 6시간 안에 고장 나면 환불해 드립니다. 보증 시간은 서명 결제서에 '
                          '그대로 적힙니다')                                   # r24 owner chat "Yes, 6-hour warranty"
"""),
("""                                        for v in offs) + ' 판매 중입니다(보증 없음). '""",
 """                                        for v in offs) + ' 판매 중입니다(생활용품은 6시간 보증, 식품은 보증 없음). '"""),
])
s = (HERE / 'staged' / 'sale_service.py').read_text(encoding='utf-8')
old = "'grade': v['grade'], 'price_credits': v['price'], 'quantity': 1, 'warranty': WARRANTY,"
assert s.count(old) == 1
s = s.replace(old, "'grade': v['grade'], 'price_credits': v['price'], 'quantity': 1, 'warranty': "
              "{'goods': WARRANTY_GOODS, 'food': WARRANTY}.get((inv_units.get(v['unit']) or {}).get('kind'), "
              "'생활용품은 6시간 보증, 식품은 보증 없음(지금 종류 확인 불가)'),")
(HERE / 'staged' / 'sale_service.py').write_text(s, encoding='utf-8')
for n in ('sale_native.py', 'sale_service.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
