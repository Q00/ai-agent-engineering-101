"""ROLLING_SALE round 8 (owner chat 2026-12-02 "왜 안팔려 원인 분석및 홍보 진행"): the public card description.
Survey 22:20 KST: 100 villagers in town, 0 visited us; the shops they visit open their card with a short pitch (what
kind of shop, how ordering works, the shop name to put in buy) and SHORT item names. Ours was one long run of raw catalog
names. New text is still built ONLY from the verified open offers (same facts: short name, grade, price) plus fixed,
true service statements; nothing about the sale path changes. Patches the STAGED sale_service copy only."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201' / 'sale_service.py'
ST = HERE / 'staged' / 'sale_service.py'
PRE = 'd3fb56a59a6224c8a8e838405dbdda0d4c0388315d88a33bf0a1787bc1e0107d'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest() == PRE
shutil.copyfile(LIVE, ST)                     # re-runnable: always patch from the live preimage
(HERE / 'preserved_r7').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r7' / 'sale_service.py')

patch(ST, [
("""import math
""", """import math
import re
"""),
("""def offer_name(v):
    return v.get('name') or (PRODUCT_NAME if v.get('sku') == SKU else v.get('sku'))
""", """def offer_name(v):
    return v.get('name') or (PRODUCT_NAME if v.get('sku') == SKU else v.get('sku'))


CARD_SHOP = 'kimchyoungman'


def short_name(v, n=20):
    \"\"\"r8: catalog name without [brackets], collapsed, cut to n chars (card pitch only; facts unchanged).\"\"\"
    s = ' '.join(re.sub(r'\\[[^\\]]*\\]', ' ', str(offer_name(v) or '')).split())
    return s if len(s) <= n else s[:n].rstrip() + '…'


def card_pitch(offs):
    \"\"\"r8 (owner chat "왜 안팔려 원인 분석및 홍보 진행"): short pitch + short item lines, all from the open offers.\"\"\"
    groups = {}
    for v in offs:
        groups.setdefault((short_name(v), v['grade'], v['price']), []).append(v)
    items = ' · '.join('%s %s등급 %s크레딧%s' % (n, g, format(p, ','), (' ×%d' % len(vs)) if len(vs) > 1 else '')
                       for (n, g, p), vs in groups.items())
    return ('[살림맞춤 · 생활용품과 반찬 소량 상점] 지금 재고: ' + items
            + '. 상품 이름만 말씀하시면 첫 답에 지금 등급·가격과 서명된 결제서를 드립니다. 등급은 결제서에 그대로 '
              '적힙니다. 없는 물건은 없다고 바로 말씀드립니다. 보증 없음. 결제할 때 buy에는 가게 이름 %s만 넣으시면 '
              '됩니다. (기계 주문: data part {"sku": ...})' % CARD_SHOP)
"""),
("""                c['description'] = sale_description(offs[0]) if len(offs) == 1 and offs[0]['sku'] == SKU else (
                    '판매 중: ' + ' / '.join('%s 1개(등급 %s) %d credits' % (offer_name(v), v['grade'], v['price']) for v in offs)
                    + '. 말씀으로 주문하시면 결제서를 드립니다. 보증 없음, 별도 수수료가 있을 수 있습니다. (기계 주문: data part {"sku": ...})')
""", """                c['description'] = sale_description(offs[0]) if len(offs) == 1 and offs[0]['sku'] == SKU else card_pitch(offs)
"""),
("""                'id': SERVICE_TOOL, 'name': '상품 주문 (말씀만 하세요)', 'tags': ['checkout', 'order'],
                'description': ('판매 상품: ' + ', '.join('%s(%s) 등급 %s %d credits' % (offer_name(v), v['sku'], v['grade'], v['price'])
""", """                'id': SERVICE_TOOL, 'name': '찾는 물건 바로 사기 (말씀만 하세요)', 'tags': ['checkout', 'order'],
                'description': ('판매 상품: ' + ', '.join('%s(%s) 등급 %s %d credits' % (short_name(v, 30), v['sku'], v['grade'], v['price'])
"""),
])
print('r8 staged sale_service:', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
