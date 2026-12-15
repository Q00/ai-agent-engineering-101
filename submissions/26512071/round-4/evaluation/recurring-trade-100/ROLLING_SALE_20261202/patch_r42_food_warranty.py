"""ROLLING_SALE round 42 (owner chat 2026-12-07 "보증 없음 해결하라고 했지"): food checkouts get the same honest 6 h
warranty as goods (feedback 공만기-1740: food checkout said "보증 없음", buyer did not pay). Must be adopted in the SAME
transition as forge_r42_food_warranty.py (generic_sku_checkout v14 signs warranty_hours 6 for every kind):
 - sale_native.warranty_for -> 6 for every unit (the Permit binds the same value the tool signs);
 - sale_service texts: card pitch, sale_description, offer facts, fallback reply say 6 h for goods AND food.
Refunds stay manual: every claim is reported to the owner, who approves each refund.
Preimages: sale_native 29611098825e2a10, sale_service 8cf45b9b877afce8."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
PRE = {'sale_native.py': '29611098825e2a10', 'sale_service.py': '8cf45b9b877afce8'}
(HERE / 'preserved_r41').mkdir(exist_ok=True)
for n, h in PRE.items():
    assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith(h), n
    shutil.copyfile(SALE / n, HERE / 'preserved_r41' / n)
    shutil.copyfile(SALE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / 'sale_native.py', [
("""def warranty_for(u):
    return WARRANTY_GOODS_H if u.get('kind') == 'goods' else 0
""", """def warranty_for(u):
    return WARRANTY_GOODS_H      # r42 owner chat "보증 없음 해결하라고 했지": food too == forge_r42 v14 checkout tool
"""),
])
patch(HERE / 'staged' / 'sale_service.py', [
("""생활용품은 6시간 보증(서명 결제서 warranty_hours), 식품은 보증 없음.""",
 """생활용품·식품 모두 6시간 보증(서명 결제서 warranty_hours)."""),
("""생활용품 6시간 보증·식품 보증 없음,""", """생활용품·식품 모두 6시간 보증,"""),
("""        WARRANTY = '없음(식품은 보증이 없습니다. 대신 등급과 기한이 시장 서명 결제서에 그대로 적힙니다)'
""", """        WARRANTY = ('6시간 보증(식품): 받으신 뒤 6시간 안에 상했거나 문제가 있으면 환불해 드립니다. 보증 시간과 등급·기한은 '
                    '서명 결제서에 그대로 적힙니다')                     # r42 owner chat "보증 없음 해결하라고 했지"
"""),
("""판매 중입니다(생활용품은 6시간 보증, 식품은 보증 없음). """, """판매 중입니다(생활용품·식품 모두 6시간 보증). """),
("""'생활용품은 6시간 보증, 식품은 보증 없음(지금 종류 확인 불가)'""", """'생활용품·식품 모두 6시간 보증'"""),
])
for n in PRE:
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
