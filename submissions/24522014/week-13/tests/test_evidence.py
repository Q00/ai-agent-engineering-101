import contextlib
import copy
import io
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import contract  # noqa: E402
import evidence as ev  # noqa: E402
import negotiate as nego  # noqa: E402
import refund  # noqa: E402
import run_trade as rt  # noqa: E402
import trade_log as tl  # noqa: E402
import verify as v  # noqa: E402
import test_verify as tv  # noqa: E402

KEY = contract.DEMO_KEY
SKU = "Gab7c8b3d"
NAME = "한계란 유정란 20구"
NOW = 1795610000.5


def agreement_of(evidence, prices):
    texts = evidence["transcript"][-len(prices):]
    kinds = ["offer"] + ["counter"] * (len(prices) - 2) + ["accept"]
    messages = [{"round": i // 2 + 1, "from": t["from"], "kind": kinds[i],
                 "unit_price": p, "quantity": 1, "text": t["text"]}
                for i, (t, p) in enumerate(zip(texts, prices))]
    return {"parties": {"buyer": "week13-user-agent",
                        "seller": "kcwarni-mart"},
            "item": f"{NAME} ({SKU})", "quantity": 1,
            "unit_price": prices[-1], "total": prices[-1],
            "messages": messages, "evidence_hash": contract.digest(evidence)}


def sample(prices=(8000, 9700, 9700, 9700)):
    say = [("buyer", f"[실습] {SKU} 얼마인가요?", "sent"),
           ("seller", f"{NAME} 10000크레딧입니다. 재고 3개입니다.",
            "input_required")]
    for i, price in enumerate(prices):
        last = i == len(prices) - 1
        say.append(("buyer", f"[실습] {SKU} {price}에 살게요", "sent")
                   if i % 2 == 0 else
                   ("seller", f"{NAME} {price}크레딧입니다.",
                    "completed" if last else "input_required"))
    evidence = {"agent": "kcwarni-mart",
                "transcript": [{"from": f, "text": t, "state": s}
                               for f, t, s in say],
                "checkout": {"sha256": "a" * 64, "payload": {
                    "item": SKU, "price": prices[-1], "unit": "u1",
                    "task": "t1", "claim": "1+", "iat": int(NOW) - 2}}}
    return agreement_of(evidence, list(prices)), evidence


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = pathlib.Path(folder.name) / "t.jsonl"
        self.mandate = json.loads(
            (ROOT / "mandate.json").read_text(encoding="utf-8"))
        tick = iter(range(1000))
        self.clock = lambda: NOW + next(tick)

    def trade(self, pair=None, ask=lambda s, limit: True):
        pair = pair or sample()
        return rt.run(None, self.mandate, self.log, None, ask, None,
                      self.clock, lambda *_: None, talk=lambda: pair)

    def verify(self, raw=None):
        if raw is not None:
            self.log.write_bytes(raw)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = v.main([str(self.log), "--mandate",
                           str(ROOT / "mandate.json")])
        self.out = out.getvalue()
        return code

    def check_log_refuses(self, raw):
        with self.assertRaises((rt.RunError,) + rt.ERRORS):
            rt.check_log(tl.parse(raw)[0], KEY)


class GoodTest(Base):
    def test_settled_then_refunded(self):
        cid = self.trade()
        records = tl.load(self.log)
        self.assertEqual([v.label(r) for r in records],
                         ["evidence", "negotiation", "contract", "created",
                          "routing", "paid", "ledger", "settled"])
        self.assertEqual(records[4]["data"]["decision"], "confirm")
        self.assertEqual(self.verify(), 0, self.out)
        line = refund.refund(self.log, cid, "r", self.clock, lambda *_: None)
        self.assertTrue(line.endswith("일치"))
        self.assertEqual(self.verify(), 0, self.out)
        rt.check_log(tl.load(self.log), KEY)

    def test_offer_signed_at_once(self):
        self.trade(sample((9000, 9000)))
        self.assertEqual(self.verify(), 0, self.out)

    def test_cancelled_by_person(self):
        with self.assertRaises(rt.RunError) as caught:
            self.trade(ask=lambda s, limit: False)
        self.assertEqual(caught.exception.code, 3)
        self.assertEqual(self.verify(), 0, self.out)

    def test_after_a_plain_trade(self):
        scenario = nego.load_scenario(ROOT / "scenarios.json", "auto")
        rt.run(scenario, self.mandate, self.log, clock=self.clock,
               out=lambda *_: None)
        self.trade()
        self.assertEqual(self.verify(), 0, self.out)

    def test_evidence_only_is_unfinished(self):
        self.trade()
        first = self.log.read_bytes().splitlines(True)[0]
        self.log.write_bytes(first)
        self.assertEqual(self.verify(), 1)
        cid = json.loads(first)["contract_id"]
        with self.assertRaisesRegex(rt.RunError, "unfinished"):
            refund.refund(self.log, cid, "r", self.clock, lambda *_: None)

    def test_old_agreement_rules_stay(self):
        agreement, _ = sample()
        del agreement["evidence_hash"]
        nego.check_agreement(agreement)
        for bad in ("", "A" * 64, 5, None, "a" * 63):
            agreement["evidence_hash"] = bad
            with self.assertRaises(nego.NegotiationError):
                nego.check_agreement(agreement)


class BadTest(Base):
    """한 곳씩 고치고, 공개 키로 해시와 태그를 다시 맞춘 기록도 거부한다."""

    def rebuilt(self, change, rehash=True):
        records = copy.deepcopy(self.records)
        change(records)
        by = {r["type"]: r["data"] for r in records if r["type"] != "event"}
        if rehash and "evidence" in by:
            by["negotiation"]["evidence_hash"] = v.digest(by["evidence"])
        body = by["contract"]["body"]
        body["negotiation_hash"] = v.digest(by["negotiation"])
        for r in records:
            if r["type"] == "contract":
                tv.retag(r)
            if r["type"] == "event":
                r["data"]["contract_hash"] = v.digest(body)
                tv.retag(r)
        return tv.build(records)

    def setUp(self):
        super().setUp()
        self.trade()
        self.records = tl.load(self.log)
        self.assertEqual(self.rebuilt(lambda r: None), self.log.read_bytes())

    def refused(self, change, rehash=True):
        raw = self.rebuilt(change, rehash)
        self.check_log_refuses(raw)
        self.assertEqual(self.verify(raw), 1)
        self.assertIn("FAIL", self.out)

    def both(self, r, i, text):
        """대화와 합의문의 글을 같이 바꾼다."""
        r[0]["data"]["transcript"][2 + i]["text"] = text
        r[1]["data"]["messages"][i]["text"] = text

    def test_pairing(self):
        self.refused(lambda r: r.pop(0), rehash=False)
        self.refused(lambda r: r[1]["data"].pop("evidence_hash"), False)
        self.refused(lambda r: r[1]["data"].update(evidence_hash="0" * 64),
                     False)
        self.refused(lambda r: r.insert(1, copy.deepcopy(r[0])))
        self.refused(lambda r: r.insert(1, r.pop(0)))

    def test_words(self):
        def talk(r, i, **kw):
            r[0]["data"]["transcript"][i].update(kw)
        for i, kw in ((2, {"text": f"{SKU} 1에 살게요"}), (5, {"text": "다름"}),
                      (0, {"from": "seller"}), (0, {"state": "completed"}),
                      (1, {"state": "completed"}), (1, {"text": " "}),
                      (5, {"state": "input_required"}), (1, {"x": 1})):
            with self.subTest(i=i, kw=kw):
                self.refused(lambda r: talk(r, i, **kw))
        for i, text in ((0, f"{SKU} 8001에 살게요"), (0, "G00000000 8000에 살게요"),
                        (0, "8000에 살게요"),
                        (0, f"{SKU} 8000에 살게요 {SKU} 8000에 살게요"),
                        (1, f"{NAME} 9800크레딧"), (1, "두부 9700크레딧"),
                        (3, f"{NAME} 9700크레딧 9700크레딧"),
                        (3, f"{NAME} 없음")):
            with self.subTest(i=i, text=text):
                self.refused(lambda r: self.both(r, i, text))

    def test_transcript_length(self):
        def cut(r):
            del r[0]["data"]["transcript"][:4]

        def grow(r, pairs):
            t = r[0]["data"]["transcript"]
            t[:0] = copy.deepcopy(t[:2]) * pairs
        self.refused(cut)
        self.refused(lambda r: grow(r, 4))
        self.refused(lambda r: r[0]["data"]["transcript"].pop(0))
        self.assertEqual(self.verify(self.rebuilt(lambda r: grow(r, 3))), 0)

    def test_checkout(self):
        def payload(r, name, value):
            r[0]["data"]["checkout"]["payload"][name] = value
        for name, value in (("item", "G00000000"), ("item", None),
                            ("price", 9701), ("price", 9699),
                            ("price", 9700.0), ("price", True), ("iat", 0),
                            ("iat", int(NOW) + 5), ("iat", "x")):
            with self.subTest(name=name, value=value):
                self.refused(lambda r: payload(r, name, value))
        for sha in ("A" * 64, "a" * 63, 1, None):
            self.refused(lambda r: r[0]["data"]["checkout"].update(sha256=sha))
        self.refused(lambda r: r[0]["data"]["checkout"].update(raw="jwt"))
        self.refused(lambda r: r[0]["data"]["checkout"].update(payload=[]))

    def test_agent_and_item(self):
        self.refused(lambda r: r[0]["data"].update(agent="두레상점"))
        self.refused(lambda r: r[0]["data"].update(extra=1))

        def item(r, value):
            r[1]["data"]["item"] = value
            r[2]["data"]["body"]["offer"]["item"] = value
        for value in (NAME, f"{NAME} (G00000000)", f"두부 ({SKU})"):
            self.refused(lambda r: item(r, value))

    def test_quantity(self):
        def two(r):
            a, offer = r[1]["data"], r[2]["data"]["body"]["offer"]
            for m in a["messages"]:
                m["quantity"] = 2
            for part in (a, offer):
                part["quantity"], part["total"] = 2, 2 * a["unit_price"]
        raw = self.rebuilt(two)
        self.check_log_refuses(raw)
        self.assertEqual(self.verify(raw), 1)
        self.assertIn("수량", self.out)
        a, e = sample()
        a["quantity"] = 2
        with self.assertRaisesRegex(contract.ContractError, "quantity"):
            ev.check(e, a)

    def test_evidence_line_alone_is_checked(self):
        record = copy.deepcopy(self.records[0])
        record["data"]["transcript"][1]["state"] = "completed"
        self.check_log_refuses(tv.build([record]))

    def test_run_writes_nothing_when_checkout_is_from_the_future(self):
        self.log.unlink()
        for ahead, good in ((1, False), (10**6, False), (0, True)):
            pair = sample()
            pair[1]["checkout"]["payload"]["iat"] = int(NOW) + ahead
            pair[0]["evidence_hash"] = contract.digest(pair[1])
            self.clock = lambda: int(NOW)
            if good:
                self.trade(pair)
                self.assertEqual(self.verify(), 0, self.out)
            else:
                with self.assertRaisesRegex(rt.RunError, "later than"):
                    self.trade(pair)
                self.assertFalse(self.log.exists())

    def test_run_writes_nothing_when_evidence_is_wrong(self):
        self.log.unlink()
        for change in (lambda a, e: e.update(agent="x"),
                       lambda a, e: a.pop("evidence_hash"),
                       lambda a, e: a.update(total=1),
                       lambda a, e: a["messages"][1].update(kind="offer"),
                       lambda a, e: e["checkout"]["payload"].update(price=1)):
            a, e = sample()
            change(a, e)
            with self.assertRaises(rt.ERRORS):
                self.trade((a, e))
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
