"""Channel measures against fixture files, including the public vote lookup."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import digest
from tests import test_measure


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False))


def line_dump(path, records):
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in records))


class MarketChannels(unittest.TestCase):
    def setUp(self):
        self.shop = test_measure.Efficiency()
        self.shop.setUp()
        self.addCleanup(self.shop.tearDown)

    def test_last_three_hours_and_current_card(self):
        root = Path(self.shop.home) / 'r4-v1/agent'
        now = self.shop.now
        rows = [
            {'ts': now - 70, 'action': 'forum_post', 'observation': '{"ok": true, "result": {"status": 200, "post": 42}}'},
            {'ts': now - 60, 'action': 'forum_post', 'observation': '{"ok": true, "result": {"status": 200, "post": 42}}'},
            {'ts': now - 50, 'action': 'forum_post', 'observation': '{"ok": true, "result": {"status": 429, "post": 44}}'},
            {'ts': now - 45, 'action': 'forum_post', 'observation': '{"ok": true, "result": {"skipped": "cooldown"}}'},
            {'ts': now - 11000, 'action': 'forum_post', 'observation': '{"ok": true, "result": {"status": 200, "post": 1}}'},
        ]
        line_dump(root / 'logs/react.jsonl', rows)
        dump(root / 'data/forum_mentions.json', {'items': [
            {'id': 12, 'ts': now - 120, 'kind': 'refund'},
            {'id': 12, 'ts': now - 120, 'kind': 'refund'},
            {'id': 13, 'ts': now - 110, 'kind': 'issue'},
            {'id': 14, 'ts': now - 100, 'kind': 'praise'},
            {'id': 15, 'ts': now - 90, 'kind': 'question'},
            {'id': 16, 'ts': now - 10900, 'kind': 'praise'},
        ]})
        fridge = {'unit': 'u1', 'sku': 'fridge', 'name': '냉장고', 'grade': 'C', 'kind': 'goods', 'supplied_at': now - 3 * 86400}
        old = {'unit': 'u2', 'sku': 'soap', 'name': '세탁세제', 'grade': 'A', 'kind': 'goods', 'supplied_at': now - 4 * 86400}
        new = {'unit': 'u3', 'sku': 'toothpaste', 'name': '치약', 'grade': 'A', 'kind': 'goods', 'supplied_at': now - 100}
        dump(root / 'data/stock.json', {'units': [fridge]})
        dump(root / 'data/prices.json', {'u1': {'rule': 'clearG2', 'price': 1000}})
        dump(root / 'card.json', {'description': '정리 특가: 냉장고 C등급 1000원 (오래 진열된 생활용품이라 등급 그대로 싸게 드립니다).',
                                  'products': [dict(fridge, price=1000)]})
        os.utime(root / 'card.json', (now - 120, now - 120))
        line_dump(root / 'data/book.jsonl', [
            {'ts': now - 100, 'sold': [old, new]},
            {'ts': now - 90, 'sold': [old]},
        ])
        line_dump(root / 'data/demand.jsonl', [
            {'ts': now - 150, 'text': '세탁세제 있어요?', 'unit': 'u2', 'order_signed': True},
            {'ts': now - 80, 'text': '세탁세제 얼마예요?'},
            {'ts': now - 70, 'text': '정리 특가 냉장고 있어요?'},
            {'ts': now - 60, 'text': '정리 특가 뭐 있나요?'},
            {'ts': now - 50, 'text': '치약 있어요?'},
            {'ts': now - 11000, 'text': '냉장고 있어요?'},
        ])
        result = self.measure([{'id': 42, 'author': 'lee-sungsoo', 'role': 'shop', 'likes': 2, 'dislikes': 1}])
        expected = {
            'posts': 1, 'likes': 2, 'dislikes': 1, 'mentions': 4, 'praise': 1,
            'problems': 2, 'questions': 1, 'card_age_min': 2, 'card_clearance': 1,
            'card_featured': 1, 'clearance_inquiries': 3, 'clearance_sales': 1,
        }
        self.assertEqual({key: result['channels'][key] for key in expected}, expected)
        missing = self.measure([])
        self.assertEqual(missing['channels']['posts'], 1)
        self.assertIsNone(missing['channels']['likes'])
        paragraphs = digest.s_channels(result)
        self.assertIn('clearance', ' '.join(paragraphs).lower())
        self.assertIn('| 1 | 2 | 1 | 4 | 1 | 2 | 1 |', paragraphs)

    def measure(self, posts):
        script = ('import io, json, runpy, sys, urllib.request\n'
                  f'rows = {posts!r}\n'
                  'def fetch(url, timeout):\n'
                  '    assert url.endswith("since=41&limit=1"), url\n'
                  '    return io.StringIO(json.dumps(rows))\n'
                  'urllib.request.urlopen = fetch\n'
                  'path = sys.argv.pop(1)\n'
                  'runpy.run_path(path, run_name="__main__")\n')
        measure = str(Path(__file__).resolve().parents[2] / 'measure.py')
        proc = subprocess.run([sys.executable, '-c', script, measure, '3'], text=True,
                              capture_output=True, env=dict(os.environ, HOME=self.shop.home))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)
