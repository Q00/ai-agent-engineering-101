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
import contract  # noqa: E402
import mock_payment as mp  # noqa: E402
import run_trade as rt  # noqa: E402
import trade_log as tl  # noqa: E402
from trade_log import TradeLog, load  # noqa: E402

KEY = contract.DEMO_KEY
DONE = ["negotiation", "contract", "created", "routing", "paid", "ledger",
        "settled"]
CANCELLED = DONE[:4] + ["cancelled"]


class Crash(BaseException):
    pass


def steps(records):
    return [r["data"]["event"] if r["type"] == "event" else r["type"]
            for r in records]


def never(summary, limit):
    raise AssertionError("must not ask")


class Base(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop(contract.KEY_ENV, None)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.log = self.folder / "trade.jsonl"
        self.mandate = json.loads(
            (ROOT / "mandate.json").read_text(encoding="utf-8"))
        real = ROOT / "logs"
        before = {p: p.read_bytes() for p in real.glob("*")} \
            if real.exists() else {}
        self.addCleanup(lambda: self.assertEqual(
            before, {p: p.read_bytes() for p in real.glob("*")}
            if real.exists() else {}))

    def main(self, scenario="auto", *more, ask=never, ready=lambda: None):
        path = self.folder / "mandate.json"
        path.write_text(json.dumps(self.mandate), encoding="utf-8")
        self.out, self.err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.out), \
                contextlib.redirect_stderr(self.err):
            return rt.main(["--scenario", scenario, "--log", str(self.log),
                            "--mandate", str(path), *more], ask, ready)

    def check(self):
        return rt.check_log(load(self.log), KEY)


class CompleteTest(Base):
    def test_auto(self):
        self.assertEqual(self.main(), 0)
        records = load(self.log)
        self.assertEqual(steps(records), DONE)
        self.assertEqual(len({r["contract_id"] for r in records}), 1)
        agreement, wrapper = records[0]["data"], records[1]["data"]
        body = contract.verify(wrapper, KEY)
        self.assertEqual(body["negotiation_hash"], contract.digest(agreement))
        self.assertEqual(body["offer"]["total"], 12300)
        self.assertEqual(records[3]["data"]["decision"], "auto")
        self.assertEqual(records[3]["data"]["mandate"], self.mandate)
        ledger = records[5]["data"]
        self.assertEqual(ledger["balances"],
                         {"user": -12300, "seller": 11931, "platform": 369})
        self.assertEqual(ledger["sum"], 0)
        self.assertEqual([e["delta"] for e in ledger["entries"]],
                         [-12300, 11931, 369])
        event = mp.verify_event(records[6]["data"], KEY)
        self.assertEqual((event["contract_hash"], event["fee"]),
                         (wrapper["hash"], 369))
        self.assertFalse(os.path.exists(str(self.log) + ".lock"))

    def test_second_run_appends(self):
        self.main()
        first = self.log.read_bytes()
        self.assertEqual(self.main(), 0)
        self.assertTrue(self.log.read_bytes().startswith(first))
        records = load(self.log)
        self.assertEqual(steps(records), DONE * 2)
        self.assertEqual(len({r["contract_id"] for r in records}), 2)
        self.assertEqual(records[12]["data"]["balances"],
                         {"user": -24600, "seller": 23862, "platform": 738})
        self.assertEqual(len(records[12]["data"]["entries"]), 3)
        ledger, trades = self.check()
        self.assertEqual(set(trades.values()), {"settled"})
        self.assertEqual(len(ledger.entries), 6)

    def test_each_line_is_written_before_the_next_step(self):
        seen = []
        real = rt.state.Trade.settle

        def settle(trade, now):
            seen.extend(steps(load(self.log)))
            return real(trade, now)
        with mock.patch.object(rt.state.Trade, "settle", settle):
            self.assertEqual(self.main(), 0)
        self.assertEqual(seen, DONE[:5])


class ConfirmTest(Base):
    def test_yes(self):
        seen = []

        def yes(summary, limit):
            seen.append((summary, limit, steps(load(self.log))))
            return True
        self.assertEqual(self.main("confirm", ask=yes), 0)
        self.assertEqual(len(seen), 1)
        summary, limit, written = seen[0]
        self.assertEqual((summary["seller"], summary["item"],
                          summary["quantity"], summary["total"], limit),
                         ("두레상점", "햅쌀 10kg", 1, 44000, 30000))
        self.assertEqual(summary["reason"], "total is over auto_limit")
        self.assertEqual(written, DONE[:4])
        records = load(self.log)
        self.assertEqual(steps(records), DONE)
        self.assertEqual(records[4]["data"]["route"], "confirm")
        self.assertEqual(records[5]["data"]["sum"], 0)

    def test_no(self):
        self.assertEqual(self.main("confirm", ask=lambda s, m: False), 3)
        records = load(self.log)
        self.assertEqual(steps(records), CANCELLED)
        self.assertEqual(records[-1]["data"]["reason"],
                         "person declined: total is over auto_limit")
        self.assertIn("person declined", self.err.getvalue())
        self.assertEqual(self.check()[0].entries, [])
        self.assertEqual(self.main(), 0)

    def test_untrusted(self):
        self.assertEqual(self.main("untrusted", ask=lambda s, m: True), 0)
        self.assertEqual(load(self.log)[3]["data"]["reason"],
                         "seller is not trusted")

    def test_other_answer_is_refused(self):
        for answer in (None, 1, "y"):
            self.assertEqual(
                self.main("confirm", ask=lambda s, m: answer), 1)
        self.assertEqual(steps(load(self.log)), DONE[:4] * 3)

    def test_mandate_expires_while_waiting(self):
        self.mandate["valid_until"] = 2000000000
        times = iter([1999999990, 1999999991, 1999999992, 2000000001,
                      2000000002])
        with mock.patch.object(rt.time, "time"):
            with self.assertRaises(rt.RunError) as caught:
                rt.run(rt.nego.load_scenario(ROOT / "scenarios.json",
                                             "confirm"),
                       self.mandate, self.log, ask=lambda s, m: True,
                       clock=lambda: next(times), out=lambda s: None)
        self.assertEqual(caught.exception.code, 3)
        self.assertIn("mandate expired", str(caught.exception))
        self.assertEqual(steps(load(self.log)), CANCELLED)
        self.check()

    def terminal(self, *typed):
        feed = iter(typed)

        def read(prompt):
            value = next(feed)
            if isinstance(value, BaseException):
                raise value
            return value
        out = io.StringIO()
        with mock.patch.object(rt, "is_terminal", lambda s: True), \
                contextlib.redirect_stdout(out):
            try:
                summary = {"seller": "두레상점", "item": "햅쌀", "quantity": 1,
                           "total": 44000, "currency": "KRW",
                           "reason": "total is over auto_limit"}
                return rt.ask_terminal(summary, 30000, read)
            finally:
                self.shown = out.getvalue()
                self.left = list(feed)

    def test_terminal_answers(self):
        self.assertIs(self.terminal("y"), True)
        for text in ("두레상점", "햅쌀", "44,000", "30,000", "자율 한도를 넘습니다"):
            self.assertIn(text, self.shown)
        self.assertIs(self.terminal("n"), False)
        self.assertIs(self.terminal("yes", "y"), True)
        self.assertIs(self.terminal("", "N", "n"), False)
        self.assertEqual(self.left, [])
        for typed in (("Y", "y ", "ㅛ", "y"), (EOFError(),),
                      (KeyboardInterrupt(),)):
            with self.assertRaises(rt.RunError) as caught:
                self.terminal(*typed)
            self.assertEqual(caught.exception.code, 5)
        self.terminal("a", "b", "y")
        self.assertEqual(self.left, [])

    def test_no_answer_records_nothing_more(self):
        def silent(summary, limit):
            raise rt.RunError("no answer from a person", 5)
        self.assertEqual(self.main("confirm", ask=silent), 5)
        self.assertEqual(steps(load(self.log)), DONE[:4])
        self.assertEqual(self.main(), 0)
        self.assertIn("끝나지 않은 거래", self.out.getvalue())

    def test_not_a_terminal(self):
        for stdin in ({"input": b"y\n"}, {"stdin": subprocess.DEVNULL}):
            done = subprocess.run(
                [sys.executable, "-B", str(ROOT / "run_trade.py"),
                 "--scenario", "confirm", "--log", str(self.log)],
                capture_output=True, **stdin)
            self.assertEqual(done.returncode, 5)
            self.assertFalse(self.log.exists())
        with mock.patch.object(rt.sys, "stdin", io.StringIO("y\n")):
            with self.assertRaises(rt.RunError):
                rt.ask_terminal({}, 1, never)
        with mock.patch.object(rt.sys, "stdin", None):
            with self.assertRaises(rt.RunError):
                rt.require_terminal()

    def test_nul_is_not_a_terminal(self):
        with open(os.devnull, encoding="utf-8") as stream:
            self.assertFalse(rt.is_terminal(stream))


class RefusalTest(Base):
    def test_blocked(self):
        self.assertEqual(self.main("blocked"), 3)
        records = load(self.log)
        self.assertEqual(steps(records), CANCELLED)
        self.assertEqual(records[3]["data"]["decision"], "reject")
        self.assertEqual(records[4]["data"]["reason"],
                         "routing: seller is blocked")
        self.check()

    def test_expired_and_revoked(self):
        self.mandate["valid_until"] = 1
        self.assertEqual(self.main(), 3)
        self.mandate.update(valid_until=4000000000, revoked=True)
        self.assertEqual(self.main(), 3)
        self.assertEqual([r["data"]["reason"] for r in load(self.log)
                          if r["data"].get("event") == "cancelled"],
                         ["routing: mandate expired",
                          "routing: mandate revoked"])
        self.check()

    def test_no_deal_writes_nothing(self):
        self.assertEqual(self.main("nodeal"), 4)
        self.assertFalse(self.log.exists())

    def test_duplicate_contract_id(self):
        self.assertEqual(self.main("auto", "--contract-id", "c-1"), 0)
        first = self.log.read_bytes()
        self.assertEqual(self.main("auto", "--contract-id", "c-1"), 1)
        self.assertIn("already in the log", self.err.getvalue())
        self.assertEqual(self.log.read_bytes(), first)
        self.assertEqual(self.main("auto", "--contract-id", ""), 1)
        self.assertEqual(self.log.read_bytes(), first)

    def test_bad_files(self):
        self.assertEqual(self.main("x"), 1)
        self.mandate["auto_limit"] = True
        self.assertEqual(self.main(), 1)
        self.assertFalse(self.log.exists())

    def test_broken_log_is_left_alone(self):
        self.main()
        raw = self.log.read_bytes()[:-5]
        self.log.write_bytes(raw)
        self.assertEqual(self.main(), 1)
        self.assertIn("log line 7", self.err.getvalue())
        self.assertEqual(self.log.read_bytes(), raw)

    def test_locked(self):
        with TradeLog(self.log):
            self.assertEqual(self.main(), 1)
        self.assertIn("locked", self.err.getvalue())

    def test_nonzero_sum_is_not_recorded(self):
        real = rt.ledger_data

        def bad(ledger, cid):
            return dict(real(ledger, cid), sum=1)
        with mock.patch.object(rt, "ledger_data", bad):
            self.assertEqual(self.main(), 1)
        self.assertEqual(steps(load(self.log)), DONE[:5])

    def test_other_key_refuses_the_old_log(self):
        self.main()
        with mock.patch.dict(os.environ, {contract.KEY_ENV: "other"}):
            self.assertEqual(self.main(), 1)
        self.assertIn("tag mismatch", self.err.getvalue())


class CrashTest(Base):
    def test_after_each_line(self):
        real = TradeLog.append
        for count in range(1, 8):
            with self.subTest(count=count):
                self.log = self.folder / f"c{count}.jsonl"
                written = []

                def append(log, *args):
                    record = real(log, *args)
                    written.append(record)
                    if len(written) == count:
                        raise Crash
                    return record
                with mock.patch.object(TradeLog, "append", append):
                    with self.assertRaises(Crash):
                        self.main()
                left = self.log.read_bytes()
                self.assertEqual(steps(load(self.log)), DONE[:count])
                self.assertEqual(self.main(), 0)
                self.assertTrue(self.log.read_bytes().startswith(left))
                self.assertEqual(steps(load(self.log)), DONE[:count] + DONE)
                self.assertEqual("끝나지 않은" in self.out.getvalue(),
                                 count < 7)
                ledger, trades = self.check()
                self.assertEqual(list(trades.values()),
                                 [DONE[count - 1], "settled"])
                self.assertEqual(len(ledger.entries), 6 if count > 5 else 3)

    def test_process_death_leaves_the_lock(self):
        code = ("import sys, os; sys.path.insert(0, sys.argv[1])\n"
                "import run_trade as rt\n"
                "real = rt.TradeLog.append\n"
                "def append(log, kind, *a):\n"
                "    real(log, kind, *a)\n"
                "    if kind == 'routing': os._exit(9)\n"
                "rt.TradeLog.append = append\n"
                "rt.main(['--scenario', 'auto', '--log', sys.argv[2]])\n")
        done = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT),
                               str(self.log)], capture_output=True)
        self.assertEqual(done.returncode, 9)
        self.assertEqual(steps(load(self.log)), DONE[:4])
        self.assertEqual(self.main(), 1)
        self.assertIn("locked", self.err.getvalue())
        os.remove(str(self.log) + ".lock")
        self.assertEqual(self.main(), 0)


class CheckLogTest(Base):
    """앞줄 해시까지 다시 맞춘 기록도 내용이 틀리면 거부한다."""

    def setUp(self):
        super().setUp()
        self.main()
        self.main("blocked")
        self.main("confirm", ask=lambda s, m: False)
        self.main("confirm", ask=lambda s, m: True)
        self.records = load(self.log)
        self.assertEqual(steps(self.records),
                         DONE + CANCELLED + CANCELLED + DONE)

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

    def test_good(self):
        ledger, trades = rt.check_log(self.records, KEY)
        self.assertEqual(list(trades.values()),
                         ["settled", "cancelled", "cancelled", "settled"])
        self.assertEqual(sum(ledger.balance(a) for a in mp.ACCOUNTS), 0)

    def test_order(self):
        for i in range(6):
            self.refused("cannot follow", lambda r: r.pop(i))
            self.refused("cannot follow", lambda r: r.insert(i, r[i]))
        self.refused("cannot follow",
                     lambda r: r.__setitem__(slice(5, 7), [r[6], r[5]]))
        self.refused("cannot follow", lambda r: r[2]["data"].update(event=[]))

    def test_agreement_and_contract(self):
        self.refused("negotiation_hash",
                     lambda r: r[0]["data"].update(item="다른 것"))
        self.refused("agreement.total", lambda r: r[0]["data"].update(total=1))

        def swap(r):
            r[1]["data"] = r[8]["data"]
        self.refused("another contract id", swap)
        self.refused("tag mismatch",
                     lambda r: r[1]["data"]["auth_tags"].update(
                         buyer="0" * 64))

        def tampered_and_cut(r):  # 계약 줄에서 끝난 기록도 계약을 확인한다
            r[1]["data"]["auth_tags"]["buyer"] = "0" * 64
            del r[2:]
        self.refused("tag mismatch", tampered_and_cut)

        def reseal(**offer):
            def change(r):
                body = r[1]["data"]["body"]
                body["offer"].update(offer)
                r[1]["data"] = contract.seal(body, KEY)
            return change
        self.refused("differs from the agreement",
                     reseal(quantity=1, unit_price=12300))
        self.refused("differs from the agreement", reseal(item="다른 것"))

        def party(r):
            body = r[1]["data"]["body"]
            body["parties"]["seller"] = "다른 상점"
            r[1]["data"] = contract.seal(body, KEY)
        self.refused("differs from the agreement", party)

    def test_routing(self):
        for changes in ({"decision": "confirm"}, {"reason": "x"}):
            self.refused("routing differs",
                         lambda r: r[3]["data"].update(changes))
        self.refused("unknown key", lambda r: r[3]["data"].update(x=1))
        self.refused("missing key", lambda r: r[3]["data"].pop("at"))
        self.refused("routing differs", lambda r: r[3]["data"]["mandate"]
                     .update(auto_limit=1))
        self.refused("earlier than the created",
                     lambda r: r[3]["data"].update(at=1))
        self.refused("paid is earlier",
                     lambda r: r[3]["data"].update(
                         at=r[4]["data"]["paid_at"] + 1))

    def test_events(self):
        self.refused("paid route differs",
                     lambda r: self.resign(r[4]["data"], route="confirm"))
        self.refused("platform tag mismatch",
                     lambda r: r[4]["data"].update(route="confirm"))
        self.refused("settled_at differs", lambda r: self.resign(
            r[6]["data"], settled_at=r[6]["data"]["settled_at"] + 1))
        for i, reasons in ((11, ("x", "routing: mandate expired",
                                 "person declined: seller is blocked")),
                           (16, ("x", "routing: seller is blocked"))):
            for reason in reasons:
                self.refused("cancelled reason differs", lambda r: self.resign(
                    r[i]["data"], reason=reason))

        def cancelled_auto(r):
            wrapper = r[1]["data"]
            r[4]["data"] = mp.make_event(
                "cancelled", wrapper, r[4]["data"]["paid_at"], KEY,
                reason="person declined: trusted and within auto_limit")
            del r[5:7]
        self.refused("cancelled reason differs", cancelled_auto)

    def test_ledger(self):
        def entry(r):
            return r[5]["data"]["entries"][0]
        self.refused("unbalanced", lambda r: entry(r).update(delta=-1))
        self.refused("unknown account", lambda r: entry(r).update(acct="x"))
        for changes in ({"sum": 1}, {"sum": False}, {"sum": 0.0}, {"x": 1},
                        {"balances": {}}):
            self.refused("ledger differs",
                         lambda r: r[5]["data"].update(changes))
        self.refused("ledger differs", lambda r: r[5]["data"]["balances"]
                     .update(user=-12300.0))
        self.refused("not the settlement's", lambda r: [
            e.update(txn="other") for e in r[5]["data"]["entries"]])
        self.refused("not a list", lambda r: r[5]["data"].update(entries=None))

        def other_split(r):
            entries = r[5]["data"]["entries"]
            entries[1]["delta"] += 1
            entries[2]["delta"] -= 1
            r[5]["data"]["balances"].update(seller=11932, platform=368)
        self.refused("not the settlement's", other_split)

        def mixed_time(r):
            entry(r)["ts"] -= 1
        self.refused("settled_at differs", mixed_time)


if __name__ == "__main__":
    unittest.main()
