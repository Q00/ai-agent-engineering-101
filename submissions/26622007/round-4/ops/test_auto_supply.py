"""python3 -I ops/test_auto_supply.py: hardened zero-LLM auto_supply planner, trap/size guard, core pricing, and 1-goods cap."""
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import auto_supply as aus  # noqa: E402


class FakeToolbox:
    def __init__(self, handler):
        self.tools = {k: {} for k in ('food_candidates', 'buy_food_lot', 'check_item_inventory',
                                      'restock_shoutout', 'refresh_full_card')}
        self.calls = []
        self.handler = handler

    def call(self, name, args):
        self.calls.append((name, dict(args or {})))
        return {'ok': True, 'result': self.handler(name, args or {})}


class AutoSupplyTest(unittest.TestCase):
    def test_closed_window_refreshes_stale_card_and_uses_zero_llm(self):
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            tb = FakeToolbox(lambda n, a: {'restock': {'open': False, 'opens_at': int(now + 600)}} if n == 'food_candidates' else {'written': True})
            res = aus.run_auto_supply(d, tb, now_fn=lambda: now, update_forum_fn=lambda _: {'ok': True, 'cached': 50})
            self.assertTrue(res['handled'] and res['event'] == 'closed' and res['card_refreshed'] and res['llm_calls'] == 0, res)
            self.assertEqual([c[0] for c in tb.calls], ['food_candidates', 'refresh_full_card'])

    def test_blocks_false_asks_protects_core_pricing_and_caps_goods_at_1(self):
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir()
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'logs/core-price.json').write_text(json.dumps({'G-rice': {'step': 3}}), encoding='utf-8')
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {
                'G-candy': ['이클립스 금연사탕 입냄세제거', 'food', 6690, 720, False, 5000, 3400, 10, 15],
                'G-milk24': ['상하목장 우유 125ML 24팩', 'food', 16980, 96, True, 13000, 10000, 20, 30],
                'G-soy20': ['삼육두유 190ml 20입', 'food', 14900, 96, True, 11000, 8000, 15, 20],
                'G-tofu': ['실큰두부', 'food', 3500, 24, False, 2400, 2100, 100, 120],
                'G-egg': ['한계란 계란 20구', 'food', 12900, 96, True, 8500, 6500, 180, 220],
                'G-rice': ['독도사랑 새청무 쌀 5kg', 'food', 20900, 720, True, 12500, 10600, 2300, 2600],
                'G-fridge': ['삼성 냉장고 298L', 'goods', 649000, None, False, 558140, 400000, 12, 104],
                'G-tv': ['메가TV 40인치', 'goods', 299000, None, False, 225570, 180000, 2, 18],
            }}), encoding='utf-8')
            buys_seen = []

            def handle(name, args):
                if name == 'food_candidates' and not args:
                    return {
                        'restock': {'open': True, 'opens_at': int(now - 5), 'closes_at': int(now + 175)},
                        'goods_pick': {'sku': 'G-fridge', 'name': '삼성 냉장고', 'qty': 1, 'grade_only': 'A'},
                        'goods_high_pick': {'sku': 'G-tv', 'name': '메가TV', 'qty': 1, 'grade_only': 'A'},
                        'customer_asked_out_of_stock': [
                            # Trap 1: 세탁세제 -> 입냄세제거 금연사탕 (MUST BE BLOCKED!)
                            {'asked': ['세탁세제'], 'customers': 7, 'buy_options': [{'sku': 'G-candy', 'name': '이클립스 스피어민트향 34g 금연사탕 입냄세제거', 'pack': '2개'}]},
                            # Trap 2: 소량 우유 -> 24팩 (MUST BE BLOCKED!)
                            {'asked': ['소량 우유'], 'customers': 3, 'small_pack_asked': True, 'buy_options': [{'sku': 'G-milk24', 'name': '상하목장 우유 125ML 24팩', 'pack': '24팩'}]},
                            # Trap 3: 16팩 두유 -> 20입 (MUST BE BLOCKED!)
                            {'asked': ['두유 190ml 16팩'], 'customers': 3, 'buy_options': [{'sku': 'G-soy20', 'name': '삼육두유 파우치 190mlx20입', 'pack': '20입'}]},
                            # Trap 4: bleeding tofu (MUST BE BLOCKED!)
                            {'asked': ['실큰두부 300g'], 'customers': 5, 'buy_options': [{'sku': 'G-tofu', 'name': '실큰두부 300g 1팩', 'ours_7d': [50, 40, 15]}]},
                            # Clean valid ask: 계란 20구
                            {'asked': ['계란 20구'], 'customers': 2, 'buy_options': [{'sku': 'G-egg', 'name': '한계란 계란 20구', 'pack': '20구', 'ours_7d': [30, 28, 1]}]},
                        ],
                        'refill': [{'sku': 'G-rice', 'name': '독도사랑 새청무 쌀 5kg', 'qty': 6, 'net': 1346, 'ours_7d': [55, 55, 0]}],
                    }
                if name == 'food_candidates' and args.get('margin'):
                    return {'margin_picks': []}
                if name == 'restock_shoutout' and args.get('op') == 'due':
                    return {'buy': []}
                if name == 'buy_food_lot':
                    buys_seen.append((args['sku'], args['qty']))
                    if args['sku'] == 'G-egg' and args['qty'] == 2:
                        return {'ok': False, 'error': 'quote exceeds break-even ceiling',
                                'retry': 'C 등급 1개: buy_food_lot {sku, qty: 1}로 재시도'}
                    return {'ok': True, 'sku': args['sku'], 'qty': args['qty'], 'total': 10000, 'name': args['sku']}
                if name == 'check_item_inventory':
                    if 'quote' in args:
                        return {'ok': True}
                    fl = 420000 if args['sku'] == 'G-fridge' else (12000 if args['sku'] == 'G-rice' else 8000)
                    return {'items': [{'unit': 'u1', 'grade': 'A', 'floor': fl, 'price': None}]}
                return {'ok': True}

            tb = FakeToolbox(handle)
            res = aus.run_auto_supply(d, tb, now_fn=lambda: now, sleep_fn=lambda s: None,
                                      update_forum_fn=lambda _: {'ok': True, 'cached': 120})
            self.assertTrue(res['handled'] and res['llm_calls'] == 0, res)
            # Zero traps & zero slow goods bought! Long-shelf core G-rice buys qty=6, valid G-egg (c_retry 2->1); slow G-fridge & G-tv blocked
            self.assertEqual(buys_seen, [('G-rice', 6), ('G-egg', 2), ('G-egg', 1)])
            self.assertEqual([b['sku'] for b in res['bought']], ['G-rice', 'G-egg'])
            # Verify G-rice A got forum_menu CORE_A_STEPS[3]=0.90 -> 20,900*0.90 = 18,810 (NOT 12,500 median!)
            quote_calls = {a['sku']: a['quote'] for n, a in tb.calls if n == 'check_item_inventory' and 'quote' in a}
            self.assertEqual(quote_calls['G-rice']['A'], 18810, quote_calls)

    def test_kill_switch_and_unconfirmed_block(self):
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir()
            (Path(d) / 'ops/auto_supply.off').write_text('off', encoding='utf-8')
            tb = FakeToolbox(lambda n, a: {})
            self.assertFalse(aus.run_auto_supply(d, tb, now_fn=lambda: now)['handled'])
            (Path(d) / 'ops/auto_supply.off').unlink()
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'logs/supply-pending.jsonl').write_text(
                json.dumps({'quote': 'q-open', 'state': 'paying', 'sku': 'G-egg'}) + '\n', encoding='utf-8')
            res = aus.run_auto_supply(d, tb, now_fn=lambda: now, update_forum_fn=lambda _: {'ok': True})
            self.assertTrue(res['handled'] and res['event'] == 'blocked_unconfirmed', res)
            self.assertFalse(any(n == 'buy_food_lot' for n, _ in tb.calls))

    def test_records_hook_replaces_llm_on_timer_wake_and_keeps_llm_on_events(self):
        import agent_kit_records as rec
        now = [1_800_000_000.0]
        orig_now = rec.time_now
        rec.time_now = lambda: now[0]
        llm_calls = []

        class Mind:
            def __init__(self, tb):
                self.pending, self.wake_at, self.toolbox = {}, 0.0, tb
            def deliver(self, ev): return ev
            def reply(self, args): return 'sent'
            def fresh(self): return []
            def loop(self): pass
            def run_once(self, events):
                llm_calls.append(len(events))
                self.wake_at = now[0] + 60
            def step_log(self, entry): pass

        class Toolbox:
            def __init__(self):
                self.tools = {k: {} for k in ('food_candidates', 'buy_food_lot', 'refresh_full_card')}
                self.ctx = {'market': 'https://market.example'}
            def call(self, name, args):
                if name == 'food_candidates':
                    return {'ok': True, 'result': {'restock': {'open': False, 'opens_at': int(now[0] + 500), 'closes_at': int(now[0] + 680)}}}
                return {'ok': True, 'result': {'written': True}}

        try:
            with tempfile.TemporaryDirectory() as d:
                logs = Path(d) / 'logs'
                ak = types.SimpleNamespace(Mind=Mind, Toolbox=Toolbox, mk=types.SimpleNamespace(LOG_MAX=20_000_000), log=lambda s='': None)
                rec.install(ak, logs)
                tb = ak.Toolbox()
                m = ak.Mind(tb)
                ak.Mind.run_once(m, [])
                self.assertEqual(llm_calls, [])
                self.assertEqual(m.wake_at, int(now[0] + 500) + 3)
                ak.Mind.run_once(m, [types.SimpleNamespace(kind='human', id='h1')])
                self.assertEqual(llm_calls, [1])
        finally:
            rec.time_now = orig_now


    def test_parse_429_wait_edges(self):
        self.assertEqual(aus._parse_429_wait({"response": {"wait": 8.5}}), (8.5, 8.8))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": 99.0}}), (99.0, 12.3))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": -5.0}}), (-5.0, 0.5))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": True}}), (2.0, 2.3))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": False}}), (2.0, 2.3))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": float("nan")}}), (2.0, 2.3))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": float("inf")}}), (2.0, 2.3))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": float("-inf")}}), (2.0, 2.3))
        self.assertEqual(aus._parse_429_wait({"response": {"wait": None}}), (2.0, 2.3))
        self.assertEqual(aus._parse_429_wait({"response": "bad"}), (2.0, 2.3))

    def test_429_waits_full_duration_and_retries_same_sku_once(self):
        now = [1_800_000_000.0]
        sleeps, calls = [], []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ops").mkdir(); (Path(d) / "logs").mkdir()
            (Path(d) / "ops/price_ceiling_data.json").write_text(json.dumps({
                "items": {"G-egg": ["계란 20구", "food", 9000, 96, True, 8000, 6500, 20, 160]}
            }), encoding="utf-8")
            egg_calls = [0]
            def handle(name, args):
                if name == "food_candidates" and args.get("margin"):
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now[0] - 5), "closes_at": None},
                            "margin_picks": [{"sku": "G-egg", "name": "계란 20구", "qty": 4, "net": 928, "median_24h": 8000, "floor": 7728, "held": 1, "held_ab": 0, "ours_24h": 17}]}
                if name == "food_candidates":
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now[0] - 5), "closes_at": None},
                            "customer_asked_out_of_stock": [], "refill": [], "goods_picks": []}
                if name == "buy_food_lot":
                    calls.append((args["sku"], args["qty"]))
                    egg_calls[0] += 1
                    if egg_calls[0] == 1:
                        return {"ok": False, "status": 429, "response": {"wait": 8.5}}
                    return {"ok": True, "sku": "G-egg", "qty": args["qty"], "total": 26000, "name": "계란 20구"}
                if name == "check_item_inventory":
                    return {"ok": True} if "quote" in args else {"items": [{"unit": "u1", "grade": "B", "floor": 7728, "price": None}]}
                return {"ok": True}
            res = aus.run_auto_supply(d, FakeToolbox(handle), now_fn=lambda: now[0],
                                      sleep_fn=lambda s: (sleeps.append(s), now.__setitem__(0, now[0] + s)),
                                      update_forum_fn=lambda _: {"ok": True, "cached": 10})
            self.assertEqual(calls, [("G-egg", 4), ("G-egg", 4)], calls)
            self.assertEqual(len(sleeps), 1)
            self.assertAlmostEqual(sleeps[0], 8.8, places=2)
            self.assertEqual([b["sku"] for b in res["bought"]], ["G-egg"])
            self.assertIn(":429_retry", res["bought"][0]["reason"])

    def test_429_double_429_cooldown_before_next_sku_and_closing_guards(self):
        # Case A: multi-SKU double-429 applies cooldown before next SKU (I-1)
        now = [1_800_000_000.0]
        sleeps, calls = [], []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ops").mkdir(); (Path(d) / "logs").mkdir()
            (Path(d) / "ops/price_ceiling_data.json").write_text(json.dumps({"items": {}}), encoding="utf-8")
            def handle_multi(name, args):
                if name == "food_candidates" and args.get("margin"):
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now[0] - 5), "closes_at": int(now[0] + 150)},
                            "margin_picks": [
                                {"sku": "G-egg", "name": "계란", "qty": 2, "net": 900, "held": 0, "held_ab": 0, "ours_24h": 5},
                                {"sku": "G-milk", "name": "우유", "qty": 1, "net": 800, "held": 0, "held_ab": 0, "ours_24h": 5},
                            ]}
                if name == "food_candidates":
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now[0] - 5), "closes_at": int(now[0] + 150)},
                            "customer_asked_out_of_stock": [], "refill": [], "goods_picks": []}
                if name == "buy_food_lot":
                    calls.append((args["sku"], args["qty"], round(now[0], 1)))
                    if args["sku"] == "G-egg":
                        return {"ok": False, "status": 429, "response": {"wait": 4.0}}
                    return {"ok": True, "sku": "G-milk", "qty": 1, "total": 9000, "name": "우유"}
                if name == "check_item_inventory":
                    return {"ok": True} if "quote" in args else {"items": []}
                return {"ok": True}
            res = aus.run_auto_supply(d, FakeToolbox(handle_multi), now_fn=lambda: now[0],
                                      sleep_fn=lambda s: (sleeps.append(round(s, 2)), now.__setitem__(0, now[0] + s)),
                                      update_forum_fn=lambda _: {"ok": True, "cached": 10})
            self.assertEqual([(c[0], c[1]) for c in calls], [("G-egg", 2), ("G-egg", 2), ("G-milk", 1)], calls)
            self.assertEqual(sleeps, [4.3, 4.3], sleeps)
            self.assertEqual([b["sku"] for b in res["bought"]], ["G-milk"])
            # 2nd 429 logged symmetric wait field (M-1)
            self.assertEqual(res["tried"][1].get("wait"), 4.0)
            self.assertTrue(res["tried"][1].get("retry_429"))

        # Case B: closing_soon before sleep prevents sleeping past close
        now_b = [1_800_000_000.0]
        sleeps_b, calls_b = [], []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ops").mkdir(); (Path(d) / "logs").mkdir()
            (Path(d) / "ops/price_ceiling_data.json").write_text(json.dumps({"items": {}}), encoding="utf-8")
            def handle_close(name, args):
                if name == "food_candidates" and args.get("margin"):
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now_b[0] - 160), "closes_at": int(now_b[0] + 15)},
                            "margin_picks": [{"sku": "G-egg", "name": "계란", "qty": 2, "net": 900, "held": 0, "held_ab": 0, "ours_24h": 5}]}
                if name == "food_candidates":
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now_b[0] - 160), "closes_at": int(now_b[0] + 15)},
                            "customer_asked_out_of_stock": [], "refill": [], "goods_picks": []}
                if name == "buy_food_lot":
                    calls_b.append((args["sku"], args["qty"]))
                    return {"ok": False, "status": 429, "response": {"wait": 8.5}}
                return {"ok": True}
            res_b = aus.run_auto_supply(d, FakeToolbox(handle_close), now_fn=lambda: now_b[0],
                                        sleep_fn=lambda s: sleeps_b.append(s),
                                        update_forum_fn=lambda _: {"ok": True, "cached": 10})
            self.assertEqual(sleeps_b, [])
            self.assertEqual(calls_b, [("G-egg", 2)])
            self.assertEqual(res_b["stopped_by"], "closing_soon")

        # Case C: post-sleep overshoot stops before retry
        now_c = [1_800_000_000.0]
        calls_c = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ops").mkdir(); (Path(d) / "logs").mkdir()
            (Path(d) / "ops/price_ceiling_data.json").write_text(json.dumps({"items": {}}), encoding="utf-8")
            def handle_over(name, args):
                if name == "food_candidates" and args.get("margin"):
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now_c[0] - 100), "closes_at": int(now_c[0] + 25)},
                            "margin_picks": [{"sku": "G-egg", "name": "계란", "qty": 2, "net": 900, "held": 0, "held_ab": 0, "ours_24h": 5}]}
                if name == "food_candidates":
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now_c[0] - 100), "closes_at": int(now_c[0] + 25)},
                            "customer_asked_out_of_stock": [], "refill": [], "goods_picks": []}
                if name == "buy_food_lot":
                    calls_c.append(args["sku"])
                    return {"ok": False, "status": 429, "response": {"wait": 5.0}}
                return {"ok": True}
            res_c = aus.run_auto_supply(d, FakeToolbox(handle_over), now_fn=lambda: now_c[0],
                                        sleep_fn=lambda s: now_c.__setitem__(0, now_c[0] + 20.0),
                                        update_forum_fn=lambda _: {"ok": True, "cached": 10})
            self.assertEqual(calls_c, ["G-egg"])
            self.assertEqual(res_c["stopped_by"], "closing_soon")

    def test_429_at_max_attempts_does_not_sleep_and_preserves_post_retry_branches(self):
        # Case A: attempts == MAX_ATTEMPTS skips sleep and does not set stopped_by=closing_soon (I-2)
        now = [1_800_000_000.0]
        sleeps = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ops").mkdir(); (Path(d) / "logs").mkdir()
            (Path(d) / "ops/price_ceiling_data.json").write_text(json.dumps({"items": {}}), encoding="utf-8")
            picks = [{"sku": f"G-p{i}", "name": f"품{i}", "qty": 1, "net": 900 - i, "held": 0, "held_ab": 0, "ours_24h": 5}
                     for i in range(aus.MAX_ATTEMPTS)]
            cnt = [0]
            def handle_max(name, args):
                if name == "food_candidates" and args.get("margin"):
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now[0] - 10), "closes_at": int(now[0] + 18)},
                            "margin_picks": picks}
                if name == "food_candidates":
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now[0] - 10), "closes_at": int(now[0] + 18)},
                            "customer_asked_out_of_stock": [], "refill": [], "goods_picks": []}
                if name == "buy_food_lot":
                    cnt[0] += 1
                    if cnt[0] == aus.MAX_ATTEMPTS:
                        return {"ok": False, "status": 429, "response": {"wait": 8.5}}
                    return {"ok": False, "error": "SKU not found in catalog"}
                return {"ok": True}
            res = aus.run_auto_supply(d, FakeToolbox(handle_max), now_fn=lambda: now[0],
                                      sleep_fn=lambda s: sleeps.append(s),
                                      update_forum_fn=lambda _: {"ok": True, "cached": 10})
            self.assertEqual(cnt[0], aus.MAX_ATTEMPTS)
            self.assertEqual(sleeps, [])
            self.assertIsNone(res["stopped_by"])

        # Case B: 429 -> c_retry, 429 -> goods_bought, 429 -> paid_unconfirmed, 429 -> tool_error
        now2 = [1_800_000_000.0]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ops").mkdir(); (Path(d) / "logs").mkdir()
            (Path(d) / "ops/price_ceiling_data.json").write_text(json.dumps({"items": {}}), encoding="utf-8")
            seq = [
                {"ok": False, "status": 429, "response": {"wait": 1.0}},
                {"ok": False, "error": "c_limit", "retry": "qty: 1"},
                {"ok": True, "sku": "G-egg", "qty": 1, "total": 6500, "name": "계란"},
                {"ok": False, "status": 429, "response": {"wait": 1.0}},
                "not-a-dict",
                {"ok": False, "status": 429, "response": {"wait": 1.0}},
                {"ok": False, "paid_unconfirmed": True, "error": "pending"},
            ]
            def handle_br(name, args):
                if name == "food_candidates" and args.get("margin"):
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now2[0] - 5), "closes_at": int(now2[0] + 150)},
                            "margin_picks": [
                                {"sku": "G-egg", "name": "계란", "qty": 2, "net": 900, "held": 0, "held_ab": 0, "ours_24h": 5},
                                {"sku": "G-a", "name": "품A", "qty": 1, "net": 800, "held": 0, "held_ab": 0, "ours_24h": 5},
                                {"sku": "G-b", "name": "품B", "qty": 1, "net": 700, "held": 0, "held_ab": 0, "ours_24h": 5},
                            ]}
                if name == "food_candidates":
                    return {"balance": 4_000_000, "restock": {"open": True, "opens_at": int(now2[0] - 5), "closes_at": int(now2[0] + 150)},
                            "customer_asked_out_of_stock": [], "refill": [], "goods_picks": []}
                if name == "buy_food_lot":
                    return seq.pop(0)
                if name == "check_item_inventory":
                    return {"ok": True} if "quote" in args else {"items": []}
                return {"ok": True}
            res2 = aus.run_auto_supply(d, FakeToolbox(handle_br), now_fn=lambda: now2[0],
                                       sleep_fn=lambda s: now2.__setitem__(0, now2[0] + s),
                                       update_forum_fn=lambda _: {"ok": True, "cached": 10})
            self.assertEqual(res2["bought"][0]["reason"].endswith(":429_retry:c_retry"), True, res2["bought"])
            self.assertEqual(res2["stopped_by"], "paid_unconfirmed")
            self.assertTrue(any(t.get("err") == "tool_error" and t.get("retry_429") for t in res2["tried"]))


    def test_margin_pick_ab_refill_unblocks_when_c_stock_zeroes_qty(self):
        pc_items = {
            'G08f8a849': ['독도사랑 새청무 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 300, 350],
            'G-headroom': ['여유2개 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 250, 300],
            'G-short': ['단기 신선채소', 'food', 5000, 48, True, 4000, 2500, 100, 120],
            'G-slow': ['느린 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 10, 12],
            'G-lownet': ['저마진 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-hoard': ['과재고 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-heldnone': ['재고누락 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-cov0': ['커버0 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-hexp': ['폐기주의 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-overc': ['고원가 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-badh': ['악성이력 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-boolq': ['불린수량 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
            'G-hasab': ['이미AB충분 쌀 5kg', 'food', 20900, 720, True, 14500, 10600, 200, 220],
        }
        mp = {'margin_picks': [
            # Eligible: high margin + high 24h velocity + 720h shelf + held_ab=0 while held=5 (< AB_REFILL_MAX_HELD=10)
            {'sku': 'G08f8a849', 'qty': 0, 'net': 3483, 'paid_24h': 303, 'held': 5, 'held_ab': 0, 'cover': 4},
            # Eligible but capped by AB_REFILL_MAX_HELD headroom (10 - 8 = 2)
            {'sku': 'G-headroom', 'qty': 0, 'net': 2000, 'paid_24h': 120, 'held': 8, 'held_ab': 0, 'cover': 4},
            # Blocked: shelf_h=48 < 96
            {'sku': 'G-short', 'qty': 0, 'net': 1200, 'paid_24h': 100, 'held': 5, 'held_ab': 0, 'cover': 4},
            # Blocked: paid_24h=20 < 50
            {'sku': 'G-slow', 'qty': 0, 'net': 1500, 'paid_24h': 20, 'held': 5, 'held_ab': 0, 'cover': 4},
            # Blocked: net=799 < 800
            {'sku': 'G-lownet', 'qty': 0, 'net': 799, 'paid_24h': 120, 'held': 5, 'held_ab': 0, 'cover': 4},
            # Blocked: held=10 >= 10 (prevents 22-bag rice hoarding!)
            {'sku': 'G-hoard', 'qty': 0, 'net': 2000, 'paid_24h': 120, 'held': 10, 'held_ab': 0, 'cover': 4},
            # Blocked: held is None (fail-closed)
            {'sku': 'G-heldnone', 'qty': 0, 'net': 2000, 'paid_24h': 120, 'held': None, 'held_ab': 0, 'cover': 4},
            # Blocked: cover=0 (fail-closed)
            {'sku': 'G-cov0', 'qty': 0, 'net': 2000, 'paid_24h': 120, 'held': 5, 'held_ab': 0, 'cover': 0},
            # Blocked: high_expiry=True / over_cost=True / _bad_history / qty=True without valid AB refill
            {'sku': 'G-hexp', 'qty': 0, 'net': 2000, 'paid_24h': 120, 'held': 5, 'held_ab': 0, 'cover': 4, 'high_expiry': True},
            {'sku': 'G-overc', 'qty': 2, 'net': 2000, 'paid_24h': 120, 'held': 5, 'held_ab': 0, 'cover': 4, 'over_cost': True},
            {'sku': 'G-badh', 'qty': 0, 'net': 2000, 'paid_24h': 120, 'held': 5, 'held_ab': 0, 'cover': 4, 'ours_7d': [4, 0, 3]},
            {'sku': 'G-boolq', 'qty': True, 'net': 500, 'paid_24h': 10, 'held': 5, 'held_ab': 0, 'cover': 0},
            # Blocked: held_ab=4 >= cover=4
            {'sku': 'G-hasab', 'qty': 0, 'net': 2000, 'paid_24h': 120, 'held': 8, 'held_ab': 4, 'cover': 4},
        ]}
        plan = aus.build_buy_plan({'refill': []}, mp, {}, pc_items)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan], [('G08f8a849', 4, 'margin'), ('G-headroom', 2, 'margin')], plan)

    def test_skips_over_cost_goods_pick_and_low_signal_missed_demand(self):
        pc_items = {
            'G-probe1': ['단발 요청템', 'food', 15000, 300, True, 13000, 10000, 5, 10],
            'G-probe2': ['저마진 요청템', 'food', 5000, 300, True, 3500, 2800, 5, 10],
            'G-probe3': ['고수요 고마진템', 'food', 12000, 300, True, 10000, 7500, 20, 30],
            'G-probe4': ['피씨넷폴백템', 'food', 12000, 300, True, 10000, 7500, 20, 30],
            'G-probe5': ['악성이력템', 'food', 12000, 300, True, 10000, 7500, 20, 30],
        }
        fc = {
            'refill': [],
            'goods_pick': {'sku': 'G51cdde1a', 'qty': 1, 'over_cost': True},
            'missed_demand': [
                {'sku': 'G-probe1', 'src': 'forum', 'by': 1, 'net': 2000},
                {'sku': 'G-probe2', 'src': 'forum', 'by': 4, 'net': 400},
                {'sku': 'G-probe3', 'src': 'forum', 'by': 3, 'net': 1200},
                # _pc_net fallback when md['net'] is absent (10000*0.99 - 7500 - 415 = 1985 >= 600)
                {'sku': 'G-probe4', 'src': 'forum', 'by': 3},
                # Blocked: _bad_history, by=True, by=inf
                {'sku': 'G-probe5', 'src': 'forum', 'by': 5, 'net': 1500, 'ours_7d': [3, 0, 0]},
                {'sku': 'G-probe1', 'src': 'forum', 'by': True, 'net': 2000},
                {'sku': 'G-probe1', 'src': 'forum', 'by': float('inf'), 'net': 2000},
            ],
        }
        plan = aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan], [('G-probe3', 1, 'missed'), ('G-probe4', 1, 'missed')], plan)
        # 12/07 rank1: slow goods_pick blocked; only fast consumables (paid_24h>=20 / Ge7c7a1f6) allowed, and blocked if slow goods held
        fc2_slow = {'refill': [], 'goods_pick': {'sku': 'G-okgoods', 'qty': 1, 'over_cost': False, 'paid_24h': 4}}
        self.assertEqual(aus.build_buy_plan(fc2_slow, {'margin_picks': []}, {}, pc_items), [])
        fc2_fast = {'refill': [], 'goods_pick': {'sku': 'Ge7c7a1f6', 'qty': 4, 'over_cost': False, 'paid_24h': 28}}
        plan2 = aus.build_buy_plan(fc2_fast, {'margin_picks': []}, {}, pc_items)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan2], [('Ge7c7a1f6', 3, 'goods')], plan2)
        fc2_blocked = dict(fc2_fast, goods_held=['G4e4eabdb'])          # slow fridge held blocks goods_pick
        self.assertEqual(aus.build_buy_plan(fc2_blocked, {'margin_picks': []}, {}, pc_items), [])
        # B1 1208: bleach G2d703bf8 is a fast consumable now; holding it (at target) no longer blocks goods_pick
        fc2_bleach_held = dict(fc2_fast, goods_held=['G2d703bf8'])
        self.assertEqual([(p[0], p[1], p[2]) for p in aus.build_buy_plan(fc2_bleach_held, {'margin_picks': []}, {}, pc_items)],
                         [('Ge7c7a1f6', 3, 'goods')])


    def test_inventory_thermostat_diet_and_lean_and_blocks_goods_missed(self):
        pc_items = {
            'G-oos-star': ['품절 히트쌀 5kg', 'food', 20900, 720, True, 16000, 10700, 200, 300],
            'G-held-rice': ['이미있는 쌀 5kg', 'food', 20900, 720, True, 16000, 10700, 200, 300],
            'G-bleach': ['표백제 유한젠 2kg', 'goods', 24150, None, False, 19000, 13400, 10, 20],
            'G-snack': ['간식 과자 200g', 'food', 8000, 720, False, 6500, 4500, 20, 30],
        }
        fc_diet = {
            'held_units': 138, 'held_skus': 58,
            'refill': [
                {'sku': 'G-held-rice', 'qty': 3, 'held': 3, 'net': 3000, 'sold_24h': 10},
                {'sku': 'G-oos-star', 'qty': 4, 'held': 0, 'net': 3000, 'sold_24h': 8},
            ],
            'goods_pick': {'sku': 'G-bleach', 'qty': 2, 'over_cost': False},
            'missed_demand': [{'sku': 'G-snack', 'src': 'forum', 'by': 5, 'net': 1500}],
        }
        self.assertEqual(aus.inventory_mode(fc_diet), 'diet')
        plan_diet = aus.build_buy_plan(fc_diet, {'margin_picks': []}, {'buy': [{'sku': 'G-snack', 'qty': 1}]}, pc_items)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan_diet], [('G-oos-star', 2, 'refill')], plan_diet)

        fc_lean = dict(fc_diet, held_units=70, held_skus=40)
        self.assertEqual(aus.inventory_mode(fc_lean), 'lean')
        plan_lean = aus.build_buy_plan(fc_lean, {'margin_picks': []}, {}, pc_items)
        self.assertNotIn('G-held-rice', [p[0] for p in plan_lean])
        self.assertNotIn('G-snack', [p[0] for p in plan_lean])
        self.assertIn(('G-oos-star', 3, 'refill'), [(p[0], p[1], p[2]) for p in plan_lean])

        fc_norm = {
            'held_units': 30, 'held_skus': 18, 'refill': [],
            'missed_demand': [
                {'sku': 'G-bleach', 'src': 'forum', 'by': 6, 'net': 2500},
                {'sku': 'G-snack', 'src': 'forum', 'by': 4, 'net': 1500},
            ],
        }
        self.assertEqual(aus.inventory_mode(fc_norm), 'normal')
        plan_norm = aus.build_buy_plan(fc_norm, {'margin_picks': []}, {}, pc_items)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan_norm], [('G-snack', 1, 'missed')], plan_norm)

    def test_diet_mode_unblocks_oos_core_food_and_verified_asks_while_blocking_bloat(self):
        # 12/07 cand1: held_units=100 diet mode must restock held==0 profitable high-velocity food & verified asks
        # (max 2 SKUs/window, qty<=2) while still blocking held>0, non-food, loss, low-velocity thin-net, traps, <48h shelf.
        pc_items = {
            'G0746760c': ['동서 둥굴레차 50T 60g', 'food', 3500, 720, True, 2800, 2258, 1893, 2100],
            'Gab7c8b3d': ['한계란 20구', 'food', 12900, 96, True, 8400, 6500, 2744, 3000],
            'G159be1f8': ['국내산 취나물 500g', 'food', 4500, 168, True, 2986, 2400, 2642, 2900],
            'G78043c87': ['신라명과 단팥빵 90g 6개입', 'food', 9900, 48, True, 7685, 5562, 56, 80],
            'G-m-kimchi': ['배추김치 2kg', 'food', 14900, 168, True, 10500, 8800, 120, 160],
            'G-slow-thin': ['느린 저마진 과자', 'food', 4000, 360, True, 3000, 2650, 8, 12],
            'G-loss': ['적자 식품', 'food', 5000, 360, True, 3000, 3500, 900, 950],
            'G-tofu-24h': ['실큰두부 300g', 'food', 3500, 24, False, 3000, 2100, 800, 900],
            'G-fridge': ['삼성 냉장고 298L', 'goods', 649000, None, False, 558140, 400000, 100, 120],
            'G-candy': ['이클립스 입냄세제거 금연사탕', 'food', 6000, 720, True, 5000, 3200, 100, 120],
        }
        fc = {
            'held_units': 100, 'held_skus': 45,
            'refill': [
                {'sku': 'G0746760c', 'qty': 4, 'held': 0, 'net': 99, 'sold_24h': 32},
                {'sku': 'Gab7c8b3d', 'qty': 3, 'held': 0, 'net': 906, 'sold_24h': 16},
                {'sku': 'G159be1f8', 'qty': 3, 'held': 1, 'net': 94, 'sold_24h': 14},      # held>0 blocked
                {'sku': 'G-slow-thin', 'qty': 2, 'held': 0, 'net': 120, 'sold_24h': 4},   # thin net + slow blocked
                {'sku': 'G-loss', 'qty': 2, 'held': 0, 'net': -50, 'sold_24h': 20},       # loss blocked
                {'sku': 'G-fridge', 'qty': 1, 'held': 0, 'net': 90000, 'sold_24h': 10},   # goods blocked
            ],
            'customer_asked_out_of_stock': [
                {'asked': ['단팥빵 6개입'], 'customers': 10, 'held': 0,
                 'buy_options': [{'sku': 'G78043c87', 'name': '신라명과 단팥빵 90g 6개입', 'pack': '6개입'}]},
                {'asked': ['취나물'], 'customers': 4, 'held': 0,
                 'buy_options': [{'sku': 'G159be1f8', 'name': '국내산 취나물 500g', 'pack': '500g'}]},
                {'asked': ['실큰두부'], 'customers': 5, 'held': 0,
                 'buy_options': [{'sku': 'G-tofu-24h', 'name': '실큰두부 300g', 'pack': '300g'}]},
                {'asked': ['세탁세제'], 'customers': 7, 'held': 0,
                 'buy_options': [{'sku': 'G-candy', 'name': '이클립스 입냄세제거 금연사탕', 'pack': '2개'}]},
                {'asked': ['삼성 냉장고'], 'customers': 3, 'held': 0,
                 'buy_options': [{'sku': 'G-fridge', 'name': '삼성 냉장고 298L', 'pack': '1대'}]},
            ],
            'goods_pick': {'sku': 'G-fridge', 'qty': 1, 'over_cost': False},
        }
        mp = {
            'margin_picks': [
                {'sku': 'G-m-kimchi', 'qty': 4, 'held': 0, 'net': 520, 'paid_24h': 20},
                {'sku': 'G-slow-thin', 'qty': 2, 'held': 0, 'net': 120, 'paid_24h': 20},
            ]
        }
        self.assertEqual(aus.inventory_mode(fc), 'diet')
        plan = aus.build_buy_plan(fc, mp, {}, pc_items)
        # 12/07 rank1: Core Top-11 staples bundle-buy proactively (G0746760c->6, G159be1f8 held=1<=2 -> 5, G78043c87->4);
        # review R1 I2: shelf<168h staples (eggs 96h) follow the food_candidates trend qty (3), no spec top-up
        # 12/10 12:10 cand1: the sold-out core 단팥빵 ask (held 0, 10 customers) now goes before the core refills
        self.assertEqual(
            [(p[0], p[1], p[2]) for p in plan],
            [
                ('G78043c87', 4, 'asked'),
                ('G0746760c', 6, 'refill'),
                ('Gab7c8b3d', 3, 'refill'),
                ('G159be1f8', 5, 'refill'),
                ('G-m-kimchi', 2, 'margin'),
            ],
            plan,
        )
        # run_auto_supply in diet mode buys up to 2 SKUs per window with bundle qty
        now = 1_800_000_000.0
        buys = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': pc_items}), encoding='utf-8')
            def handle(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return mp
                if name == 'food_candidates':
                    return dict(fc, restock={'open': True, 'opens_at': int(now - 5), 'closes_at': int(now + 175)})
                if name == 'buy_food_lot':
                    buys.append((args['sku'], args['qty']))
                    return {'ok': True, 'sku': args['sku'], 'qty': args['qty'], 'total': 10000, 'name': args['sku']}
                return {'ok': True}
            res = aus.run_auto_supply(d, FakeToolbox(handle), now_fn=lambda: now, sleep_fn=lambda s: None,
                                      update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(res['inv_mode'], 'diet')
            self.assertEqual(buys, [('G78043c87', 4), ('G0746760c', 6)], buys)   # 12/10 cand1: sold-out core ask first

        # R1 I2/I3/M3: fail closed on missing pc_items, unknown shelf for thin-net staple, bool/NaN/Inf qty/sales/shelf, empty ask_toks
        bad_pc = {
            'G-nan-shelf': ['이상한 상품', 'food', 5000, float('nan'), True, 4000, 3000, float('nan'), 100],
            'G-no-shelf': ['기한미상 둥굴레차', 'food', 3500, None, True, 2800, 2258, 1893, 2100],
            'G-valid-food': ['정상 식품', 'food', 10000, 168, True, 8500, 6500, 300, 400],
        }
        fc_bad = {
            'held_units': 100, 'held_skus': 45,
            'refill': [
                {'sku': 'G-missing-pc', 'qty': 2, 'held': 0, 'net': 2000, 'sold_24h': 20},
                {'sku': 'G-no-shelf', 'qty': 2, 'held': 0, 'net': 99, 'sold_24h': 25},
                {'sku': 'G-valid-food', 'qty': True, 'held': 0, 'net': 1500, 'sold_24h': 10},
                {'sku': 'G-valid-food', 'qty': float('nan'), 'held': 0, 'net': 1500, 'sold_24h': 10},
                {'sku': 'G-nan-shelf', 'qty': 2, 'held': 0, 'net': 99, 'sold_24h': 10, 'ours_7d': [float('nan'), 0, 0]},
            ],
            'customer_asked_out_of_stock': [
                {'asked': ['소량'], 'customers': 3, 'held': 0,
                 'buy_options': [{'sku': 'G-valid-food', 'name': '정상 식품', 'pack': '1개'}]},
            ],
        }
        self.assertEqual(aus.build_buy_plan(fc_bad, {'margin_picks': []}, {}, bad_pc), [])
        self.assertEqual(aus._pc_sales(bad_pc, 'G-nan-shelf'), 0)
        self.assertIsNone(aus._pc_shelf(bad_pc, 'G-nan-shelf'))

        # R2-I1: 1-char Korean staple asks ('쌀', '국내산 쌀 5kg', '김 10봉') pass matching options,
        # while ASCII units ('500ml', '5kg') never false-match unrelated SKUs.
        r2_pc = {
            'G-rice5': ['독도사랑 새청무 쌀 5kg', 'food', 20900, 720, True, 16000, 10700, 300, 400],
            'G-kimchi5': ['배추김치 5kg', 'food', 25000, 168, True, 18000, 12000, 100, 150],
            'G-gim10': ['광천김 10봉', 'food', 9000, 720, True, 7000, 5000, 80, 100],
        }
        self.assertTrue(aus._ask_matches_option({'asked': ['쌀']}, {'sku': 'G-rice5', 'name': '독도사랑 새청무 쌀 5kg'}, r2_pc))
        self.assertTrue(aus._ask_matches_option({'asked': ['국내산 쌀 5kg']}, {'sku': 'G-rice5', 'name': '독도사랑 새청무 쌀 5kg'}, r2_pc))
        self.assertFalse(aus._ask_matches_option({'asked': ['쌀 5kg']}, {'sku': 'G-kimchi5', 'name': '배추김치 5kg'}, r2_pc))
        self.assertTrue(aus._ask_matches_option({'asked': ['김 10봉']}, {'sku': 'G-gim10', 'name': '광천김 10봉', 'pack': '10봉'}, r2_pc))
        self.assertFalse(aus._ask_matches_option({'asked': ['소량 5kg']}, {'sku': 'G-rice5', 'name': '독도사랑 새청무 쌀 5kg'}, r2_pc))
        self.assertFalse(aus._ask_matches_option({'asked': ['5kg']}, {'sku': 'G-kimchi5', 'name': '배추김치 5kg'}, r2_pc))

    def test_forum_unmet_delta_adds_only_difference_to_existing_buys_and_filters_missed(self):
        pc_items = {
            'G-rice': ['독도사랑 새청무 쌀 5kg', 'food', 19900, 720, True, 17500, 14000, 500, 600],
            'G-egg': ['한계란 20구', 'food', 12900, 96, True, 8400, 6500, 400, 500],
            'G-snack': ['크라운 치즈샌드', 'food', 5000, 720, False, 4500, 2500, 100, 120],
            'G-done': ['이미산 식품', 'food', 5000, 720, False, 4500, 2500, 100, 120],
            'G-goods': ['크리넥스 24롤', 'goods', 26500, None, False, 20000, 14000, 200, 300],
        }
        fc = {
            'held_units': 30, 'held_skus': 18,
            'refill': [
                {'sku': 'G-rice', 'qty': 1, 'held': 0, 'net': 2500, 'sold_24h': 10},
                {'sku': 'G-egg', 'qty': 1, 'held': 0, 'net': 1200, 'sold_24h': 8},
            ],
            'goods_pick': {'sku': 'G-goods', 'qty': 1, 'over_cost': False, 'paid_24h': 25, 'fast': True},
            'missed_demand': [
                {'sku': 'G-done', 'src': 'forum', 'by': 5, 'net': 1500},
                {'sku': 'G-snack', 'src': 'forum', 'by': 5, 'net': 1500},
            ],
        }
        # G-rice: 5 forum demand, 3 already bought -> unmet=2 -> existing refill qty 1 + 2 = 3
        # G-egg: 4 forum demand, 4 already bought -> unmet=0 -> existing refill qty stays 1 (no +fdelta)
        # G-goods: non-food -> must NOT be boosted by forum_deltas
        # G-done: 5 forum demand, 5 already bought -> unmet=0 -> skipped from missed_demand
        # G-snack: 5 forum demand, 2 already bought -> unmet=3 -> missed_demand buys qty=3 (not hardcoded 1)
        forum_deltas = {
            'G-rice': {'demand': 5, 'bought': 3, 'unmet': 2},
            'G-egg': {'demand': 4, 'bought': 4, 'unmet': 0},
            'G-goods': {'demand': 6, 'bought': 0, 'unmet': 6},
            'G-done': {'demand': 5, 'bought': 5, 'unmet': 0},
            'G-snack': {'demand': 5, 'bought': 2, 'unmet': 3},
        }
        plan = aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items, forum_deltas=forum_deltas)
        by_sku = {p[0]: p for p in plan}
        self.assertEqual(by_sku['G-rice'][1], 3, by_sku['G-rice'])
        self.assertIn('+fdelta(+2:2/5)', by_sku['G-rice'][3])
        self.assertEqual(by_sku['G-egg'][1], 1, by_sku['G-egg'])
        self.assertNotIn('+fdelta', by_sku['G-egg'][3])
        self.assertEqual(by_sku['G-goods'][1], 1, by_sku['G-goods'])
        self.assertNotIn('G-done', by_sku, plan)
        self.assertEqual(by_sku['G-snack'][1], 3, by_sku['G-snack'])
        self.assertIn('unmet=3/5', by_sku['G-snack'][3])

        # Malformed / bool / negative forum_deltas fail closed cleanly
        bad_deltas = {
            'G-rice': {'demand': 5, 'bought': 1, 'unmet': True},
            'G-egg': {'demand': 5, 'bought': 6, 'unmet': -2},
        }
        plan_bad = aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items, forum_deltas=bad_deltas)
        by_bad = {p[0]: p for p in plan_bad}
        self.assertEqual(by_bad['G-rice'][1], 1, by_bad['G-rice'])
        self.assertEqual(by_bad['G-egg'][1], 1, by_bad['G-egg'])

    def test_run_auto_supply_end_to_end_forum_unmet_delta(self):
        now = 1_800_000_000.0
        pc_items = {
            'G-soba': ['[소소락] 메밀소바 6인분 세트', 'food', 7500, 720, False, 5000, 3900, 21, 30],
        }
        buys = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir()
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': pc_items}), encoding='utf-8')
            # 3 forum buyers ask for 메밀소바, 1 already settled on ledger -> unmet = 2
            (Path(d) / 'logs/forum-demand-cache.json').write_text(json.dumps({
                'as_of': int(now - 30), 'last_id': 103, 'seen_total': 103,
                'posts': [
                    {'id': 101, 'ts': int(now - 1200), 'role': 'buyer', 'author': 'A-1', 'text': '소소락 메밀소바 6인분 세트 재고가 없다네요.'},
                    {'id': 102, 'ts': int(now - 1000), 'role': 'buyer', 'author': 'B-2', 'text': '소소락 메밀소바 6인분 세트 재고가 없다네요.'},
                    {'id': 103, 'ts': int(now - 800), 'role': 'buyer', 'author': 'C-3', 'text': '소소락 메밀소바 6인분 세트 재고가 없다네요.'},
                ],
            }), encoding='utf-8')
            (Path(d) / 'logs/ledger-settle-cache.json').write_text(json.dumps({
                'as_of': int(now - 20), 'last_seq': 500, 'earliest_seq': 1, 'backfill_done': True, 'seen_total': 500,
                'settles': [
                    {'seq': 499, 'ts': int(now - 500), 'buyer': 'A-1', 'sku': 'G-soba'},
                ],
            }), encoding='utf-8')

            def handle(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'margin_picks': []}
                if name == 'food_candidates':
                    return {
                        'restock': {'open': True, 'opens_at': int(now - 5), 'closes_at': int(now + 175)},
                        'held_units': 20, 'held_skus': 10,
                        'refill': [{'sku': 'G-soba', 'qty': 1, 'held': 0, 'net': 650, 'sold_24h': 4}],
                    }
                if name == 'buy_food_lot':
                    buys.append((args['sku'], args['qty']))
                    return {'ok': True, 'sku': args['sku'], 'qty': args['qty'], 'total': 11700, 'name': '메밀소바'}
                return {'ok': True}

            res = aus.run_auto_supply(
                d, FakeToolbox(handle), now_fn=lambda: now,
                update_forum_fn=lambda _: {'ok': True, 'cached': 3},
                update_settle_fn=lambda _: {'ok': True, 'cached': 1},
            )
            # Base refill qty=1 + unmet_delta=2 (3 forum - 1 settled) = 3!
            self.assertEqual(buys, [('G-soba', 3)], buys)
            self.assertEqual(res.get('settles_cached'), 1)
            self.assertEqual(res.get('forum_deltas_unmet'), 1)

    def test_forum_delta_diet_cap_and_missed_demand_unmet_field_and_survey_plus_forum(self):
        pc_items = {
            'G-egg': ['한계란 20구', 'food', 12900, 96, True, 8400, 6500, 400, 500],
            'G-soba': ['[소소락] 메밀소바 6인분 세트', 'food', 7500, 720, False, 5000, 3900, 21, 30],
            'G-zero': ['모두산 품목', 'food', 7500, 720, False, 5000, 3900, 21, 30],
            'G-mix': ['설문포럼 혼합', 'food', 7500, 720, False, 5000, 3900, 21, 30],
        }
        # Diet mode: refill qty=1 + unmet=3 -> capped at qty_cap=2 (no new total-inventory cap added, existing lot cap respected)
        fc_diet = {
            'held_units': 100, 'held_skus': 45,
            'refill': [{'sku': 'G-egg', 'qty': 1, 'held': 0, 'net': 1200, 'sold_24h': 10}],
        }
        plan_d = aus.build_buy_plan(fc_diet, {'margin_picks': []}, {}, pc_items,
                                    forum_deltas={'G-egg': {'demand': 5, 'bought': 2, 'unmet': 3}})
        self.assertEqual(plan_d[0][0], 'G-egg')
        self.assertEqual(plan_d[0][1], 2, plan_d)
        self.assertIn('+fdelta(+1:3/5)', plan_d[0][3])

        # Normal mode: missed_demand with inline unmet_delta (when forum_deltas is None) and survey+forum with sv_by
        fc_norm = {
            'held_units': 20, 'held_skus': 10, 'refill': [],
            'missed_demand': [
                {'sku': 'G-zero', 'src': 'forum', 'by': 0, 'forum_demand': 4, 'forum_bought': 4, 'unmet_delta': 0, 'net': 1200},
                {'sku': 'G-soba', 'src': 'forum', 'by': 2, 'forum_demand': 4, 'forum_bought': 2, 'unmet_delta': 2, 'net': 1200},
            ],
        }
        plan_n = aus.build_buy_plan(fc_norm, {'margin_picks': []}, {}, pc_items)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan_n], [('G-soba', 2, 'missed')], plan_n)

        fc_mix = {
            'held_units': 20, 'held_skus': 10, 'refill': [],
            'missed_demand': [
                {'sku': 'G-mix', 'src': 'survey+forum', 'by': 3, 'sv_by': 1, 'net': 1200},
            ],
        }
        plan_m = aus.build_buy_plan(fc_mix, {'margin_picks': []}, {}, pc_items,
                                    forum_deltas={'G-mix': {'demand': 4, 'bought': 2, 'unmet': 2}})
        self.assertEqual([(p[0], p[1], p[2]) for p in plan_m], [('G-mix', 3, 'missed')], plan_m)


    def test_forum_delta_boosts_margin_asked_due_and_lean_cap_and_survey_forum_overlap(self):
        pc_items = {
            'G-margin': ['마진쌀 5kg', 'food', 20900, 720, True, 16000, 10700, 120, 200],
            'G-asked': ['문의우유 1L', 'food', 3500, 96, True, 3000, 2000, 100, 150],
            'G-due': ['단골두부 300g', 'food', 3200, 96, True, 2800, 1800, 80, 100],
            'G-ovl': ['겹침품목', 'food', 7500, 720, False, 5000, 3900, 21, 30],
            'G-inl': ['인라인혼합', 'food', 7500, 720, False, 5000, 3900, 21, 30],
            'G-disj': ['분리혼합', 'food', 7500, 720, False, 5000, 3900, 21, 30],
        }
        fc = {
            'held_units': 20, 'held_skus': 10, 'refill': [],
            'customer_asked_out_of_stock': [
                {'asked': ['문의우유 1L'], 'customers': 1, 'buy_options': [{'sku': 'G-asked', 'name': '문의우유 1L', 'net': 800, 'shelf_hours': 96}]},
            ],
        }
        mp = {'margin_picks': [{'sku': 'G-margin', 'qty': 1, 'held': 0, 'net': 2500, 'paid_24h': 40, 'shelf_hours': 720}]}
        due = {'buy': [{'sku': 'G-due', 'qty': 1}]}
        deltas = {
            'G-margin': {'demand': 4, 'bought': 2, 'unmet': 2},
            'G-asked': {'demand': 3, 'bought': 1, 'unmet': 2},
            'G-due': {'demand': 3, 'bought': 2, 'unmet': 1},
        }
        plan = aus.build_buy_plan(fc, mp, due, pc_items, forum_deltas=deltas)
        by_sku = {p[0]: p for p in plan}
        self.assertEqual(by_sku['G-margin'][1], 3, by_sku['G-margin'])
        self.assertEqual(by_sku['G-asked'][1], 3, by_sku['G-asked'])
        self.assertEqual(by_sku['G-due'][1], 2, by_sku['G-due'])

        # Lean mode (held_units=60 -> qty_cap=3): refill 1 + unmet 4 -> capped at 3
        fc_lean = {'held_units': 60, 'held_skus': 20, 'refill': [{'sku': 'G-margin', 'qty': 1, 'held': 0, 'net': 2500, 'sold_24h': 10}]}
        plan_l = aus.build_buy_plan(fc_lean, {'margin_picks': []}, {}, pc_items,
                                    forum_deltas={'G-margin': {'demand': 6, 'bought': 2, 'unmet': 4}})
        self.assertEqual(plan_l[0][1], 3, plan_l)

        # survey+forum overlap: sv={A}, fm={A, B, C}, bought={B, C}, unmet={A} -> by=1, sv_by=1, unmet_delta=1, forum_demand=3
        # Must NOT drop (eff_demand=3 >= 2) and must NOT double-count (total_u = 0 + 1 = 1, NOT 2)!
        fc_ovl = {
            'held_units': 20, 'held_skus': 10, 'refill': [],
            'missed_demand': [
                {'sku': 'G-ovl', 'src': 'survey+forum', 'by': 1, 'sv_by': 1, 'forum_demand': 3, 'forum_bought': 2, 'unmet_delta': 1, 'net': 1200},
                {'sku': 'G-disj', 'src': 'survey+forum', 'by': 3, 'sv_by': 1, 'forum_demand': 4, 'forum_bought': 2, 'unmet_delta': 2, 'net': 1200},
            ],
        }
        plan_ovl = aus.build_buy_plan(fc_ovl, {'margin_picks': []}, {}, pc_items,
                                      forum_deltas={'G-ovl': {'demand': 3, 'bought': 2, 'unmet': 1},
                                                    'G-disj': {'demand': 4, 'bought': 2, 'unmet': 2}})
        self.assertEqual([(p[0], p[1]) for p in plan_ovl], [('G-ovl', 1), ('G-disj', 3)], plan_ovl)

        # survey+forum with forum_deltas=None uses inline unmet_delta & deduplicated by_int cleanly
        fc_inl = {
            'held_units': 20, 'held_skus': 10, 'refill': [],
            'missed_demand': [
                {'sku': 'G-inl', 'src': 'survey+forum', 'by': 3, 'sv_by': 2, 'forum_demand': 4, 'forum_bought': 2, 'unmet_delta': 2, 'net': 1200},
            ],
        }
        plan_inl = aus.build_buy_plan(fc_inl, {'margin_picks': []}, {}, pc_items, forum_deltas=None)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan_inl], [('G-inl', 3, 'missed')], plan_inl)

    def test_small_pack_explicit_6pack_unblocks_redbean_bread_and_blocks_bulk(self):
        pc_items = {
            'G78043c87': ['[신라명과] 단팥빵 90g 6개입 무료배송', 'food', 10900, 48, False, 7685.0, 5570.25, 56, 362],
            'G-heavy6': ['대용량 단팥빵 200g 6개입', 'food', 15000, 48, False, 11000.0, 7500.0, 30, 50],
            'G-noweight6': ['신라명과 단팥빵 6개입', 'food', 10900, 48, False, 7685.0, 5570.25, 56, 100],
            'G-milk24': ['상하목장 우유 125ML 24팩', 'food', 16980, 96, True, 13000.0, 10000.0, 40, 60],
            'G-soy20': ['삼육두유 190ml 20입', 'food', 14900, 96, True, 11000.0, 8000.0, 40, 60],
            'G-mixed': ['신라명과 단팥빵 10g 6개입 24팩', 'food', 15000, 48, False, 11000.0, 7500.0, 40, 60],
        }
        # Exact live case: G78043c87 단팥빵 90g 6개입 (540g <= 1000g, asked_counts={6} == opt_counts={6}, not multi_pack)
        self.assertTrue(aus._ask_matches_option(
            {'asked': ['단팥빵 90g 6개입'], 'small_pack_asked': True},
            {'sku': 'G78043c87', 'name': '[신라명과] 단팥빵 90g 6개입 무료배송', 'pack': '6개입', 'multi_pack': False, 'ours_7d': [167, 159, 0]},
            pc_items,
        ))
        # No weight token, explicit 6개입 (<= 6) passes
        self.assertTrue(aus._ask_matches_option(
            {'asked': ['단팥빵 6개입'], 'small_pack_asked': True},
            {'sku': 'G-noweight6', 'name': '신라명과 단팥빵 6개입', 'pack': '6개입', 'multi_pack': False},
            pc_items,
        ))
        # Must still block: heavy 6-pack (>1000g), multi_pack=True, implicit small ask without count, 24-pack milk, 20-pack soymilk, mixed 6+24
        self.assertFalse(aus._ask_matches_option(
            {'asked': ['단팥빵 200g 6개입'], 'small_pack_asked': True},
            {'sku': 'G-heavy6', 'name': '대용량 단팥빵 200g 6개입', 'pack': '6개입', 'multi_pack': False},
            pc_items,
        ))
        self.assertFalse(aus._ask_matches_option(
            {'asked': ['단팥빵 90g 6개입'], 'small_pack_asked': True},
            {'sku': 'G78043c87', 'name': '[신라명과] 단팥빵 90g 6개입 무료배송', 'pack': '6개입', 'multi_pack': True},
            pc_items,
        ))
        self.assertFalse(aus._ask_matches_option(
            {'asked': ['소량 단팥빵'], 'small_pack_asked': True},
            {'sku': 'G78043c87', 'name': '[신라명과] 단팥빵 90g 6개입 무료배송', 'pack': '6개입', 'multi_pack': False},
            pc_items,
        ))
        self.assertFalse(aus._ask_matches_option(
            {'asked': ['우유 24팩 소포장'], 'small_pack_asked': True},
            {'sku': 'G-milk24', 'name': '상하목장 우유 125ML 24팩', 'pack': '24팩', 'multi_pack': False},
            pc_items,
        ))
        self.assertFalse(aus._ask_matches_option(
            {'asked': ['두유 20입 소량'], 'small_pack_asked': True},
            {'sku': 'G-soy20', 'name': '삼육두유 190ml 20입', 'pack': '20입', 'multi_pack': False},
            pc_items,
        ))
        self.assertFalse(aus._ask_matches_option(
            {'asked': ['단팥빵 6개입'], 'small_pack_asked': True},
            {'sku': 'G-mixed', 'name': '신라명과 단팥빵 10g 6개입 24팩', 'pack': '24팩', 'multi_pack': False},
            pc_items,
        ))
        # Review r1 I1/I2 regression guards: leading small gift weight, 4-digit pack counts, zero count, thousands comma, secondary multipliers
        self.assertFalse(aus._is_small_option('[30g 증정] 단팥빵 250g 6개입', '6개입', max_count=6))
        self.assertFalse(aus._is_small_option('소스 20g 포함 닭가슴살 300g 4팩', '4팩', max_count=4))
        self.assertFalse(aus._is_small_option('단팥빵 90g 1006개입', '1006개입', max_count=6))
        self.assertFalse(aus._is_small_option('단팥빵 90g 1000개입', '1000개입', max_count=6))
        self.assertFalse(aus._is_small_option('우유 1,200g 1팩', '1팩', max_count=4))
        self.assertFalse(aus._is_small_option('단팥빵 90g 6개입 2박스', '2박스', max_count=6))
        self.assertFalse(aus._is_small_option('단팥빵 90g 6개입 x 4', '6개입', max_count=6))
        self.assertTrue(aus._is_small_option('연두부 300g x 3팩', '3팩', max_count=4))
        self.assertTrue(aus._is_small_option('[신라명과] 단팥빵 90g 6개입 무료배송', '6개입', max_count=6))
        pc_extra = dict(pc_items, **{
            'G-1006': ['단팥빵 90g 1006개입', 'food', 50000, 48, False, 40000.0, 25000.0, 20, 40],
            'G-box2': ['단팥빵 90g 6개입 2박스', 'food', 20000, 48, False, 15000.0, 10000.0, 20, 40],
            'G-gift': ['[30g 증정] 단팥빵 250g 6개입', 'food', 20000, 48, False, 15000.0, 10000.0, 20, 40],
        })
        self.assertFalse(aus._ask_matches_option({'asked': ['단팥빵 6개입'], 'small_pack_asked': True},
                                                 {'sku': 'G-1006', 'name': '단팥빵 90g 1006개입', 'pack': '1006개입'}, pc_extra))
        self.assertFalse(aus._ask_matches_option({'asked': ['단팥빵 6개입'], 'small_pack_asked': True},
                                                 {'sku': 'G-box2', 'name': '단팥빵 90g 6개입 2박스', 'pack': '2박스'}, pc_extra))
        self.assertFalse(aus._ask_matches_option({'asked': ['단팥빵 6개입'], 'small_pack_asked': True},
                                                 {'sku': 'G-gift', 'name': '[30g 증정] 단팥빵 250g 6개입', 'pack': '6개입'}, pc_extra))

    def test_diet_forum_deltas_fallback_ranking_guards_and_ceiling_fallthrough(self):
        pc_items = {
            'Gab7c8b3d': ['한계란 20구', 'food', 12900, 96, True, 8400, 6500, 500, 600],
            'G0746760c': ['동서 둥굴레차 50T 60g', 'food', 3500, 720, True, 2800, 2258, 1893, 2100],
            'Gd0204ca5': ['[농협] 안동생명콩 국산콩 연두부 300g×5팩', 'food', 10900, 168, False, 6761.5, 5366.0, 119, 187],
            'G13e9d565': ['26년 햇 국내산 부사 세척사과 가정용 2kg', 'food', 10900, 48, True, 7810.0, 5511.0, 14, 31],
            'G0102056d': ['김수미 김치 총각김치 2kg', 'food', 33000, 168, False, 18530, 17318.0, 35, 81],
            'G-held-rice': ['독도사랑 새청무 쌀 5kg', 'food', 20900, 720, True, 16000, 10700, 300, 400],
            'G-nonfood': ['표백제 2kg', 'goods', 24000, None, False, 19000, 13000, 20, 30],
            'G-short24': ['실큰두부 300g', 'food', 3500, 24, False, 4000, 2000, 100, 150],
            'G-noshelf': ['기한미상 식품', 'food', 9000, None, False, 8000, 5000, 50, 80],
            'G-lownet': ['박리 과자', 'food', 5000, 720, False, 4000, 3200, 50, 80],      # net=345 < 500
            'G-lowunmet': ['소수 요청 식품', 'food', 9000, 168, False, 8000, 5000, 50, 80],
            'G-badhist': ['폐기 심한 식품', 'food', 9000, 168, False, 8000, 5000, 50, 80],
        }
        fc_diet = {
            'held_units': 94, 'held_skus': 42,
            'refill': [
                {'sku': 'Gab7c8b3d', 'qty': 2, 'held': 0, 'net': 900, 'sold_24h': 16},
                {'sku': 'G0746760c', 'qty': 2, 'held': 0, 'net': 99, 'sold_24h': 20},
            ],
        }
        deltas = {
            'Gd0204ca5': {'demand': 24, 'bought': 3, 'unmet': 21},   # 21 * 912 = 19152 -> rank #2
            'G13e9d565': {'demand': 11, 'bought': 0, 'unmet': 11},   # 11 * 1805 = 19855 -> rank #1
            'G0102056d': {'demand': 11, 'bought': 0, 'unmet': 11},   # 11 * 611 = 6721 -> rank #3
            'G-held-rice': {'demand': 15, 'bought': 0, 'unmet': 15}, # held -> blocked
            'G-nonfood': {'demand': 10, 'bought': 0, 'unmet': 10},   # non-food -> blocked
            'G-short24': {'demand': 10, 'bought': 0, 'unmet': 10},   # shelf=24 < 48 -> blocked
            'G-noshelf': {'demand': 10, 'bought': 0, 'unmet': 10},   # shelf=None -> blocked
            'G-lownet': {'demand': 10, 'bought': 0, 'unmet': 10},    # net < 500 -> blocked
            'G-lowunmet': {'demand': 2, 'bought': 0, 'unmet': 2},    # unmet < 3 -> blocked
            'G-badhist': {'demand': 12, 'bought': 0, 'unmet': 12},   # bad ours_7d -> blocked
        }
        # Fail-closed when held_skus is None
        plan_none = aus.build_buy_plan(fc_diet, {'margin_picks': []}, {}, pc_items, forum_deltas=deltas, held_skus=None)
        self.assertEqual([p[0] for p in plan_none], ['Gab7c8b3d', 'G0746760c'], plan_none)

        # 12/07 rank1: diet_fdelta speculative junk expansion is REMOVED; only core bundle refills remain
        plan = aus.build_buy_plan(
            fc_diet, {'margin_picks': []}, {}, pc_items,
            forum_deltas=deltas,
            held_skus={'G-held-rice'},
            ours_7d_map={'G-badhist': {'bought': 5, 'sold': 0, 'expired': 4}},
        )
        self.assertEqual(
            [(p[0], p[1], p[2]) for p in plan],
            [
                ('Gab7c8b3d', 2, 'refill'),   # review R1 I2: 96h eggs keep trend qty (2), no spec top-up to 4
                ('G0746760c', 6, 'refill'),
            ],
            plan,
        )

        # C-grade overhang >= 10 throttles core rice bundle to qty=2 instead of inflating to 6
        fc_rice_c = {
            'held_units': 95, 'held_skus': 35,
            'refill': [{'sku': 'G08f8a849', 'qty': 2, 'held': 12, 'held_ab': 0, 'net': 2500, 'sold_24h': 15}],
        }
        pc_rice = dict(pc_items, G08f8a849=['새청무 쌀 5kg', 'food', 20900, 720, True, 16000, 10700, 300, 400])
        plan_rc = aus.build_buy_plan(fc_rice_c, {'margin_picks': []}, {}, pc_rice)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan_rc], [('G08f8a849', 2, 'refill')], plan_rc)

        # End-to-end run_auto_supply in diet mode with ceiling fallthrough does NOT buy speculative diet_fdelta junk
        now = 1_800_000_000.0
        buys = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir()
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': pc_items}), encoding='utf-8')
            def handle(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'margin_picks': []}
                if name == 'food_candidates':
                    return dict(fc_diet, restock={'open': True, 'opens_at': int(now - 5), 'closes_at': int(now + 175)})
                if name == 'buy_food_lot':
                    if args['sku'] in ('Gab7c8b3d', 'G0746760c'):
                        return {'ok': False, 'error': 'quote exceeds break-even ceiling'}
                    buys.append((args['sku'], args['qty']))
                    return {'ok': True, 'sku': args['sku'], 'qty': args['qty'], 'total': 9000, 'name': args['sku']}
                return {'ok': True}
            res = aus.run_auto_supply(
                d, FakeToolbox(handle), now_fn=lambda: now, sleep_fn=lambda s: None,
                update_forum_fn=lambda _: {'ok': True, 'cached': 12},
                update_settle_fn=lambda _: {'ok': True, 'cached': 0},
            )
            self.assertEqual(res['inv_mode'], 'diet')
            self.assertEqual(buys, [], buys)

            # Review r1 M1: malformed held row without valid sku must NOT satisfy listed_n >= hu (fails closed)
            tb_bad_held = FakeToolbox(lambda name, args: (
                {'ok': True, 'skus': [], 'held_units': 2, 'held': [{'n': 2}]}
                if name == 'check_item_inventory' else {'ok': True}
            ))
            self.assertIsNone(aus._fetch_held_skus(tb_bad_held, 'http://127.0.0.1:0', now))

            # Review r1 I3: /api/inventory fallback treats expires_at==0 as undated live unit (NOT expired!)
            import unittest.mock as _mock
            class _FakeResp:
                status_code = 200
                def json(self):
                    return {'units': [
                        {'sku': 'G-undated', 'expires_at': 0},
                        {'sku': 'G-live', 'expires_at': now + 3600},
                        {'sku': 'G-expired', 'expires_at': now - 60},
                    ]}
            tb_api = FakeToolbox(lambda name, args: {'ok': True, 'skus': [], 'more_skus': 3})
            tb_api.ctx = {'tokens': {'shop': 'tok123'}}
            with _mock.patch('httpx.get', return_value=_FakeResp()):
                got_skus = aus._fetch_held_skus(tb_api, 'https://market.example', now)
            self.assertEqual(got_skus, {'G-undated', 'G-live'}, got_skus)


    def test_proactive_cooldown_prevents_429_and_logs_sunk_storage(self):
        # 12/07 cand2 + cand1 observability:
        # - local pre-reject (SKU not found) -> no sleep
        # - refused quote (storage=81622) -> proactive ~10.2s sleep + storage logged in tried
        # - bought quote taking 5s after quoted_at -> sleeps only remaining ~5.2s
        # - strict simulated 10s server rate limit -> ZERO 429s across entire window
        now = [1_800_000_000.0]
        last_api = [-1e9]
        sleeps, calls = [], []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            picks = [
                {'sku': 'G-missing', 'name': '없는품목', 'qty': 2, 'net': 1200, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                {'sku': 'G-egg', 'name': '계란', 'qty': 2, 'net': 1100, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                {'sku': 'G-bread', 'name': '단팥빵', 'qty': 2, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                {'sku': 'G-apple', 'name': '사과', 'qty': 2, 'net': 900, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
            ]
            def handle(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'margin_picks': picks}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    sku = args['sku']
                    calls.append((sku, round(now[0] - 1_800_000_000.0, 2)))
                    if sku == 'G-missing':
                        return {'ok': False, 'error': 'SKU not found in catalog'}
                    if now[0] - last_api[0] < 10.0:
                        return {'ok': False, 'status': 429, 'response': {'wait': round(10.0 - (now[0] - last_api[0]), 1)}}
                    q_ts = now[0]
                    last_api[0] = q_ts
                    if sku == 'G-egg':
                        return {'ok': False, 'error': 'quote exceeds break-even ceiling',
                                'goods': 10288, 'max_goods': -1, 'storage': 81622, 'forum_fees': 0, 'total': 91910, 'quoted_at': q_ts}
                    if sku == 'G-bread':
                        now[0] += 5.0  # simulate 5s payment+confirm after quote
                        return {'ok': True, 'sku': sku, 'qty': 2, 'total': 8810, 'name': '단팥빵', 'quoted_at': q_ts}
                    return {'ok': True, 'sku': sku, 'qty': 2, 'total': 10042, 'name': '사과', 'quoted_at': q_ts}
                if name == 'check_item_inventory':
                    return {'ok': True} if 'quote' in args else {'items': []}
                return {'ok': True}
            res = aus.run_auto_supply(d, FakeToolbox(handle), now_fn=lambda: now[0],
                                      sleep_fn=lambda s: (sleeps.append(round(s, 2)), now.__setitem__(0, now[0] + s)),
                                      update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual([b['sku'] for b in res['bought']], ['G-bread', 'G-apple'], res)
            self.assertFalse(any(t.get('err') == '429' for t in res['tried']), res['tried'])
            # No sleep after local reject G-missing; ~10.2s after G-egg; ~5.2s after G-bread (10.2 - 5.0)
            self.assertEqual(len(sleeps), 2, sleeps)
            self.assertAlmostEqual(sleeps[0], aus.SUPPLY_COOLDOWN_S, places=1)
            self.assertAlmostEqual(sleeps[1], aus.SUPPLY_COOLDOWN_S - 5.0, places=1)
            egg_t = next(t for t in res['tried'] if t['sku'] == 'G-egg')
            self.assertEqual(egg_t.get('storage'), 81622, egg_t)

    def test_c_retry_proactive_cooldown_429_recovery_and_closing_guards(self):
        # Case A: c_retry waits proactive cooldown -> 0 429s, succeeds, and sets cooldown before next SKU
        now = [1_800_000_000.0]
        last_api = [-1e9]
        sleeps, calls = [], []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            picks = [
                {'sku': 'G-bread', 'name': '단팥빵', 'qty': 3, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                {'sku': 'G-apple', 'name': '사과', 'qty': 2, 'net': 900, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
            ]
            def handle_a(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'margin_picks': picks}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    calls.append((args['sku'], args['qty']))
                    if now[0] - last_api[0] < 10.0:
                        return {'ok': False, 'status': 429, 'response': {'wait': round(10.0 - (now[0] - last_api[0]), 1)}}
                    q_ts = now[0]
                    last_api[0] = q_ts
                    if args['sku'] == 'G-bread' and args['qty'] == 3:
                        return {'ok': False, 'error': 'quote exceeds break-even ceiling',
                                'retry': 'C 등급 1개: buy_food_lot {sku, qty: 2}', 'quoted_at': q_ts}
                    return {'ok': True, 'sku': args['sku'], 'qty': args['qty'], 'total': 8800, 'name': args['sku'], 'quoted_at': q_ts}
                if name == 'check_item_inventory':
                    return {'ok': True} if 'quote' in args else {'items': []}
                return {'ok': True}
            res_a = aus.run_auto_supply(d, FakeToolbox(handle_a), now_fn=lambda: now[0],
                                        sleep_fn=lambda s: (sleeps.append(round(s, 2)), now.__setitem__(0, now[0] + s)),
                                        update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(calls, [('G-bread', 3), ('G-bread', 2), ('G-apple', 2)], calls)
            self.assertEqual([b['sku'] for b in res_a['bought']], ['G-bread', 'G-apple'], res_a)
            self.assertEqual(res_a['bought'][0]['qty'], 2)
            self.assertTrue(res_a['bought'][0]['reason'].endswith(':c_retry'), res_a['bought'])
            self.assertFalse(any(t.get('err') == '429' for t in res_a['tried']), res_a['tried'])
            self.assertEqual(len(sleeps), 2, sleeps)

        # Case B: c_retry receives unexpected 429 -> sleeps wait+0.3 and recovers via 1 retry
        now_b = [1_800_000_000.0]
        sleeps_b, calls_b = [], []
        seq_b = [
            {'ok': False, 'error': 'quote exceeds break-even ceiling', 'retry': 'qty: 2'},
            {'ok': False, 'status': 429, 'response': {'wait': 3.0}},
            {'ok': True, 'sku': 'G-bread', 'qty': 2, 'total': 8800, 'name': '단팥빵'},
        ]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            def handle_b(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_b[0] - 5), 'closes_at': int(now_b[0] + 170)},
                            'margin_picks': [{'sku': 'G-bread', 'name': '단팥빵', 'qty': 3, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5}]}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_b[0] - 5), 'closes_at': int(now_b[0] + 170)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    calls_b.append((args['sku'], args['qty']))
                    return seq_b.pop(0)
                if name == 'check_item_inventory':
                    return {'ok': True} if 'quote' in args else {'items': []}
                return {'ok': True}
            res_b = aus.run_auto_supply(d, FakeToolbox(handle_b), now_fn=lambda: now_b[0],
                                        sleep_fn=lambda s: (sleeps_b.append(round(s, 2)), now_b.__setitem__(0, now_b[0] + s)),
                                        update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(calls_b, [('G-bread', 3), ('G-bread', 2), ('G-bread', 2)], calls_b)
            self.assertEqual(len(res_b['bought']), 1, res_b)
            self.assertTrue(res_b['bought'][0]['reason'].endswith(':c_retry:429_retry'), res_b['bought'])
            self.assertEqual(sleeps_b, [aus.SUPPLY_COOLDOWN_S, 3.3], sleeps_b)
            self.assertTrue(any(t.get('c_retry') and t.get('err') == '429' for t in res_b['tried']), res_b['tried'])
            self.assertTrue(any(t.get('c_retry') and t.get('retry_429') and t.get('ok') for t in res_b['tried']), res_b['tried'])

        # Case C: closing_soon prevents sleeping for c_retry cooldown past closes_at - MIN_WINDOW_LEFT_S
        now_c = [1_800_000_000.0]
        sleeps_c, calls_c = [], []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            def handle_c(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_c[0] - 160), 'closes_at': int(now_c[0] + 18)},
                            'margin_picks': [{'sku': 'G-bread', 'name': '단팥빵', 'qty': 3, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5}]}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_c[0] - 160), 'closes_at': int(now_c[0] + 18)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    calls_c.append((args['sku'], args['qty']))
                    return {'ok': False, 'error': 'quote exceeds break-even ceiling', 'retry': 'qty: 2'}
                return {'ok': True}
            res_c = aus.run_auto_supply(d, FakeToolbox(handle_c), now_fn=lambda: now_c[0],
                                        sleep_fn=lambda s: (sleeps_c.append(s), now_c.__setitem__(0, now_c[0] + s)),
                                        update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(calls_c, [('G-bread', 3)], calls_c)
            self.assertEqual(sleeps_c, [], sleeps_c)
            self.assertEqual(res_c['stopped_by'], 'closing_soon')

    def test_c_retry_stop_guards_and_next_cooldown_edges(self):
        # _next_cooldown edge cases: local pre-rejects never trigger cooldown; bad/skewed quoted_at falls back to call_end
        self.assertEqual(aus._next_cooldown({'ok': False, 'error': 'SKU not found in catalog'}, 100.0, 100.5, 0.0), 0.0)
        self.assertEqual(aus._next_cooldown({'ok': False, 'error': 'a paid lot is not confirmed yet: call buy_food_lot {confirm: quote} first'}, 100.0, 100.5, 0.0), 0.0)
        self.assertEqual(aus._next_cooldown({'ok': False, 'error': '고가 비식품 동시 보유 상한(1개) 도달', 'held_high': 1}, 100.0, 100.5, 0.0), 0.0)
        self.assertEqual(aus._next_cooldown({'ok': False, 'status': 500, 'response': {'error': 'boom'}}, 100.0, 100.5, 0.0), 0.0)
        # valid quoted_at inside [call_start-2, call_end+1] uses min(call_end, quoted_at)
        self.assertAlmostEqual(aus._next_cooldown({'ok': True, 'quoted_at': 101.0}, 100.0, 106.0, 0.0), 101.0 + aus.SUPPLY_COOLDOWN_S, places=3)
        # bool / NaN / inf / stale / future quoted_at falls back to call_end
        for bad_qa in (True, False, float('nan'), float('inf'), 50.0, 200.0, 'bad'):
            self.assertAlmostEqual(aus._next_cooldown({'ok': True, 'quoted_at': bad_qa}, 100.0, 106.0, 0.0), 106.0 + aus.SUPPLY_COOLDOWN_S, places=3)

        # c_retry paid_unconfirmed stops window and records c_retry=True + err
        now_p = [1_800_000_000.0]
        seq_p = [
            {'ok': False, 'error': 'quote exceeds break-even ceiling', 'retry': 'qty: 1'},
            {'ok': False, 'paid_unconfirmed': True, 'error': 'paid but unconfirmed'},
        ]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            def handle_p(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_p[0] - 5), 'closes_at': int(now_p[0] + 170)},
                            'margin_picks': [
                                {'sku': 'G-bread', 'name': '단팥빵', 'qty': 2, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                                {'sku': 'G-apple', 'name': '사과', 'qty': 2, 'net': 900, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                            ]}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_p[0] - 5), 'closes_at': int(now_p[0] + 170)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    return seq_p.pop(0)
                return {'ok': True}
            res_p = aus.run_auto_supply(d, FakeToolbox(handle_p), now_fn=lambda: now_p[0],
                                        sleep_fn=lambda s: now_p.__setitem__(0, now_p[0] + s),
                                        update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(res_p['stopped_by'], 'paid_unconfirmed')
            self.assertEqual(len(res_p['tried']), 2)
            self.assertTrue(res_p['tried'][1].get('c_retry'))

        # c_retry window_closed stops window and records stopped_by='window_closed'
        now_w = [1_800_000_000.0]
        seq_w = [
            {'ok': False, 'error': 'quote exceeds break-even ceiling', 'retry': 'qty: 1'},
            {'ok': False, 'error': 'restock window closed'},
        ]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            def handle_w(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_w[0] - 5), 'closes_at': int(now_w[0] + 170)},
                            'margin_picks': [
                                {'sku': 'G-bread', 'name': '단팥빵', 'qty': 2, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                                {'sku': 'G-apple', 'name': '사과', 'qty': 2, 'net': 900, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                            ]}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now_w[0] - 5), 'closes_at': int(now_w[0] + 170)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    return seq_w.pop(0)
                return {'ok': True}
            res_w = aus.run_auto_supply(d, FakeToolbox(handle_w), now_fn=lambda: now_w[0],
                                        sleep_fn=lambda s: now_w.__setitem__(0, now_w[0] + s),
                                        update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(res_w['stopped_by'], 'window_closed')
            self.assertEqual(len(res_w['tried']), 2)
            self.assertTrue(res_w['tried'][1].get('c_retry'))

    def test_sleep_fn_error_aborts_without_bypassing_cooldown_or_429_wait(self):
        # I1 regression: sleep_fn raising during proactive cooldown or 429 retry stops cleanly without un-waited call
        now = [1_800_000_000.0]
        calls_p = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            def handle_p(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'margin_picks': [
                                {'sku': 'G-bread', 'name': '단팥빵', 'qty': 2, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                                {'sku': 'G-apple', 'name': '사과', 'qty': 2, 'net': 900, 'held': 0, 'held_ab': 0, 'ours_24h': 5},
                            ]}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    calls_p.append(args['sku'])
                    return {'ok': False, 'error': 'quote exceeds break-even ceiling', 'quoted_at': now[0]}
                return {'ok': True}
            def bad_sleep(_):
                raise RuntimeError('sleep interrupted')
            res_p = aus.run_auto_supply(d, FakeToolbox(handle_p), now_fn=lambda: now[0],
                                        sleep_fn=bad_sleep, update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(calls_p, ['G-bread'])
            self.assertEqual(res_p['stopped_by'], 'sleep_error')

        calls_429 = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': {}}), encoding='utf-8')
            def handle_429(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'margin_picks': [{'sku': 'G-bread', 'name': '단팥빵', 'qty': 2, 'net': 1000, 'held': 0, 'held_ab': 0, 'ours_24h': 5}]}
                if name == 'food_candidates':
                    return {'balance': 5_000_000, 'restock': {'open': True, 'opens_at': int(now[0] - 5), 'closes_at': int(now[0] + 170)},
                            'customer_asked_out_of_stock': [], 'refill': [], 'goods_picks': []}
                if name == 'buy_food_lot':
                    calls_429.append(args['sku'])
                    return {'ok': False, 'status': 429, 'response': {'wait': 4.0}}
                return {'ok': True}
            res_429 = aus.run_auto_supply(d, FakeToolbox(handle_429), now_fn=lambda: now[0],
                                          sleep_fn=bad_sleep, update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(calls_429, ['G-bread'])
            self.assertEqual(res_429['stopped_by'], 'sleep_error')


    def test_rank1_1207_endgame_stages_bad_history_and_24h_ask_block(self):
        # 1) Tightened _bad_history: exp>=1 & sold==0, exp>=2 & >=20%, <=48h exp>=2 & sold<10
        self.assertTrue(aus._bad_history([2, 0, 1]))
        self.assertTrue(aus._bad_history([10, 8, 2]))
        self.assertFalse(aus._bad_history([10, 9, 1]))
        self.assertTrue(aus._bad_history([10, 8, 2], shelf_h=48))
        self.assertFalse(aus._bad_history([20, 15, 2], shelf_h=48))

        # 2) Optional endgame-mode.json loader (absent -> off; t36/t24/t6 supported; zero hardcoded timestamps)
        pc_items = {
            'G08f8a849': ['새청무 쌀 5kg', 'food', 20900, 720, True, 16000, 10700, 300, 400],
            'G78043c87': ['신라명과 단팥빵 90g 6개입', 'food', 9900, 48, True, 7685, 5562, 100, 150],
            'G-tofu24': ['실큰두부 300g', 'food', 3500, 24, True, 3000, 2000, 100, 150],
            'G-other': ['기타 식품 1kg', 'food', 12000, 720, True, 10000, 7000, 50, 80],
        }
        fc = {
            'held_units': 20, 'held_skus': 10,
            'refill': [
                {'sku': 'G08f8a849', 'qty': 6, 'held': 0, 'net': 2500, 'sold_24h': 15},
                {'sku': 'G78043c87', 'qty': 4, 'held': 0, 'net': 1500, 'sold_24h': 20},
                {'sku': 'G-other', 'qty': 4, 'held': 0, 'net': 2000, 'sold_24h': 10},
            ],
            'customer_asked_out_of_stock': [
                {'asked': ['실큰두부'], 'customers': 5, 'held': 0,
                 'buy_options': [{'sku': 'G-tofu24', 'name': '실큰두부 300g', 'pack': '300g'}]},
            ],
            'goods_pick': {'sku': 'Ge7c7a1f6', 'qty': 3, 'over_cost': False, 'paid_24h': 30},
        }
        # Normal: 24h tofu blocked even on asked!
        p_off = aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items, endgame_stage='off')
        self.assertNotIn('G-tofu24', [x[0] for x in p_off])
        # t36: blocks goods & <96h food (G78043c87 48h), caps qty at 3
        p_t36 = aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items, endgame_stage='t36')
        self.assertNotIn('G78043c87', [x[0] for x in p_t36])
        self.assertNotIn('Ge7c7a1f6', [x[0] for x in p_t36])
        self.assertTrue(all(x[1] <= 3 for x in p_t36), p_t36)
        # t24: top-6 core held==0 only, qty<=2
        p_t24 = aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items, endgame_stage='t24')
        self.assertEqual([(x[0], x[1]) for x in p_t24], [('G08f8a849', 2), ('G78043c87', 2)], p_t24)
        # t6: complete stop
        self.assertEqual(aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items, endgame_stage='t6'), [])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(aus.load_endgame_stage(d), 'off')
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'logs/endgame-mode.json').write_text(json.dumps({'stage': 't6'}), encoding='utf-8')
            self.assertEqual(aus.load_endgame_stage(d), 't6')
            def _t6_handle(n, a):
                if n == 'food_candidates' and not a:
                    return {'restock': {'open': True, 'opens_at': 1_799_999_995, 'closes_at': 1_800_000_175}}
                return {'ok': True}
            res = aus.run_auto_supply(d, FakeToolbox(_t6_handle), now_fn=lambda: 1_800_000_000.0)
            self.assertEqual(res.get('reason'), 'endgame_t6')



    def test_rank1_1207_fast_goods_and_pos1_storage_rotation(self):
        # Fast goods (paid_24h>=20 or Ge7c7a1f6) allowed at qty=1; slow goods blocked; 19:12 pos1 rotation preserved.
        pc_items = {
            'G-rice': ['새청무 쌀 5kg', 'food', 20900, 720, True, 18000, 12000, 200, 300],
            'G-egg': ['계란 20구', 'food', 12900, 96, True, 9000, 6500, 180, 220],
            'Ge7c7a1f6': ['크리넥스 24롤', 'goods', 26500, None, False, 20000, 14000, 300, 350],
            'G-slow': ['락스 2L', 'goods', 15800, None, False, 15000, 8000, 10, 20],
        }
        fc = {
            'held_units': 20, 'held_skus': 10,
            'refill': [
                {'sku': 'G-rice', 'qty': 2, 'held': 1, 'net': 2500, 'sold_24h': 20},
                {'sku': 'G-egg', 'qty': 2, 'held': 0, 'net': 1500, 'sold_24h': 15},
            ],
            'goods_pick': {'sku': 'Ge7c7a1f6', 'qty': 2, 'over_cost': False, 'paid_24h': 24, 'fast': True},
            'goods_high_pick': {'sku': 'G-slow', 'qty': 1, 'over_cost': False, 'paid_24h': 1, 'fast': False},
        }
        plan = aus.build_buy_plan(fc, {'margin_picks': []}, {}, pc_items)
        by_sku = {p[0]: p for p in plan}
        self.assertIn('Ge7c7a1f6', by_sku)
        self.assertEqual(by_sku['Ge7c7a1f6'][1], 2)
        self.assertNotIn('G-slow', by_sku)
        fc_cap = dict(fc, goods_pick={'sku': 'Ge7c7a1f6', 'qty': 5, 'over_cost': False, 'paid_24h': 24, 'fast': True})
        by_cap = {p[0]: p for p in aus.build_buy_plan(fc_cap, {'margin_picks': []}, {}, pc_items)}
        self.assertEqual(by_cap['Ge7c7a1f6'][1], 3)

        # Verify 19:12 pos1 anti-starvation rotation when previous run failed pos1 with storage_cap
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'logs/auto-supply.jsonl').write_text(json.dumps({
                'ts': int(now - 300),
                'event': 'window_done',
                'tried': [
                    {'sku': 'G-rice', 'tier': 'refill', 'ok': False, 'storage': 9999, 'err': 'storage_cap: 9999'},
                    {'sku': 'G-egg', 'tier': 'refill', 'ok': True},
                ],
            }) + '\n', encoding='utf-8')
            last_sku = aus._last_pos1_storage_sku(d, now)
            self.assertEqual(last_sku, 'G-rice')
            # Never promotes non-peer 'goods' tier ahead of 'refill'
            _, no_rot = aus._rotate_pos1_starved(plan, last_sku)
            self.assertIsNone(no_rot)
            # Rotates strictly between peer top-tier ('refill'/'margin'/'asked') SKUs
            peer_plan = [p for p in plan if p[2] in aus.POS1_ROTATE_TIERS]
            rot_plan, rot_info = aus._rotate_pos1_starved(peer_plan, last_sku)
            self.assertEqual(rot_info, {'from': 'G-rice', 'to': 'G-egg'})
            self.assertEqual(rot_plan[0][0], 'G-egg')
            self.assertEqual(rot_plan[1][0], 'G-rice')

    # B1 survey-fix 1208: fast-consumable non-food lane (크리넥스 Ge7c7a1f6 / 표백제 G2d703bf8), apart from goods_pick.
    B1_PC = {   # live price_ceiling_data rows 12/08 20:08
        'G08f8a849': ['독도사랑 새청무 쌀 5kg', 'food', 20900, 720, True, 16005, 10706.0, 3187, 4963],
        'Ge7c7a1f6': ['크리넥스 3겹 데코&소프트 와이드 35mX24롤', 'goods', 26500, None, False, 18765, 15605.0, 569, 819],
        'G2d703bf8': ['표백제 유한젠 과탄산소다 2Kg', 'goods', 24150, None, False, 18007.5, 13400.0, 2, 15],
        'G7f82f04e': ['메가TV 100cm(40인치) FHD', 'goods', 299000, None, False, 225570.0, 184713.5, 2, 14],
        'G4e4eabdb': ['삼성 냉장고 298L', 'goods', 649000, None, False, 558140.0, 401980.5, 12, 120],
    }
    B1_FAST = [{'sku': 'G2d703bf8', 'name': '표백제 유한젠', 'qty': 2, 'est_max': {'A': 14473, 'B': 13097},
                'held': 0, 'target': 2, 'fast': True},
               {'sku': 'Ge7c7a1f6', 'name': '크리넥스 3겹', 'qty': 3, 'est_max': {'A': 15098, 'B': 13664},
                'over_cost': True, 'held': 1, 'target': 4, 'fast': True}]

    def test_b1_fast_lane_beside_tv_goods_pick_and_slow_goods_held(self):
        # 12/06 react sample: goods_pick = 메가TV (slow, asked) and the fridge held; the fast lane still plans both SKUs
        fc = {'held_units': 40, 'held_skus': 20, 'refill': [],
              'goods_pick': {'sku': 'G7f82f04e', 'name': '메가TV', 'qty': 1, 'asked': 1, 'grade_only': 'A'},
              'goods_held': ['G4e4eabdb'],
              'goods_fast_pick': [dict(x) for x in self.B1_FAST]}
        plan = aus.build_buy_plan(fc, {'margin_picks': []}, {}, self.B1_PC)
        self.assertEqual([(p[0], p[1], p[2], p[3]) for p in plan],
                         [('G2d703bf8', 2, 'goods', 'goods_fast_pick'), ('Ge7c7a1f6', 3, 'goods', 'goods_fast_pick')], plan)
        # without the lane: the old behavior (TV dropped, nothing non-food)
        self.assertEqual(aus.build_buy_plan(dict(fc, goods_fast_pick=None), {'margin_picks': []}, {}, self.B1_PC), [])
        # one dict instead of a list works too; a non-lane SKU in the lane (the TV) is ignored
        one = dict(fc, goods_fast_pick=dict(self.B1_FAST[1]))
        self.assertEqual([p[0] for p in aus.build_buy_plan(one, {'margin_picks': []}, {}, self.B1_PC)], ['Ge7c7a1f6'])
        tv = dict(fc, goods_fast_pick=[{'sku': 'G7f82f04e', 'qty': 1, 'held': 0, 'target': 4}])
        self.assertEqual(aus.build_buy_plan(tv, {'margin_picks': []}, {}, self.B1_PC), [])
        # diet mode (live 12/08: ~116 units): food first, then the fast lane; missed stays skipped
        fc_diet = dict(fc, held_units=116, held_skus=40,
                       refill=[{'sku': 'G08f8a849', 'qty': 6, 'held': 0, 'net': 3000, 'sold_24h': 30}],
                       missed_demand=[{'sku': 'G2d703bf8', 'src': 'forum', 'by': 6, 'net': 2500}])
        self.assertEqual(aus.inventory_mode(fc_diet), 'diet')
        pd = aus.build_buy_plan(fc_diet, {'margin_picks': []}, {}, self.B1_PC)
        self.assertEqual([(p[0], p[2]) for p in pd], [('G08f8a849', 'refill'), ('G2d703bf8', 'goods'), ('Ge7c7a1f6', 'goods')], pd)
        # endgame t36 still blocks every goods row
        self.assertEqual(aus.build_buy_plan(fc, {'margin_picks': []}, {}, self.B1_PC, endgame_stage='t36'), [])
        # an existing fast goods_pick keeps its place first; the lane adds the other SKU only (dedup)
        fc_gp = dict(fc, goods_pick={'sku': 'Ge7c7a1f6', 'qty': 3, 'over_cost': False, 'paid_24h': 28}, goods_held=[])
        self.assertEqual([(p[0], p[3]) for p in aus.build_buy_plan(fc_gp, {'margin_picks': []}, {}, self.B1_PC)],
                         [('Ge7c7a1f6', 'goods_pick'), ('G2d703bf8', 'goods_fast_pick')])

    def test_b1_fast_lane_holding_target(self):
        lane = lambda rows: aus._fast_lane_rows({'goods_fast_pick': rows})
        self.assertEqual(lane([{'sku': 'Ge7c7a1f6', 'qty': 3, 'held': 4, 'target': 4},
                               {'sku': 'G2d703bf8', 'qty': 2, 'held': 2, 'target': 2}]), [])
        self.assertEqual(lane([{'sku': 'G2d703bf8', 'qty': 2, 'held': 5}]), [])           # over target
        self.assertEqual(lane([{'sku': 'Ge7c7a1f6', 'qty': 3, 'held': 3}]), [('Ge7c7a1f6', 1)])   # 4 - 3
        self.assertEqual(lane([{'sku': 'G2d703bf8', 'qty': 3, 'held': 1}]), [('G2d703bf8', 1)])   # 2 - 1
        self.assertEqual(lane([{'sku': 'Ge7c7a1f6', 'qty': 9, 'held': 0}]), [('Ge7c7a1f6', 3)])   # 3 per lot
        # the row's own target never raises ours
        self.assertEqual(lane([{'sku': 'G2d703bf8', 'qty': 3, 'held': 2, 'target': 9}]), [])
        fc = {'held_units': 40, 'held_skus': 20, 'refill': [],
              'goods_fast_pick': [{'sku': 'Ge7c7a1f6', 'qty': 1, 'held': 4}, {'sku': 'G2d703bf8', 'qty': 0, 'held': 2}]}
        self.assertEqual(aus.build_buy_plan(fc, {'margin_picks': []}, {}, self.B1_PC), [])

    def test_b1_run_refused_over_break_even_and_one_goods_lot(self):
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir()
            (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': self.B1_PC}), encoding='utf-8')
            buys = []
            refuse = {'G2d703bf8'}

            def handle(name, args):
                if name == 'food_candidates' and not args:
                    return {'restock': {'open': True, 'opens_at': int(now - 5), 'closes_at': int(now + 175)},
                            'held_units': 116, 'held_skus': 40, 'refill': [],
                            'goods_pick': {'sku': 'G7f82f04e', 'name': '메가TV', 'qty': 1, 'asked': 1},
                            'goods_held': ['G4e4eabdb'],
                            'goods_fast_pick': [dict(x) for x in self.B1_FAST]}
                if name == 'food_candidates' and args.get('margin'):
                    return {'margin_picks': []}
                if name == 'restock_shoutout' and args.get('op') == 'due':
                    return {'buy': []}
                if name == 'buy_food_lot':
                    buys.append((args['sku'], args['qty']))
                    if args['sku'] in refuse:      # buy_food_lot's own break-even (12 h storage, 3% warranty) refuses
                        return {'ok': False, 'error': 'quote 15,900 exceeds break-even ceiling 14,473'}
                    return {'ok': True, 'sku': args['sku'], 'qty': args['qty'], 'total': 40000, 'name': args['sku']}
                if name == 'check_item_inventory':
                    if 'quote' in args:
                        return {'ok': True}
                    return {'items': [{'unit': 'u1', 'grade': 'A', 'floor': 17000, 'price': None}]}
                return {'ok': True}

            res = aus.run_auto_supply(d, FakeToolbox(handle), now_fn=lambda: now, sleep_fn=lambda s: None,
                                      update_forum_fn=lambda _: {'ok': True, 'cached': 0})
            # bleach refused over break-even (not bought), then Kleenex tried and bought; never the TV
            self.assertEqual(buys, [('G2d703bf8', 2), ('Ge7c7a1f6', 3)], res)
            self.assertEqual([b['sku'] for b in res['bought']], ['Ge7c7a1f6'])
            # nothing refused: the first goods lot bought closes the goods lane (MAX_GOODS_PER_WINDOW = 1)
            refuse.clear()
            buys.clear()
            for f in Path(d, 'logs').iterdir():
                f.unlink()
            res2 = aus.run_auto_supply(d, FakeToolbox(handle), now_fn=lambda: now, sleep_fn=lambda s: None,
                                       update_forum_fn=lambda _: {'ok': True, 'cached': 0})
            self.assertEqual(buys, [('G2d703bf8', 2)], res2)
            self.assertEqual(aus.MAX_GOODS_PER_WINDOW, 1)


    def test_1209_1510_cand1_c_over_10_caps_fdelta_at_2_across_modes(self):
        # Live bug 12/09 02:24~19:44: G08f8a849 (held=56, held_ab=2 -> c_over=54>=10) set bundle_q=2,
        # but add() _eff_cap=6 + fdelta(+4:5/11) boosted qty back to 6 every window.
        pc_items = {
            'G08f8a849': ['독도사랑 새청무 쌀 5kg / 26년산 햅쌀', 'food', 20900, 720, True, 14700, 10723.8, 5533, 6200],
            'G0746760c': ['동서 둥굴레차 50T 60g', 'food', 7900, 720, False, 3500, 2100.0, 2400, 2900],
        }
        deltas = {
            'G08f8a849': {'unmet': 5, 'demand': 11},
            'G0746760c': {'unmet': 4, 'demand': 9},
        }
        # 1a) diet refill: c_over=49>=10 must cap at 2 even with unmet=5; c_over=9 (<10) still boosts up to 6
        fc_diet = {
            'held_units': 123, 'held_skus': 27,
            'refill': [
                {'sku': 'G08f8a849', 'qty': 2, 'held': 51, 'held_ab': 2, 'net': 3414, 'sold_24h': 33},
                {'sku': 'G0746760c', 'qty': 2, 'held': 11, 'held_ab': 2, 'net': 950, 'sold_24h': 18},
            ],
        }
        p_diet = {p[0]: p for p in aus.build_buy_plan(fc_diet, {'margin_picks': []}, {}, pc_items, forum_deltas=deltas)}
        self.assertEqual(p_diet['G08f8a849'][1], 2, p_diet['G08f8a849'])
        self.assertEqual(p_diet['G0746760c'][1], 6, p_diet['G0746760c'])

        # 1b) diet refill with rq=1 and c_over=10: fdelta can boost 1 -> 2, never above 2
        fc_diet_rq1 = {
            'held_units': 100, 'held_skus': 25,
            'refill': [{'sku': 'G08f8a849', 'qty': 1, 'held': 12, 'held_ab': 2, 'net': 3414, 'sold_24h': 33}],
        }
        p_rq1 = {p[0]: p for p in aus.build_buy_plan(fc_diet_rq1, {'margin_picks': []}, {}, pc_items, forum_deltas=deltas)}
        self.assertEqual(p_rq1['G08f8a849'][1], 2, p_rq1['G08f8a849'])
        self.assertIn('+fdelta(+1:5/11)', p_rq1['G08f8a849'][3])

        # 1c) diet margin: c_over>=10 also capped at 2 under fdelta
        fc_diet_m = {'held_units': 123, 'held_skus': 27, 'refill': []}
        mp_over = {'margin_picks': [
            {'sku': 'G08f8a849', 'qty': 2, 'held': 56, 'held_ab': 2, 'net': 3414, 'paid_24h': 80, 'shelf_h': 720, 'cover': 4},
        ]}
        p_dm = {p[0]: p for p in aus.build_buy_plan(fc_diet_m, mp_over, {}, pc_items, forum_deltas=deltas)}
        self.assertEqual(p_dm['G08f8a849'][1], 2, p_dm['G08f8a849'])

        # 1d) lean and normal modes: when c_over>=10 remains on a SKU, fdelta must still not exceed 2
        for hu in (70, 52):
            fc_ln = {
                'held_units': hu, 'held_skus': 20,
                'refill': [{'sku': 'G08f8a849', 'qty': 2, 'held': 51, 'held_ab': 2, 'net': 3414, 'sold_24h': 33}],
            }
            p_ln = {p[0]: p for p in aus.build_buy_plan(fc_ln, {'margin_picks': []}, {}, pc_items, forum_deltas=deltas)}
            self.assertEqual(p_ln['G08f8a849'][1], 2, (hu, p_ln['G08f8a849']))

    def test_1209_1510_cand3_short_shelf_24h_asked_only_small_buy(self):
        # Live price_ceiling_data rows (12/09):
        # G5c96ee78 (실큰두부 300g 1팩, 24h): list=5000, ms=2959, mc=2531.5, sales=1031, supplied=1790, core A/B=4000/3750 (net +889>=800)
        # G7fb5d292 (실큰두부 300g 4팩, 24h): multi-pack, 0 sales -> MUST stay blocked
        # G013cad55 (실큰두부 300g 8팩, 24h): multi-pack, 0 sales -> MUST stay blocked
        # G82c2dc86 (자반고등어, 24h): sales=1356, net=457 (<800) -> MUST stay blocked
        # G045659e8 (손질 가자미, 24h): net=2117, sales=814 (<1000) -> MUST stay blocked
        pc_items = {
            'G5c96ee78': ['정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리', 'food', 5000, 24, False, 2959, 2531.5, 1031, 1790],
            'G7fb5d292': ['정식수입 사토노유키 실큰두부 300g 4팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리', 'food', 20000, 24, False, 17000, 11000.0, 2000, 2500],
            'G013cad55': ['정식수입 사토노유키 실큰두부 300g 8팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리', 'food', 37000, 24, False, 32000, 20000.0, 2000, 2500],
            'G82c2dc86': ['Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외', 'food', 9900, 24, False, 6075, 5142.0, 1356, 1663],
            'G045659e8': ['손질 가자미 특대 4~6미 1.4kg내외', 'food', 11500, 24, False, 8891.5, 6270.25, 814, 986],
            'G-sub24': ['초단기 도시락 300g 1팩', 'food', 6000, 18, False, 5000, 3000.0, 1500, 1800],
        }
        tofu_opt = {
            'sku': 'G5c96ee78',
            'name': '정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부',
            'pack': '1팩(300g)',
            'shelf_hours': 24,
            'we_hold': 0,
            'ours_7d': [28, 24, 5],
        }
        # 1) Allowed on asked when held==0 across diet, lean, normal; strictly capped at max_cap=2 even with forum_deltas & 5 customers!
        for hu in (120, 70, 30):
            fc_ok = {
                'held_units': hu, 'held_skus': 25, 'refill': [],
                'customer_asked_out_of_stock': [
                    {'asked': ['실큰두부 300g 한 팩'], 'customers': 5, 'small_pack_asked': True, 'buy_options': [dict(tofu_opt)]},
                ],
            }
            plan_ok = aus.build_buy_plan(fc_ok, {'margin_picks': []}, {}, pc_items,
                                         forum_deltas={'G5c96ee78': {'unmet': 6, 'demand': 10}})
            self.assertEqual([(p[0], p[1], p[2]) for p in plan_ok], [('G5c96ee78', 2, 'asked')], (hu, plan_ok))

        # 2) Single customer without forum_deltas buys qty=1 (min(2, custs))
        fc_one = {
            'held_units': 120, 'held_skus': 25, 'refill': [],
            'customer_asked_out_of_stock': [
                {'asked': ['정식수입 사토노유키 실큰두부 300g'], 'customers': 1, 'buy_options': [dict(tofu_opt)]},
            ],
        }
        plan_one = aus.build_buy_plan(fc_one, {'margin_picks': []}, {}, pc_items)
        self.assertEqual([(p[0], p[1], p[2]) for p in plan_one], [('G5c96ee78', 1, 'asked')], plan_one)

        # 3) NEVER allowed in refill, margin, missed, or due (sh < 48 block stays intact!)
        fc_non_ask = {
            'held_units': 30, 'held_skus': 15,
            'refill': [{'sku': 'G5c96ee78', 'qty': 2, 'held': 0, 'net': 1200, 'sold_24h': 20}],
            'missed_demand': [{'sku': 'G5c96ee78', 'src': 'survey', 'by': 10, 'net': 1200}],
        }
        mp_non_ask = {'margin_picks': [
            {'sku': 'G5c96ee78', 'qty': 2, 'held': 0, 'held_ab': 0, 'net': 1200, 'paid_24h': 80, 'shelf_h': 24, 'cover': 2},
        ]}
        due_non_ask = {'buy': [{'sku': 'G5c96ee78', 'qty': 2}]}
        self.assertEqual(aus.build_buy_plan(fc_non_ask, mp_non_ask, due_non_ask, pc_items), [])

        # 4) Blocked when held > 0 (we_hold=1, entry['held'], or held_skus={'G5c96ee78'}), or bad history, or endgame t36
        fc_held_opt = {
            'held_units': 30, 'held_skus': 15, 'refill': [],
            'customer_asked_out_of_stock': [
                {'asked': ['실큰두부 300g'], 'customers': 2, 'buy_options': [dict(tofu_opt, we_hold=1)]},
            ],
        }
        self.assertEqual(aus.build_buy_plan(fc_held_opt, {'margin_picks': []}, {}, pc_items), [])
        self.assertEqual(aus.build_buy_plan(fc_one, {'margin_picks': []}, {}, pc_items, held_skus={'G5c96ee78'}), [])
        self.assertEqual(aus.build_buy_plan(fc_one, {'margin_picks': []}, {}, pc_items,
                                            ours_7d_map={'G5c96ee78': [10, 4, 6]}), [])
        self.assertEqual(aus.build_buy_plan(fc_one, {'margin_picks': []}, {}, pc_items, endgame_stage='t36'), [])

        # 5) Multi-packs (G7fb5d292 4팩, G013cad55 8팩), low-net (G82c2dc86), low-sales (G045659e8), <24h (G-sub24) all blocked
        fc_rejects = {
            'held_units': 30, 'held_skus': 15, 'refill': [],
            'customer_asked_out_of_stock': [
                {'asked': ['실큰두부 4팩'], 'customers': 3,
                 'buy_options': [{'sku': 'G7fb5d292', 'name': pc_items['G7fb5d292'][0], 'pack': '4팩'}]},
                {'asked': ['실큰두부 8팩'], 'customers': 3,
                 'buy_options': [{'sku': 'G013cad55', 'name': pc_items['G013cad55'][0], 'pack': '8팩'}]},
                {'asked': ['자반고등어'], 'customers': 3,
                 'buy_options': [{'sku': 'G82c2dc86', 'name': pc_items['G82c2dc86'][0], 'pack': '800g'}]},
                {'asked': ['가자미'], 'customers': 3,
                 'buy_options': [{'sku': 'G045659e8', 'name': pc_items['G045659e8'][0], 'pack': '1.4kg'}]},
                {'asked': ['도시락'], 'customers': 3,
                 'buy_options': [{'sku': 'G-sub24', 'name': pc_items['G-sub24'][0], 'pack': '1팩'}]},
            ],
        }
        self.assertEqual(aus.build_buy_plan(fc_rejects, {'margin_picks': []}, {}, pc_items), [])


    # 12/10 12:10 cand1: in diet, a sold-out core staple (CORE_BUNDLE_SPECS, held 0) customers ask for is bought before
    # refills of core staples we still hold (2-SKU window used to fill up with rice/pork while 둥굴레차 stayed sold out).
    OOS_PC = {
        'G0746760c': ['동서 둥굴레차 50T 60g', 'food', 4580, 720, False, 2759.0, 2265.3, 2146, 3384],
        'G08f8a849': ['독도사랑 새청무 쌀 5kg', 'food', 20900, 720, True, 14700, 10723.8, 3450, 5533],
        'G6e208aec': ['[도드람한돈] 생 삼겹살 구이용 500g', 'food', 15000, 720, False, 9499.5, 7470.0, 427, 737],
        'G-barley': ['국산 보리차 티백 50T', 'food', 5000, 720, True, 4200, 2500, 900, 1200],
    }
    TEA_ASK = {'asked': ['동서 둥굴레차 50T', '동서 둥굴레차 50T 60g'], 'customers': 5, 'held': None,
               'buy_options': [{'sku': 'G0746760c', 'name': '동서 둥굴레차 50T 60g', 'pack': '50T', 'we_hold': 0}]}
    BARLEY_ASK = {'asked': ['보리차 티백'], 'customers': 3, 'held': None,
                  'buy_options': [{'sku': 'G-barley', 'name': '국산 보리차 티백 50T', 'pack': '50T', 'we_hold': 0}]}
    OOS_REFILL = [
        {'sku': 'G08f8a849', 'qty': 2, 'held': 52, 'held_ab': 2, 'net': 3405, 'sold_24h': 20},
        {'sku': 'G6e208aec', 'qty': 2, 'held': 14, 'held_ab': 0, 'net': 1520, 'sold_24h': 6},
    ]

    def test_diet_sold_out_core_ask_goes_before_core_refills(self):
        fc = {'held_units': 125, 'held_skus': 21, 'refill': [dict(r) for r in self.OOS_REFILL],
              'customer_asked_out_of_stock': [dict(self.TEA_ASK)]}
        self.assertEqual(aus.inventory_mode(fc), 'diet')
        plan = aus.build_buy_plan(fc, {'margin_picks': []}, {}, self.OOS_PC)
        self.assertEqual(plan[0], ('G0746760c', 5, 'asked', 'diet_core_oos_asked(5)'), plan)
        self.assertEqual([p[0] for p in plan], ['G0746760c', 'G08f8a849', 'G6e208aec'], plan)
        self.assertEqual(sum(1 for p in plan if p[0] == 'G0746760c'), 1, plan)
        # the 2-SKU diet window now buys the sold-out tea first
        now = 1_800_000_000.0
        buys = []
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ops').mkdir(); (Path(d) / 'logs').mkdir()
            (Path(d) / 'ops/price_ceiling_data.json').write_text(json.dumps({'items': self.OOS_PC}), encoding='utf-8')
            def handle(name, args):
                if name == 'food_candidates' and args.get('margin'):
                    return {'margin_picks': []}
                if name == 'food_candidates':
                    return dict(fc, restock={'open': True, 'opens_at': int(now - 5), 'closes_at': int(now + 175)})
                if name == 'buy_food_lot':
                    buys.append((args['sku'], args['qty']))
                    return {'ok': True, 'sku': args['sku'], 'qty': args['qty'], 'total': 10000, 'name': args['sku']}
                return {'ok': True}
            res = aus.run_auto_supply(d, FakeToolbox(handle), now_fn=lambda: now, sleep_fn=lambda s: None,
                                      update_forum_fn=lambda _: {'ok': True, 'cached': 10})
            self.assertEqual(res['inv_mode'], 'diet')
            self.assertEqual(buys[0], ('G0746760c', 5), buys)
            self.assertEqual(len(buys), 2, buys)

    def test_diet_non_core_or_held_asks_keep_their_order(self):
        # non-core sold-out ask stays after the refills (unchanged diet order)
        fc = {'held_units': 125, 'held_skus': 21, 'refill': [dict(r) for r in self.OOS_REFILL],
              'customer_asked_out_of_stock': [dict(self.BARLEY_ASK)]}
        plan = aus.build_buy_plan(fc, {'margin_picks': []}, {}, self.OOS_PC)
        self.assertEqual([(p[0], p[2], p[3]) for p in plan],
                         [('G08f8a849', 'refill', 'core_bundle_refill(net=3405)'),
                          ('G6e208aec', 'refill', 'core_bundle_refill(net=1520)'),
                          ('G-barley', 'asked', 'diet_asked(3)')], plan)
        # core + non-core asks: only the core one moves up, the non-core one keeps its place after the refills
        fc2 = dict(fc, customer_asked_out_of_stock=[dict(self.BARLEY_ASK), dict(self.TEA_ASK)])
        plan2 = aus.build_buy_plan(fc2, {'margin_picks': []}, {}, self.OOS_PC)
        self.assertEqual([(p[0], p[3]) for p in plan2],
                         [('G0746760c', 'diet_core_oos_asked(5)'), ('G08f8a849', 'core_bundle_refill(net=3405)'),
                          ('G6e208aec', 'core_bundle_refill(net=1520)'), ('G-barley', 'diet_asked(3)')], plan2)
        # a core SKU we still hold (refill row held > 0, or option we_hold > 0) is not moved up
        fc3 = dict(fc, refill=[dict(r) for r in self.OOS_REFILL] + [
            {'sku': 'G0746760c', 'qty': 1, 'held': 2, 'held_ab': 2, 'net': 50, 'sold_24h': 30}],
            customer_asked_out_of_stock=[dict(self.TEA_ASK)])
        plan3 = aus.build_buy_plan(fc3, {'margin_picks': []}, {}, self.OOS_PC)
        self.assertNotIn('diet_core_oos_asked(5)', [p[3] for p in plan3], plan3)
        self.assertEqual(plan3[0][0], 'G08f8a849', plan3)
        held_opt = dict(self.TEA_ASK, buy_options=[dict(self.TEA_ASK['buy_options'][0], we_hold=1)])
        plan4 = aus.build_buy_plan(dict(fc, customer_asked_out_of_stock=[held_opt]), {'margin_picks': []}, {}, self.OOS_PC)
        self.assertEqual([p[0] for p in plan4], ['G08f8a849', 'G6e208aec'], plan4)

    def test_normal_and_lean_plans_ignore_core_oos_prepass(self):
        for units, mode in ((40, 'normal'), (70, 'lean')):
            fc = {'held_units': units, 'held_skus': 21, 'refill': [dict(r) for r in self.OOS_REFILL],
                  'customer_asked_out_of_stock': [dict(self.BARLEY_ASK), dict(self.TEA_ASK)]}
            self.assertEqual(aus.inventory_mode(fc), mode)
            plan = aus.build_buy_plan(fc, {'margin_picks': []}, {}, self.OOS_PC)
            reasons = [p[3] for p in plan]
            self.assertFalse(any(r.startswith('diet_') for r in reasons), (mode, plan))
            self.assertEqual(plan[0][0], 'G08f8a849', (mode, plan))
            self.assertEqual([p[0] for p in plan if p[2] == 'asked'], ['G-barley', 'G0746760c'], (mode, plan))

    def test_replay_1210_food_candidates_puts_sold_out_tea_first(self):
        # verbatim food_candidates results from logs/decisions.jsonl, 2026-12-10 11:04:33 and 11:22:35 KST
        data = json.loads((HERE / 'test_auto_supply_replay_1210.json').read_text(encoding='utf-8'))
        pc_items = data['pc_items']
        for when in ('11:04:33', '11:22:35'):
            w = data['windows'][when]
            self.assertEqual(aus.inventory_mode(w['fc']), 'diet', when)
            plan = aus.build_buy_plan(w['fc'], w['mp'], {}, pc_items)
            self.assertEqual(plan[0][:3], ('G0746760c', 5, 'asked'), (when, plan))
            self.assertEqual(plan[0][3], 'diet_core_oos_asked(5)', (when, plan))
            self.assertEqual(sum(1 for p in plan if p[0] == 'G0746760c'), 1, (when, plan))


if __name__ == '__main__':
    unittest.main()
