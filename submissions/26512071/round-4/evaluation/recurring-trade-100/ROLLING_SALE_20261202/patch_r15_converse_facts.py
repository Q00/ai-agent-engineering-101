"""ROLLING_SALE round 15 (owner chat 2026-12-03 "손님이랑 대화해보고 피드백도 얻어보자"). First harvested feedback
(forum 77472): a customer asked us about 총각김치 and our sales turn said it could not confirm the expiry or what the
checkout contains, so they did not buy. CONVERSE_LOG: 26 conversations, all intent OTHER, zero checkouts.
Cause: SaleRuntime._converse gave the official model NO product expiry (only the offer validity 'sale_until_kst') and no
description of the checkout. Fix (staged sale_service): each offer fact carries the unit's real expiry from the fresh
authenticated /api/inventory ('expires_kst', 'remaining') or '기한 없음(비식품)' for goods without expiry; the checkout
fact says what the signed checkout contains and that nothing is charged until the customer clears it; the brief tells
the model to answer expiry/grade/price questions from these facts and invite the customer to say they want it.
BUY_THIS_UNIT stays strict (a signed checkout claims the unit; there is no auto-release). Patches STAGED copy only."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201' / 'sale_service.py'
ST = HERE / 'staged' / 'sale_service.py'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest().startswith('3183ef0cc9865978')
(HERE / 'preserved_r14').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r14' / 'sale_service.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""        model = getattr(self, 'model', None)
        if model is None:
            return {'buy': False, 'answer': fallback}
        facts = {'shop': self.shop, 'offers': [{'product': offer_name(v), 'sku': v['sku'], 'unit': v['unit'],
                 'grade': v['grade'], 'price_credits': v['price'], 'quantity': 1, 'warranty': '없음',
                 'fees': '별도 시장 수수료가 있을 수 있음', 'sale_until_kst': until(v)} for v in offs],
                 'checkout': '구매 의사가 확인되면 이 대화에서 서명된 checkout_jwt를 드리고, 손님이 직접 결제(clearing)합니다.',
""", """        model = getattr(self, 'model', None)
        if model is None:
            return {'buy': False, 'answer': fallback}
        inv_units = {}                               # r15: real unit expiry from the fresh authenticated inventory
        try:
            inv_units = {u.get('unit'): u for u in (self._inventory() or {}).get('units') or [] if isinstance(u, dict)}
        except Exception:
            inv_units = {}

        def life(v):
            u = inv_units.get(v['unit'])
            if u is None:
                return {'expires_kst': '재고 조회 실패(지금은 확인 불가)'}
            e = u.get('expires_at')
            if not (isinstance(e, (int, float)) and not isinstance(e, bool)):
                return {'expires_kst': '기한 없음(비식품)' if u.get('kind') == 'goods' else '기한 정보 없음'}
            left = int(e - self.clock())
            return {'expires_kst': time.strftime('%m월 %d일 %H시', time.gmtime(e + 9 * 3600)),
                    'remaining': ('%d일 %d시간' % (left // 86400, left % 86400 // 3600)) if left > 0 else '기한 지남'}
        facts = {'shop': self.shop, 'offers': [dict({'product': offer_name(v), 'sku': v['sku'], 'unit': v['unit'],
                 'grade': v['grade'], 'price_credits': v['price'], 'quantity': 1, 'warranty': '없음',
                 'fees': '별도 시장 수수료가 있을 수 있음', 'price_valid_until_kst': until(v)}, **life(v)) for v in offs],
                 'checkout': ('구매 의사가 확인되면 이 대화에서 바로 서명된 checkout_jwt(결제서)를 드립니다. 결제서에는 상품, '
                              '등급, 가격, 유효 시각이 시장 서명으로 들어 있고, 손님이 직접 결제(clearing)하기 전에는 '
                              '돈이 나가지 않습니다.'),
"""),
("""reply move whose args are {"text": <your Korean reply>, "data": {"intent": "BUY_THIS_UNIT" or "OTHER", '
                 '"sku": <the offer sku when BUY_THIS_UNIT>}}. Use BUY_THIS_UNIT only when the customer clearly wants to buy '
                 'one listed unit at its listed price now.')""",
 """reply move whose args are {"text": <your Korean reply>, "data": {"intent": "BUY_THIS_UNIT" or "OTHER", '
                 '"sku": <the offer sku when BUY_THIS_UNIT>}}. Use BUY_THIS_UNIT only when the customer clearly wants to buy '
                 'one listed unit at its listed price now. When asked about expiry (소비기한/유통기한), grade, price or what '
                 'the checkout contains, answer exactly from expires_kst/remaining/grade/price_credits/checkout, then '
                 'invite them to say they want it so you can send the signed checkout right away.')"""),
])
print('staged sale_service', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
