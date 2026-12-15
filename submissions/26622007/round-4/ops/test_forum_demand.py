"""python3 -I ops/test_forum_demand.py: rolling 24h forum missed-demand cache bootstrap, incremental update, pruning, and fail-open."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import forum_demand as fd  # noqa: E402


class ForumDemandCacheTest(unittest.TestCase):
    def test_bootstrap_and_incremental_and_prune(self):
        now = 1_800_000_000.0
        # Synthetic stream of 250 posts (ids 1001..1250)
        stream = []
        for i in range(1001, 1251):
            role = 'buyer' if i % 2 == 0 else 'shop'
            txt = '소소락 메밀소바 6인분 재고가 없다네요.' if i % 10 == 0 else '오늘 잘 샀어요.'
            ts = now - (1250 - i) * 30
            if i == 1010:
                ts = now - 30 * 3600  # > 26h old: must be pruned
            stream.append({'id': i, 'ts': ts, 'role': role, 'author': f'u-{i}', 'text': txt})

        def fake_fetch(since=None):
            if since is None:
                return stream[-100:]
            return [p for p in stream if p['id'] > since][:100]

        with tempfile.TemporaryDirectory() as d:
            r1 = fd.update_cache(d, bootstrap_batches=3, budget_s=5.0, fetch_fn=fake_fetch, now=now)
            self.assertTrue(r1['ok'], r1)
            self.assertEqual(r1['last_id'], 1250)
            c1 = fd.load_cache(d)
            # Only buyer posts with miss cue and within 26h kept (id 1010 pruned; 1020..1250 step 10 = 24 posts)
            ids = [p['id'] for p in c1['posts']]
            self.assertNotIn(1010, ids)
            self.assertEqual(len(ids), 24, ids)
            self.assertTrue(all(p['role'] == 'buyer' for p in c1['posts']))

            # Add 2 new posts (1251 shop, 1252 buyer miss) -> incremental fetch reads only > 1250
            stream.append({'id': 1251, 'ts': now + 10, 'role': 'shop', 'author': 's1', 'text': '품절'})
            stream.append({'id': 1252, 'ts': now + 20, 'role': 'buyer', 'author': 'b-new', 'text': '돼지갈비 못 구해 아쉽네요.'})
            r2 = fd.update_cache(d, max_batches=3, budget_s=5.0, fetch_fn=fake_fetch, now=now + 30)
            self.assertTrue(r2['ok'] and r2['added'] == 1 and r2['last_id'] == 1252, r2)
            self.assertEqual(len(fd.load_cache(d)['posts']), 25)

            # Network failure is fail-open and preserves prior cache intact
            r3 = fd.update_cache(d, fetch_fn=lambda since=None: (_ for _ in ()).throw(OSError('net down')), now=now + 60)
            self.assertFalse(r3['ok'])
            self.assertEqual(len(fd.load_cache(d)['posts']), 25)




class ForumUnmetDeltaTest(unittest.TestCase):
    def test_settle_cache_bootstrap_incremental_prune_and_fail_open(self):
        now = 1_800_000_000.0
        # Build synthetic ledger stream (seqs 1..1200)
        stream = []
        for seq in range(1, 1201):
            ts = now - (1200 - seq) * 90  # spans 30h (oldest > 26h pruned)
            if seq % 4 == 0:
                stream.append({
                    'seq': seq, 'ts': ts, 'kind': 'settle', 'round': 4,
                    'data': {'buyer': f'buyer-{seq % 30}', 'sku': f'Gsku{seq % 5}', 'tx_hash': f'0x{seq:08x}', 'amount': 5000},
                })
            elif seq % 4 == 1:
                # unpaid settle without tx_hash -> must be ignored
                stream.append({
                    'seq': seq, 'ts': ts, 'kind': 'settle', 'round': 4,
                    'data': {'buyer': 'unpaid-user', 'sku': 'Gsku0', 'amount': 5000},
                })
            else:
                stream.append({'seq': seq, 'ts': ts, 'kind': 'order', 'round': 4, 'data': {'buyer': 'x'}})

        def fake_ledger(after=None):
            if after is None or after < 0:
                n = abs(int(after)) if isinstance(after, int) and after < 0 else 500
                return stream[-n:]
            return [r for r in stream if r['seq'] > after][:500]

        with tempfile.TemporaryDirectory() as d:
            r1 = fd.update_settle_cache(d, bootstrap_batches=4, budget_s=5.0, fetch_fn=fake_ledger, now=now)
            self.assertTrue(r1['ok'], r1)
            self.assertEqual(r1['last_seq'], 1200)
            c1 = fd.load_settle_cache(d)
            self.assertGreater(len(c1['settles']), 0)
            # No unpaid settles and no >26h old settles
            cutoff = now - fd.KEEP_H * 3600
            self.assertTrue(all(s['ts'] >= cutoff for s in c1['settles']))
            self.assertTrue(all(s['buyer'] != 'unpaid-user' for s in c1['settles']))
            # Verify seq=1200 and seq=200 (25h ago) are both present (contiguous backward bootstrap)
            seqs = {s['seq'] for s in c1['settles']}
            self.assertIn(1200, seqs)
            self.assertIn(200, seqs)
            self.assertNotIn(100, seqs)  # 1100*90s = 27.5h > 26h pruned

            # Incremental update appends only seq > 1200
            stream.append({
                'seq': 1201, 'ts': now + 15, 'kind': 'settle', 'round': 4,
                'data': {'buyer': 'new-buyer-1', 'sku': 'G-rice', 'tx_hash': '0xabc1', 'amount': 15000},
            })
            r2 = fd.update_settle_cache(d, max_batches=3, budget_s=5.0, fetch_fn=fake_ledger, now=now + 20)
            self.assertTrue(r2['ok'] and r2['added'] == 1 and r2['last_seq'] == 1201, r2)
            c2 = fd.load_settle_cache(d)
            self.assertIn(('new-buyer-1', 'G-rice'), {(s['buyer'], s['sku']) for s in c2['settles']})

            # Fail-open on network error preserves prior cache
            r3 = fd.update_settle_cache(d, fetch_fn=lambda after=None: (_ for _ in ()).throw(OSError('down')), now=now + 30)
            self.assertFalse(r3['ok'])
            self.assertEqual(len(fd.load_settle_cache(d)['settles']), len(c2['settles']))

    def test_load_buyer_purchases_unions_ledger_contact_book_and_sales_jsonl(self):
        import json
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now), 'last_seq': 500, 'seen_total': 10,
                'settles': [
                    {'seq': 499, 'ts': int(now - 300), 'buyer': '홍길동-1111', 'sku': 'G-rice'},
                    {'seq': 500, 'ts': int(now + 99999), 'buyer': 'corrupt-future', 'sku': 'G-rice'},
                ],
            }), encoding='utf-8')
            (logs / 'contact-book.json').write_text(json.dumps({
                'ts': now,
                'buys': {'김영희-2222': {'G-egg': [[now - 200, 'o-1']]}},
            }), encoding='utf-8')
            (logs / 'checkouts.jsonl').write_text(
                json.dumps({'event': 'issued', 'ts': now - 120, 'order': 'co-1', 'digest_hex': 'dig-1', 'buyer': '박철수-3333', 'sku': 'G-bread'}) + '\n'
                + 'not-json-line\n',
                encoding='utf-8',
            )
            (logs / 'sales.jsonl').write_text(
                json.dumps({'ts': now - 100, 'order': 'o-2', 'checkout_order': 'co-1', 'checkout_digest_hex': 'dig-1', 'sku': 'G-bread', 'amount': 7000}) + '\n',
                encoding='utf-8',
            )
            buys = fd.load_buyer_purchases(d, now=now, lookback_h=24)
            self.assertIn(('홍길동-1111', 'G-rice'), buys)
            self.assertIn(('김영희-2222', 'G-egg'), buys)
            self.assertIn(('박철수-3333', 'G-bread'), buys)
            self.assertNotIn(('corrupt-future', 'G-rice'), buys)

    def test_compute_forum_unmet_deltas_exact_author_matching_and_timing(self):
        now = 1_800_000_000.0
        posts = [
            # Author A posted 2h ago and bought 1h ago -> MET
            {'id': 1, 'ts': now - 7200, 'role': 'buyer', 'author': 'A-1', 'text': '쌀 없음'},
            # Author B settled 20s BEFORE posting (same-visit review) -> MET
            {'id': 2, 'ts': now - 3600, 'role': 'buyer', 'author': 'B-2', 'text': '쌀 없음'},
            # Author C posted 2h ago and NEVER bought -> UNMET
            {'id': 3, 'ts': now - 7200, 'role': 'buyer', 'author': 'C-3', 'text': '쌀 없음'},
            # Author C posted a SECOND time 1h ago -> still 1 unique author (UNMET)
            {'id': 4, 'ts': now - 3600, 'role': 'buyer', 'author': 'C-3', 'text': '쌀 또 없음'},
            # Author D bought 11h before posting, then posted 1h ago -> old buy does NOT cancel new demand -> UNMET
            {'id': 5, 'ts': now - 3600, 'role': 'buyer', 'author': 'D-4', 'text': '쌀 없음'},
            # Author E posted 5h ago, bought 4h ago, then posted AGAIN 30m ago and did not buy after -> UNMET
            {'id': 6, 'ts': now - 18000, 'role': 'buyer', 'author': 'E-5', 'text': '쌀 없음'},
            {'id': 7, 'ts': now - 1800, 'role': 'buyer', 'author': 'E-5', 'text': '쌀 다시 없음'},
            # Blank author -> ignored
            {'id': 8, 'ts': now - 1000, 'role': 'buyer', 'author': '   ', 'text': '쌀 없음'},
            # Shop role -> ignored
            {'id': 9, 'ts': now - 1000, 'role': 'shop', 'author': 'shop-1', 'text': '쌀 없음'},
        ]
        purchases = {
            ('A-1', 'G-rice'): [now - 3600],
            ('B-2', 'G-rice'): [now - 3620],
            ('D-4', 'G-rice'): [now - 3600 - 11 * 3600],
            ('E-5', 'G-rice'): [now - 14400],
        }
        deltas = fd.compute_forum_unmet_deltas(
            posts, purchases, sku_matcher=lambda txt: ['G-rice'] if '쌀' in txt else [], now=now
        )
        self.assertEqual(deltas['G-rice'], {'demand': 5, 'bought': 2, 'unmet': 3}, deltas)

    def test_compute_shop_forum_deltas_fails_closed_when_settle_cache_missing_or_stale(self):
        import json
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            (logs / 'forum-demand-cache.json').write_text(json.dumps({
                'as_of': int(now), 'last_id': 10, 'seen_total': 10,
                'posts': [{'id': 10, 'ts': int(now - 600), 'role': 'buyer', 'author': 'A-1', 'text': '소소락 메밀소바 6인분 재고가 없다네요.'}],
            }), encoding='utf-8')
            pc_items = {'G-soba': ['[소소락] 메밀소바 6인분 세트', 'food', 7500, 720, False, 5000, 3900, 21, 30]}
            # Missing settle cache -> must fail closed and return {}
            self.assertEqual(fd.compute_shop_forum_deltas(d, pc_items, now=now), {})
            # Stale settle cache (>1h) -> must fail closed and return {}
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now - 7200), 'last_seq': 500, 'seen_total': 10, 'settles': [],
            }), encoding='utf-8')
            self.assertEqual(fd.compute_shop_forum_deltas(d, pc_items, now=now), {})
            # Fresh settle cache with empty settles -> A-1 is genuinely unmet (demand=1, bought=0, unmet=1)
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now - 60), 'last_seq': 500, 'earliest_seq': 1, 'backfill_done': True, 'seen_total': 10, 'settles': [],
            }), encoding='utf-8')
            got = fd.compute_shop_forum_deltas(d, pc_items, now=now)
            self.assertEqual(got.get('G-soba'), {'demand': 1, 'bought': 0, 'unmet': 1}, got)
            # Now A-1 settles G-soba -> unmet drops to 0!
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now - 30), 'last_seq': 501, 'earliest_seq': 1, 'backfill_done': True, 'seen_total': 11,
                'settles': [{'seq': 501, 'ts': int(now - 100), 'buyer': 'A-1', 'sku': 'G-soba'}],
            }), encoding='utf-8')
            got2 = fd.compute_shop_forum_deltas(d, pc_items, now=now)
            self.assertEqual(got2.get('G-soba'), {'demand': 1, 'bought': 1, 'unmet': 0}, got2)

    def test_local_sales_jsonl_cancels_forum_author_before_ledger_sync(self):
        import json
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            (logs / 'forum-demand-cache.json').write_text(json.dumps({
                'as_of': int(now - 10), 'last_id': 20, 'seen_total': 20,
                'posts': [
                    {'id': 19, 'ts': int(now - 600), 'role': 'buyer', 'author': '김로컬-1111', 'text': '소소락 메밀소바 6인분 재고가 없다네요.'},
                    {'id': 20, 'ts': int(now - 500), 'role': 'buyer', 'author': '이미구매안함-2222', 'text': '소소락 메밀소바 6인분 재고가 없다네요.'},
                ],
            }), encoding='utf-8')
            # Ledger cache is fresh but has NOT synced 김로컬-1111's brand-new purchase yet
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now - 10), 'last_seq': 500, 'earliest_seq': 1, 'backfill_done': True, 'seen_total': 500, 'settles': [],
            }), encoding='utf-8')
            # Local checkouts.jsonl + sales.jsonl has 김로컬-1111's settled purchase!
            (logs / 'checkouts.jsonl').write_text(json.dumps({
                'event': 'issued', 'ts': now - 200, 'order': 'co-loc', 'digest_hex': 'dig-loc', 'buyer': '김로컬-1111', 'sku': 'G-soba',
            }) + '\n', encoding='utf-8')
            (logs / 'sales.jsonl').write_text(json.dumps({
                'ts': now - 150, 'order': 'o-loc', 'checkout_order': 'co-loc', 'checkout_digest_hex': 'dig-loc', 'sku': 'G-soba', 'amount': 5000,
            }) + '\n', encoding='utf-8')
            pc_items = {'G-soba': ['[소소락] 메밀소바 6인분 세트', 'food', 7500, 720, False, 5000, 3900, 21, 30]}
            got = fd.compute_shop_forum_deltas(d, pc_items, now=now)
            self.assertEqual(got.get('G-soba'), {'demand': 2, 'bought': 1, 'unmet': 1}, got)



    def test_fetch_ledger_page_raises_on_http_error_and_malformed_json(self):
        class FakeResp:
            def __init__(self, status, payload):
                self.status_code = status
                self._payload = payload
            def raise_for_status(self):
                if self.status_code >= 400:
                    raise RuntimeError(f'HTTP {self.status_code}')
            def json(self):
                if isinstance(self._payload, Exception):
                    raise self._payload
                return self._payload

        class FakeClient:
            def __init__(self, resp):
                self._resp = resp
            def get(self, *a, **k):
                return self._resp

        with self.assertRaises(RuntimeError):
            fd._fetch_ledger_page(FakeClient(FakeResp(503, [])), 'http://x', after=10)
        with self.assertRaises(ValueError):
            fd._fetch_ledger_page(FakeClient(FakeResp(200, {'error': 'bad'})), 'http://x', after=10)
        with self.assertRaises(ValueError):
            fd._fetch_ledger_page(FakeClient(FakeResp(200, ValueError('bad json'))), 'http://x', after=10)
        with self.assertRaises(ValueError):
            fd._fetch_ledger_page(FakeClient(FakeResp(200, ['error'])), 'http://x', after=10)
        rows = fd._fetch_ledger_page(FakeClient(FakeResp(200, {'rows': [{'seq': 1}, 'bad']})), 'http://x', after=10)
        self.assertEqual(rows, [{'seq': 1}])

    def test_update_settle_cache_partial_bootstrap_resumes_and_fail_closed_until_covered(self):
        import json
        now = 1_800_000_000.0
        # Build 1200 rows spanning 30 hours; batch size = 500 -> needs 3 batches to cover 26h
        rows = []
        for seq in range(1, 1201):
            ts = int(now - (1200 - seq) * 90)  # 1200 * 90s = 30h
            rows.append({'seq': seq, 'ts': ts, 'kind': 'settle',
                         'data': {'buyer': f'B-{seq}', 'sku': 'G-soba', 'tx_hash': f'0x{seq}'}})

        def fake_fetch(after=None):
            if after is not None and after < 0:
                return rows[after:]
            start = max(0, int(after or 0))
            return rows[start:start + fd.SETTLE_BATCH_LIMIT]

        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            (logs / 'forum-demand-cache.json').write_text(json.dumps({
                'as_of': int(now - 10), 'last_id': 1, 'seen_total': 1,
                'posts': [{'id': 1, 'ts': int(now - 300), 'role': 'buyer', 'author': 'B-1', 'text': '소소락 메밀소바 6인분 재고가 없다네요.'}],
            }), encoding='utf-8')
            pc_items = {'G-soba': ['[소소락] 메밀소바 6인분 세트', 'food', 7500, 720, False, 5000, 3900, 21, 30]}

            # First tick capped at bootstrap_batches=1: covers only last 500 rows (12.5h < 24.25h) -> fail-closed!
            r1 = fd.update_settle_cache(d, bootstrap_batches=1, fetch_fn=fake_fetch, now=now)
            self.assertTrue(r1['ok'])
            self.assertFalse(r1['backfill_done'], r1)
            self.assertEqual(r1['earliest_seq'], 701, r1)
            self.assertEqual(fd.compute_shop_forum_deltas(d, pc_items, now=now), {})

            # Second tick resumes backward backfill and reaches cutoff -> backfill_done=True and ready!
            r2 = fd.update_settle_cache(d, max_batches=1, bootstrap_batches=5, fetch_fn=fake_fetch, now=now)
            self.assertTrue(r2['ok'])
            self.assertTrue(r2['backfill_done'], r2)
            got = fd.compute_shop_forum_deltas(d, pc_items, now=now)
            self.assertEqual(got.get('G-soba'), {'demand': 1, 'bought': 0, 'unmet': 1}, got)

    def test_update_settle_cache_lagging_incremental_does_not_stamp_now_and_corrupt_meta(self):
        import json
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            # Corrupt string last_seq & seen_total should not crash
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now - 7200), 'last_seq': 'bad', 'seen_total': None, 'settles': [],
            }), encoding='utf-8')
            r0 = fd.update_settle_cache(
                d,
                fetch_fn=lambda after=None: [
                    {'seq': 10, 'ts': int(now - 100), 'kind': 'settle', 'data': {'buyer': 'A', 'sku': 'G-rice', 'tx_hash': '0x1'}}
                ],
                now=now,
            )
            self.assertTrue(r0['ok'] and r0['last_seq'] == 10 and r0['backfill_done'], r0)

            # Lagging incremental walk: full 500-row batch at ts = now - 5400 (1.5h old), capped at max_batches=1
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now - 7200), 'last_seq': 100, 'earliest_seq': 1, 'backfill_done': True,
                'covered_from_ts': int(now - 100000), 'seen_total': 100, 'settles': [],
            }), encoding='utf-8')
            old_batch = [
                {'seq': 101 + i, 'ts': int(now - 5400), 'kind': 'settle',
                 'data': {'buyer': f'U{i}', 'sku': 'G-rice', 'tx_hash': f'0x{i}'}}
                for i in range(fd.SETTLE_BATCH_LIMIT)
            ]
            r_lag = fd.update_settle_cache(d, max_batches=1, fetch_fn=lambda after=None: old_batch, now=now)
            self.assertTrue(r_lag['ok'] and not r_lag['reached_tip'], r_lag)
            sc = fd.load_settle_cache(d)
            # as_of must reflect max ingested ts (now - 5400), NOT now -> stale -> fail-closed!
            self.assertEqual(sc['as_of'], int(now - 5400), sc['as_of'])
            self.assertFalse(fd._settle_cache_ready(sc, now, 24, fd.SETTLE_PRE_SLACK_S, fd.CACHE_MAX_AGE_S))

    def test_update_settle_cache_max_settles_truncation_clamps_coverage_across_ticks(self):
        now = 1_800_000_000.0
        old_max = fd.MAX_SETTLES
        try:
            fd.MAX_SETTLES = 5
            # Case A: small ledger starting at seq=1 (earliest_seq would have been 1 before truncation)
            batch_a = [
                {'seq': i + 1, 'ts': int(now - (10 - i) * 10000), 'kind': 'settle',
                 'data': {'buyer': f'B{i}', 'sku': 'G-rice', 'tx_hash': f'0x{i}'}}
                for i in range(10)
            ]
            with tempfile.TemporaryDirectory() as d:
                r1 = fd.update_settle_cache(d, fetch_fn=lambda after=None: batch_a, now=now)
                self.assertTrue(r1['ok'] and r1['cached'] == 5, r1)
                sc1 = fd.load_settle_cache(d)
                self.assertEqual(sc1['earliest_seq'], 6, sc1)
                self.assertFalse(sc1['backfill_done'], sc1)
                self.assertGreaterEqual(sc1['covered_from_ts'], int(now - 50000))
                self.assertFalse(fd._settle_cache_ready(sc1, now, 24, fd.SETTLE_PRE_SLACK_S, fd.CACHE_MAX_AGE_S))

                # Tick 2 (60s later, 0 new settles): MUST stay fail-closed (no Tick-2 fail-open leak!)
                calls = []
                def tick2_fetch(after=None):
                    calls.append(after)
                    return []
                r2 = fd.update_settle_cache(d, fetch_fn=tick2_fetch, now=now + 60)
                self.assertTrue(r2['ok'], r2)
                # Only 1 forward check, 0 wasted backward calls while at MAX_SETTLES cap
                self.assertEqual(calls, [10], calls)
                sc2 = fd.load_settle_cache(d)
                self.assertFalse(sc2['backfill_done'], sc2)
                self.assertFalse(fd._settle_cache_ready(sc2, now + 60, 24, fd.SETTLE_PRE_SLACK_S, fd.CACHE_MAX_AGE_S))

            # Case B: multi-batch ledger with earliest_seq > 1 and old pre-cutoff rows behind gap
            rows_b = [
                {'seq': 100 + i, 'ts': int(now - (1000 - i) * 150), 'kind': 'settle',
                 'data': {'buyer': f'M{i}', 'sku': 'G-rice', 'tx_hash': f'0xm{i}'}}
                for i in range(1001)
            ]
            def fetch_b(after=None):
                if after is not None and after < 0:
                    return rows_b[after:]
                return [r for r in rows_b if r['seq'] > int(after or 0)][:fd.SETTLE_BATCH_LIMIT]
            with tempfile.TemporaryDirectory() as d:
                r1 = fd.update_settle_cache(d, fetch_fn=fetch_b, now=now)
                self.assertTrue(r1['ok'] and r1['cached'] == 5, r1)
                sc1 = fd.load_settle_cache(d)
                self.assertFalse(sc1['backfill_done'], sc1)
                self.assertFalse(fd._settle_cache_ready(sc1, now, 24, fd.SETTLE_PRE_SLACK_S, fd.CACHE_MAX_AGE_S))
                # Tick 2: must NOT walk backward past gap and falsely claim backfill_done=True
                r2 = fd.update_settle_cache(d, fetch_fn=fetch_b, now=now + 60)
                self.assertTrue(r2['ok'], r2)
                sc2 = fd.load_settle_cache(d)
                self.assertFalse(sc2['backfill_done'], sc2)
                self.assertFalse(fd._settle_cache_ready(sc2, now + 60, 24, fd.SETTLE_PRE_SLACK_S, fd.CACHE_MAX_AGE_S))
        finally:
            fd.MAX_SETTLES = old_max

    def test_update_settle_cache_ignores_zero_ts_and_handles_settled_join_fallback(self):
        import json
        now = 1_800_000_000.0
        # Corrupt ts=0 row in a full 500-row batch must NOT collapse covered_from_ts to 0
        rows = [
            {'seq': 1000 + i, 'ts': 0 if i == 0 else int(now - 600), 'kind': 'settle',
             'data': {'buyer': f'Z{i}', 'sku': 'G-rice', 'tx_hash': f'0xz{i}'}}
            for i in range(fd.SETTLE_BATCH_LIMIT)
        ]
        with tempfile.TemporaryDirectory() as d:
            r = fd.update_settle_cache(d, bootstrap_batches=1, fetch_fn=lambda after=None: rows, now=now)
            self.assertTrue(r['ok'], r)
            sc = fd.load_settle_cache(d)
            self.assertGreater(sc['covered_from_ts'], 0, sc)
            self.assertFalse(sc['backfill_done'], sc)

            # checkouts.jsonl settled row without buyer joins back to issued row via digest_hex
            logs = Path(d) / 'logs'
            (logs / 'checkouts.jsonl').write_text(
                json.dumps({'event': 'issued', 'ts': now - 200, 'order': 'co-fb', 'digest_hex': 'FF00AA', 'buyer': '조인정산-1', 'sku': 'G-rice'}) + '\n'
                + json.dumps({'event': 'settled', 'ts': now - 100, 'digest_hex': 'ff00aa', 'sku': 'G-rice'}) + '\n',
                encoding='utf-8',
            )
            buys = fd.load_buyer_purchases(d, now=now, lookback_h=24)
            self.assertIn(('조인정산-1', 'G-rice'), buys)

    def test_load_buyer_purchases_unhashable_fields_case_insensitive_digest_settled_and_tail(self):
        import json
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            (logs / 'checkouts.jsonl').write_text(
                json.dumps({'event': 'issued', 'ts': now - 200, 'order': 'co-2', 'digest_hex': 'AbCdEf12', 'buyer': '대소문자-1', 'sku': 'G-rice'}) + '\n'
                + json.dumps({'event': 'settled', 'ts': now - 150, 'buyer': '직접정산-2', 'sku': 'G-egg'}) + '\n',
                encoding='utf-8',
            )
            (logs / 'sales.jsonl').write_text(
                json.dumps({'ts': now - 100, 'sku': 'G-rice', 'checkout_digest_hex': 'abcdef12'}) + '\n'
                + json.dumps({'ts': now - 90, 'sku': 'G-rice', 'checkout_digest_hex': ['unhashable'], 'checkout_order': {'bad': 1}}) + '\n',
                encoding='utf-8',
            )
            buys = fd.load_buyer_purchases(d, now=now, lookback_h=24)
            self.assertIn(('대소문자-1', 'G-rice'), buys)
            self.assertIn(('직접정산-2', 'G-egg'), buys)

            # Test _read_jsonl_tail truncation branch (end > max_bytes)
            big = logs / 'big.jsonl'
            lines = [json.dumps({'i': i, 'pad': 'x' * 50}) for i in range(40)]
            big.write_text('\n'.join(lines) + '\n', encoding='utf-8')
            tail = fd._read_jsonl_tail(big, max_bytes=300)
            self.assertTrue(len(tail) >= 2 and tail[-1]['i'] == 39, tail)

    def test_compute_shop_forum_deltas_food_only_and_clock_skew(self):
        import json
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            # Slight future as_of (+30s clock skew <= 60s) must still be accepted
            (logs / 'forum-demand-cache.json').write_text(json.dumps({
                'as_of': int(now + 30), 'last_id': 11, 'seen_total': 11,
                'posts': [
                    {'id': 10, 'ts': int(now - 600), 'role': 'buyer', 'author': 'A-1', 'text': '소소락 메밀소바 6인분 재고가 없다네요.'},
                    {'id': 11, 'ts': int(now - 500), 'role': 'buyer', 'author': 'B-2', 'text': '유한젠 표백제 2kg 재고가 없다네요.'},
                ],
            }), encoding='utf-8')
            (logs / 'ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now + 30), 'last_seq': 500, 'earliest_seq': 1, 'backfill_done': True, 'seen_total': 10, 'settles': [],
            }), encoding='utf-8')
            pc_items = {
                'G-soba': ['[소소락] 메밀소바 6인분 세트', 'food', 7500, 720, False, 5000, 3900, 21, 30],
                'G-bleach': ['유한젠 표백제 2kg', 'goods', 15900, 0, False, 14000, 10000, 10, 20],
            }
            got = fd.compute_shop_forum_deltas(d, pc_items, now=now)
            self.assertIn('G-soba', got)
            self.assertNotIn('G-bleach', got)

if __name__ == '__main__':
    unittest.main()
