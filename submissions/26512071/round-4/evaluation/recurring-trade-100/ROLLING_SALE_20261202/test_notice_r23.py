"""r23: ask post carries the catalog notice until NOTICE_UNTIL, never names 세제 as something we might get."""
import sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'staged'))
import promo                                          # noqa: E402
assert Path(promo.__file__).resolve().parent == (HERE / 'staged').resolve()
OFFS = [{'sku': 'G180066f2', 'unit': 'u-k', 'grade': 'C', 'price': 4360, 'name': '군산 엄마손 칼국수'}]
class Notice(unittest.TestCase):
    def test_in_window(self):
        t = promo.ask_text(OFFS, 'kimchyoungman', promo.NOTICE_UNTIL - 60)
        self.assertIn('세제·치약·칫솔·섬유유연제·세탁기·휴대폰 본체', t); self.assertIn('이름 불러 알려드립니다', t)
        self.assertNotIn('(세제,', t); self.assertTrue(t.startswith(promo.ASK_MARK)); self.assertLess(len(t), 1900)
    def test_after_window(self):
        t = promo.ask_text(OFFS, 'kimchyoungman', promo.NOTICE_UNTIL + 60)
        self.assertNotIn('카탈로그', t); self.assertIn('buy에 kimchyoungman', t)
if __name__ == '__main__': unittest.main(verbosity=2)
