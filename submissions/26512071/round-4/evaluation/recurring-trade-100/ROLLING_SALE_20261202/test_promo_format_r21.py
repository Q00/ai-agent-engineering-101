"""r21: staged promo.stock_text uses the top-shop numbered format."""
import sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'staged'))
import promo                                          # noqa: E402
assert Path(promo.__file__).resolve().parent == (HERE / 'staged').resolve()

NOW = promo.TRAFFIC_UNTIL - 3600
OFFS = [{'sku': 'G2f0cd216', 'unit': 'u-m', 'grade': 'B', 'price': 11577, 'name': '가성비최고 저염 알명란젓 400g (파지)'},
        {'sku': 'G02a83f63', 'unit': 'u-d', 'grade': 'A', 'price': 23827, 'name': '[특가] KM-5216 컴퓨터 입식 테이블 책상'},
        {'sku': 'G180066f2', 'unit': 'u-k', 'grade': 'C', 'price': 4360, 'name': '군산 엄마손 칼국수'}]
INV = {'u-m': {'kind': 'food', 'expires_at': NOW + 120 * 3600 + 59}, 'u-d': {'kind': 'goods', 'expires_at': None}}


class Format(unittest.TestCase):
    def test_numbered_lines(self):
        t = promo.stock_text(OFFS, 'kimchyoungman', INV, NOW)
        L = t.split('\n')
        self.assertEqual(L[0], '[살림맞춤·kimchyoungman] 원가 판매 중(수수료만 붙인 가격, 오늘 하루) · %s 재고'
                         % promo.time.strftime('%H:%M', promo.time.gmtime(NOW + 9 * 3600)))
        self.assertEqual(L[1], '1) 가성비최고 저염 알명란젓 400g… · B등급 · 남은 120시간 · 11,577크레딧')
        self.assertEqual(L[2], '2) KM-5216 컴퓨터 입식 테이블… · A등급 · 기한 없는 생활용품 · 23,827크레딧')
        self.assertEqual(L[3], '3) 군산 엄마손 칼국수 · C등급 · 기한 확인 중 · 4,360크레딧')
        self.assertEqual(L[4], '번호나 품목명만 말씀하시면 첫 답에 서명 결제서를 드립니다(등급 그대로 기재). buy에 kimchyoungman')
        self.assertLess(len(t), 1900)

    def test_after_window_and_expired(self):
        t = promo.stock_text(OFFS[:1], 'kimchyoungman', {'u-m': {'expires_at': promo.TRAFFIC_UNTIL}}, promo.TRAFFIC_UNTIL + 60)
        self.assertNotIn('원가', t); self.assertIn('기한 임박', t)

    def test_nine_offers_fit(self):
        offs = [dict(OFFS[0], unit='u%d' % i, name='아주 긴 상품 이름 ' * 6) for i in range(9)]
        self.assertLess(len(promo.stock_text(offs, 'kimchyoungman', {}, NOW)), 1900)


if __name__ == '__main__':
    unittest.main(verbosity=2)
