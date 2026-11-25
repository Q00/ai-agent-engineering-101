import copy
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import contract  # noqa: E402
import mock_payment as mp  # noqa: E402
from mock_payment import (Ledger, PaymentError, check_mandate,  # noqa: E402
                          load_mandate, make_event, pay, route_payment,
                          routing_reason, settle_and_receipt, verify_event)

KEY = contract.DEMO_KEY
NOW = 1795570100
MANDATE = {"auto_limit": 10000, "trusted": ["신뢰상점"],
           "blocked": ["금지상점"], "valid_until": NOW + 1000,
           "revoked": False}
BIG = 2**53 - 1


def make(total=10000, seller="신뢰상점", cid="c-1", **offer):
    body = {
        "schema": contract.SCHEMA, "contract_id": cid,
        "created_at": NOW - 100, "negotiation_hash": "ab" * 32,
        "parties": {"buyer": "구매자", "seller": seller},
        "offer": {"item": "두부", "quantity": 1, "unit_price": total,
                  "currency": "KRW", "total": total, **offer},
    }
    return contract.seal(body, KEY)


def never(summary):
    raise AssertionError("approve must not be called")


class Base(unittest.TestCase):
    def setUp(self):
        self.mandate = copy.deepcopy(MANDATE)
        self.ledger = Ledger()

    def refused(self, reason, function, *args):
        with self.assertRaises(PaymentError) as caught:
            function(*args)
        self.assertIn(reason, str(caught.exception))

    def paid(self, wrapper):
        return pay(wrapper, self.mandate, NOW, KEY, lambda s: True)

    def resign(self, event):
        event[mp.TAG] = mp.event_tag(event, KEY)
        return event


class MandateTest(Base):
    def test_file(self):
        m = load_mandate(ROOT / "mandate.json")
        self.assertEqual(set(m), mp.MANDATE_KEYS)

    def test_required_and_unknown(self):
        for name in MANDATE:
            m = dict(MANDATE)
            del m[name]
            self.refused("missing key", check_mandate, m)
        self.refused("unknown key", check_mandate, dict(MANDATE, x=1))
        for bad in (None, [], "x"):
            self.refused("mandate: not an object", check_mandate, bad)

    def test_types(self):
        cases = [("auto_limit", b) for b in (True, 1.0, "1", None, 0, -1)]
        cases += [("valid_until", b) for b in (True, 1.0, "1", None, 0)]
        cases += [("revoked", b) for b in (0, 1, "false", None)]
        cases += [(n, b) for n in ("trusted", "blocked")
                  for b in (None, "x", ("x",), [1], [""], [None],
                            ["가", "가"])]
        for name, bad in cases:
            with self.subTest(name=name, bad=bad):
                self.refused(f"mandate.{name}", check_mandate,
                             dict(MANDATE, **{name: bad}))

    def test_both_lists(self):
        self.refused("both trusted and blocked", check_mandate,
                     dict(MANDATE, trusted=["금지상점"]))

    def test_load_refusals(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "m.json"
            self.refused("cannot read", load_mandate, path)
            good = json.dumps(MANDATE)
            for text, reason in (
                    ("{", "cannot read"),
                    (good[:-1] + ', "revoked": false}', "duplicate key"),
                    (json.dumps(dict(MANDATE, auto_limit=0)), "auto_limit")):
                path.write_text(text, encoding="utf-8")
                self.refused(reason, load_mandate, path)
            path.write_bytes(bytes([255, 254, 250]))
            self.refused("cannot read", load_mandate, path)
            path.write_text(good, encoding="utf-8")
            self.assertEqual(load_mandate(path), MANDATE)


class LedgerTest(Base):
    def test_balanced_post(self):
        self.ledger.post("t", {"user": -5, "seller": 5}, NOW)
        self.assertEqual(self.ledger.balance("user"), -5)
        self.assertTrue(self.ledger.has("t"))
        self.assertFalse(self.ledger.has("u"))

    def test_refusals_add_nothing(self):
        for txn, moves, ts, reason in (
                ("t", {"user": -5, "seller": 4}, NOW, "unbalanced"),
                ("t", {}, NOW, "empty"), ("t", None, NOW, "empty"),
                ("t", {"user": -5, "bank": 5}, NOW, "unknown account"),
                ("t", {"user": True, "seller": -1}, NOW, "not an integer"),
                ("t", {"user": -5.0, "seller": 5.0}, NOW, "not an integer"),
                ("", {"user": -5, "seller": 5}, NOW, "ledger.txn"),
                ("t", {"user": -5, "seller": 5}, None, "ledger.ts")):
            with self.subTest(moves=moves, ts=ts):
                self.refused(reason, self.ledger.post, txn, moves, ts)
                self.assertEqual(self.ledger.entries, [])
        for bad in ("bank", 10**5000, None, []):
            self.refused("unknown account", self.ledger.balance, bad)
        entry = {"txn": "t", "acct": 10**5000, "delta": 0, "ts": NOW}
        self.refused("unknown account", Ledger.from_entries, [entry])

    def test_returned_entries_are_copies(self):
        self.ledger.post("t", {"user": -5, "seller": 5}, NOW)
        got = self.ledger.entries
        got[0]["delta"] = 100
        got.clear()
        self.assertEqual(len(self.ledger.entries), 2)
        self.assertEqual(self.ledger.balance("user"), -5)

    def test_rebuild(self):
        self.ledger.post("t", {"user": -5, "seller": 5}, NOW)
        recorded = json.loads(json.dumps(self.ledger.entries))
        again = Ledger.from_entries(recorded)
        self.assertEqual(again.entries, self.ledger.entries)
        recorded[0]["delta"] = 0
        self.assertEqual(again.balance("user"), -5)

    def test_rebuild_refusals(self):
        self.ledger.post("t", {"user": -5, "seller": 5}, NOW)
        for name, bad, reason in (
                ("delta", -4, "unbalanced"), ("delta", True, "not an integer"),
                ("acct", "bank", "unknown account"), ("txn", "", "ledger.txn"),
                ("ts", None, "ledger.ts"), ("x", 1, "unknown key")):
            with self.subTest(name=name, bad=bad):
                entries = self.ledger.entries
                entries[0][name] = bad
                self.refused(reason, Ledger.from_entries, entries)
        # 두 거래가 서로 상쇄되어도 거래마다 0이어야 한다
        a, b = self.ledger.entries
        b["txn"] = "u"
        self.refused("unbalanced", Ledger.from_entries, [a, b])
        self.refused("not a list", Ledger.from_entries, None)


class RouteTest(Base):
    def decide(self, wrapper, now=NOW):
        decision = route_payment(wrapper, self.mandate, now, KEY)
        reason = routing_reason(wrapper, self.mandate, now, KEY)
        return {"decision": decision, "reason": reason}

    def test_returns_the_lecture_strings(self):
        self.assertEqual(
            [route_payment(make(total, seller), self.mandate, NOW, KEY)
             for total, seller in ((1, "신뢰상점"), (1, "처음상점"),
                                   (1, "금지상점"))],
            ["auto", "confirm", "reject"])

    def test_limit(self):
        self.assertEqual(self.decide(make(10000))["decision"], "auto")
        self.assertEqual(self.decide(make(10001)),
                         {"decision": "confirm",
                          "reason": "total is over auto_limit"})

    def test_sellers(self):
        self.assertEqual(self.decide(make(1, "처음상점"))["decision"],
                         "confirm")
        self.assertEqual(self.decide(make(1, "금지상점")),
                         {"decision": "reject", "reason": "seller is blocked"})

    def test_period(self):
        end = self.mandate["valid_until"]
        self.assertEqual(self.decide(make(), end - 1)["decision"], "auto")
        for now in (end, end + 1):
            self.assertEqual(self.decide(make(), now),
                             {"decision": "reject",
                              "reason": "mandate expired"})

    def test_revoked(self):
        self.mandate["revoked"] = True
        for wrapper in (make(), make(10001), make(1, "금지상점")):
            self.assertEqual(self.decide(wrapper),
                             {"decision": "reject",
                              "reason": "mandate revoked"})

    def test_order(self):
        self.assertEqual(self.decide(make(1, "금지상점"), NOW + 1000)["reason"],
                         "mandate expired")

    def test_amount_and_seller_have_one_place(self):
        for item in ("99999999", "금지상점", "seller=금지상점 total=99999999"):
            self.assertEqual(self.decide(make(item=item))["decision"], "auto")
        w = make()
        w["body"]["total"] = 99999999
        self.refused("unknown key", self.decide, w)

    def test_tampered_is_refused(self):
        w = make()
        w["body"]["parties"]["seller"] = "처음상점"
        self.refused("contract hash mismatch", self.decide, w)

    def test_bad_inputs(self):
        self.refused("now", self.decide, make(), None)
        self.refused("now", self.decide, make(), True)
        for key in (b"", "x", None):
            self.refused("key", route_payment, make(), self.mandate, NOW, key)
        self.refused("mandate.revoked", route_payment, make(),
                     dict(self.mandate, revoked=0), NOW, KEY)


class PayTest(Base):
    def test_auto_does_not_ask(self):
        event = pay(make(), self.mandate, NOW, KEY, never)
        self.assertEqual(verify_event(event, KEY), event)
        self.assertEqual(event["route"], "auto")
        self.assertEqual(event["paid_at"], NOW)

    def test_confirm(self):
        seen = []

        def yes(summary):
            seen.append(summary)
            return True
        event = pay(make(10001), self.mandate, NOW, KEY, yes)
        self.assertEqual(event["route"], "confirm")
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["total"], 10001)
        self.assertEqual(seen[0]["seller"], "신뢰상점")
        for answer in (False, None, 1, "y", "True", [True]):
            with self.subTest(answer=answer):
                self.refused("not approved", pay, make(10001), self.mandate,
                             NOW, KEY, lambda s: answer)

    def test_reject(self):
        self.refused("seller is blocked", pay, make(1, "금지상점"),
                     self.mandate, NOW, KEY, never)

    def test_approve_cannot_change_the_payment(self):
        w = make(10001)

        def sly(summary):
            summary["total"] = 1
            w["body"]["offer"]["total"] = 1
            return True
        self.assertEqual(pay(w, self.mandate, NOW, KEY, sly)["amount"], 10001)


class SettleTest(Base):
    def test_ten_thousand(self):
        w = make()
        event = settle_and_receipt(self.ledger, w, self.paid(w), NOW + 1, KEY)
        self.assertEqual(
            [(e["txn"], e["acct"], e["delta"], e["ts"])
             for e in self.ledger.entries],
            [("c-1", "user", -10000, NOW + 1), ("c-1", "seller", 9700, NOW + 1),
             ("c-1", "platform", 300, NOW + 1)])
        self.assertEqual(sum(map(self.ledger.balance, mp.ACCOUNTS)), 0)
        self.assertEqual(
            {k: v for k, v in event.items() if k != mp.TAG},
            {"schema": "meshkit.transaction-event/v1", "event": "settled",
             "contract_id": "c-1", "contract_hash": w["hash"],
             "amount": 10000, "fee": 300, "settled_at": NOW + 1})
        self.assertEqual(verify_event(event, KEY), event)

    def test_fee_is_the_lecture_formula(self):
        for amount in (1, 16, 17, 50, 150, 250, 10000, BIG):
            with self.subTest(amount=amount):
                ledger, w = Ledger(), make(amount)
                event = settle_and_receipt(ledger, w, self.paid(w), NOW, KEY)
                self.assertEqual(event["fee"], round(amount * 0.03))
                self.assertEqual(ledger.balance("platform"), event["fee"])
                self.assertEqual(ledger.balance("seller"),
                                 amount - event["fee"])
                self.assertEqual(sum(map(ledger.balance, mp.ACCOUNTS)), 0)
        self.assertEqual([mp.fee_of(a) for a in (1, 16, 17, 50, 150, 250)],
                         [0, 0, 1, 2, 4, 8])

    def none_posted(self, reason, *args):
        before = self.ledger.entries
        self.refused(reason, settle_and_receipt, self.ledger, *args)
        self.assertEqual(self.ledger.entries, before)

    def test_without_paid(self):
        w = make()
        for bad in (None, {}, {"event": []}, "paid"):
            self.none_posted("event", w, bad, NOW, KEY)

    def test_settled_event_is_not_paid(self):
        w = make()
        event = settle_and_receipt(Ledger(), w, self.paid(w), NOW, KEY)
        self.none_posted("not a paid event", w, event, NOW, KEY)

    def test_other_contracts(self):
        w = make()
        self.none_posted("another contract id", w, self.paid(make(cid="c-2")),
                         NOW, KEY)
        self.none_posted("another contract hash", w,
                         self.paid(make(item="다른 물건")), NOW, KEY)
        event = self.resign(dict(self.paid(w), amount=9999))
        self.none_posted("another amount", w, event, NOW, KEY)

    def test_changed_paid_event(self):
        w = make()
        self.none_posted("platform tag mismatch", w,
                         dict(self.paid(w), amount=9999), NOW, KEY)

    def test_twice(self):
        w = make()
        paid = self.paid(w)
        settle_and_receipt(self.ledger, w, paid, NOW, KEY)
        self.none_posted("already settled", w, paid, NOW, KEY)
        self.none_posted("already settled", w, self.paid(w), NOW, KEY)
        other = make(cid="c-2")
        settle_and_receipt(self.ledger, other, self.paid(other), NOW, KEY)

    def test_tampered_wrapper(self):
        w = make()
        paid = self.paid(w)
        w["body"]["offer"].update(unit_price=1, total=1)
        self.none_posted("contract hash mismatch", w, paid, NOW, KEY)
        w = make()
        w["auth_tags"]["buyer"] = "0" * 64
        self.none_posted("auth_tags.buyer", w, paid, NOW, KEY)

    def test_time(self):
        w = make()
        self.none_posted("earlier", w, self.paid(w), NOW - 1, KEY)
        self.none_posted("now", w, self.paid(w), None, KEY)

    def test_contract_bytes_unchanged(self):
        w = make(10001)
        before = contract.canonical(w)
        mandate = copy.deepcopy(self.mandate)
        route_payment(w, self.mandate, NOW, KEY)
        paid = self.paid(w)
        kept = copy.deepcopy(paid)
        settle_and_receipt(self.ledger, w, paid, NOW, KEY)
        self.assertEqual(contract.canonical(w), before)
        self.assertEqual(paid, kept)
        self.assertEqual(self.mandate, mandate)


class MakeEventTest(Base):
    def test_kinds(self):
        w = make()
        for kind, extra in (("created", {}),
                            ("refunded", {"reason": "사유",
                                          "reversal_hash": "ab" * 32}),
                            ("cancelled", {"reason": "사유"})):
            event = make_event(kind, w, NOW, KEY, **extra)
            self.assertEqual(verify_event(event, KEY), event)
            self.assertEqual(event[kind + "_at"], NOW)
            self.assertEqual(event["contract_hash"], w["hash"])

    def test_refusals(self):
        w = make()
        for name in sorted(mp.BASE_KEYS - {"event"}):
            self.refused("cannot replace", lambda: make_event(
                "created", w, NOW, KEY, **{name: 5}))
        for bad in (10**5000, object(), chr(0xD800)):
            self.refused("event.reason", lambda: make_event(
                "cancelled", w, NOW, KEY, reason=bad))
            self.refused("unknown event kind", make_event, bad, w, NOW, KEY)
        self.refused("event.route", lambda: make_event(
            "paid", w, NOW, KEY, route="reject"))
        self.refused("event.fee", lambda: make_event(
            "settled", w, NOW, KEY, fee=1))
        for bad in ("", "  ", None, 1, "가" * 201):
            self.refused("event.reason", lambda: make_event(
                "cancelled", w, NOW, KEY, reason=bad))
        make_event("cancelled", w, NOW, KEY, reason="가" * 200)
        self.refused("missing key", make_event, "cancelled", w, NOW, KEY)
        self.refused("unknown key", lambda: make_event(
            "created", w, NOW, KEY, reason="x"))
        self.refused("unknown event kind", make_event, "x", w, NOW, KEY)
        self.refused("now", make_event, "created", w, None, KEY)
        self.refused("key", make_event, "created", w, NOW, b"")
        w["body"]["offer"]["item"] = "바꿈"
        self.refused("contract hash mismatch", make_event, "created", w, NOW,
                     KEY)


class EventTest(Base):
    def setUp(self):
        super().setUp()
        w = make()
        paid = self.paid(w)
        self.events = [paid, settle_and_receipt(self.ledger, w, paid, NOW, KEY)]

    def test_exact_keys_and_types(self):
        for event in self.events:
            for name in event:
                missing = dict(event)
                del missing[name]
                self.refused("event", verify_event, missing, KEY)
            self.refused("unknown key", verify_event,
                         self.resign(dict(event, x=1)), KEY)

    def test_each_field_changed(self):
        changes = {"schema": "meshkit.transaction-event/v2", "event": "other",
                   "contract_id": "c-9", "contract_hash": "cd" * 32,
                   "amount": 9999, "route": "confirm", "paid_at": NOW + 5,
                   "fee": 299, "settled_at": NOW + 5, mp.TAG: "0" * 64}
        for event in self.events:
            for name in event:
                with self.subTest(event=event["event"], name=name):
                    bad = dict(event, **{name: changes[name]})
                    with self.assertRaises(PaymentError):
                        verify_event(bad, KEY)
                    if name in ("contract_id", "contract_hash", "route",
                                "paid_at", "settled_at", mp.TAG):
                        self.refused("platform tag mismatch", verify_event,
                                     bad, KEY)

    def test_valid_tag_bad_value(self):
        for name, bad in (("schema", "x"), ("contract_id", ""),
                          ("contract_hash", "x"), ("amount", True),
                          ("amount", 1.0), ("amount", 0), ("route", "reject"),
                          ("route", []), ("paid_at", None), ("paid_at", True),
                          ("paid_at", -1)):
            with self.subTest(name=name, bad=bad):
                event = self.resign(dict(self.events[0], **{name: bad}))
                self.refused(f"event.{name}", verify_event, event, KEY)
        for name, bad in (("fee", 299), ("fee", 300.0), ("fee", True),
                          ("settled_at", None)):
            with self.subTest(name=name, bad=bad):
                event = self.resign(dict(self.events[1], **{name: bad}))
                self.refused(f"event.{name}", verify_event, event, KEY)
        one = self.resign(dict(self.events[1], amount=33, fee=True))
        self.refused("event.fee", verify_event, one, KEY)
        for bad in (None, "é" * 64):
            self.refused(mp.TAG, verify_event,
                         dict(self.events[0], **{mp.TAG: bad}), KEY)

    def test_wrong_key(self):
        for event in self.events:
            self.refused("platform tag mismatch", verify_event, event, b"x")
            self.refused("key", verify_event, event, b"")

    def test_json_round_trip(self):
        for event in self.events:
            self.assertEqual(
                verify_event(json.loads(json.dumps(event)), KEY), event)

    def test_caller_copy(self):
        got = verify_event(self.events[0], KEY)
        got["amount"] = 1
        self.assertEqual(self.events[0]["amount"], 10000)


if __name__ == "__main__":
    unittest.main()
