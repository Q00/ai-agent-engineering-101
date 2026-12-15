"""ROLLING_SALE round 51 (owner chat 2026-12-11 "찾아서 고쳐": public feedback 안요한-bd91 09:3x - after we sent the
signed 봉지라면 checkout, the shop said it could not confirm the signature/payment and asked the buyer to show it).
Root cause: _converse() builds facts.checkouts_pending from pending_checkout_offers(), i.e. only offers of the CURRENT
activation. A claimed unit is dropped from the activation at the next renew (~11 min), so a follow-up turn has no fact
that we issued a checkout -> the model improvises ("확인할 수 없다, 결제서를 보여 달라"). All 3 pending invoices at
12-11 10:3x were absent from the activation.
Fix: issued_checkouts() reads the fsynced SIGN_JOURNAL (SIGNED with deadline still ahead, latest per unit, unit still
in our inventory when inventory is readable) and merges it into checkouts_pending with issued/pay-by times and whether
it went to this same (claimed, unverified) customer. The brief forbids asking the customer to show the checkout or
saying the signature/issuance cannot be confirmed. Facts only; no signing, price or gate change.
Preimage == live sale_service 844c9f1ef6af8499."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
n = 'sale_service.py'
(HERE / 'preserved_r50').mkdir(exist_ok=True)
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('844c9f1ef6af8499'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r50' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""    def _offer(self, sku):
""", """    def issued_checkouts(self, claimed_from=None, inv_units=None):
        \"\"\"r51: signed checkouts still awaiting payment, from the fsynced SIGN_JOURNAL (not the activation, which drops
        a claimed unit at the next renew). Latest SIGNED per unit with deadline ahead; skipped when a readable inventory
        no longer holds the unit (paid/gone). Facts only.\"\"\"
        try:
            now = self.clock()
            buyer, signed = {}, {}
            with open(self.dir / 'SIGN_JOURNAL.jsonl', encoding='utf-8') as f:
                for r in map(json.loads, filter(str.strip, f)):
                    if r.get('event') == 'PRESIGN':
                        buyer[r.get('task')] = r.get('buyer_claim_unverified')
                    elif r.get('event') == 'SIGNED' and isinstance(r.get('deadline'), (int, float)):
                        signed[r.get('unit')] = r
            names = {v['sku']: offer_name(v) for v in offers_of(self.activation)}
            out = []
            for unit, r in signed.items():
                if not now < r['deadline']:
                    continue
                if inv_units and unit not in inv_units:
                    continue
                kst = lambda t: time.strftime('%m월 %d일 %H:%M', time.gmtime(t + 9 * 3600))
                mine = (isinstance(claimed_from, str) and claimed_from != ''
                        and buyer.get(r.get('task')) == claimed_from)
                out.append({'unit': unit, 'sku': r.get('sku'), 'grade': r.get('grade'),
                            'product': names.get(r.get('sku')) or (inv_units or {}).get(unit, {}).get('name') or r.get('sku'),
                            'price_credits': r.get('signed_price') or r.get('price'),
                            'issued_kst': kst(r['at']), 'pay_by_kst': kst(r['deadline']),
                            'issued_to_this_customer': mine})
            return out
        except Exception:
            return []

    def _offer(self, sku):
"""),
("""                                       for v in pend],
                 'customer_text'""", """                                       for v in pend if v['unit'] not in {c['unit'] for c in issued}]
                                     + [dict(c, note=('이 상품의 서명된 결제서(checkout_jwt)는 %s에 이미 발급되었고 %s까지 '
                                                      '결제하시면 됩니다. 결제서에는 상품·등급·가격이 시장 서명으로 들어 있어 '
                                                      '결제할 때 시장이 서명을 확인합니다. 가게 기록상 아직 결제 전입니다. 같은 '
                                                      '물건에 새 결제서는 드릴 수 없고, 기한이 지나면 다시 판매됩니다.')
                                             % (c['issued_kst'], c['pay_by_kst']))
                                        for c in issued],
                 'customer_text'"""),
("""                 'never say it is unlisted: say exactly what its note says, with its grade and price, and use intent OTHER.')
""", """                 'never say it is unlisted: say exactly what its note says, with its grade and price, and use intent OTHER. '
                 'If an item has issued_to_this_customer true, tell them their signed checkout for it was already sent at '
                 'issued_kst and to pay it before pay_by_kst. Never ask the customer to show, send or paste a checkout, and '
                 'never say you cannot confirm that it was issued or signed.')
"""),
("""        if not offs and not pend:
            return {'buy': False, 'answer': self._refuse('no_unit_available')}
""", """        if not offs and not pend and not self.issued_checkouts():
            return {'buy': False, 'answer': self._refuse('no_unit_available')}
"""),
("""        facts = {'shop': self.shop, 'offers'""", """        issued = self.issued_checkouts(a.get('claimed_from'), inv_units)   # r51
        facts = {'shop': self.shop, 'offers'"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
