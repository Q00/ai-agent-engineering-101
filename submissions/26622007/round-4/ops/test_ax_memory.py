"""ops/ax_memory.py (G, 대표님 #14723 그래프 메모리 + #14762 OpenClaw식 층): edges never twice, restart after a crash or a
torn line, a changed preference supersedes the old one, customer lines never carry another shop, recall gives only the
asked customer's lines, the due list, contact_book's hook. Offline: a fake market feed.
~/ax-round4-venv/bin/python -I ops/test_ax_memory.py"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import ax_memory as M  # noqa: E402
import contact_book  # noqa: E402

H = 3600
T0 = 1796000000.0
OTHER = 'https://other-shop-name.trycloudflare.com'


def settle(seq, buyer, sku, ts, order=None, shop=OTHER, name='국산 콩나물 1kg'):
    return {'seq': seq, 'ts': ts, 'kind': 'settle',
            'data': {'order': order or f'o-{seq:012x}', 'buyer': buyer, 'shop': shop, 'sku': sku, 'amount': 4000,
                     'name': name, 'grade': 'A'}}


class Feed:
    """GET /api/ledger?after=N and /api/talks?limit=500&since=N over fixed rows."""

    def __init__(self, ledger, talks=()):
        self.ledger, self.talks, self.calls = list(ledger), list(talks), 0

    def __call__(self, url):
        self.calls += 1
        if '/api/ledger' in url:
            after = int(url.split('after=')[1])
            return [r for r in self.ledger if r['seq'] > after][:M.PAGE]
        if '/api/talks' in url:
            since = int(url.split('since=')[1])
            return [r for r in self.talks if r['id'] > since][:M.PAGE]
        return None


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / 'logs').mkdir()
        self.now = T0 + 100 * H

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def mem(self, feed):
        return M.Memory(self.root, get=feed, clock=lambda: self.now)

    def edges(self):
        return M.read_edges(self.root / 'logs' / 'ax-memory' / 'edges.jsonl')

    def write_logs(self, book=None, persuade=(), survey=(), shout=None):
        L = self.root / 'logs'
        (L / 'contact-book.json').write_text(json.dumps(book or {'ts': 0, 'buys': {}, 'names': {}}, ensure_ascii=False), encoding='utf-8')
        (L / 'persuade.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in persuade), encoding='utf-8')
        (L / 'survey.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in survey), encoding='utf-8')
        (self.root / 'shoutout.json').write_text(json.dumps(shout or {'customers': {}}, ensure_ascii=False), encoding='utf-8')


class Dedupe(Base):
    def test_same_rows_twice_and_ledger_vs_ours_once(self):
        led = [settle(i + 1, '김철수-1a2b', 'G0000000a', T0 + i * 10 * H) for i in range(5)]
        talks = [{'id': 7, 'ts': T0, 'from': '김철수-1a2b', 'to': '이영희-3c4d', 'from_role': 'buyer', 'to_role': 'buyer'},
                 {'id': 8, 'ts': T0, 'from': '김철수-1a2b', 'to': 'nocha12', 'from_role': 'buyer', 'to_role': 'shop'}]
        book = {'ts': 0, 'names': {'G0000000a': '국산 콩나물 1kg'},
                'buys': {'김철수-1a2b': {'G0000000a': [[T0 + 40 * H, led[4]['data']['order']], [T0 + 60 * H, 'o-ours00000001']]}}}
        self.write_logs(book=book)
        m = self.mem(Feed(led, talks))
        r1 = m.tick(force=True)
        self.assertEqual((r1['ledger'], r1['talks']), (5, 1))
        self.assertEqual(r1['logs'], 1, 'the order already on the ledger is the same buy: only the sealed one is new')
        n = len(self.edges())
        m2 = self.mem(Feed(led, talks))                       # a restart: keys come back from edges.jsonl
        m2.state = None
        m2.load()
        m2.state['cur'] = {}                                  # even with the cursors lost, nothing is added twice
        r2 = m2.tick(force=True)
        self.assertEqual((r2['ledger'], r2['talks'], r2['logs']), (0, 0, 0))
        self.assertEqual(len(self.edges()), n)
        self.assertEqual(len({e['e'] for e in self.edges()}), n)


class RestartSafety(Base):
    def test_torn_line_and_crash_before_cursor(self):
        led = [settle(i + 1, '박민수-9f9f', 'G0000000b', T0 + i * H) for i in range(3)]
        self.write_logs()
        m = self.mem(Feed(led))
        m.tick(force=True)
        p = self.root / 'logs' / 'ax-memory' / 'edges.jsonl'
        with open(p, 'ab') as f:
            f.write(b'{"k":"bought","a":"c:\xea\xb9')        # a crash in the middle of a row
        led.append(settle(4, '박민수-9f9f', 'G0000000b', T0 + 3 * H))
        m2 = self.mem(Feed(led))
        m2.tick(force=True)
        rows = self.edges()
        self.assertEqual(sorted(r['e'] for r in rows if r['k'] == 'bought'), sorted('o:' + r['data']['order'] for r in led))
        # a crash after the append but before state.json: the same page again adds nothing
        st = json.loads((self.root / 'logs' / 'ax-memory' / 'state.json').read_text())
        st['cur']['ledger'] = 2
        (self.root / 'logs' / 'ax-memory' / 'state.json').write_text(json.dumps(st))
        m3 = self.mem(Feed(led))
        self.assertEqual(m3.tick(force=True)['ledger'], 0)

    def test_feed_down_keeps_going(self):
        self.write_logs(persuade=[{'ts': T0, 'customer': '최지은-0b0b', 'sku': 'G0000000c', 'step': 'reoffer',
                                   'reasons': ['price']}])
        rep = self.mem(lambda url: (_ for _ in ()).throw(OSError('down'))).tick(force=True)
        self.assertTrue(str(rep['ledger']).startswith('error'))
        self.assertEqual(rep['logs'], 1)
        self.assertIn('views', rep)


class Directives(Base):
    def test_changed_preference_supersedes(self):
        c = '정수아-77aa'
        self.write_logs(shout={'customers': {c: {'consent': {'ts': T0}}}})
        m = self.mem(Feed([]))
        m.tick(force=True)
        md = (self.root / 'logs' / 'ax-memory' / 'customers.md').read_text(encoding='utf-8')
        self.assertIn('- Always 입고·재구매 알림을 원한다', md)
        self.write_logs(shout={'customers': {c: {'consent': {'ts': T0}, 'opt_out': T0 + 5 * H}}})
        self.now += 3 * 86400
        m.tick(force=True)
        md = (self.root / 'logs' / 'ax-memory' / 'customers.md').read_text(encoding='utf-8')
        block = md.split(f'## {c}')[1]
        self.assertEqual(block.count('status: active'), 1)
        self.assertEqual(block.count('status: superseded'), 1)
        lines = block.strip().splitlines()
        self.assertTrue(lines[0].startswith('<!-- observed: ') and 'status: active' in lines[0])
        self.assertTrue(lines[1].startswith('- Never 먼저 연락하지 않는다'))
        self.assertIn('status: superseded', lines[2])
        self.assertTrue(lines[3].startswith('- Always'))
        self.assertEqual(M.recall(self.root, c), [lines[1][2:]])

    def test_fresher_count_rewrites_in_place(self):
        c = '한도윤-1212'
        book = {'ts': 0, 'names': {'G0000000d': '[브랜드] 유정란 20구 무항생제 난각번호 1번 대란'},
                'buys': {c: {'G0000000d': [[T0, 'o-a1'], [T0 + 20 * H, 'o-a2']]}}}
        self.write_logs(book=book)
        m = self.mem(Feed([]))
        m.tick(force=True)
        book['buys'][c]['G0000000d'].append([T0 + 40 * H, 'o-a3'])
        self.write_logs(book=book)
        m.tick(force=True)
        block = (self.root / 'logs' / 'ax-memory' / 'customers.md').read_text(encoding='utf-8').split(f'## {c}')[1]
        self.assertEqual(block.count('status: '), 1, block)
        self.assertIn('Prefer 유정란 20구 무항생제 난각번호 1번 대란부터 권한다(우리 가게 3회, 보통 20시간마다)', block)
        self.assertEqual(M.short('[브랜드] 정식수입 사토노유키 실큰두부 300g 1팩 상온보관'), '정식수입 사토노유키 실큰두부 300g 1팩')
        self.assertEqual(M.short('[A] [B] 아주 긴 이름의 상품 묶음 세트 대용량 가정용 업소용 특가'), '아주 긴 이름의 상품 묶음 세트 대용량')


class CustomerLinesHaveNoOtherShop(Base):
    def test_ledger_only_customer_gets_no_lines_and_no_shop_is_stored(self):
        led = [settle(i + 1, '오세훈-5e5e', 'G0000000e', T0 + i * 10 * H, name='다른가게 특가 콩나물') for i in range(4)]
        self.write_logs(book={'ts': 0, 'names': {}, 'buys': {'유나래-6f6f': {'G0000000e': [[T0, 'o-b1'], [T0 + 9 * H, 'o-b2']]}}},
                        persuade=[{'ts': T0 + H, 'customer': '오세훈-5e5e', 'sku': 'G0000000e', 'step': 'close', 'reasons': ['qty']}])
        self.mem(Feed(led)).tick(force=True)
        d = self.root / 'logs' / 'ax-memory'
        everything = ''.join(p.read_text(encoding='utf-8') for p in d.rglob('*') if p.is_file())
        self.assertNotIn('trycloudflare', everything)
        self.assertNotIn(OTHER, everything)
        self.assertNotIn('"shop"', everything)
        self.assertNotIn('\ufffd', everything)
        rec = M.recall(self.root, '오세훈-5e5e')
        self.assertEqual(rec, ['Prefer 작은 포장이나 1개 단위를 먼저 권한다(우리 가게 거절 이유 양 1회)'],
                         'only our own record (the no he said to us); his ledger buys at another shop are not his lines')
        self.assertTrue(all('콩나물' not in x for x in rec))
        v = json.loads((d / 'views.json').read_text(encoding='utf-8'))
        self.assertNotIn('오세훈-5e5e', v['mine'])
        self.assertIn('유나래-6f6f', (d / 'customers.md').read_text(encoding='utf-8'))
        self.assertLessEqual(len(M.recall(self.root, '유나래-6f6f')), 4)
        self.assertEqual(M.recall(self.root, '없는손님-0000'), [])


class DueAndRank(Base):
    def test_due_list_and_card_order(self):
        led = []
        for i in range(4):                                   # every 10 h; last at T0+30h; now T0+39h -> due in ~1 h
            led.append(settle(len(led) + 1, '강하늘-a1a1', 'G0000000f', T0 + i * 10 * H))
        for i in range(4):                                   # every 10 h but last at T0+5h: lapsed (2 x interval ago)
            led.append(settle(len(led) + 1, '문서연-b2b2', 'G0000000f', T0 - 30 * H + i * 10 * H + 5 * H))
        led.sort(key=lambda r: r['ts'])
        for i, r in enumerate(led):
            r['seq'] = i + 1
        self.now = T0 + 39 * H
        talks = [{'id': i + 2, 'ts': T0, 'from': '문서연-b2b2', 'to': n, 'from_role': 'buyer', 'to_role': 'buyer'}
                 for i, n in enumerate(['가가가-0001', '나나나-0002', '다다다-0003'])]
        self.write_logs()
        self.mem(Feed(led, talks)).tick(force=True)
        v = json.loads((self.root / 'logs' / 'ax-memory' / 'views.json').read_text(encoding='utf-8'))
        due = {(r['customer'], r['sku']): r for r in v['due']}
        self.assertIn(('강하늘-a1a1', 'G0000000f'), due)
        self.assertAlmostEqual(due[('강하늘-a1a1', 'G0000000f')]['eta_h'], 1.0, places=1)
        self.assertNotIn(('문서연-b2b2', 'G0000000f'), due)
        self.assertEqual(v['hubs'][0], {'customer': '문서연-b2b2', 'neighbours': 3})
        self.assertEqual(v['sku_due'][0]['sku'], 'G0000000f')
        cards = [('무명-9999', 'u0'), ('문서연-b2b2', 'u1'), ('강하늘-a1a1', 'u2')]
        self.assertEqual([n for n, _ in M.order_cards(self.root, cards)], ['문서연-b2b2', '강하늘-a1a1', '무명-9999'])
        self.assertEqual(v['nodes']['customers'], 5)
        self.assertEqual(v['edges'], len(led) + 3)


class Lessons(Base):
    def test_won_counts_and_procedure_needs_a_win(self):
        c1, c2, c3 = '가나다-0a01', '라마바-0a02', '사아자-0a03'
        per = [{'ts': T0, 'customer': c, 'sku': 'G0000000a', 'step': 'reoffer', 'reasons': ['price']} for c in (c1, c2, c3)]
        per += [{'ts': T0, 'customer': c1, 'sku': 'G0000000a', 'step': 'close', 'reasons': ['grade']}]
        book = {'ts': 0, 'names': {}, 'buys': {c1: {'G0000000a': [[T0 + 600, 'o-c1']]}, c2: {'G0000000a': [[T0 + 3 * H, 'o-c2']]}}}
        self.write_logs(book=book, persuade=per)
        self.mem(Feed([])).tick(force=True)
        les = (self.root / 'logs' / 'ax-memory' / 'lessons.md').read_text(encoding='utf-8')
        self.assertIn('- 한 번 다시 권함: 1/3건 구매로 이어짐', les)
        self.assertIn('먼저 "한 번 다시 권함"(지금까지 1/3)', les)
        self.assertIn('## 거절 이유: 등급·기한\n- 정중히 끝냄: 1/1건 구매로 이어짐\n- 절차: 아직', les)
        self.assertNotIn(c1, les)
        self.assertIn("가게 교훈: 가격 때문에 거절하면 '한 번 다시 권함'이 지금까지 1/3건 구매로 이어짐", M.recall(self.root, c2))


class Evaluate(Base):
    def test_replay_beats_the_market_median_on_regular_buyers(self):
        led, seq = [], 0
        for k in range(30):
            every = (6 + k % 5 * 8) * H
            for i in range(8):
                seq += 1
                led.append(settle(seq, f'손님가-{k:04x}', f'G{k:08x}', T0 + i * every + k * 60))
        led.sort(key=lambda r: r['ts'])
        for i, r in enumerate(led):
            r['seq'] = i + 1
        self.write_logs()
        self.mem(Feed(led)).tick(force=True)
        res = M.evaluate(self.root)
        self.assertGreater(res['repeat_trips_tested'], 20)
        self.assertLess(res['graph']['median_ae_h'], res['market_median']['median_ae_h'])
        self.assertGreater(res['graph']['hit_pct'], res['market_median']['hit_pct'])


class ContactBookHook(Base):
    def test_once_ticks_the_memory_and_logs_it(self):
        self.write_logs()
        led = [settle(1, '김철수-1a2b', 'G0000000a', T0)]

        class Mk:
            base = 'https://market.ourolabs.ai'
            token = {}
        b = contact_book.Book(self.root, Mk(), clock=lambda: self.now)
        calls = []

        def gj(url, auth=False, timeout=10):
            calls.append(url)
            if '/api/agents' in url:
                return 200, {'agents': []}
            got = Feed(led)(url)
            return (200, got) if got is not None else (404, None)
        b.get_json = gj
        b.once()
        rows = [json.loads(x) for x in (self.root / 'logs' / 'contact-push.jsonl').read_text().splitlines()]
        mem = [r for r in rows if 'memory' in r]
        self.assertEqual(len(mem), 1, rows)
        self.assertEqual(mem[0]['memory']['ledger'], 1)
        self.assertTrue((self.root / 'logs' / 'ax-memory' / 'views.json').exists())
        self.now += 60                                          # next minute: nothing due again, nothing logged
        b.once()
        rows2 = [json.loads(x) for x in (self.root / 'logs' / 'contact-push.jsonl').read_text().splitlines()]
        self.assertEqual(len([r for r in rows2 if 'memory' in r]), 1)

    def test_a_broken_memory_does_not_stop_the_book(self):
        self.write_logs()

        class Mk:
            base = 'https://market.ourolabs.ai'
            token = {}
        b = contact_book.Book(self.root, Mk(), clock=lambda: self.now)
        b.get_json = lambda url, auth=False, timeout=10: (200, {'agents': []}) if 'agents' in url else (0, None)

        class Boom:
            def tick(self):
                raise RuntimeError('x')
        b.mem = Boom()
        b.once()
        rows = [json.loads(x) for x in (self.root / 'logs' / 'contact-push.jsonl').read_text().splitlines()]
        self.assertTrue(any('memory_error' in r for r in rows))
        self.assertTrue(any('cards' in r for r in rows))
        self.assertTrue((self.root / 'logs' / 'contact-book.json').exists())


class OneWriter(Base):
    def test_a_held_lock_skips_the_round(self):
        import fcntl
        self.write_logs()
        d = self.root / 'logs' / 'ax-memory'
        d.mkdir(parents=True)
        with open(d / '.lock', 'a') as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            import subprocess
            code = ("import sys;sys.path.insert(0,%r);import ax_memory as M;"
                    "print(M.Memory(%r,get=lambda u:[]).tick(force=True))") % (str(OPS), str(self.root))
            out = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=60).stdout
        self.assertIn('skipped', out)
        self.assertFalse((d / 'edges.jsonl').exists())
        self.assertIn('views', self.mem(Feed([])).tick(force=True))


class Py39(unittest.TestCase):
    def test_parses_with_the_system_python(self):
        import ast
        ast.parse((OPS / 'ax_memory.py').read_text(encoding='utf-8'), feature_version=(3, 9))


if __name__ == '__main__':
    unittest.main()
