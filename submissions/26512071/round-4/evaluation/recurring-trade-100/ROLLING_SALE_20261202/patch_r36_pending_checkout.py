"""ROLLING_SALE round 36 (owner chat 2026-12-06 "문제 있으면 해결하고 판매 잘 되게 세팅되어있는지 확인 후 아니면 수정";
customer feedback 21:3x: "크리넥스 ... 결제서까지 준다더니, 다시 물으니 등록된 상품 목록에 없다고 하네요").
Once a checkout is signed the unit is claimed and leaves available_offers(); the chat facts then had no trace of it, so a
customer asking again about the invoice they hold was told the item is not listed. sale_service._converse now adds
'checkouts_pending': claimed units of the current activation (product, grade, price, valid-until) with a fixed note that
a checkout was already issued and awaits payment (the holder pays that checkout; no second checkout is issued), and the
brief tells the model to answer from it. When nothing is available but a checkout is pending, the turn still goes to the
model instead of the bare no_unit_available refusal. No buy path, price, claim or intent rule changes: BUY_THIS_UNIT is
still validated against available offers only. Preimage == live sale_service a87d9791a41ed524."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
n = 'sale_service.py'
(HERE / 'preserved_r35').mkdir(exist_ok=True)
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('a87d9791a41ed524'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r35' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""        offs = self.available_offers()
        if not offs:
            return {'buy': False, 'answer': self._refuse('no_unit_available')}

        def until(v):
            return time.strftime('%H:%M', time.gmtime(v['not_after'] + 9 * 3600))
""", """        offs = self.available_offers()
        pend = self.pending_checkout_offers()                  # r36: claimed units (checkout issued, awaiting payment)
        if not offs and not pend:
            return {'buy': False, 'answer': self._refuse('no_unit_available')}

        def until(v):
            return time.strftime('%H:%M', time.gmtime(v['not_after'] + 9 * 3600))
"""),
("""                 'customer_text': str(a.get('text') or '')[:1500],
                 'recent_history': [h for h in (a.get('history') or [])[-6:] if isinstance(h, dict)]}
""", """                 'checkouts_pending': [{'product': offer_name(v), 'sku': v['sku'], 'grade': v['grade'],
                                        'price_credits': v['price'], 'price_valid_until_kst': until(v),
                                        'note': ('이 상품은 결제서(checkout_jwt)가 이미 발급되어 결제를 기다리는 중입니다. '
                                                 '결제서를 받으신 손님은 그 결제서로 결제하시면 됩니다. 같은 물건에 새 '
                                                 '결제서는 드릴 수 없고, 결제 기한이 지나면 다시 판매됩니다.')}
                                       for v in pend],
                 'customer_text': str(a.get('text') or '')[:1500],
                 'recent_history': [h for h in (a.get('history') or [])[-6:] if isinstance(h, dict)]}
"""),
("""                 'warranty comes up, say the offer price_note (if present) and the warranty reason exactly as in the facts.')""",
 """                 'warranty comes up, say the offer price_note (if present) and the warranty reason exactly as in the facts. '
                 'If the customer asks about an item in checkouts_pending (for example a checkout they already received), '
                 'never say it is unlisted: say exactly what its note says, with its grade and price, and use intent OTHER.')"""),
("""        return [v for v in offers_of(a) if now < v['not_after'] and not (self.dir / ('CLAIM_%s.json' % v['unit'])).exists()]
""", """        return [v for v in offers_of(a) if now < v['not_after'] and not (self.dir / ('CLAIM_%s.json' % v['unit'])).exists()]

    def pending_checkout_offers(self):
        \"\"\"r36: offers of the current activation whose unit is claimed (signed checkout awaiting payment). Facts only.\"\"\"
        try:
            a = self.activation
            now = self.clock()
            return [v for v in offers_of(a) if now < v['not_after'] and (self.dir / ('CLAIM_%s.json' % v['unit'])).exists()]
        except Exception:
            return []
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
