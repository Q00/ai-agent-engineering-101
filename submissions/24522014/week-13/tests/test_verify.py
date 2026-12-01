import contextlib
import copy
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import verify as v  # noqa: E402

REAL = ROOT / "logs" / "trade.jsonl"
SIZE = 10182  # 거래 (a), (b), (b)의 환불까지의 바이트 수
A, B = "wk13-5088ede82d059240", "wk13-0b62bf1146fa0a17"


def tag(value):
    import hmac
    return hmac.new(v.DEMO_KEY, v.canonical(value),
                    hashlib.sha256).hexdigest()


def retag(record):
    """데모 키로 이벤트 태그나 계약 해시·태그를 새로 만든다."""
    data = record["data"]
    if record["type"] == "event":
        data.pop("platform_auth_tag", None)
        data["platform_auth_tag"] = tag(data)
    if record["type"] == "contract":
        data["hash"] = v.digest(data["body"])
        data["auth_tags"] = {r: tag({"contract_hash": data["hash"],
                                     "party": r})
                             for r in ("buyer", "seller")}


def build(records):
    """seq와 앞줄 해시를 다시 맞춘 기록 바이트."""
    out, prev = b"", "0" * 64
    for number, record in enumerate(records, 1):
        line = v.canonical(dict(record, seq=number, prev=prev))
        prev = hashlib.sha256(line).hexdigest()
        out += line + b"\n"
    return out


def leaves(node, path=()):
    items = node.items() if isinstance(node, dict) else enumerate(node)
    for name, value in items:
        if isinstance(value, (dict, list)) and value:
            yield from leaves(value, path + (name,))
        else:
            yield path + (name,), value


def put(node, path, value):
    for name in path[:-1]:
        node = node[name]
    node[path[-1]] = value


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.log = self.folder / "trade.jsonl"
        self.mandate = self.folder / "mandate.json"
        shutil.copy(ROOT / "mandate.json", self.mandate)
        self.raw = REAL.read_bytes()[:SIZE]
        self.records = [json.loads(x) for x in self.raw.splitlines()]

    def verify(self, raw=None, *more):
        if raw is not None:
            self.log.write_bytes(raw)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = v.main([str(self.log), "--mandate", str(self.mandate),
                           *more])
        self.lines = out.getvalue().splitlines()
        self.assertEqual(self.lines[-1], "FAIL" if code else "PASS")
        self.assertEqual(len(self.lines), len(v.Verifier.CHECKS) + 1)
        return code

    def passes(self, raw, *more):
        self.assertEqual(self.verify(raw, *more), 0, self.lines)
        self.assertTrue(all(x.startswith("PASS") for x in self.lines))

    def fails(self, check, raw, *more):
        self.assertEqual(self.verify(raw, *more), 1)
        first = next(x for x in self.lines if x.startswith("FAIL"))
        if check:
            self.assertTrue(first.startswith(f"FAIL {check}"), first)

    def changed(self, change, tagged=None):
        records = copy.deepcopy(self.records)
        change(records)
        if tagged is not None:
            retag(records[tagged])
        return build(records)


class PassTest(Base):
    def test_real_log_is_unchanged(self):
        before = REAL.read_bytes()
        self.log = REAL
        self.mandate = ROOT / "mandate.json"
        self.assertEqual(self.verify(), 0)
        self.assertIn(hashlib.sha256(before).hexdigest(), self.lines[0])
        self.assertEqual(REAL.read_bytes(), before)

    def test_prefixes(self):
        for count in (7, 14, 16):
            self.passes(build(self.records[:count]))
        self.assertEqual(build(self.records), self.raw)
        for count in set(range(16)) - {0, 7, 14}:
            self.fails("순서·상태 전이", build(self.records[:count]))

    def test_sha256(self):
        good = hashlib.sha256(self.raw).hexdigest()
        self.passes(self.raw, "--sha256", good)
        self.passes(self.raw, "--sha256", good.upper())
        self.fails("sha256", self.raw, "--sha256", "0" * 64)
        self.fails("sha256", self.raw, "--sha256", "")

    def test_standalone(self):
        shutil.copy(ROOT / "verify.py", self.folder)
        self.log.write_bytes(self.raw)
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", "verify.py",
             "trade.jsonl", "--mandate", "mandate.json"],
            cwd=self.folder, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["mandate.json", "trade.jsonl", "verify.py"])
        self.assertEqual(self.log.read_bytes(), self.raw)
        names = {"contract", "mock_payment", "state", "negotiate",
                 "trade_log", "run_trade", "refund"}
        source = (ROOT / "verify.py").read_text(encoding="utf-8")
        for name in names:
            self.assertNotRegex(source, rf"(?m)^\s*(import|from) {name}\b")

    def test_key_env(self):
        with mock.patch.dict(os.environ, {"WK13_T": "meshkit-demo-key",
                                          "WK13_U": "other", "WK13_E": ""}):
            self.passes(self.raw, "--key-env", "WK13_T")
            self.fails("계약 인증 태그", self.raw, "--key-env", "WK13_U")
            self.fails("키", self.raw, "--key-env", "WK13_E")
            self.fails("키", self.raw, "--key-env", "WK13_MISSING")


class FileTest(Base):
    def test_files(self):
        self.fails("파일", None)  # 없는 파일
        self.fails("파일", b"")
        self.fails("줄 형식", self.raw[:-1])
        self.fails("줄 형식", self.raw[:-30])
        self.fails("줄 형식", self.raw.replace(b"\n", b"\r\n"))
        self.fails("줄 형식", b"\n")
        for bad in (b"{", b"[]", b"null", b"1", bytes([0xFF]), b"[" * 99999,
                    b"9" * 5000, bytes([0xEF, 0xBB, 0xBF]) + b"{}"):
            self.fails("줄 형식", bad + b"\n")
        first = self.raw.split(b"\n")[0]
        for old, new in ((b'"seq":1,', b'"seq":NaN,'),
                         (b'"seq":1,', b'"seq":1e999,'),
                         (b'"seq":1,', b'"seq":' + b"9" * 400 + b","),
                         (b'"seq":1,', b'"seq":true,'),
                         (b'"seq":1,', b'"seq":1,"seq":1,'),
                         (b'"seq":1,', b'"seq":1, '),
                         (b'"seq":1,', b'"seq":1,"x":1,')):
            self.assertIn(old, first)
            self.fails("줄 형식", self.raw.replace(old, new, 1))
        self.mandate.unlink()
        self.fails("mandate", self.raw)

    def test_chain(self):
        self.fails("앞줄 해시", self.raw.replace(b"0" * 64, b"1" * 64, 1))
        self.fails("앞줄 해시",
                   self.raw.replace("국산".encode(), "중국".encode(), 1))

    def test_line_fields(self):
        for changes in ({"type": "x"}, {"type": []}, {"data": []},
                        {"contract_id": ""}, {"contract_id": 1}):
            self.fails("줄 형식",
                       self.changed(lambda r: r[0].update(changes)))

        self.fails("줄 형식", self.changed(lambda r: r[0].update(x=1)))
        self.fails("줄 형식", self.changed(
            lambda r: r[0]["data"].update(zz=float("nan"))))

    def test_huge_and_odd_values(self):
        for value in (10**400, 1e308, -1, 0, True, None, "x", [], {},
                      [[]], 1.5):
            for i in (0, 1, 2, 3, 4, 5, 6, 14, 15):
                for name, old in list(self.records[i]["data"].items()):
                    if type(old) is type(value) and old == value:
                        continue  # 원래 값과 같음 (sum 0)
                    self.fails(None, self.changed(
                        lambda r: r[i]["data"].update({name: value})))

    def test_mandate_file(self):
        good = json.loads(self.mandate.read_text(encoding="utf-8"))
        for changes in ({"auto_limit": True}, {"auto_limit": 0},
                        {"auto_limit": 2**53},
                        {"valid_until": 1.5}, {"revoked": 0},
                        {"trusted": "x"}, {"trusted": [1]},
                        {"blocked": ["두레상점"]},
                        {"trusted": ["가", "가"]}, {"x": 1}):
            self.mandate.write_text(json.dumps({**good, **changes}),
                                    encoding="utf-8")
            self.fails("mandate", self.raw)
        for bad in ("{", "[]", "", json.dumps(good)[:-1] + ',"revoked":false}',
                    json.dumps(good).replace("30000", "NaN")):
            self.mandate.write_text(bad, encoding="utf-8")
            self.fails("mandate", self.raw)
        # 거래 때와 다른 mandate: 판정 결과가 같아도 실패
        for changes in ({"auto_limit": 30001}, {"blocked": []}):
            self.mandate.write_text(json.dumps({**good, **changes}),
                                    encoding="utf-8")
            self.fails("라우팅", self.raw)


class OrderTest(Base):
    def test_drop_repeat_swap(self):
        for i in range(16):
            self.fails(None, self.changed(lambda r: r.pop(i)))
            self.fails(None, self.changed(lambda r: r.insert(i, r[i])))
            for j in range(i):
                def swap(r):
                    r[i], r[j] = r[j], r[i]
                self.fails(None, self.changed(swap))

    def test_the_two_accepted_before(self):
        self.fails("순서·상태 전이", self.changed(lambda r: r.pop(6)))

        def swap(r):
            r[6], r[7] = r[7], r[6]
        self.fails("순서·상태 전이", self.changed(swap))

    def test_contract_id_of_a_line(self):
        for i in range(16):
            for other in ("zz", A, B):
                if other != self.records[i]["contract_id"]:
                    self.fails("순서·상태 전이", self.changed(
                        lambda r: r[i].update(contract_id=other)))

    def test_lines_after_a_trade(self):
        r = self.records
        self.fails("순서·상태 전이", build(r[:7] + [r[4], r[6]]))
        cancelled = copy.deepcopy(r[:5])
        cancelled[4]["data"] = {"event": "cancelled"}
        self.fails("순서·상태 전이",
                   build(cancelled + [dict(r[14], contract_id=A),
                                      dict(r[15], contract_id=A)]))

    def test_refund_placement(self):
        def line(title, after, before, tail=" → 일치"):
            return title + ": " + ", ".join(
                f"{n} {after[n]} = {before[n]}" for n in v.ACCOUNTS) + tail
        a = {"user": -12300, "seller": 11931, "platform": 369}
        zero = dict.fromkeys(v.ACCOUNTS, 0)
        sums = ("환불 후 이 계약의 user·seller 합 = 거래 전 (사이에 다른 "
                "거래가 있어 계약별 합으로 비교)")

        def refund_a(at, running, before_line):
            entries = [{"txn": A, "acct": n, "delta": -a[n], "ts": at}
                       for n in v.ACCOUNTS]
            balances = {n: running[n] - a[n] for n in v.ACCOUNTS}
            ledger = {"type": "ledger", "contract_id": A, "data": {
                "entries": entries, "balances": balances, "sum": 0,
                "before": zero, "check": before_line}}
            event = copy.deepcopy(self.records[15])
            event["contract_id"] = A
            event["data"].update(
                contract_id=A, amount=12300, refunded_at=at,
                contract_hash=self.records[1]["data"]["hash"],
                reversal_hash=v.digest({"entries": entries}))
            retag(event)
            return [ledger, event]
        r = self.records
        # (a)의 환불이 파일 끝에: 계약별 합으로 비교
        late = refund_a(1795574800, a, line(sums, zero, zero))
        self.passes(build(r + late))
        both = {"user": -56300, "seller": 54611, "platform": 1689}
        end = refund_a(1795574800, both, line(sums, zero, zero))
        self.passes(build(r[:14] + end))
        # 계약별 합을 쓸 자리에 파일 전체 잔고 줄을 쓰면 실패
        wrong = refund_a(1795574800, a, line(
            "환불 후 user·seller 잔고 = 거래 전", zero, zero))
        self.fails("장부", build(r + wrong))
        # 자기 거래 바로 뒤
        near = refund_a(1795573000, a, line(
            "환불 후 user·seller 잔고 = 거래 전", zero, zero))
        self.passes(build(r[:7] + near))
        # 바로 뒤 환불 다음에 새 거래는 되고, 떨어진 환불 다음은 안 된다
        self.assertEqual(self.verify(build(r[:7] + near + r[7:])), 1)
        self.assertIn("PASS 순서", self.lines[6])
        self.fails("장부", None)  # (b)의 잔고 줄이 달라서 장부에서만 실패
        third = copy.deepcopy(r[:7])
        for record in third:
            record["contract_id"] = "wk13-c"
        self.fails("순서·상태 전이", build(r[:14] + end + third))
        # 같은 거래 두 번 환불
        self.fails("순서·상태 전이", build(r + r[14:16]))
        self.fails("순서·상태 전이", build(r + late + late))


class EditTest(Base):
    def edits(self, tagged):
        for i, record in enumerate(self.records):
            for path, value in leaves(record["data"]):
                if tagged and type(value) not in (int, float):
                    continue
                new = (not value) if type(value) is bool else \
                    value + 1000 if type(value) in (int, float) else \
                    value + "x" if type(value) is str else ["x"]
                with self.subTest(line=i + 1, path=path):
                    yield i, path, new

    def test_every_value(self):
        for i, path, new in self.edits(False):
            self.fails(None, self.changed(lambda r: put(r[i]["data"], path,
                                                        new)))

    def test_every_number_retagged(self):
        for i, path, new in self.edits(True):
            self.fails(None, self.changed(
                lambda r: put(r[i]["data"], path, new), tagged=i))

    def test_extra_key(self):
        for i in range(16):
            self.fails(None, self.changed(
                lambda r: r[i]["data"].update(zz=1), tagged=i))

    def test_mandate_copy(self):
        self.fails("라우팅", self.changed(
            lambda r: r[3]["data"]["mandate"].update(auto_limit=29999)))

    def rewrite(self, change):
        """첫 거래 전체를 바꾼 뒤 해시와 태그를 데모 키로 다시 맞춘다."""
        records = copy.deepcopy(self.records[:7])
        change(records)
        n, c = records[0]["data"], records[1]["data"]
        c["body"]["negotiation_hash"] = v.digest(n)
        retag(records[1])
        for i in (2, 4, 6):
            records[i]["data"].update(contract_hash=c["hash"])
            retag(records[i])
        return records

    def test_rules_behind_the_tags(self):
        """키를 알고 다시 태그해도 규칙을 어기면 실패한다."""
        self.passes(build(self.rewrite(lambda r: None)))

        def both(name, value):
            def change(r):
                r[0]["data"][name] = value
                r[1]["data"]["body"]["offer"][name] = value
            return change

        def message(i, **kw):
            return lambda r: r[0]["data"]["messages"][i].update(kw)

        def parties(r):
            same = {"buyer": "가", "seller": "가"}
            r[0]["data"]["parties"] = r[1]["data"]["body"]["parties"] = same

        def unit(r):  # 합의 가격만 다른 값으로
            both("unit_price", 4000)(r)
            both("total", 12000)(r)
        for check, change in (
                ("합의문", both("total", 12301)),
                ("합의문", both("total", 12300.0)),
                ("계약", lambda r: r[1]["data"]["body"].update(
                    created_at=2**53)),
                ("합의문", both("item", " ")),
                ("합의문", parties), ("합의문", unit),
                ("합의문", both("quantity", 3.0)),
                ("합의문", message(0, kind="counter")),
                ("합의문", message(3, round=9)),
                ("합의문", message(3, quantity=4)),
                ("합의문", message(3, unit_price=0)),
                ("합의문", message(3, text="")),
                ("합의문", message(3, zz=1)),
                ("합의문", message(7, unit_price=4200)),
                ("합의문", lambda r: r[0]["data"].update(messages=[])),
                ("계약", lambda r: r[1]["data"]["body"]["offer"].update(
                    currency="USD")),
                ("계약", lambda r: r[1]["data"]["body"].update(
                    created_at=True)),
                ("계약", lambda r: r[1]["data"]["body"]["offer"].update(
                    item="다른 것")),
                ("라우팅", lambda r: r[3]["data"].update(at=True)),
                ("라우팅", lambda r: r[3]["data"].update(reason="x")),
                ("이벤트", lambda r: r[4]["data"].update(route="confirm")),
                ("이벤트", lambda r: r[4]["data"].update(paid_at=1795572994.7)),
                ("이벤트", lambda r: r[6]["data"].update(fee=370)),
                ("이벤트", lambda r: r[6]["data"].update(amount=12299)),
                ("이벤트", lambda r: r[2]["data"].update(created_at=True)),
                ("시각", lambda r: r[2]["data"].update(created_at=1)),
                ("장부", lambda r: r[5]["data"].update(sum=False)),
                ("장부", lambda r: r[5]["data"]["entries"].reverse()),
                ("장부", lambda r: r[5]["data"].update(before={}))):
            self.fails(check, build(self.rewrite(change)))

    def test_wrong_contract_hash_with_matching_tags(self):
        records = self.rewrite(lambda r: None)
        wrapper = records[1]["data"]
        wrapper["hash"] = "0" * 64
        wrapper["auth_tags"] = {
            r: tag({"contract_hash": "0" * 64, "party": r})
            for r in ("buyer", "seller")}
        for i in (2, 4, 6):
            records[i]["data"]["contract_hash"] = "0" * 64
            retag(records[i])
        self.fails("계약", build(records))

    def test_route_and_fee_tables(self):
        m = {"auto_limit": 100, "trusted": ["가"], "blocked": ["나"],
             "valid_until": 50, "revoked": False}
        for total, seller, now, changes, want in (
                (100, "가", 49, {}, "auto"), (101, "가", 49, {}, "confirm"),
                (1, "다", 49, {}, "confirm"), (1, "나", 49, {}, "reject"),
                (1, "가", 50, {}, "reject"),
                (1, "가", 49, {"revoked": True}, "reject")):
            self.assertEqual(v.route(total, seller, {**m, **changes}, now)[0],
                             want)
        for total, fee in ((1, 0), (17, 1), (50, 2), (150, 4), (10000, 300)):
            self.assertEqual(v.moves(total), {
                "user": -total, "seller": total - fee, "platform": fee})

    def test_refund_reason(self):
        for reason in (" ", "", "가" * 201):
            self.fails("이벤트", self.changed(
                lambda r: r[15]["data"].update(reason=reason), tagged=15))

    def decided(self, seller, at_shift, tail):
        """판매자를 바꾸고 cancelled로 끝나는 거래를 만든다."""
        def change(r):
            r[0]["data"]["parties"]["seller"] = seller
            r[1]["data"]["body"]["parties"]["seller"] = seller
            at = r[3]["data"]["at"]
            total = r[0]["data"]["total"]
            decision, reason = v.route(total, seller, r[3]["data"]["mandate"],
                                       at)
            r[3]["data"].update(decision=decision, reason=reason)
            event = r[2]["data"]
            r[4]["data"] = {k: event[k] for k in (
                "schema", "contract_id", "contract_hash", "amount")}
            r[4]["data"].update(event="cancelled", reason=tail,
                                cancelled_at=at + at_shift)
            r[6]["data"] = {"contract_hash": ""}
        return build(self.rewrite(change)[:5])

    def test_cancelled(self):
        self.passes(self.decided("무명상점", 0, "routing: seller is blocked"))
        self.passes(self.decided("처음상점", 5,
                                 "person declined: seller is not trusted"))
        late = 1798729199 - 1795572994
        self.passes(self.decided("처음상점", late, "routing: mandate expired"))
        for seller, shift, reason in (
                ("무명상점", 0, "routing: x"),
                ("무명상점", 1, "routing: seller is blocked"),
                ("무명상점", 0, "person declined: seller is blocked"),
                ("처음상점", 5, "routing: mandate expired"),
                ("처음상점", 5, "x"), ("처음상점", 5, "x" * 201),
                ("처음상점", late, "person declined: seller is not trusted")):
            self.fails("이벤트", self.decided(seller, shift, reason))
        self.fails("라우팅", self.decided(
            "두레상점", 0, "person declined: trusted and within auto_limit"))

    def test_paid_although_rejected_or_expired(self):
        def blocked(r):
            r[0]["data"]["parties"]["seller"] = "무명상점"
            r[1]["data"]["body"]["parties"]["seller"] = "무명상점"
            r[3]["data"].update(decision="reject", reason="seller is blocked")
            r[4]["data"]["route"] = "reject"
        self.fails("라우팅", build(self.rewrite(blocked)))

        def expired(r):
            r[0]["data"]["parties"]["seller"] = "처음상점"
            r[1]["data"]["body"]["parties"]["seller"] = "처음상점"
            r[3]["data"].update(decision="confirm",
                                reason="seller is not trusted")
            r[4]["data"].update(route="confirm", paid_at=1798729199)
            r[6]["data"]["settled_at"] = 1798729199
            for e in r[5]["data"]["entries"]:
                e["ts"] = 1798729199
        self.fails("이벤트", build(self.rewrite(expired)))

    def test_paid_then_refunded_without_settlement(self):
        def change(r):
            event = r[4]["data"]
            r[6]["data"] = {k: event[k] for k in (
                "schema", "contract_id", "amount")}
            r[6]["data"].update(event="refunded", reason="사유",
                                refunded_at=event["paid_at"] + 1,
                                reversal_hash=v.digest({"entries": []}))
        records = self.rewrite(change)
        self.passes(build(records[:5] + records[6:]))
        records[6]["data"]["reversal_hash"] = "0" * 64
        retag(records[6])
        self.fails("이벤트", build(records[:5] + records[6:]))


class KnownLimitTest(Base):
    """막을 수 없는 것. PASS가 나오는 것이 지금의 한계이고 --sha256만 잡는다."""

    def limit(self, raw):
        self.assertNotEqual(raw, self.raw)
        self.passes(raw)
        self.fails("sha256", raw, "--sha256",
                   hashlib.sha256(self.raw).hexdigest())

    def test_retagged_refund_reason(self):
        self.limit(self.changed(lambda r: r[15]["data"].update(reason="다른 이유"),
                                tagged=15))

    def test_times_moved_inside_the_order(self):
        # 태그가 없는 confirm의 routing at, 다시 태그한 paid_at
        def earlier(i, name):
            return lambda r: r[i]["data"].update(
                {name: r[i]["data"][name] - 1})
        self.limit(self.changed(lambda r: r[10]["data"].update(
            at=r[10]["data"]["at"] + 1)))
        self.limit(self.changed(earlier(11, "paid_at"), tagged=11))

    def test_last_trade_or_refund_removed(self):
        self.limit(build(self.records[:14]))
        self.limit(build(self.records[:7]))

    def test_whole_log_rewritten_with_the_public_key(self):
        import run_trade as rt
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rt.main(
                ["--scenario", "auto", "--log", str(self.log),
                 "--mandate", str(self.mandate)]), 0)
        self.limit(self.log.read_bytes())


if __name__ == "__main__":
    unittest.main()
