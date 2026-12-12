import copy
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import negotiate as n  # noqa: E402
from negotiate import NegotiationError  # noqa: E402

FILE = ROOT / "scenarios.json"


def scenario(**changes):
    base = {"buyer": "구매자", "seller": "상점", "item": "두부", "quantity": 2,
            "max_rounds": 10,
            "buyer_agent": {"first": 3000, "highest": 4500, "step": 300},
            "seller_agent": {"first": 5000, "lowest": 3500, "step": 300}}
    for path, value in changes.items():
        node, _, name = path.rpartition("__")
        (base[node] if node else base)[name] = value
    return base


class Base(unittest.TestCase):
    def refused(self, reason, function, *args):
        with self.assertRaises(NegotiationError) as caught:
            function(*args)
        self.assertIn(reason, str(caught.exception))


class NegotiateTest(Base):
    def test_deal(self):
        agreement, messages = n.negotiate(scenario())
        self.assertEqual(agreement["unit_price"], 4100)
        self.assertEqual(agreement["total"], 8200)
        self.assertEqual(agreement["parties"],
                         {"buyer": "구매자", "seller": "상점"})
        self.assertEqual(agreement["messages"], messages)
        self.assertEqual([m["kind"] for m in messages],
                         ["offer"] + ["counter"] * 7 + ["accept"])
        self.assertEqual([m["unit_price"] for m in messages],
                         [3000, 5000, 3300, 4700, 3600, 4400, 3900, 4100,
                          4100])

    def test_seller_accepts(self):
        agreement, messages = n.negotiate(scenario(buyer_agent__first=4500,
                                                   seller_agent__first=4400))
        self.assertEqual(agreement["unit_price"], 4500)
        self.assertEqual((messages[-1]["from"], len(messages)), ("seller", 2))

    def test_deterministic(self):
        for name in json.loads(FILE.read_text(encoding="utf-8")):
            s = n.load_scenario(FILE, name)
            kept = copy.deepcopy(s)
            self.assertEqual(n.negotiate(s), n.negotiate(copy.deepcopy(s)))
            self.assertEqual(s, kept)

    def test_scenario_file_outcomes(self):
        totals = {}
        for name in json.loads(FILE.read_text(encoding="utf-8")):
            agreement, _ = n.negotiate(n.load_scenario(FILE, name))
            totals[name] = agreement and agreement["total"]
        self.assertEqual(totals, {"auto": 12300, "confirm": 44000,
                                  "untrusted": 4100, "blocked": 4100,
                                  "nodeal": None})

    def test_no_deal_when_limits_do_not_meet(self):
        agreement, messages = n.negotiate(scenario(buyer_agent__highest=3400))
        self.assertIsNone(agreement)
        self.assertEqual(messages[-1]["kind"], "end")

    def test_no_deal_when_rounds_run_out(self):
        agreement, messages = n.negotiate(scenario(max_rounds=3))
        self.assertIsNone(agreement)
        self.assertEqual(len(messages), 6)

    def test_limits_are_never_crossed(self):
        deals = 0
        for highest in range(3000, 5200, 130):
            for lowest in range(2500, 5000, 170):
                for step in (1, 70, 300, 5000):
                    s = scenario(buyer_agent__highest=highest,
                                 seller_agent__lowest=lowest,
                                 buyer_agent__step=step,
                                 seller_agent__step=step, max_rounds=40)
                    agreement, messages = n.negotiate(s)
                    for m in messages:
                        if m["from"] == "buyer":
                            self.assertLessEqual(m["unit_price"], highest)
                        else:
                            self.assertGreaterEqual(m["unit_price"], lowest)
                    if agreement:
                        deals += 1
                        self.assertTrue(
                            lowest <= agreement["unit_price"] <= highest)
        self.assertGreater(deals, 100)

    def test_limits_that_meet_make_a_deal(self):
        for price in (3000, 3700, 5000):
            s = scenario(buyer_agent__highest=price,
                         seller_agent__lowest=price, max_rounds=40)
            self.assertEqual(n.negotiate(s)[0]["unit_price"], price)

    def test_limit_privacy(self):
        buyer = n.BuyerAgent(3000, 4500, 300, 2)
        seller = n.SellerAgent(5000, 3500, 300, 2)
        self.assertNotIn(3500, vars(buyer).values())
        self.assertNotIn(4500, vars(seller).values())
        # 상대 한도만 다르고 오간 메시지가 같으면 답도 같다
        _, messages = n.negotiate(scenario())
        for other in (3400, 3000, 1):
            again = n.SellerAgent(5000, 3500, 300, 2)
            peer = n.BuyerAgent(3000, 4500 + other, 300, 2)
            for i, m in enumerate(messages):
                agent = again if m["from"] == "seller" else peer
                self.assertEqual(agent.respond(messages[:i]), m)
        # 판매자 한도를 바꿔도 구매자는 같은 메시지에 같은 답을 한다
        a = n.negotiate(scenario(seller_agent__lowest=3500))[1]
        b = n.negotiate(scenario(seller_agent__lowest=1000))[1]
        self.assertEqual(a, b)
        # 메시지에 한도 값이 들어 있지 않다
        self.assertNotIn("4500", json.dumps(messages))
        self.assertNotIn("3500", json.dumps(messages))

    def test_agents_get_copies(self):
        class Vandal(n.SellerAgent):
            def respond(self, messages):
                messages[0]["unit_price"] = 1
                return super().respond(messages)
        original = n.SellerAgent
        n.SellerAgent = Vandal
        try:
            _, messages = n.negotiate(scenario())
        finally:
            n.SellerAgent = original
        self.assertEqual(messages[0]["unit_price"], 3000)


class ScenarioTest(Base):
    def test_refusals(self):
        for changes, reason in (
                ({"buyer": ""}, "scenario.buyer"),
                ({"seller": "구매자"}, "the same"),
                ({"item": None}, "scenario.item"),
                ({"quantity": True}, "scenario.quantity"),
                ({"max_rounds": 0}, "scenario.max_rounds"),
                ({"max_rounds": 101}, "too many"),
                ({"x": 1}, "unknown key"),
                ({"buyer_agent__first": 4501}, "over highest"),
                ({"seller_agent__first": 3499}, "under lowest"),
                ({"buyer_agent__step": 0}, "buyer_agent.step"),
                ({"seller_agent__lowest": 1.5}, "seller_agent.lowest"),
                ({"buyer_agent__x": 1}, "unknown key"),
                ({"seller_agent": None}, "not an object")):
            with self.subTest(changes=changes):
                self.refused(reason, n.negotiate, scenario(**changes))

    def test_load(self):
        self.refused("unknown name", n.load_scenario, FILE, "x")
        self.refused("cannot read", n.load_scenario, ROOT / "none.json", "x")
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "s.json"
            for text, reason in (("{", "cannot read"), ("[]", "unknown name"),
                                 ('{"a": {}}', "missing key")):
                path.write_text(text, encoding="utf-8")
                self.refused(reason, n.load_scenario, path, "a")


class AgreementTest(Base):
    def setUp(self):
        self.good = n.negotiate(scenario())[0]

    def test_good(self):
        self.assertEqual(n.check_agreement(self.good), self.good)

    def test_changes(self):
        def top(name, value):
            return lambda a: a.update({name: value})

        def msg(i, name, value):
            return lambda a: a["messages"][i].update({name: value})
        for change, reason in (
                (top("total", 8201), "agreement.total"),
                (top("quantity", True), "agreement.quantity"),
                (top("item", ""), "agreement.item"),
                (top("parties", {"buyer": "a"}), "agreement.parties"),
                (top("parties", {"buyer": "a", "seller": ""}),
                 "agreement.parties.seller"),
                (top("messages", []), "agreement.messages"),
                (top("messages", None), "agreement.messages"),
                (top("x", 1), "unknown key"),
                (lambda a: a["messages"].pop(), "kind"),
                (lambda a: a["messages"].pop(0), "messages[0]"),
                (lambda a: a.update(unit_price=4000, total=8000),
                 "not the accepted price"),
                (msg(-1, "unit_price", 4000), "not the accepted price"),
                (msg(-2, "unit_price", 4000), "not the accepted price"),
                (msg(0, "from", "seller"), "messages[0].from"),
                (msg(3, "round", 9), "messages[3].round"),
                (msg(3, "kind", "accept"), "messages[3].kind"),
                (msg(3, "quantity", 3), "messages[3].quantity"),
                (msg(3, "quantity", 2.0), "messages[3].quantity"),
                (msg(3, "unit_price", 0), "messages[3].unit_price"),
                (msg(3, "text", ""), "messages[3].text"),
                (msg(3, "x", 1), "unknown key")):
            bad = copy.deepcopy(self.good)
            change(bad)
            with self.subTest(reason=reason):
                self.refused(reason, n.check_agreement, bad)


if __name__ == "__main__":
    unittest.main()
