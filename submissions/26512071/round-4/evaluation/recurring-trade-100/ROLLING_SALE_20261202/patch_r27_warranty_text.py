"""ROLLING_SALE round 27: r24 (owner chat "Yes, 6-hour warranty") left three customer-facing strings saying "보증 없음".
Customer feedback 2026-12-03 17:1x (황재숙-1ba4, 청소포 A 6,249): "처음엔 6시간 보증이라더니 결제서에는 보증 없음".
The SIGNED checkout carries warranty_hours 6 for goods (sale_native guard + post_verify bind it); only our text lied.
 sale_service.py  card_pitch     : '보증 없음.' -> goods 6 h / food none
                  sale_description: same
                  BUY handoff reply: '보증 없음' -> from the signed gate value v['gate']['warranty_hours']
Preimage == live sale_service 8e28a94811bca99a (r25)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
(HERE / 'preserved_r26').mkdir(exist_ok=True)
n = 'sale_service.py'
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('8e28a94811bca99a'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r26' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""'적힙니다. 없는 물건은 없다고 바로 말씀드립니다. 보증 없음. 결제할 때""",
 """'적힙니다. 없는 물건은 없다고 바로 말씀드립니다. 생활용품은 6시간 보증(서명 결제서 warranty_hours), 식품은 보증 없음. 결제할 때"""),
("""말씀으로 주문하시면 결제서를 드립니다. 보증 없음, 별도 수수료가 있을 수 '""",
 """말씀으로 주문하시면 결제서를 드립니다. 생활용품 6시간 보증·식품 보증 없음, 별도 수수료가 있을 수 '"""),
("""('결제서를 드립니다: %s 1개(등급 %s), %d credits, 보증 없음. '""",
 """('결제서를 드립니다: %s 1개(등급 %s), %d credits, %s. '"""),
("""                                                           % (offer_name(act), act['grade'], act['price']))""",
 """                                                           % (offer_name(act), act['grade'], act['price'],
                                                              ('%d시간 보증(결제서 warranty_hours)' % v['gate']['warranty_hours'])
                                                              if v['gate'].get('warranty_hours') else '보증 없음'))   # r27"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
