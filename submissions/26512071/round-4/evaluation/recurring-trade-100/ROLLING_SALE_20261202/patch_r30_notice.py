"""ROLLING_SALE round 30 (owner chat 2026-12-05 "결제서 발급문제 수정하고 포럼에 글 쓰는것도 추가" -> draft shown ->
"이대로 올려"). promo.py gains ONE more fixed post kind:
  {"kind": "notice"}   the owner-approved notice text NOTICE_R30 (fixed, never from caller text), posted at most ONCE
                       (promo_state 'notice_r30_at'); same local rate limit / open-sale-phase checks as the others.
Preimage == live promo.py e1670d9f8b2d65b5."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
n = 'promo.py'
(HERE / 'preserved_r29').mkdir(exist_ok=True)
assert hashlib.sha256((HERE / n).read_bytes()).hexdigest().startswith('e1670d9f8b2d65b5'), n
shutil.copyfile(HERE / n, HERE / 'preserved_r29' / n)
shutil.copyfile(HERE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""def post(svc, body, state=STATE, now=None):
""", """NOTICE_R30 = ("[살림맞춤 안내] 오늘 김치를 주문하신 손님께 결제서가 발급되지 않은 일이 있었습니다. 지난 미결제 주문이 상품을 "
              "계속 잡고 있던 탓이었고, 지금은 고쳐서 김치(8,610)·전기포트·커피·둥굴레차·청소포·수세미를 다시 판매합니다. "
              "또 예전에 결제서에 '보증 없음'으로 잘못 적혀 나간 것도 바로잡았습니다. 생활용품은 6시간 보증(결제서 "
              "warranty_hours), 식품은 보증 없음입니다. 불편을 드려 죄송합니다. "
              "buy=https://cute-fun-accidents-manuals.trycloudflare.com")   # r30: owner chat "이대로 올려"


def post(svc, body, state=STATE, now=None):
"""),
("""    if kind not in ('stock', 'reply', 'ask') or (kind in ('stock', 'ask') and set(body) != {'kind'}) \\""",
 """    if kind not in ('stock', 'reply', 'ask', 'notice') or (kind in ('stock', 'ask', 'notice') and set(body) != {'kind'}) \\"""),
("""    s = _state(st)
    if now - s.get('last_post_at', 0) < MIN_GAP_S:""",
 """    s = _state(st)
    if kind == 'notice' and s.get('notice_r30_at'):                       # r30: once only
        return 409, {'ok': False, 'error': 'notice_already_posted'}
    if now - s.get('last_post_at', 0) < MIN_GAP_S:"""),
("""    if kind == 'stock':
        text = stock_text(offs, shop, inv_units, now)""",
 """    if kind == 'notice':
        text = NOTICE_R30
    elif kind == 'stock':
        text = stock_text(offs, shop, inv_units, now)"""),
("""        elif kind == 'ask':
            s['last_ask_at'] = now""",
 """        elif kind == 'ask':
            s['last_ask_at'] = now
        elif kind == 'notice':
            s['notice_r30_at'] = now"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
