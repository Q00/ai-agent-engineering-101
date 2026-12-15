"""r8 (owner chat "왜 안팔려 원인 분석및 홍보 진행"): staged card pitch is built only from the open offers."""
import sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_rolling_start as TR                     # noqa: E402  (installs the staged modules first)
ss = TR.ss

K = '크리넥스 3겹 데코&소프트 와이드 35mX24롤'
OFFS = [{'sku': 'Ge7c7a1f6', 'name': K, 'grade': 'A', 'price': 16704},
        {'sku': 'Ge7c7a1f6', 'name': K, 'grade': 'A', 'price': 16704},
        {'sku': 'G180066f2', 'name': '[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)', 'grade': 'C', 'price': 4532}]


class Pitch(unittest.TestCase):
    def test_short_names_grouped_prices_and_shop(self):
        t = ss.card_pitch(OFFS)
        self.assertIn('크리넥스 3겹 데코&소프트 와이드 3… A등급 16,704크레딧 ×2', t)
        self.assertIn('군산 엄마손 칼국수 3인세트(면3팩+… C등급 4,532크레딧', t)
        self.assertNotIn('마녀바스켓', t)
        self.assertIn('buy에는 가게 이름 kimchyoungman만', t)
        self.assertIn('data part {"sku": ...}', t)

    def test_every_offer_price_present(self):
        t = ss.card_pitch(OFFS)
        for v in OFFS:
            self.assertIn(format(v['price'], ','), t)


if __name__ == '__main__':
    unittest.main(verbosity=2)
