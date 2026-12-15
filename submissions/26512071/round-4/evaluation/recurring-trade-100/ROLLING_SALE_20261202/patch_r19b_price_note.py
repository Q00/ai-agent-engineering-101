"""ROLLING_SALE round 19b (owner chat 2026-12-03 "피드백 수정도 만들어놓고 r19랑 같이 적용하자").
Feedback (forum, 이성희-1ace, bought 크리넥스 A 16,532 at 10:03): "보증은 없다고 해서 가격 생각하면 좀 돈 아깝네".
The price was already the r18 break-even band, but the sales turn never told the customer that; only the 24-min stock
post carries '원가 판매 중'. And '보증 없음' was given with no reason.
Fix (staged sale_service, on top of r19 d9e3510415084e90; adopted together as ROLLING_ROUND 19):
 - during the r18 window (TRAFFIC_UNTIL, same value as rolling_select) each offer fact gets 'price_note' = 원가 수준
   (매입가+수수료, 이익 거의 없음) until 12/04 09:41; the generic fallback reply carries the same one line.
 - 'warranty' fact explains why: 소량 재판매 상품이라 보증 없음, 대신 등급·가격이 시장 서명 결제서에 그대로 적힘
   (both true: checkout fact already says the signed checkout carries grade/price).
 - brief: when price/value/warranty comes up, say price_note and the warranty reason from the facts.
After TRAFFIC_UNTIL no price_note (nothing else to undo). No price, checkout or BUY rule changes."""
import hashlib
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
ST = HERE / 'staged' / 'sale_service.py'
assert hashlib.sha256(ST.read_bytes()).hexdigest().startswith('d9e3510415084e90')
UNTIL = 1796344898                 # == rolling_select.TRAFFIC_UNTIL (r18), 12-04 09:41 KST

patch(ST, [
("""        def until(v):
            return time.strftime('%H:%M', time.gmtime(v['not_after'] + 9 * 3600))
        fallback = {'reply': ' / '.join('%s 1개(등급 %s) %d credits(%s KST까지)' % (offer_name(v), v['grade'], v['price'], until(v))
                                        for v in offs) + ' 판매 중입니다(보증 없음). 사시려면 상품명과 함께 "살게요"라고 말씀해 주세요.',
                    'state': 'input_required'}
""", """        def until(v):
            return time.strftime('%%H:%%M', time.gmtime(v['not_after'] + 9 * 3600))
        TRAFFIC_UNTIL = %d      # r19b: == rolling_select.TRAFFIC_UNTIL (r18 owner traffic window)
        price_note = ('원가 수준 가격(매입가+수수료만, 이익 거의 없음), 12/04 09:41까지'
                      if self.clock() < TRAFFIC_UNTIL else None)
        WARRANTY = '없음(소량 재판매 상품이라 보증은 못 드립니다. 대신 등급과 가격이 시장 서명 결제서에 그대로 적힙니다)'
        fallback = {'reply': ' / '.join('%%s 1개(등급 %%s) %%d credits(%%s KST까지)' %% (offer_name(v), v['grade'], v['price'], until(v))
                                        for v in offs) + ' 판매 중입니다(보증 없음). '
                    + (('지금은 ' + price_note + '. ') if price_note else '')
                    + '사시려면 상품명과 함께 "살게요"라고 말씀해 주세요.',
                    'state': 'input_required'}
""" % UNTIL),
("""                 'grade': v['grade'], 'price_credits': v['price'], 'quantity': 1, 'warranty': '없음',
                 'fees': '별도 시장 수수료가 있을 수 있음', 'price_valid_until_kst': until(v)}, **life(v)) for v in offs],""",
 """                 'grade': v['grade'], 'price_credits': v['price'], 'quantity': 1, 'warranty': WARRANTY,
                 'fees': '별도 시장 수수료가 있을 수 있음', 'price_valid_until_kst': until(v)},
                 **life(v), **({'price_note': price_note} if price_note else {})) for v in offs],"""),
("""                 'invite them to say they want it so you can send the signed checkout right away.')""",
 """                 'invite them to say they want it so you can send the signed checkout right away. When price, value or '
                 'warranty comes up, say the offer price_note (if present) and the warranty reason exactly as in the facts.')"""),
])
print('staged sale_service', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
