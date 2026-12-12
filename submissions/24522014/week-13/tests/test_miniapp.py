import base64
import contextlib
import copy
import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import check_checkout  # noqa: E402
import mock_payment as mp  # noqa: E402
import refund  # noqa: E402
import run_miniapp as rm  # noqa: E402
import run_trade as rt  # noqa: E402
import trade_log as tl  # noqa: E402
import user_agent as ua  # noqa: E402
import verify as v  # noqa: E402

CONFIG = rm.load_config(ROOT / "miniapp.json")
SKU, NAME = CONFIG["sku"], CONFIG["name"]
CARD = "https://shop.example/card"
A2A = "https://shop.example/a2a"


def b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def token(price, item=SKU, **more):
    body = {"item": item, "price": price, "unit": "u", "task": "t",
            "claim": "1+", "iat": 1764000000, **more}
    return ".".join((b64(b'{"alg":"EIP191"}'), b64(json.dumps(body).encode()),
                     b64(b"sig")))


def answer(text, state="TASK_STATE_INPUT_REQUIRED", tokens=(), task="task1"):
    return {"jsonrpc": "2.0", "id": 1, "result": {"task": {
        "id": task, "status": {"state": state, "message": {
            "parts": [{"text": text}]}},
        "artifacts": [{"parts": [{"data": {"checkout_jwt": t}}]}
                      for t in tokens]}}}


def quote(price, count=3):
    return answer(f"{NAME} {price}크레딧입니다. 등급 1+, 재고 {count}개입니다.")


def counter(price):
    return answer(f"{NAME} {price}크레딧까지 가능합니다.")


def signed(price, text=None, jwt=None):
    return answer(text or f"{NAME} {price}크레딧입니다. 결제서는 data에.",
                  "TASK_STATE_COMPLETED", [jwt or token(price)])


class Market:
    """가짜 시장과 상점. 진짜 주소를 부르지 않는다."""

    def __init__(self, answers=()):
        self.answers, self.sent, self.gets = list(answers), [], []
        self.restock = [{"open": False, "now": 1000, "opens_at": 2000}]
        self.stock = {SKU: 3}
        self.card = {"supportedInterfaces": [{"url": A2A}]}
        self.agents = [{"name": "other", "card": "https://o.example"},
                       {"name": "kcwarni-mart", "card": CARD}]

    def __call__(self, url, body=None):
        if body is not None:
            assert url == A2A
            self.sent.append(copy.deepcopy(body))
            reply = self.answers.pop(0)
            if isinstance(reply, BaseException):
                raise reply
            return reply
        self.gets.append(url)
        if url == ua.MARKET + "/api/restock":
            return self.restock.pop(0) if len(self.restock) > 1 \
                else self.restock[0]
        if url == ua.MARKET + "/api/shops":
            return {"shops": [{"name": "kcwarni-mart", "stock": self.stock}]}
        if url == ua.MARKET + "/api/agents":
            return {"agents": self.agents}
        assert url == CARD, url
        return self.card

    def texts(self):
        return [b["params"]["message"]["parts"][0]["text"] for b in self.sent]


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.log = self.folder / "trade-miniapp.jsonl"
        self.raw = self.folder / "raw.txt"
        self.slept = []

    def go(self, market, answer="y", ready=lambda: None, log=None):
        def ask(summary, limit):
            self.summary = summary
            if answer is None:
                raise rt.RunError("no answer from a person", 5)
            return answer == "y"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = rm.main(["--log", str(log or self.log), "--talks",
                            str(self.folder), "--raw", str(self.raw)],
                           market, ask, ready, self.slept.append)
        self.text = out.getvalue() + err.getvalue()
        return code

    def talks(self):
        files = sorted(self.folder.glob("miniapp-talk-*.jsonl"))
        return [[json.loads(x) for x in f.read_text("utf-8").splitlines()]
                for f in files]

    def result(self):
        return self.talks()[-1][-1]["result"]

    def verify(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = v.main([str(self.log), "--mandate",
                           str(ROOT / "mandate.json")])
        self.assertEqual(code, 0, out.getvalue())


class AgreedTest(Base):
    def test_signed_at_first_offer(self):
        m = Market([quote(9405), signed(8464)])
        self.assertEqual(self.go(m), 0, self.text)
        self.assertEqual(m.texts(), [
            f"{ua.PREFIX}{SKU} 얼마인가요?", f"{ua.PREFIX}{SKU} 8464에 살게요"])
        self.verify()
        records = tl.load(self.log)
        self.assertEqual(records[0]["type"], "evidence")
        self.assertEqual(records[4]["data"]["reason"], "seller is not trusted")
        self.assertEqual(self.summary["total"], 8464)
        self.assertEqual(self.result(), "agreement")

    def test_counter_then_signed_and_refund(self):
        m = Market([quote(9000), counter(8730), signed(8730)])
        self.assertEqual(self.go(m), 0, self.text)
        self.assertEqual(m.texts()[1:], [f"{ua.PREFIX}{SKU} 8100에 살게요",
                                         f"{ua.PREFIX}{SKU} 8730에 살게요"])
        self.verify()
        cid = tl.load(self.log)[0]["contract_id"]
        line = refund.refund(self.log, cid, "r", out=lambda *_: None)
        self.assertTrue(line.endswith("일치"))
        self.verify()

    def test_message_shape(self):
        m = Market([quote(9000), signed(8100)])
        self.go(m)
        first, second = (b["params"]["message"] for b in m.sent)
        self.assertNotIn("taskId", first)
        self.assertEqual(second["taskId"], "task1")
        self.assertEqual(first["role"], "ROLE_USER")
        self.assertEqual(first["metadata"], {"from": "week13-user-agent"})
        self.assertNotEqual(first["messageId"], second["messageId"])
        self.assertEqual(m.sent[0]["method"], "SendMessage")

    def test_raw_checkout_and_address_stay_out(self):
        jwt = token(8100)
        self.go(Market([quote(9000), signed(8100)]))
        self.assertEqual(self.raw.read_text(), jwt + "\n")
        for path in [self.log, *self.folder.glob("miniapp-talk-*")]:
            text = path.read_text("utf-8")
            self.assertNotIn(jwt, text)
            self.assertNotIn(jwt.split(".")[2], text)
            self.assertNotIn("shop.example", text)
            self.assertIn(hashlib.sha256(jwt.encode()).hexdigest(), text)

    def test_budget_caps_the_first_offer(self):
        m = Market([quote(20000), signed(12900)])
        self.assertEqual(self.go(m), 0, self.text)

    def test_second_trade_appends(self):
        self.go(Market([quote(9000), signed(8100)]))
        before = self.log.read_bytes()
        with mock.patch("time.strftime", lambda *_: "y"):
            self.assertEqual(
                self.go(Market([quote(9000), signed(8100)])), 0, self.text)
        self.assertTrue(self.log.read_bytes().startswith(before))
        self.verify()

    def test_person_says_no(self):
        self.assertEqual(self.go(Market([quote(9000), signed(8100)]), "n"), 3)
        self.verify()

    def test_no_answer_then_next_run_refused(self):
        self.assertEqual(self.go(Market([quote(9000), signed(8100)]), None), 5)
        m = Market([quote(9000), signed(8100)])
        self.assertEqual(self.go(m), 1)
        self.assertIn("unfinished", self.text)
        self.assertEqual(m.gets + m.sent, [])


class NoAgreementTest(Base):
    def ends(self, result, code, *answers):
        for old in self.folder.glob("miniapp-talk-*"):
            old.unlink()
        m = Market(answers)
        self.assertEqual(self.go(m), code, self.text)
        self.assertEqual(self.result(), result)
        self.assertFalse(self.log.exists())
        self.assertEqual(m.answers, [])
        return m

    def test_unreachable(self):
        for bad in (OSError(), ValueError(), RecursionError(), {}, [], None,
                    {"error": {}}, {"result": {"task": {"id": "x"}}}):
            with self.subTest(bad=bad):
                self.ends("unreachable", 1, bad)
        m = self.ends("unreachable", 1, quote(9000), TimeoutError())
        self.assertEqual(len(m.sent), 2)  # 다시 보내지 않는다
        self.ends("unreachable", 1, OSError("https://secret.example"))
        self.assertNotIn("secret", json.dumps(self.talks()) + self.text)

    def test_wrong_item(self):
        self.ends("wrong_item", 1, answer("두부 900크레딧입니다."))
        self.ends("wrong_item", 1, quote(9000),
                  signed(8100, jwt=token(8100, "G00000000")))
        self.ends("wrong_item", 1, quote(9000), signed(8100, "두부 8100크레딧"))

    def test_wrong_price(self):
        self.ends("wrong_price", 1, quote(9000), signed(8100, jwt=token(8000)))
        self.ends("wrong_price", 1, quote(9000), signed(8100, jwt=token(8200)))
        self.ends("wrong_price", 1, quote(9000),
                  signed(8100, jwt=token(8100.0)))
        self.ends("wrong_price", 1, quote(9000),
                  signed(8100, f"{NAME} 8000크레딧입니다."))

    def test_no_stock(self):
        many = answer("찾으시는 물건은 지금 없습니다. 있는 식품: 콩나물 "
                      "3575크레딧, 시금치 7085크레딧")
        self.ends("no_stock", 4, many)
        self.ends("no_stock", 4, quote(9000), many)
        self.ends("no_stock", 4, quote(9000), answer("다른 손님이 결제 중입니다."))

    def test_unclear(self):
        self.ends("unclear", 4, answer("두부 1크레딧 콩 2크레딧"))
        self.ends("unclear", 4, answer("잠시 바빠서 답을 못 했어요."))
        self.ends("unclear", 4, answer(f"{NAME} 0크레딧"))
        self.ends("unclear", 4, quote(1))
        self.ends("unclear", 4, signed(9000))
        self.ends("unclear", 4, answer(" "))
        self.ends("unclear", 4, quote(9000), counter(8100))
        self.ends("unclear", 4, quote(9000), counter(8000))
        self.ends("unclear", 4, quote(9000), answer("x", "TASK_STATE_COMPLETED"))
        self.ends("unclear", 4, quote(9000), answer("x", "TASK_STATE_REJECTED"))
        self.ends("unclear", 4, quote(9000), answer("x", tokens=[token(8100)]))
        self.ends("unclear", 4, quote(9000), answer(
            "x", "completed", [token(8100), token(8100)]))
        self.ends("unclear", 4, quote(9000), signed(8100, jwt="a.b"))
        self.ends("unclear", 4, quote(9000), signed(8100, jwt="a.%%.c"))
        self.ends("unclear", 4, quote(9000),
                  signed(8100, jwt=token(8100, iat="x")))

    def test_state_must_match_the_checkout(self):
        good = f"{NAME} 8100크레딧입니다."
        self.ends("unclear", 4, quote(9000),
                  answer(f"{NAME} 8500크레딧까지 가능합니다.",
                         "TASK_STATE_COMPLETED"))
        self.ends("unclear", 4, quote(9000), answer(good, tokens=[token(8100)]))
        self.ends("unclear", 4, answer(f"{NAME} 9000크레딧", "rejected"))
        self.ends("unclear", 4, quote(9000), answer(
            good, "completed", [token(8100), token(8100)]))

    def test_address_or_token_text_is_not_kept(self):
        for text in (f"{NAME} 9000크레딧 https://x.example",
                     f"{NAME} 9000크레딧 eyJabc", "x" * 2001):
            self.ends("unclear", 4, answer(text))
            self.assertNotIn(text, json.dumps(self.talks(),
                                              ensure_ascii=False))

    def test_no_deal(self):
        self.ends("no_deal", 4, quote(9000), counter(12901))
        m = self.ends("no_deal", 4, quote(9000), *map(counter, (
            8200, 8300, 8400, 8500, 8600)))
        self.assertEqual(len(m.sent), 6)

    def test_talk_takes_too_long(self):
        agent = ua.UserAgent(Market([quote(9000)]), A2A, CONFIG,
                             ua.TalkFile(self.folder / "t"), None,
                             iter([0, 1, 91]).__next__)
        with self.assertRaisesRegex(ua.TalkEnd, "too long"):
            agent.negotiate()

    def test_interrupt_is_recorded(self):
        with self.assertRaises(KeyboardInterrupt):
            self.go(Market([KeyboardInterrupt()]))
        self.assertEqual(self.result(), "stopped")
        self.assertFalse(self.log.exists())


class BeforeTest(Base):
    """한 마디도 보내지 않고, 파일도 남기지 않는다."""

    def stopped(self, m, code=1, **kw):
        self.assertEqual(self.go(m, **kw), code, self.text)
        self.assertEqual(m.sent, [])
        self.assertEqual(self.talks(), [])
        self.assertFalse(self.log.exists())

    def test_not_a_terminal(self):
        def ready():
            raise rt.RunError("confirm needs a person at a terminal", 5)
        m = Market()
        self.stopped(m, 5, ready=ready)
        self.assertEqual(m.gets, [])

    def test_restock(self):
        closed = {"open": False, "now": 1000, "opens_at": 2000}
        for bad in ({**closed, "open": True}, {**closed, "open": None},
                    {**closed, "opens_at": 1120}, {**closed, "opens_at": 900},
                    {**closed, "opens_at": None}, {}, [], None):
            for order in ([bad], [closed, bad]):
                m = Market()
                m.restock = list(order)
                with self.subTest(bad=bad, order=len(order)):
                    self.stopped(m)
        m = Market([quote(9000), signed(8100)])
        m.restock = [{**closed, "opens_at": 1121}]
        self.slept.clear()
        self.assertEqual(self.go(m), 0)
        self.assertEqual(self.slept, [31])

    def test_stock(self):
        for stock in ({}, {SKU: 1}, {SKU: None}, {SKU: "3"}, None):
            m = Market()
            m.stock = stock
            self.stopped(m)

    def test_addresses(self):
        for card in (None, "http://shop.example", "file:///c:/x", "https://",
                     "https://[", 5):
            m = Market()
            m.agents[1]["card"] = card
            self.stopped(m)
            m = Market()
            m.card = {"supportedInterfaces": [{"url": card}]}
            self.stopped(m)
        m = Market()
        m.agents.append(dict(m.agents[1]))
        self.stopped(m)
        for card in ({}, [], {"supportedInterfaces": []}):
            m = Market()
            m.card = card
            self.stopped(m)

    def test_market_down(self):
        def down(url, body=None):
            raise OSError("https://secret.example")
        down.sent = []
        self.stopped(down)
        self.assertNotIn("secret", self.text)

    def test_submitted_log_is_refused(self):
        m = Market()
        self.stopped(m, log=self.folder / "Trade.jsonl")
        self.assertEqual(m.gets, [])

    def test_locked_log(self):
        pathlib.Path(f"{self.log}.lock").write_text("1")
        m = Market()
        self.stopped(m)
        self.assertEqual(m.gets, [])

    def test_talk_file_is_never_reused(self):
        (self.folder / "miniapp-talk-x.jsonl").write_text("{}\n")
        m = Market([quote(9000), signed(8100)])
        with mock.patch("time.strftime", lambda *_: "x"):
            self.assertEqual(self.go(m), 1)
        self.assertEqual(m.sent, [])

    def test_mandate(self):
        good = mp.load_mandate(ROOT / "mandate.json")
        for change in ({"revoked": True}, {"valid_until": 1},
                       {"blocked": ["kcwarni-mart"]}):
            m = Market()
            with mock.patch.object(mp, "load_mandate",
                                   lambda _: {**good, **change}):
                self.stopped(m)
            self.assertEqual(m.gets, [])

    def test_three_runs_at_most(self):
        for n in range(3):
            (self.folder / f"miniapp-talk-{n}.jsonl").write_text("{}\n")
        m = Market()
        self.assertEqual(self.go(m), 1)
        self.assertEqual(m.sent + m.gets, [])


class WordsTest(unittest.TestCase):
    def test_disclosure_has_no_trigger_words(self):
        for word in ("결제", "구매", "주문", "살게", "살래", "사겠", "진행",
                     "checkout", "체크아웃", "환불", "정산", "송금", "이체",
                     "입금", "해시", "고장", "항의", "불만", "보증", "돈을 냈",
                     "있나요", "재고", "찾", "파시", "아니라", "말고", "필요 없",
                     "않겠", "가능", "하겠습니다", "크레딧"):
            self.assertNotIn(word, ua.PREFIX)
        self.assertFalse(any(c.isdigit() for c in ua.PREFIX))
        for said in ("수업 실습", "모의", "돈을 내지 않"):
            self.assertIn(said, ua.PREFIX)

    def test_no_redirects(self):
        self.assertIsNone(ua._NoRedirect().redirect_request(
            None, None, 307, "", {}, "https://x.example"))

    def test_real_http_is_not_used_here(self):
        http = ua.Http()
        sent = []

        class Answer(io.BytesIO):
            pass

        def open_(request, timeout):
            sent.append((request, timeout))
            return Answer(b'{"a": 1}')
        http._opener = mock.Mock(open=open_)
        self.assertEqual(http("https://x.example", {"b": 1}), {"a": 1})
        request, timeout = sent[0]
        self.assertEqual(request.get_header("A2a-version"), "1.0")
        self.assertEqual(request.data, b'{"b": 1}')
        self.assertEqual(timeout, ua.TIMEOUT)
        http("https://x.example")
        self.assertIsNone(sent[1][0].data)
        with mock.patch.object(ua, "MAX_REPLY", 3):
            with self.assertRaises(ValueError):
                http("https://x.example")


class CheckCheckoutTest(Base):
    def check(self, recover=lambda t: check_checkout.WALLET):
        with contextlib.redirect_stdout(io.StringIO()):
            return check_checkout.check(self.raw, self.log, recover)

    def test_all(self):
        self.go(Market([quote(9000), signed(8100)]))
        self.assertTrue(self.check())
        self.assertFalse(self.check(lambda t: "0x0"))
        raw = self.log.read_text("utf-8")
        self.log.write_text(raw.replace('"price":8100', '"price":8101'),
                            "utf-8")
        self.assertFalse(self.check())
        self.log.write_text(raw, "utf-8")
        self.raw.write_text("a.b.c\n")
        self.assertFalse(self.check())
        self.log.write_text("")
        self.assertFalse(self.check())


if __name__ == "__main__":
    unittest.main()
