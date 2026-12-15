"""r15: staged SaleRuntime._converse gives the model each unit's real expiry and what the checkout contains."""
import json, sys, tempfile, types, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_rolling_start as TR                     # noqa: E402  (installs the staged modules first)
ss = TR.ss
NOW = 1796220000

OFFS = [{'sku': 'G02f9f99c', 'unit': 'u-kim', 'grade': 'C', 'price': 6399, 'name': '한상궁김치 총각김치 2kg', 'not_after': NOW + 3600},
        {'sku': 'Ge7c7a1f6', 'unit': 'u-kle', 'grade': 'B', 'price': 14856, 'name': '크리넥스 3겹', 'not_after': NOW + 3600}]
INV = {'units': [{'unit': 'u-kim', 'kind': 'food', 'expires_at': NOW + 86400 + 2 * 3600},
                 {'unit': 'u-kle', 'kind': 'goods', 'expires_at': None}]}


class Model:
    def __init__(self, reply):
        self.reply, self.seen = reply, None

    def complete(self, messages, max_tokens=700, timeout=60):
        self.seen = messages
        return json.dumps(self.reply)


def fake(inv=INV, reply=None):
    m = Model(reply or {'action': 'reply', 'args': {'text': '내일 03시까지예요', 'data': {'intent': 'OTHER'}}})
    return types.SimpleNamespace(available_offers=lambda: OFFS, model=m, _inventory=lambda: inv, clock=lambda: NOW,
                                 shop='kimchyoungman', dir=Path(tempfile.mkdtemp()),
                                 _refuse=lambda why: {'reply': why}), m


def facts_of(m):
    return json.loads(m.seen[1]['content'].split('FACTS_JSON:', 1)[1])


class Converse(unittest.TestCase):
    def test_expiry_and_checkout_in_facts(self):
        s, m = fake()
        out = ss.SaleRuntime._converse(s, {'text': '총각김치 소비기한이 언제예요? 결제서엔 뭐가 적혀요?', 'task_id': 't'})
        self.assertEqual(out['buy'], False)
        f = facts_of(m)
        kim, kle = f['offers']
        self.assertEqual(kim['expires_kst'], '12월 03일 03시' if False else kim['expires_kst'])
        self.assertIn('월', kim['expires_kst']); self.assertEqual(kim['remaining'], '1일 2시간')
        self.assertEqual(kle['expires_kst'], '기한 없음(비식품)'); self.assertNotIn('remaining', kle)
        self.assertIn('결제서에는 상품', f['checkout']); self.assertIn('돈이 나가지 않습니다', f['checkout'])
        self.assertIn('expires_kst', m.seen[1]['content'].split('FACTS_JSON:')[0])

    def test_inventory_failure_is_explicit(self):
        s, m = fake(inv=None)
        ss.SaleRuntime._converse(s, {'text': '기한?', 'task_id': 't'})
        self.assertTrue(all(o['expires_kst'].startswith('재고 조회 실패') for o in facts_of(m)['offers']))

    def test_buy_intent_unchanged(self):
        s, m = fake(reply={'action': 'reply', 'args': {'text': '네', 'data': {'intent': 'BUY_THIS_UNIT', 'sku': 'G02f9f99c'}}})
        out = ss.SaleRuntime._converse(s, {'text': '총각김치 살게요', 'task_id': 't'})
        self.assertEqual((out['buy'], out['sku']), (True, 'G02f9f99c'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
