import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
import unittest
from unittest.mock import Mock, patch

from promotion_watch import restock_prompt
from shop.assortment import assortment_plan, assortment_quote_terms, fill_open_window, register_assortment_arrival
from shop.opportunity import InquirySignal


class AssortmentTests(unittest.TestCase):
    def test_exact_buyer_request_can_prioritize_a_sku_with_older_comparables(self):
        sku = "Gab7c8b3d"
        catalog = [{"sku": sku, "name": "한계란 유정란 20구", "kind": "food", "list_price": 9000}]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        ledger = [{"seq": i, "ts": 1500, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": n, "grade": "B", "amount": 7000}}
                  for i, n in enumerate(("east", "west", "east"), 1)]
        signal = InquirySignal("case", "4", sku, 1, 6200, 7200, 7000, 7200)
        params = dict(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=7001)
        self.assertEqual(assortment_plan(**params), [])
        choice, = assortment_plan(**params, inquiries=[signal])
        self.assertEqual(choice["request_price_ceiling"], {"B": 6200})
        self.assertEqual(choice["direct_requests"], 1)
        self.assertEqual(assortment_plan(**dict(params, now=7200), inquiries=[signal]), [])

    def test_new_skus_need_velocity_and_shelf_life_and_stock_has_a_ceiling(self):
        skus = {"G00000011": ("계란 20구", 96), "G00000012": ("손질 가자미", 24), "G00000013": ("두유 190ml", 96)}
        catalog = [{"sku": sku, "name": name, "kind": "food", "list_price": 9000, "shelf_hours": hours}
                   for sku, (name, hours) in skus.items()]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        sales = {"G00000011": 4, "G00000012": 4, "G00000013": 1}      # last-hour rival sales
        ledger = [{"seq": 100 * index + i, "ts": 990, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": ("east", "west")[i % 2], "grade": "B", "amount": 6500}}
                  for index, (sku, count) in enumerate(sales.items(), 1) for i in range(max(3, count))
                  if i < count or count >= 3]
        args = dict(catalog=catalog, ledger=ledger, posts=[], own_shop="own", now=1000)
        chosen = {row["sku"] for row in assortment_plan(shops=shops, **args)}
        self.assertIn("G00000011", chosen)          # moves and keeps
        self.assertNotIn("G00000012", chosen)       # 24 h food we never sold
        self.assertNotIn("G00000013", chosen)       # one sale an hour is not enough for a new SKU
        full = [dict(shops[0], stock={"G99999999": 24}), *shops[1:]]
        self.assertEqual(assortment_plan(shops=full, **args), [])   # soft cap: nothing new
        packed = [dict(shops[0], stock={"G99999999": 40}), *shops[1:]]
        self.assertEqual(assortment_plan(shops=packed, **args), [])  # hard cap

    def test_a_c_grade_draw_of_a_proven_seller_with_a_day_left_is_bought(self):
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": 1000, "target_price": 3500, "proven": True,
                     "comparisons": {"B": {"grade": "B", "lowest": 3301, "median": 3500, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "C", "list_price": 5500, "cost": 2000}
        calc = {"inventory": {"round": 4, "balance": 4_000_000, "units": []}, "now": 1020,
                "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}}
        quote = lambda expires: {"status": 402, "observed_at": 1010,
                                 "body": {"total": 2100, "goods": 2000, "units": [dict(unit, expires_at=expires)]}}
        self.assertIsNotNone(assortment_quote_terms(candidate, quote(1020 + 30 * 3600), **calc))
        self.assertIsNone(assortment_quote_terms(candidate, quote(1020 + 10 * 3600), **calc))       # too little left
        self.assertIsNone(assortment_quote_terms(dict(candidate, proven=False), quote(1020 + 30 * 3600), **calc))

    def test_proven_sellers_are_replenished_even_at_the_stock_ceiling(self):
        sku = "G00000031"
        catalog = [{"sku": sku, "name": "한계란 20구", "kind": "food", "list_price": 12900, "shelf_hours": 96}]
        shops = [{"name": "own", "url": "https://now.invalid", "stock": {"G99999999": 45}},
                 *({"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("east", "west"))]
        ledger = [{"seq": i, "ts": 990, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": ("east", "west")[i % 2], "grade": "B", "amount": 9000}} for i in range(1, 5)]
        args = dict(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=1000)
        self.assertEqual(assortment_plan(**args), [])               # at the ceiling, an unproven SKU waits
        # we sold it today under an earlier tunnel URL: the dashboard's record by name makes it a proven seller
        with patch("shop.assortment.live.own_sold", return_value={sku: 5}):
            self.assertEqual([row["sku"] for row in assortment_plan(**args)], [sku])

    def test_days_of_cover_gate_new_skus_not_proven_sellers(self):
        skus = ("G00000041", "G00000042")
        catalog = [{"sku": s, "name": n, "kind": "food", "list_price": 9000, "shelf_hours": 96}
                   for s, n in zip(skus, ("계란 20구", "총각김치 2kg"))]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        ledger = [{"seq": 10 * k + i, "ts": 990, "round": 4, "kind": "settle",
                   "data": {"sku": s, "shop": ("east", "west")[i % 2], "grade": "B", "amount": 6500}}
                  for k, s in enumerate(skus, 1) for i in range(1, 6)]
        args = dict(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=1000)
        with patch("shop.assortment.live.cover_days", return_value=0.4), \
                patch("shop.assortment.live.market_share", return_value=0.05):
            self.assertEqual({r["sku"] for r in assortment_plan(**args)}, set(skus))
        with patch("shop.assortment.live.cover_days", return_value=2.0), \
                patch("shop.assortment.live.own_sold", return_value={skus[0]: 3}):
            self.assertEqual([r["sku"] for r in assortment_plan(**args)], [skus[0]])   # only what we sell
        # 12/3 audit (0 of 88 promised customers came back for the item): a promise is no longer bought like a
        # request; it gets no priority over what the market says
        with patch("shop.assortment.live.cover_days", return_value=1.2), \
                patch("shop.assortment.live.preorders", return_value={skus[1]: 990}):
            plan = assortment_plan(**args)
        self.assertTrue(all(row["priority"] == 0 for row in plan))

    def test_an_a_grade_draw_of_a_best_seller_is_bought_on_the_b_price(self):
        # 12/2: eggs were out 10 h; every fresh (A) draw was refused for lacking an A-grade comparable, and C draws
        # for lacking a forum-requested grade
        from shop.assortment import assortment_quote_terms
        now = 10_000
        candidate = {"sku": "Gab7c8b3d", "quantity": 1, "observed_at": now, "target_price": 8385, "stock_target": 3,
                     "priority": 1, "direct_requests": 0, "proven": True, "request_grades": ("B",),
                     "request_price_ceiling": {"B": 8385}, "grade_prices": {"B": 7965},
                     "comparisons": {"B": {"grade": "B", "lowest": 7592, "median": 8385}}}
        chain = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 0}
        for grade in ("A", "C"):
            quote = {"status": 402, "observed_at": now, "body": {"total": 6430, "goods": 6430, "units": [
                {"sku": "Gab7c8b3d", "unit": "u1", "grade": grade, "cost": 6430, "list_price": 12900,
                 "expires_at": now + 90 * 3600}]}}
            terms = assortment_quote_terms(candidate, quote, inventory={"round": 4, "balance": 5_000_000, "units": []},
                                           chain=chain, now=now)
            self.assertIsNotNone(terms, grade)
        direct = dict(candidate, direct_requests=1)                  # a customer asked us for B directly: keep it
        quote["body"]["units"][0]["grade"] = "C"
        diagnostic = {}
        self.assertIsNone(assortment_quote_terms(direct, quote, inventory={"round": 4, "balance": 5_000_000, "units": []},
                                                 chain=chain, now=now, diagnostic=diagnostic))
        self.assertEqual(diagnostic["reason"], "no_request_for_grade")

    def test_village_calendar_moves_the_stock_caps(self):
        from shop import assortment
        with patch("shop.assortment.live.calendar", return_value={"payday": True}):
            self.assertEqual(assortment.stock_caps(), (36, 60))
        with patch("shop.assortment.live.calendar", return_value={"weather": "비"}):
            self.assertEqual(assortment.stock_caps(), (18, 30))
        with patch("shop.assortment.live.calendar", return_value={}):
            self.assertEqual(assortment.stock_caps(), (24, 40))

    def test_village_need_lets_a_long_lived_untried_sku_in(self):
        catalog = [{"sku": "G00000021", "name": "크리넥스 화장지 24롤", "kind": "goods", "list_price": 20000,
                    "shelf_hours": None, "category": "생활용품"}]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        ledger = [{"seq": i, "ts": 990, "round": 4, "kind": "settle",
                   "data": {"sku": "G00000021", "shop": ("east", "west")[i % 2], "grade": "A", "amount": 15000}}
                  for i in range(1, 2)]                       # one sale in the hour: too few on its own
        args = dict(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=1000)
        self.assertEqual(assortment_plan(**args), [])
        needs = {"생활용품": {"weight": 0.3, "words": ["화장지", "휴지", "세제"]}}
        with patch("shop.assortment.live.needs", return_value=needs):
            plan = assortment_plan(**args)
        self.assertEqual([row["sku"] for row in plan], ["G00000021"])

    def test_surge_reorders_comparable_candidates_before_requesting_a_quote(self):
        skus = ("G00000001", "G00000002")
        catalog = [{"sku": sku, "name": name, "kind": "food", "list_price": 9000}
                   for sku, name in zip(skus, ("유정란 계란 20구", "연두부 300g"))]
        shops = [{"name": name, "url": f"https://{name}.invalid", "stock": {}} for name in ("own", "east", "west")]
        ledger = [{"seq": 10 * idx + i, "ts": 995, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": shop, "grade": "B", "amount": 7000}}
                  for idx, sku in enumerate(skus, 1)
                  for i, shop in enumerate(("east", "west", "east"), 1)]
        args = dict(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=1000)
        self.assertEqual(assortment_plan(**args)[0]["sku"], skus[0])
        self.assertEqual(assortment_plan(**args, surge=[{"sku": skus[0], "factor": 1.5}])[0]["sku"], skus[1])
    def test_cost_and_grade_are_checked_on_the_drawn_quote(self):
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": 1000, "target_price": 3500,
                     "comparisons": {"B": {"grade": "B", "lowest": 3301, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "B", "list_price": 5500, "cost": 2400, "expires_at": 24000}
        body = {"total": 2550, "goods": 2400, "units": [unit]}
        quote = {"status": 402, "body": body, "observed_at": 1010}
        inventory = {"round": 4, "balance": 4_000_000, "units": []}
        chain = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}
        calc = {"inventory": inventory, "chain": chain, "now": 1020}
        # The market's lowest (3,301) is below 0.70 of list, so the list floor (3,850) sets the price.
        self.assertEqual(assortment_quote_terms(candidate, quote, **calc)["price"], 5500 * 70 // 100)
        low_stock = dict(inventory, units=[dict(unit, unit="unit-b"), dict(unit, unit="unit-c")])
        restock = dict(candidate, stock_target=3)
        self.assertIsNotNone(assortment_quote_terms(restock, quote, **dict(calc, inventory=low_stock)))
        stocked = dict(low_stock, units=[*low_stock["units"], dict(unit, unit="unit-d")])
        self.assertIsNone(assortment_quote_terms(restock, quote, **dict(calc, inventory=stocked)))
        self.assertIsNone(assortment_quote_terms(candidate, quote, previously_committed=39000, **calc))
        self.assertIsNone(assortment_quote_terms(candidate, dict(quote, body=dict(body, total=4000)), **calc))
        self.assertIsNone(assortment_quote_terms(candidate, dict(quote, body=dict(body, units=[dict(unit, grade="C")])), **calc))
        self.assertIsNone(assortment_quote_terms(candidate, dict(quote, body=dict(body, units=[dict(unit, expires_at=8000)])), **calc))

    def test_raise_initial_price_only_inside_the_grade_median_and_log_margin_rejections(self):
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": 1000, "target_price": 3500,
                     "grade_prices": {"B": 3325},
                     "comparisons": {"B": {"grade": "B", "lowest": 3000, "median": 3500, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "B", "list_price": 5500, "cost": 2850, "expires_at": 24000}
        quote = {"status": 402, "observed_at": 1010, "body": {"total": 2950, "goods": 2850, "units": [unit]}}
        order = {"inventory": {"round": 4, "balance": 4_000_000, "units": []}, "now": 1020,
                 "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}}
        with patch.dict("shop.live.KNOB_DEFAULTS", {"min_unit_profit": 0}):   # about the price, not the profit floor
            terms = assortment_quote_terms(candidate, quote, **order)
        self.assertGreater(terms["price"], candidate["grade_prices"]["B"])
        self.assertLessEqual(terms["price"], max(candidate["comparisons"]["B"]["median"], 5500 * 70 // 100))
        store = Mock()
        store.operation_status.return_value = "settled"
        store.memory.return_value = []
        store.observe.return_value = True
        self.assertTrue(register_assortment_arrival(
            store, {"body": {"quote": "proof"}}, terms, **dict(order, inventory=dict(order["inventory"], units=[unit]))
        ))
        self.assertEqual(store.observe.call_args.args[-1]["price"], terms["price"])
        failure = {}
        self.assertIsNone(assortment_quote_terms(candidate, dict(quote, body=dict(quote["body"], total=3700)),
                                                  diagnostic=failure, **order))
        self.assertEqual(failure["reason"], "no_margin_at_market_price")

    def test_assortment_uses_distinct_household_needs_and_excludes_held_stock(self):
        names = {"G000a": "유정란 계란", "G000b": "특란 계란", "G000c": "총각김치", "G000d": "콩나물"}
        catalog = [{"sku": sku, "name": name, "kind": "food", "list_price": 5500} for sku, name in names.items()]
        shops = [{"name": shop, "url": f"https://{shop}.invalid", "stock": stock} for shop, stock in
                 (("own", {"G000d": 1}), ("east", {}), ("west", {}), ("south", {}))]
        ledger = [{"seq": index * 3 + i + 1, "ts": 995, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": shop, "grade": "B", "amount": 3300}}
                  for index, sku in enumerate(names) for i, shop in enumerate(("east", "west", "east"))]
        wanted = {"role": "buyer", "round": 4, "author": "customer", "ts": 997, "id": 31,
                  "text": "총각김치를 못 구했습니다."}
        plan = assortment_plan(catalog=catalog, shops=shops, ledger=ledger, posts=[wanted],
                               own_shop="own", now=1000)
        self.assertEqual([row["sku"] for row in plan], ["G000c", "G000a"])
        self.assertEqual(plan[0]["forum_requests"], 1)
        latest = [*ledger, {"seq": 20, "ts": 998, "round": 4, "kind": "settle",
                           "data": {"sku": "G000d", "shop": "south", "grade": "B", "amount": 3300}}]
        rival_only = assortment_plan(catalog=catalog, shops=shops, ledger=latest, posts=[wanted],
                                      own_shop="own", now=1000)
        # 12/3 cash plan: a mover is held at what sells before the next windows (2 h); rivals' four sales an hour at
        # our share is well under one unit, and the one we hold covers it (was: a second unit)
        self.assertNotIn("G000d", [row["sku"] for row in rival_only])
        latest.append({"seq": 21, "ts": 999, "round": 4, "kind": "settle",
                       "data": {"sku": "G000d", "shop": "https://own.invalid/", "grade": "B", "amount": 3300}})
        refilled = assortment_plan(catalog=catalog, shops=shops, ledger=latest, posts=[wanted],
                                   own_shop="own", now=1000)
        # one on hand already covers the next two hours: no second unit (was 2 under the 12 h target)
        self.assertNotIn("G000d", [row["sku"] for row in refilled])

    def test_window_dispatch_requires_fresh_open_and_one_signal_per_window(self):
        window = {"round": 4, "now": 101, "opens_at": 100, "closes_at": 280, "open": True}
        self.assertIn("fill_assortment", restock_prompt(window, 0))
        self.assertIsNone(restock_prompt(window, 100))
        self.assertIsNone(restock_prompt(dict(window, open=False), 0))
        self.assertIsNone(restock_prompt(dict(window, now=251), 0))

    def test_window_fill_stops_after_uncertain_payment(self):
        window = {"round": 4, "now": 1010, "opens_at": 1000, "closes_at": 1180, "open": True}
        store = Mock()
        store.pending_supply_operation.return_value = None
        quote = Mock(return_value={"status": 402, "body": {}})
        pay = Mock(return_value={"ok": False, "status": 503})
        callbacks = {"shop": "fixture", "window": lambda: window, "quote": quote, "pay": pay,
                     "inventory": lambda: {}, "chain": lambda: {"from_round": 4}}
        with patch("shop.assortment.time.time", return_value=1010), patch(
            "shop.assortment.assortment_quote_terms", return_value={"total": 1000}
        ):
            result = fill_open_window([{"sku": "G1", "quantity": 1}, {"sku": "G2", "quantity": 1}], store, **callbacks)
        self.assertEqual(result["action"], "payment_not_confirmed")
        quote.assert_called_once_with("G1", 1)
        pay.assert_called_once()
        store.finish_work.assert_not_called()

    def test_transient_quote_read_failure_releases_the_window_before_any_payment(self):
        window = {"round": 4, "now": 1010, "opens_at": 1000, "closes_at": 1180, "open": True}
        store = Mock()
        store.pending_supply_operation.return_value = None
        store.claim_work.return_value = "owner"
        payment = Mock()
        with patch("shop.assortment.time.time", return_value=1010):
            result = fill_open_window([{"sku": "G1", "quantity": 1}], store, shop="fixture",
                                      window=lambda: window, quote=lambda *_: {"status": 503},
                                      pay=payment, inventory=Mock(), chain=lambda: {"from_round": 4})
        self.assertEqual(result["action"], "quote_service_unavailable")
        store.finish_work.assert_called_once_with("4", "restock", "fixture:1000", "owner", 1010)
        payment.assert_not_called()

    def test_reconciled_supply_can_retry_the_same_open_window(self):
        window = {"round": 4, "now": 1010, "opens_at": 1000, "closes_at": 1180, "open": True}
        store = Mock()
        store.pending_supply_operation.side_effect = ["supply:unknown", None]
        store.observation.return_value = None
        quote = Mock(return_value={"status": 404})
        callbacks = {"shop": "fixture", "window": lambda: window, "quote": quote, "pay": Mock(),
                     "inventory": lambda: {}, "chain": lambda: {"from_round": 4}}
        with patch("shop.assortment.time.time", return_value=1010):
            blocked = fill_open_window([], store, **callbacks)
            self.assertEqual((blocked["action"], blocked["operation_id"], blocked["reason"]),
                             ("pending_supply", "supply:unknown", "transfer_hash_unknown"))
            store.claim_work.assert_not_called()
            result = fill_open_window([{"sku": "G1", "quantity": 1}], store, **callbacks)
        self.assertEqual(result["checked"], [{"sku": "G1", "action": "quote_unavailable"}])
        store.claim_work.assert_called_once()

    def test_old_dispatch_does_not_plan_or_quote_in_a_new_window(self):
        window = {"round": 4, "now": 2010, "opens_at": 2000, "closes_at": 2180, "open": True}
        store, plan, quote = Mock(), Mock(), Mock()
        with patch("shop.assortment.time.time", return_value=2010):
            self.assertEqual(fill_open_window(plan, store, shop="fixture", expected_open=1000,
                                              window=lambda: window, quote=quote, pay=Mock(),
                                              inventory=Mock(), chain=Mock()), {"action": "closed"})
        plan.assert_not_called()
        quote.assert_not_called()
        store.claim_work.assert_not_called()
