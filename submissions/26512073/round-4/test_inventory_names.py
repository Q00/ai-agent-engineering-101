"""Customer-facing inventory search using the title from the kettle cross-test."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent / 'course_support'))
from model_view import observation


class InventoryNameTests(unittest.TestCase):
    def test_kettle_lookup(self):
        title = '분유전기포트 키친아트 무선 전기 주전자 스텐 커피 포트 1.8L 1P'
        names = [title, title.replace('1.8L', '11.8L'), title.replace('키친아트', '다른회사')]
        units = [dict(name=name, sku=str(i), grade='C', list_price=30430) for i, name in enumerate(names)]
        raw = {'result': {'data': {'units': units}}}
        for query in ('Do you have a KitchenArt 1.8 L kettle?', 'KitchenArt 1.8L electric kettle',
                      '키친아트 1.8리터 전기주전자 있나요?', '0'):
            with self.subTest(query=query):
                view = observation('market_snapshot', {'kind':'inventory', 'match':query}, raw)
                self.assertEqual([u['sku'] for u in view['result']['data']['units']], ['0'])
        for query in ('KitchenArt 2 L kettle', 'KitchenArt 1.8 L kettle lid'):
            view = observation('market_snapshot', {'match':query}, raw)
            self.assertEqual(view['result']['data']['matched_unit_count'], 0)
