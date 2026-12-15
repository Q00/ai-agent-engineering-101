from market_case import MarketCase


class RestartTests(MarketCase):
    def setUp(self):
        super().setUp()
        self.prepare()

    def assert_effects(self, legs, settled, state):
        payments = self.rows("market.db", "SELECT leg, hash FROM transfers ORDER BY rowid")
        self.assertEqual([leg for leg, _ in payments], legs)
        self.assertEqual(len({h for _, h in payments}), len(legs))
        expected_wallet = 500_000 - sum({"goods": 100_620, "fee": 2_036}[leg] for leg in legs)
        self.assertEqual(self.rows("market.db", "SELECT wallet, seller_credits, (SELECT count(*) FROM units) FROM balances"),
                         [(expected_wallet, 100_620 if settled else 0, 0 if settled else 1)])
        evidence = self.rows("market.db", "SELECT order_id, goods, fee FROM settlements")
        self.assertEqual(evidence, [("order-1", payments[0][1], payments[1][1])] if settled else [])
        self.assertEqual(self.rows("agent.db", "SELECT state FROM orders"), [(state,)])

    def recover_and_replay(self):
        for _ in range(2):
            self.launch()
            self.assert_effects(["goods", "fee"], True, "complete")

    def test_settled_but_reply_lost(self):
        self.launch("settled_before_reply", 86)
        self.assert_effects(["goods", "fee"], True, "open")
        self.recover_and_replay()

    def test_goods_paid_fee_not_started(self):
        self.launch("goods_after_hash", 86)
        self.assert_effects(["goods"], False, "open")
        self.recover_and_replay()

    def test_payment_sent_but_hash_lost(self):
        self.launch("goods_before_hash", 86)
        self.assert_effects(["goods"], False, "open")
        for _ in range(2):
            self.launch()
            self.assert_effects(["goods"], False, "needs_review")

    def test_503_before_market_commit(self):
        self.launch("503_before_commit", 75)
        self.assert_effects(["goods", "fee"], False, "open")
        self.recover_and_replay()

    def test_fee_sent_but_hash_lost(self):
        self.launch("fee_before_hash", 86)
        self.assert_effects(["goods", "fee"], False, "open")
        self.assertEqual(self.rows("agent.db", "SELECT leg FROM intent WHERE hash IS NULL"), [("fee",)])
        for _ in range(2):
            self.launch()
            self.assert_effects(["goods", "fee"], False, "needs_review")
