import copy
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import contract  # noqa: E402
import mock_payment as mp  # noqa: E402
import state  # noqa: E402
from mock_payment import Ledger, make_event  # noqa: E402
from state import StateError, Trade, next_state, replay  # noqa: E402
from test_mock_payment import KEY, MANDATE, NOW, make, never  # noqa: E402

KINDS = ("created", "paid", "cancelled", "settled", "refunded")
ALLOWED = {(None, "created"), ("created", "paid"), ("created", "cancelled"),
           ("paid", "settled"), ("paid", "refunded"), ("settled", "refunded")}
EXTRA = {"paid": {"route": "auto"}, "cancelled": {"reason": "사유"},
         "refunded": {"reason": "사유", "reversal_hash": "ab" * 32}}
# 각 상태에 이르는 이벤트 순서
PATHS = {"created": ["created"], "paid": ["created", "paid"],
         "cancelled": ["created", "cancelled"],
         "settled": ["created", "paid", "settled"],
         "refunded": ["created", "paid", "settled", "refunded"]}


def ev(kind, wrapper, now=NOW):
    extra = dict(EXTRA.get(kind, {}))
    if kind == "settled":
        extra["fee"] = mp.fee_of(wrapper["body"]["offer"]["total"])
    return make_event(kind, wrapper, now, KEY, **extra)


class Base(unittest.TestCase):
    def setUp(self):
        self.w = make()
        self.mandate = copy.deepcopy(MANDATE)

    def refused(self, reason, function, *args):
        with self.assertRaises(StateError) as caught:
            function(*args)
        self.assertIn(reason, str(caught.exception))


class TableTest(Base):
    def test_every_state_and_kind(self):
        self.assertEqual(set(state.TRANSITIONS), {None, *KINDS})
        self.assertEqual(set(mp.EVENT_KEYS), set(KINDS))
        count = 0
        for now_state in (None, *KINDS):
            for kind in KINDS:
                count += 1
                with self.subTest(state=now_state, kind=kind):
                    if (now_state, kind) in ALLOWED:
                        self.assertEqual(next_state(now_state, kind), kind)
                    else:
                        self.refused("is not allowed", next_state, now_state,
                                     kind)
        self.assertEqual(count, 30)

    def test_every_state_and_kind_by_replay(self):
        for now_state, path in PATHS.items():
            events = [ev(k, self.w) for k in path]
            self.assertEqual(replay(events, self.w, KEY), now_state)
            for kind in KINDS:
                with self.subTest(state=now_state, kind=kind):
                    longer = events + [ev(kind, self.w)]
                    if (now_state, kind) in ALLOWED:
                        self.assertEqual(replay(longer, self.w, KEY), kind)
                    else:
                        self.refused("is not allowed", replay, longer, self.w,
                                     KEY)

    def test_unknown(self):
        for bad in ("x", 1, [], True):
            self.refused("unknown state", next_state, bad, "paid")
            self.refused("unknown event kind", next_state, "created", bad)
        self.refused("unknown event kind", next_state, "created", None)


class ReplayTest(Base):
    def setUp(self):
        super().setUp()
        self.events = [ev(k, self.w, NOW + i)
                       for i, k in enumerate(PATHS["settled"])]

    def test_good(self):
        before = copy.deepcopy(self.events)
        self.assertEqual(replay(self.events, self.w, KEY), "settled")
        self.assertEqual(self.events, before)
        back = json.loads(json.dumps(self.events, ensure_ascii=False))
        wrapper = json.loads(json.dumps(self.w))
        self.assertEqual(replay(back, wrapper, KEY), "settled")

    def test_paid_can_be_refunded(self):
        events = self.events[:2] + [ev("refunded", self.w, NOW + 5)]
        self.assertEqual(replay(events, self.w, KEY), "refunded")

    def test_other_contracts(self):
        for other, reason in ((make(cid="c-2"), "another contract id"),
                              (make(item="다른 물건"),
                               "another contract hash")):
            for i, kind in enumerate(PATHS["settled"]):
                with self.subTest(reason=reason, kind=kind):
                    events = list(self.events)
                    events[i] = ev(kind, other, NOW + i)
                    self.refused(f"event {i + 1} names {reason}", replay,
                                 events, self.w, KEY)
        for i in range(2):
            events = copy.deepcopy(self.events)
            events[i]["amount"] = 9999
            events[i][mp.TAG] = mp.event_tag(events[i], KEY)
            self.refused("another amount", replay, events, self.w, KEY)

    def test_removed(self):
        for i in range(2):
            events = self.events[:i] + self.events[i + 1:]
            self.refused("is not allowed", replay, events, self.w, KEY)
        # 마지막이 빠지면 목록만으로는 알 수 없고 앞 상태가 나온다
        self.assertEqual(replay(self.events[:2], self.w, KEY), "paid")

    def test_repeated_and_reordered(self):
        for i in range(3):
            events = self.events[:i + 1] + self.events[i:]
            self.refused("is not allowed", replay, events, self.w, KEY)
        a, b, c = self.events
        for events in ([b, a, c], [a, c, b], [c, b, a], [b, c, a], [c, a, b]):
            self.refused("is not allowed", replay, events, self.w, KEY)

    def test_edited(self):
        for i, event in enumerate(self.events):
            for name in event:
                with self.subTest(i=i, name=name):
                    events = copy.deepcopy(self.events)
                    value = events[i][name]
                    events[i][name] = value + (1 if type(value) is int
                                               else "x")
                    with self.assertRaises(StateError):
                        replay(events, self.w, KEY)
        events = copy.deepcopy(self.events)
        events[1]["route"] = "confirm"
        self.refused("platform tag mismatch", replay, events, self.w, KEY)

    def test_time(self):
        for times in ((NOW, NOW - 1, NOW), (NOW, NOW + 2, NOW + 1)):
            events = [ev(k, self.w, t)
                      for k, t in zip(PATHS["settled"], times)]
            self.refused("goes back in time", replay, events, self.w, KEY)
        made = self.w["body"]["created_at"]
        self.refused("event 1 goes back", replay,
                     [ev("created", self.w, made - 1)], self.w, KEY)
        same = [ev(k, self.w, made) for k in PATHS["settled"]]
        self.assertEqual(replay(same, self.w, KEY), "settled")

    def test_bad_inputs(self):
        for bad in (None, [], (), {}, "x"):
            self.refused("empty or not a list", replay, bad, self.w, KEY)
        for bad in (None, {}, "x"):
            self.refused("event", replay, [bad], self.w, KEY)
        self.refused("platform tag", replay, [
            dict(self.events[0], **{mp.TAG: "0" * 64})], self.w, KEY)
        self.refused("tag mismatch", replay, self.events, self.w, b"other")
        self.refused("key", replay, self.events, self.w, b"")
        self.w["body"]["offer"]["item"] = "바꿈"
        self.refused("contract hash mismatch", replay, self.events, self.w,
                     KEY)


class TradeTest(Base):
    def start(self, total=10000, seller="신뢰상점", **kw):
        self.ledger = Ledger()
        return Trade(make(total, seller, **kw), self.ledger, NOW, KEY)

    def unchanged(self, trade, reason, function, *args):
        events, entries = trade.events, self.ledger.entries
        self.refused(reason, function, *args)
        self.assertEqual(trade.events, events)
        self.assertEqual(self.ledger.entries, entries)

    def kinds(self, trade):
        return [e["event"] for e in trade.events]

    def test_auto_to_settled(self):
        t = self.start()
        self.assertEqual(t.state, "created")
        self.assertEqual(t.pay(self.mandate, NOW + 1, never)["event"], "paid")
        self.assertEqual(self.ledger.entries, [])
        event = t.settle(NOW + 2)
        self.assertEqual(event, t.events[-1])
        self.assertEqual(t.state, "settled")
        self.assertEqual(self.kinds(t), PATHS["settled"])
        self.assertEqual([self.ledger.balance(a) for a in mp.ACCOUNTS],
                         [-10000, 9700, 300])
        self.assertEqual(len(self.ledger.entries), 3)
        back = json.loads(json.dumps(t.events))
        self.assertEqual(replay(back, make(), KEY), "settled")

    def test_person_yes(self):
        t = self.start(10001)
        event = t.pay(self.mandate, NOW, lambda s: True)
        self.assertEqual((event["event"], event["route"]),
                         ("paid", "confirm"))

    def test_person_no(self):
        t = self.start(10001)
        asked = []
        event = t.pay(self.mandate, NOW, lambda s: bool(asked.append(s)))
        self.assertEqual(len(asked), 1)
        self.assertEqual(event["reason"],
                         "person declined: total is over auto_limit")
        self.assertEqual(t.state, "cancelled")
        self.assertEqual(self.ledger.entries, [])
        self.unchanged(t, "cancelled -> paid", t.pay, self.mandate, NOW, never)
        self.unchanged(t, "cancelled -> settled", t.settle, NOW)

    def test_routing_reject(self):
        t = self.start(1, "금지상점")
        event = t.pay(self.mandate, NOW, never)
        self.assertEqual(event["event"], "cancelled")
        self.assertEqual(event["reason"], "routing: seller is blocked")
        self.assertEqual(t.state, "cancelled")
        self.assertEqual(self.ledger.entries, [])

    def test_other_answers_stay_created(self):
        t = self.start(10001)
        for answer in (None, 0, 1, "y", "n", []):
            with self.subTest(answer=answer):
                self.unchanged(t, "not approved", t.pay, self.mandate, NOW,
                               lambda s: answer)
        self.assertEqual(t.state, "created")

    def test_approve_error_changes_nothing(self):
        t = self.start(10001)

        def broken(summary):
            raise EOFError
        with self.assertRaises(EOFError):
            t.pay(self.mandate, NOW, broken)
        self.assertEqual(self.kinds(t), ["created"])

    def test_pay_twice(self):
        t = self.start()
        t.pay(self.mandate, NOW, never)
        self.unchanged(t, "paid -> paid", t.pay, self.mandate, NOW, never)
        t.settle(NOW)
        self.unchanged(t, "settled -> paid", t.pay, self.mandate, NOW, never)

    def test_pay_twice_inside_approve(self):
        t = self.start(10001)

        def nested(summary):
            t.pay(self.mandate, NOW, lambda s: True)
            return True
        self.refused("paid -> paid", t.pay, self.mandate, NOW, nested)
        self.assertEqual(self.kinds(t), ["created", "paid"])

    def test_no_after_nested_pay(self):
        t = self.start(10001)

        def nested(summary):
            t.pay(self.mandate, NOW, lambda s: True)
            return False
        self.refused("paid -> cancelled", t.pay, self.mandate, NOW, nested)
        self.assertEqual(self.kinds(t), ["created", "paid"])

    def test_settle_order(self):
        t = self.start()
        self.unchanged(t, "created -> settled", t.settle, NOW)
        t.pay(self.mandate, NOW, never)
        t.settle(NOW)
        self.unchanged(t, "settled -> settled", t.settle, NOW)

    def test_cancel(self):
        t = self.start()
        self.assertEqual(t.cancel("마음이 바뀜", NOW)["reason"], "마음이 바뀜")
        self.unchanged(t, "cancelled -> cancelled", t.cancel, "x", NOW)
        t = self.start()
        for bad in ("", None, 10**5000, object(), chr(0xD800)):
            self.unchanged(t, "event.reason", t.cancel, bad, NOW)
        t.pay(self.mandate, NOW, never)
        self.unchanged(t, "paid -> cancelled", t.cancel, "x", NOW)
        t.settle(NOW)
        self.unchanged(t, "settled -> cancelled", t.cancel, "x", NOW)

    def test_time_goes_back(self):
        t = self.start()
        self.unchanged(t, "goes back", t.pay, self.mandate, NOW - 1, never)
        self.unchanged(t, "goes back", t.cancel, "x", NOW - 1)
        t.pay(self.mandate, NOW + 5, never)
        self.unchanged(t, "earlier than the paid", t.settle, NOW + 4)

    def test_bad_inputs(self):
        t = self.start()
        self.unchanged(t, "now", t.pay, self.mandate, None, never)
        self.unchanged(t, "mandate", t.pay, {}, NOW, never)
        t.pay(self.mandate, NOW, never)
        self.unchanged(t, "now", t.settle, None)
        for now, key in ((None, KEY), (NOW, b"")):
            with self.assertRaises(StateError):
                Trade(make(), Ledger(), now, key)
        bad = make()
        bad["hash"] = "0" * 64
        self.refused("contract hash mismatch", Trade, bad, Ledger(), NOW, KEY)

    def test_contract_settled_by_another_trade(self):
        t = self.start()
        other = Trade(make(), self.ledger, NOW, KEY)
        for x in (t, other):
            x.pay(self.mandate, NOW, never)
        t.settle(NOW)
        self.unchanged(other, "already settled", other.settle, NOW)
        self.assertEqual(other.state, "paid")

    def test_bad_settled_event_never_reaches_the_ledger(self):
        t = self.start()
        t.pay(self.mandate, NOW + 5, never)
        real = mp.settle_and_receipt

        def early(ledger, wrapper, paid, now, key):
            real(ledger, wrapper, paid, now, key)
            return ev("settled", wrapper, NOW)
        with mock.patch.object(mp, "settle_and_receipt", early):
            self.unchanged(t, "goes back in time", t.settle, NOW + 6)
        self.assertEqual(t.state, "paid")

    def test_copies(self):
        w = make()
        t = Trade(w, Ledger(), NOW, KEY)
        w["body"]["offer"]["item"] = "바꿈"
        t.events[0]["amount"] = 1
        t.events.clear()
        c = Trade(make(cid="c-2"), Ledger(), NOW, KEY)
        c.cancel("x", NOW)["reason"] = "y"
        self.assertEqual(c.state, "cancelled")
        self.assertEqual(c.events[-1]["reason"], "x")
        got = t.pay(self.mandate, NOW, never)
        got["amount"] = 1
        self.assertEqual(t.state, "paid")
        got = t.settle(NOW)
        got["fee"] = 1
        self.assertEqual(t.state, "settled")

    def test_contract_bytes_unchanged(self):
        w = make()
        before = contract.canonical(w)
        t = Trade(w, Ledger(), NOW, KEY)
        t.pay(self.mandate, NOW, never)
        t.settle(NOW)
        self.assertEqual(contract.canonical(w), before)
        self.assertEqual(self.mandate, MANDATE)


if __name__ == "__main__":
    unittest.main()
