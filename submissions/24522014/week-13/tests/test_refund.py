import contextlib
import copy
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import contract  # noqa: E402
import mock_payment as mp  # noqa: E402
import refund as rf  # noqa: E402
import run_trade as rt  # noqa: E402
import state  # noqa: E402
import test_run_trade as base  # noqa: E402
from test_mock_payment import MANDATE, NOW, make, never  # noqa: E402
from test_run_trade import CANCELLED, DONE, KEY, Crash, steps  # noqa: E402
from trade_log import TradeLog, load  # noqa: E402

REAL = ROOT / "logs" / "trade.jsonl"
A, B = "wk13-5088ede82d059240", "wk13-0b62bf1146fa0a17"
REASON = "실습 환불: 구매자 요청을 가정한 전액 환불"
REFUNDED = DONE + ["ledger", "refunded"]
TWO_TRADES = 8899  # 환불 전 실제 기록의 바이트 수 (거래 (a), (b))


class Base(base.Base):
    def two_trades(self):
        """실제 기록에서 두 거래까지만 임시 폴더로 옮긴다."""
        self.log.write_bytes(REAL.read_bytes()[:TWO_TRADES])

    def refund(self, cid, reason=REASON):
        self.out, self.err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.out), \
                contextlib.redirect_stderr(self.err):
            return rf.main(["--contract-id", cid, "--reason", reason,
                            "--log", str(self.log)])

    def trade(self, scenario="auto", cid="c-1", ask=base.never):
        return self.main(scenario, "--contract-id", cid, ask=ask)

    def not_refunded(self, reason, cid, text=REASON):
        before = self.log.read_bytes() if self.log.exists() else None
        self.assertEqual(self.refund(cid, text), 1)
        self.assertIn(reason, self.err.getvalue())
        self.assertEqual(
            self.log.read_bytes() if self.log.exists() else None, before)


class RealCopyTest(Base):
    def setUp(self):
        super().setUp()
        self.two_trades()
        self.before = self.log.read_bytes()

    def test_b(self):
        wrapper = [r["data"] for r in load(self.log)
                   if r["contract_id"] == B and r["type"] == "contract"][0]
        self.assertEqual(self.refund(B), 0)
        raw = self.log.read_bytes()
        self.assertTrue(raw.startswith(self.before))
        records = load(self.log)
        self.assertEqual(steps(records), DONE * 2 + ["ledger", "refunded"])
        data, event = records[14]["data"], records[15]["data"]
        self.assertEqual([(e["txn"], e["acct"], e["delta"])
                          for e in data["entries"]],
                         [(B, "user", 44000), (B, "seller", -42680),
                          (B, "platform", -1320)])
        want = {"user": -12300, "seller": 11931, "platform": 369}
        self.assertEqual(data["balances"], want)
        self.assertEqual(data["before"], want)
        self.assertEqual(data["sum"], 0)
        line = ("환불 후 user·seller 잔고 = 거래 전: user -12300 = -12300, "
                "seller 11931 = 11931, platform 369 = 369 → 일치")
        self.assertEqual(data["check"], line)
        self.assertIn(line, self.out.getvalue())
        self.assertEqual(event["reason"], REASON)
        self.assertEqual(event["contract_hash"], wrapper["hash"])
        self.assertEqual(event["reversal_hash"],
                         contract.digest({"entries": data["entries"]}))
        self.assertEqual({e["ts"] for e in data["entries"]},
                         {event["refunded_at"]})
        ledger, trades = self.check()
        self.assertEqual(trades, {A: "settled", B: "refunded"})
        self.assertEqual(sum(e["delta"] for e in ledger.entries), 0)
        again = [r["data"] for r in records if r["contract_id"] == B
                 and r["type"] == "contract"][0]
        self.assertEqual(contract.canonical(again),
                         contract.canonical(wrapper))

    def test_a_compares_the_contract_sums(self):
        self.assertEqual(self.refund(A), 0)
        data = load(self.log)[14]["data"]
        self.assertEqual(data["balances"],
                         {"user": -44000, "seller": 42680, "platform": 1320})
        self.assertEqual(data["before"],
                         {"user": 0, "seller": 0, "platform": 0})
        self.assertIn("계약별 합으로 비교", data["check"])
        self.assertTrue(data["check"].endswith(
            "user 0 = 0, seller 0 = 0, platform 0 = 0 → 일치"))
        self.check()

    def test_twice(self):
        self.refund(B)
        self.not_refunded("already refunded", B)

    def test_both(self):
        self.assertEqual(self.refund(B), 0)
        self.assertEqual(self.refund(A), 0)
        self.assertIn("계약별", load(self.log)[16]["data"]["check"])
        ledger, trades = self.check()
        self.assertEqual(set(trades.values()), {"refunded"})
        self.assertEqual([ledger.balance(a) for a in mp.ACCOUNTS], [0, 0, 0])

    def test_trade_after_refund(self):
        self.refund(B)
        kept = self.log.read_bytes()
        self.assertEqual(self.main(), 0)
        self.assertTrue(self.log.read_bytes().startswith(kept))
        self.assertNotIn("끝나지 않은", self.out.getvalue())
        self.assertEqual(load(self.log)[-2]["data"]["balances"],
                         {"user": -24600, "seller": 23862, "platform": 738})
        self.assertEqual(self.main("auto", "--contract-id", B), 1)
        self.check()

    def test_unknown_and_bad_reason(self):
        self.not_refunded("unknown contract id", "wk13-x")
        self.not_refunded("unknown contract id", "")
        for text in ("", "   ", "가" * 201):
            self.not_refunded("event.reason", B, text)
        self.assertEqual(self.refund(B, "가" * 200), 0)

    def test_locked(self):
        with TradeLog(self.log):
            self.not_refunded("locked", B)

    def test_tampered(self):
        for raw, reason in (
                (self.before[:-3], "incomplete"),
                (self.before.replace(b"44000", b"44001"), "prev is not"),
                (self.before.replace(b'"fee":1320', b'"fee":1321'),
                 "event.fee")):
            self.log.write_bytes(raw)
            self.not_refunded(reason, B)

    def test_other_key(self):
        with mock.patch.dict(os.environ, {contract.KEY_ENV: "other"}):
            self.not_refunded("tag mismatch", B)

    def test_clock_behind(self):
        with self.assertRaises(state.StateError):
            rf.refund(self.log, B, REASON, clock=lambda: 1795573000,
                      out=lambda s: None)
        self.assertEqual(self.log.read_bytes(), self.before)

    def test_failed_check_writes_nothing(self):
        real = rt.refund_data
        for change in ({"check": "x → 불일치"}, {"sum": 1}):
            with mock.patch.object(rt, "refund_data", lambda *a: dict(
                    real(*a), **change)):
                self.not_refunded("check failed", B)

    def test_command(self):
        done = subprocess.run(
            [sys.executable, "-B", str(ROOT / "refund.py"), "--contract-id",
             B, "--reason", REASON, "--log", str(self.log)],
            capture_output=True, env={**os.environ,
                                      "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(done.returncode, 0)
        self.assertIn("→ 일치", done.stdout.decode("utf-8"))
        self.check()


class OtherTradesTest(Base):
    def test_missing_log(self):
        self.not_refunded("unknown contract id", "c-1")

    def test_cancelled(self):
        self.trade("blocked")
        self.not_refunded("was cancelled", "c-1")

    def crash(self, count, run):
        real, written = TradeLog.append, []

        def append(log, *args):
            record = real(log, *args)
            written.append(record)
            if len(written) == count:
                raise Crash
            return record
        with mock.patch.object(TradeLog, "append", append):
            with self.assertRaises(Crash):
                run()

    def test_unfinished(self):
        for count in (1, 2, 3, 4):
            self.log = self.folder / f"u{count}.jsonl"
            self.crash(count, self.trade)
            self.not_refunded("unfinished", "c-1")

    def test_paid_but_unsettled(self):
        self.trade("auto", "c-0")
        self.crash(5, self.trade)
        self.assertEqual(steps(load(self.log)), DONE + DONE[:5])
        kept = self.log.read_bytes()
        self.assertEqual(self.refund("c-1"), 0)
        self.assertTrue(self.log.read_bytes().startswith(kept))
        records = load(self.log)
        self.assertEqual(steps(records), DONE + DONE[:5] + ["refunded"])
        self.assertEqual(records[-1]["data"]["reversal_hash"],
                         contract.digest({"entries": []}))
        self.assertIn("움직인 돈 없음", self.out.getvalue())
        self.assertIn("user -12300 = -12300", self.out.getvalue())
        ledger, trades = self.check()
        self.assertEqual(trades, {"c-0": "settled", "c-1": "refunded"})
        self.assertEqual(len(ledger.entries), 3)
        self.not_refunded("already refunded", "c-1")
        self.assertEqual(self.main(), 0)

    def test_crash_between_ledger_and_settled(self):
        self.crash(6, self.trade)
        with mock.patch.object(state.Trade, "resume") as resume:
            self.not_refunded("a person must look", "c-1")
        resume.assert_not_called()

    def test_crash_between_reversal_and_refunded(self):
        self.trade()
        self.crash(1, lambda: self.refund("c-1"))
        self.assertEqual(steps(load(self.log)), DONE + ["ledger"])
        self.not_refunded("a person must look", "c-1")
        self.assertEqual(self.main(), 1)
        self.assertIn("a person must look", self.err.getvalue())

    def test_log_made_with_another_key(self):
        with mock.patch.dict(os.environ, {contract.KEY_ENV: "other"}):
            self.trade()
            self.assertEqual(self.refund("c-1"), 0)

    def test_confirmed_trade(self):
        self.trade("confirm", ask=lambda s, m: True)
        self.assertEqual(self.refund("c-1"), 0)
        self.assertEqual(load(self.log)[7]["data"]["balances"],
                         {"user": 0, "seller": 0, "platform": 0})


class LineTest(unittest.TestCase):
    def test_both_results(self):
        zero = dict.fromkeys(mp.ACCOUNTS, 0)
        self.assertEqual(rt.check_line("t", zero, zero), "t: user 0 = 0, "
                         "seller 0 = 0, platform 0 = 0 → 일치")
        self.assertEqual(rt.check_line("t", dict(zero, seller=1), zero),
                         "t: user 0 = 0, seller 1 != 0, platform 0 = 0 "
                         "→ 불일치")


class CheckLogTest(Base):
    def setUp(self):
        super().setUp()
        self.two_trades()
        self.refund(B)
        self.records = load(self.log)

    def refused(self, reason, change):
        records = copy.deepcopy(self.records)
        change(records)
        for i, record in enumerate(records, 1):
            record["seq"] = i
        with self.assertRaises(rt.RunError) as caught:
            rt.check_log(records, KEY)
        self.assertIn(reason, str(caught.exception))

    def resign(self, event, **changes):
        event.update(changes)
        event[mp.TAG] = mp.event_tag(event, KEY)

    def test_order(self):
        self.refused("a reversal without", lambda r: r.pop())
        self.refused("cannot follow", lambda r: r.pop(14))
        self.refused("cannot follow", lambda r: r.insert(14, r[14]))
        self.refused("cannot follow", lambda r: r.append(r[15]))
        self.refused("cannot follow", lambda r: r.append(r[14]))
        self.refused("cannot follow", lambda r: r.append(r[7]))
        self.refused("cannot follow", lambda r: r.pop(13))

    def test_second_reversal_in_one_line(self):
        self.refused("not the reversal",
                     lambda r: r[14]["data"]["entries"].extend(
                         r[14]["data"]["entries"][:]))

    def test_not_the_opposite(self):
        def entry(i, **changes):
            return lambda r: r[14]["data"]["entries"][i].update(changes)

        def partial(r):
            for e, d in zip(r[14]["data"]["entries"], (100, -97, -3)):
                e["delta"] = d

        def keep_fee(r):  # 수수료를 돌려주지 않는 환불
            e = r[14]["data"]["entries"]
            e[0]["delta"], e[2]["delta"] = 42680, 0

        def same_sign(r):
            for e in r[14]["data"]["entries"]:
                e["delta"] = -e["delta"]
        for change in (partial, keep_fee, same_sign,
                       lambda r: r[14]["data"]["entries"].reverse(),
                       lambda r: r[14]["data"]["entries"].clear(),
                       lambda r: [e.update(txn=A) for e in
                                  r[14]["data"]["entries"]]):
            self.refused("not the reversal", change)
        self.refused("unbalanced", entry(0, delta=1))
        self.refused("unbalanced", entry(0, txn=A))
        self.refused("reversal_hash is not", entry(0, ts=1795574000))

    def test_numbers_and_check_line(self):
        def data(**changes):
            return lambda r: r[14]["data"].update(changes)
        for change in (data(check="환불 완료"), data(sum=1), data(sum=False),
                       data(before={}), data(x=1),
                       lambda r: r[14]["data"].pop("check"),
                       lambda r: r[14]["data"].pop("before"),
                       lambda r: r[14]["data"]["before"].update(user=0),
                       lambda r: r[14]["data"]["balances"].update(user=0),
                       lambda r: r[14]["data"]["before"].update(
                           user=-12300.0)):
            self.refused("ledger differs", change)

    def test_event(self):
        self.refused("platform tag",
                     lambda r: r[15]["data"].update(reason="x"))
        self.refused("reversal_hash is not", lambda r: self.resign(
            r[15]["data"], reversal_hash=contract.digest({"entries": []})))
        self.refused("refunded_at differs", lambda r: self.resign(
            r[15]["data"], refunded_at=r[15]["data"]["refunded_at"] + 1))
        self.refused("event.reason", lambda r: self.resign(
            r[15]["data"], reason=""))
        self.refused("another contract", lambda r: self.resign(
            r[15]["data"], contract_id=A))

    def test_unsettled_refund_event(self):
        def early(r):  # 정산 전 거래에 반대 항목이 있다고 적은 이벤트
            r[12:] = [dict(r[15], data=dict(r[15]["data"]))]
        self.refused("reversal_hash is not", early)


class RefundFunctionTest(unittest.TestCase):
    def setUp(self):
        self.ledger, self.w = mp.Ledger(), make()
        self.trade = state.Trade(self.w, self.ledger, NOW, KEY)
        self.paid = self.trade.pay(MANDATE, NOW + 1, never)
        self.settled = self.trade.settle(NOW + 2)

    def refused(self, reason, *args, ledger=None):
        ledger = self.ledger if ledger is None else ledger
        before = ledger.entries
        with self.assertRaises(mp.PaymentError) as caught:
            mp.refund_and_receipt(ledger, *args)
        self.assertIn(reason, str(caught.exception))
        self.assertEqual(ledger.entries, before)

    def test_trade_refund(self):
        kept = contract.canonical(self.w)
        event = self.trade.refund("사유", NOW + 3)
        self.assertEqual(self.trade.state, "refunded")
        self.assertEqual(event, self.trade.events[-1])
        self.assertEqual([e["delta"] for e in self.ledger.entries],
                         [-10000, 9700, 300, 10000, -9700, -300])
        self.assertEqual({e["txn"] for e in self.ledger.entries}, {"c-1"})
        self.assertEqual(contract.canonical(self.w), kept)
        entries, events = self.ledger.entries, self.trade.events
        with self.assertRaises(state.StateError) as caught:
            self.trade.refund("사유", NOW + 4)
        self.assertIn("refunded -> refunded", str(caught.exception))
        self.assertEqual((self.ledger.entries, self.trade.events),
                         (entries, events))

    def test_trade_refusals_change_nothing(self):
        entries, events = self.ledger.entries, self.trade.events
        for reason, now, text in (("", NOW + 3, "event.reason"),
                                  (None, NOW + 3, "event.reason"),
                                  ("x", NOW + 1, "earlier"),
                                  ("x", None, "now")):
            with self.assertRaises(state.StateError) as caught:
                self.trade.refund(reason, now)
            self.assertIn(text, str(caught.exception))
            self.assertEqual((self.ledger.entries, self.trade.events),
                             (entries, events))
        fresh = state.Trade(make(cid="c-2"), self.ledger, NOW, KEY)
        with self.assertRaises(state.StateError):
            fresh.refund("x", NOW)

    def test_unsettled(self):
        t = state.Trade(make(cid="c-2"), self.ledger, NOW, KEY)
        t.pay(MANDATE, NOW, never)
        t.refund("사유", NOW + 1)
        self.assertEqual(t.state, "refunded")
        self.assertEqual(len(self.ledger.entries), 3)

    def test_direct_refusals(self):
        args = (self.w, self.settled, "사유", NOW + 3, KEY)
        mp.refund_and_receipt(mp.Ledger.from_entries(self.ledger.entries),
                              *args)
        self.refused("no settled event", self.w, self.paid, "사유", NOW + 3,
                     KEY)
        self.refused("not the settlement's", *args, ledger=mp.Ledger())
        created = self.trade.events[0]
        self.refused("not a paid or settled", self.w, created, "사유",
                     NOW + 3, KEY)
        for other in (make(cid="c-2"), make(item="다른 물건")):
            self.refused("another contract", other, self.settled, "사유",
                         NOW + 3, KEY)
        self.refused("platform tag", self.w, dict(
            self.settled, settled_at=NOW), "사유", NOW + 3, KEY)
        self.refused("earlier", self.w, self.settled, "사유", NOW + 1, KEY)
        self.refused("now", self.w, self.settled, "사유", None, KEY)
        bad = copy.deepcopy(self.w)
        bad["body"]["offer"]["item"] = "바꿈"
        self.refused("contract hash mismatch", bad, self.settled, "사유",
                     NOW + 3, KEY)
        self.trade.refund("사유", NOW + 3)
        self.refused("already has the reversal", *args)

    def test_resume(self):
        events = json.loads(json.dumps(self.trade.events))
        t = state.Trade.resume(self.w, events, self.ledger, KEY)
        events[0]["amount"] = 1
        self.assertEqual(t.state, "settled")
        t.refund("사유", NOW + 3)
        with self.assertRaises(state.StateError):
            state.Trade.resume(self.w, events, self.ledger, KEY)
        with self.assertRaises(state.StateError):
            state.Trade.resume(make(cid="c-2"), self.trade.events,
                               self.ledger, KEY)
        w = make()
        t = state.Trade.resume(w, t.events, self.ledger, KEY)
        w["hash"] = "x"
        self.assertEqual(t.state, "refunded")

    def test_event_fields(self):
        for changes in ({"reason": ""}, {"reversal_hash": "x"},
                        {"reversal_hash": None}):
            with self.assertRaises(mp.PaymentError):
                mp.make_event("refunded", self.w, NOW, KEY, **{
                    "reason": "x", "reversal_hash": "ab" * 32, **changes})


if __name__ == "__main__":
    unittest.main()
