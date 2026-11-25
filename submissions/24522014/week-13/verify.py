"""거래 기록을 제3자가 다시 계산해 확인한다. 이 파일 하나와 표준 라이브러리만 쓴다.

    python verify.py logs/trade.jsonl --mandate mandate.json [--sha256 HEX]
                     [--key-env NAME]

이 과제의 다른 모듈은 import하지 않고 규칙을 따로 구현한다. 아무것도 쓰지 않는다.
검사마다 PASS/FAIL 한 줄, 마지막에 PASS 또는 FAIL. 종료 코드 0 또는 1.
앞 검사가 실패하면 그 뒤는 확인하지 못했으므로 FAIL이다.

막을 수 없는 것: 데모 키가 공개라서 누구나 태그를 새로 만들 수 있다. 환불 이유를 바꿔
다시 태그하거나, 순서를 지키는 범위에서 시각을 옮기거나(confirm의 routing at은 태그도
없다), 끝의 거래를 통째로 빼거나, 파일 전체를 새로 쓴 것은 --sha256 없이는 알 수 없다.
y를 사람이 눌렀는지도 알 수 없다.
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import sys

DEMO_KEY = b"meshkit-demo-key"  # 강의 672줄의 공개 데모 값
CONTRACT_SCHEMA = "meshkit.transaction-contract/v1"
EVENT_SCHEMA = "meshkit.transaction-event/v1"
MAX = 2**53 - 1
ACCOUNTS = ("user", "seller", "platform")
HEAD = ("negotiation", "contract", "created", "routing")
# 한 거래의 줄 순서는 HEAD 다음에 이 셋 중 하나
TAILS = (("paid", "ledger", "settled"), ("paid", "refunded"), ("cancelled",))


class Fail(Exception):
    pass


def need(condition, message):
    if not condition:
        raise Fail(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def same(a, b):  # 1과 True, 0과 0.0도 구분한다
    return canonical(a) == canonical(b)


def keys(value, names, where):
    need(type(value) is dict and set(value) == set(names),
         f"{where}: 키가 다름")


def text(value, where):
    need(type(value) is str and value.strip(), f"{where}: 빈 문자열이거나 문자열 아님")


def count(value, where):
    need(type(value) is int and 0 < value <= MAX, f"{where}: 양의 정수가 아님")


def moment(value, where):
    need(type(value) in (int, float) and 0 < value <= MAX,
         f"{where}: 시각이 아님")


def strict_object(pairs):
    need(len({k for k, _ in pairs}) == len(pairs), "중복 키")
    return dict(pairs)


def no_constant(name):
    raise Fail(f"{name}은 쓸 수 없음")


def loads(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object,
                      parse_constant=no_constant)


def route(total, seller, mandate, now):
    if mandate["revoked"]:
        return "reject", "mandate revoked"
    if now >= mandate["valid_until"]:
        return "reject", "mandate expired"
    if seller in mandate["blocked"]:
        return "reject", "seller is blocked"
    if seller not in mandate["trusted"]:
        return "confirm", "seller is not trusted"
    if total > mandate["auto_limit"]:
        return "confirm", "total is over auto_limit"
    return "auto", "trusted and within auto_limit"


def moves(total):
    fee = round(total * 0.03)
    return {"user": -total, "seller": total - fee, "platform": fee}


def label(record):
    return record["data"].get("event") if record["type"] == "event" \
        else record["type"]


class Verifier:
    def __init__(self, log, mandate, sha256, key_env):
        self.args = (log, mandate, sha256, key_env)

    # ---------- 검사 (순서대로, 앞이 통과해야 뒤를 한다) ----------

    def check_file(self):
        with open(self.args[0], "rb") as handle:
            self.raw = handle.read()
        need(self.raw, "빈 파일")
        self.sha = hashlib.sha256(self.raw).hexdigest()
        return f"{len(self.raw)} bytes, sha256 {self.sha}"

    def check_sha256(self):
        if self.args[2] is None:
            return "--sha256을 주지 않아 비교하지 않음"
        need(self.sha == self.args[2].strip().lower(), "준 값과 다름")
        return "준 값과 같음"

    def check_key(self):
        self.key = DEMO_KEY
        if self.args[3] is None:
            return "강의의 공개 데모 키"
        self.key = os.environ.get(self.args[3], "").encode("utf-8")
        need(self.key, "환경 변수가 없거나 비어 있음")
        return "환경 변수의 키"

    def check_mandate(self):
        with open(self.args[1], "rb") as handle:
            m = loads(handle.read())
        keys(m, ("auto_limit", "trusted", "blocked", "valid_until",
                 "revoked"), "mandate")
        count(m["auto_limit"], "auto_limit")
        count(m["valid_until"], "valid_until")
        need(type(m["revoked"]) is bool, "revoked: 참/거짓이 아님")
        for name in ("trusted", "blocked"):
            need(type(m[name]) is list, f"{name}: 목록이 아님")
            for seller in m[name]:
                text(seller, name)
        sellers = m["trusted"] + m["blocked"]
        need(len(set(sellers)) == len(sellers), "판매자가 겹침")
        self.mandate = m

    def check_lines(self):
        lines = self.raw.split(b"\n")
        need(lines.pop() == b"", "마지막 줄이 끝나지 않음")
        self.lines, self.records = lines, []
        for number, line in enumerate(lines, 1):
            where = f"{number}번째 줄"
            try:
                record = loads(line)
                clean = canonical(record) == line
            except (ValueError, RecursionError, Fail):
                raise Fail(f"{where}: 올바른 JSON이 아님") from None
            need(clean, f"{where}: 정해진 표기가 아님")
            keys(record, ("seq", "prev", "type", "contract_id", "data"), where)
            need(type(record["seq"]) is int and record["seq"] == number,
                 f"{where}: seq가 다름")
            text(record["contract_id"], f"{where} contract_id")
            need(type(record["data"]) is dict, f"{where}: data가 객체가 아님")
            need(record["type"] in ("negotiation", "contract", "event",
                                    "routing", "ledger", "evidence"),
                 f"{where}: 모르는 type")
            self.records.append(record)
        return f"{len(lines)}줄"

    def check_chain(self):
        prev = "0" * 64
        for number, (line, record) in enumerate(
                zip(self.lines, self.records), 1):
            need(record["prev"] == prev, f"{number}번째 줄: prev가 앞줄의 해시가 아님")
            prev = hashlib.sha256(line).hexdigest()

    def check_order(self):
        """끝난 거래가 차례로 이어지는지. 상태 전이도 이 순서로 정해진다.

        환불 두 줄(ledger, refunded)은 정산된 자기 거래 바로 뒤이거나, 그 뒤로 새
        거래가 시작되지 않는 파일의 끝부분에만 올 수 있다.
        """
        self.trades, late, i = {}, False, 0
        records = self.records
        while i < len(records):
            cid = records[i]["contract_id"]
            here = f"{i + 1}번째 줄"
            labels = [label(r) if r["contract_id"] == cid else None
                      for r in records[i:i + 8]]
            trade = self.trades.get(cid)
            if trade is None:
                need(not late, f"{here}: 떨어진 환불 뒤에 새 거래")
                for tail in TAILS:
                    shape = list(HEAD + tail)
                    if labels[0] == "evidence":
                        shape.insert(0, "evidence")
                    if labels[:len(shape)] == shape:
                        break
                else:
                    raise Fail(f"{here}: 끝나지 않았거나 순서가 틀린 거래")
                self.trades[cid] = {name: records[i + n]["data"]
                                    for n, name in enumerate(shape)}
                i += len(shape)
                continue
            need("settled" in trade and "refunded" not in trade
                 and labels[:2] == ["ledger", "refunded"],
                 f"{here}: 올 수 없는 줄")
            late = late or records[i - 1]["contract_id"] != cid
            trade["reversal"] = records[i]["data"]
            trade["refunded"] = records[i + 1]["data"]
            i += 2
        return ", ".join(
            f"{cid} " + ("cancelled" if "cancelled" in t else
                         "refunded" if "refunded" in t else "settled")
            for cid, t in self.trades.items())

    def check_agreement(self):
        for cid, trade in self.trades.items():
            a = trade["negotiation"]
            names = ("parties", "item", "quantity", "unit_price", "total",
                     "messages")
            need(("evidence" in trade) == ("evidence_hash" in a),
                 f"{cid}: evidence 줄과 evidence_hash가 짝이 아님")
            if "evidence" in trade:
                names += ("evidence_hash",)
            keys(a, names, cid)
            keys(a["parties"], ("buyer", "seller"), cid)
            for value in (*a["parties"].values(), a["item"]):
                text(value, f"{cid} 당사자·물건")
            need(a["parties"]["buyer"] != a["parties"]["seller"],
                 f"{cid}: 구매자와 판매자가 같음")
            for name in ("quantity", "unit_price", "total"):
                count(a[name], f"{cid} {name}")
            need(a["total"] == a["quantity"] * a["unit_price"],
                 f"{cid}: 총액이 수량 x 단가가 아님")
            m = a["messages"]
            need(type(m) is list and len(m) > 1, f"{cid}: 메시지가 부족함")
            for n, message in enumerate(m):
                where = f"{cid} 메시지 {n + 1}"
                keys(message, ("round", "from", "kind", "unit_price",
                               "quantity", "text"), where)
                text(message["text"], where)
                count(message["unit_price"], where)
                kind = "offer" if n == 0 else \
                    "accept" if n == len(m) - 1 else "counter"
                need(same([message["round"], message["from"],
                           message["kind"], message["quantity"]],
                          [n // 2 + 1, ("buyer", "seller")[n % 2], kind,
                           a["quantity"]]), f"{where}: 차례나 내용이 다름")
            need(m[-1]["unit_price"] == m[-2]["unit_price"]
                 == a["unit_price"], f"{cid}: 합의 가격이 메시지와 다름")
            if "evidence" in trade:
                self.evidence(cid, trade["evidence"], a)

    def evidence(self, cid, e, a):
        """대화, checkout payload, 합의문이 같은지. 지갑 서명은 확인하지 못한다."""
        keys(e, ("agent", "transcript", "checkout"), cid)
        keys(e["checkout"], ("payload", "sha256"), cid)
        sha = e["checkout"]["sha256"]
        need(type(sha) is str and re.fullmatch("[0-9a-f]{64}", sha),
             f"{cid}: checkout sha256이 아님")
        need(a["evidence_hash"] == digest(e), f"{cid}: evidence_hash가 다름")
        need(e["agent"] == a["parties"]["seller"], f"{cid}: 상점이 다름")
        need(a["quantity"] == 1, f"{cid}: checkout은 한 개짜리인데 수량이 다름")
        item = re.fullmatch(r"(.+) \((G[0-9a-f]{8})\)", a["item"], re.DOTALL)
        need(item, f"{cid}: 물건에 SKU가 없음")
        name, sku = item.groups()
        talk, m = e["transcript"], a["messages"]
        need(type(talk) is list and len(talk) in range(2, 13, 2),
             f"{cid}: 대화 길이가 다름")
        for n, entry in enumerate(talk):
            where = f"{cid} 대화 {n + 1}"
            keys(entry, ("from", "text", "state"), where)
            text(entry["text"], where)
            need([entry["from"], entry["state"]] == (
                ["buyer", "sent"] if n % 2 == 0 else
                ["seller", "completed" if n == len(talk) - 1
                 else "input_required"]), f"{where}: 차례나 상태가 다름")
        need([[x["from"], x["text"]] for x in m]
             == [[x["from"], x["text"]] for x in talk[-len(m):]],
             f"{cid}: 합의문 메시지가 대화의 끝이 아님")
        for n, x in enumerate(m):
            said = f"{cid} 메시지 {n + 1}: 글의 가격이나 물건이 다름"
            if x["from"] == "buyer":
                found = re.findall(r"(G[0-9a-f]{8}) ([0-9]{1,12})에 살게요",
                                   x["text"])
                need([(s, int(p)) for s, p in found]
                     == [(sku, x["unit_price"])], said)
            else:
                found = re.findall("([0-9]{1,12})크레딧", x["text"])
                need(x["text"].startswith(name + " ")
                     and [int(p) for p in found] == [x["unit_price"]], said)
        payload = e["checkout"]["payload"]
        need(type(payload) is dict, f"{cid}: payload가 객체가 아님")
        for field in ("price", "iat"):
            count(payload.get(field), f"{cid} payload {field}")
        need(payload.get("item") == sku, f"{cid}: checkout의 물건이 다름")
        need(payload["price"] == a["unit_price"], f"{cid}: checkout의 가격이 다름")

    def check_contract(self):
        for cid, trade in self.trades.items():
            a, wrapper = trade["negotiation"], trade["contract"]
            keys(wrapper, ("body", "hash", "auth_tags"), cid)
            moment(wrapper["body"]["created_at"], f"{cid} created_at")
            expected = {
                "schema": CONTRACT_SCHEMA, "contract_id": cid,
                "created_at": wrapper["body"]["created_at"],
                "negotiation_hash": digest(a), "parties": a["parties"],
                "offer": {"currency": "KRW", **{
                    name: a[name] for name in ("item", "quantity",
                                               "unit_price", "total")}}}
            need(same(wrapper["body"], expected),
                 f"{cid}: 계약이 합의문과 다름")
            need(wrapper["hash"] == digest(expected), f"{cid}: 해시가 다름")
            if "evidence" in trade:
                need(trade["evidence"]["checkout"]["payload"]["iat"]
                     <= wrapper["body"]["created_at"],
                     f"{cid}: checkout이 계약보다 늦음")

    def tag(self, value):
        return hmac.new(self.key, canonical(value),
                        hashlib.sha256).hexdigest()

    def check_auth_tags(self):
        for cid, trade in self.trades.items():
            wrapper = trade["contract"]
            need(same(wrapper["auth_tags"], {
                role: self.tag({"contract_hash": wrapper["hash"],
                                "party": role})
                for role in ("buyer", "seller")}), f"{cid}: 인증 태그가 다름")

    def check_routing(self):
        for cid, trade in self.trades.items():
            r = trade["routing"]
            body = trade["contract"]["body"]
            total = body["offer"]["total"]
            seller = body["parties"]["seller"]
            keys(r, ("decision", "reason", "at", "mandate"), cid)
            moment(r["at"], f"{cid} at")
            need(same(r["mandate"], self.mandate),
                 f"{cid}: 기록의 mandate가 mandate.json과 다름")
            decision, reason = route(total, seller, self.mandate, r["at"])
            need(same([r["decision"], r["reason"]], [decision, reason]),
                 f"{cid}: 라우팅 판정이 다름")
            if decision == "reject":
                need("cancelled" in trade, f"{cid}: 거절인데 결제됨")
            if decision == "auto":
                need("paid" in trade, f"{cid}: auto인데 취소됨")

    def check_events(self):
        for cid, trade in self.trades.items():
            wrapper, routing = trade["contract"], trade["routing"]
            body = wrapper["body"]
            total = body["offer"]["total"]
            seller = body["parties"]["seller"]
            for kind in ("created", "paid", "cancelled", "settled",
                         "refunded"):
                if kind not in trade:
                    continue
                event, where = trade[kind], f"{cid} {kind}"
                at = event.get(f"{kind}_at")
                moment(at, where)
                extra = {}
                if kind == "paid":
                    extra = {"route": routing["decision"]}
                    need(route(total, seller, self.mandate, at)[0]
                         == routing["decision"], f"{where}: 결제 시각의 판정이 다름")
                if kind in ("cancelled", "refunded"):
                    text(event.get("reason"), where)
                    need(len(event["reason"]) <= 200, f"{where}: 이유가 너무 김")
                    extra = {"reason": event["reason"]}
                if kind == "cancelled":
                    self.cancel_reason(where, event, routing, at, total,
                                       seller)
                if kind in ("paid", "cancelled") \
                        and routing["decision"] != "confirm":
                    need(same(at, routing["at"]), f"{where}: 라우팅과 시각이 다름")
                if kind == "settled":
                    extra = {"fee": moves(total)["platform"]}
                if kind == "refunded":
                    extra["reversal_hash"] = digest({
                        "entries": self.entries(cid, trade, "refunded")})
                expected = {"schema": EVENT_SCHEMA, "event": kind,
                            "contract_id": cid,
                            "contract_hash": wrapper["hash"],
                            "amount": total, f"{kind}_at": at, **extra}
                expected["platform_auth_tag"] = self.tag(expected)
                need(same(event, expected), f"{where}: 이벤트나 태그가 다름")

    def cancel_reason(self, where, event, routing, at, total, seller):
        reason = event["reason"]
        if routing["decision"] == "reject":
            good = reason == f"routing: {routing['reason']}"
        elif reason == f"person declined: {routing['reason']}":
            good = route(total, seller, self.mandate, at)[0] == "confirm"
        else:
            good = reason == "routing: mandate expired" and route(
                total, seller, self.mandate, at) == (
                    "reject", "mandate expired")
        need(good, f"{where}: 취소 이유가 판정과 다름")

    def entries(self, cid, trade, kind):
        """정산(settled) 또는 환불(refunded) 때 있어야 할 장부 항목."""
        if "settled" not in trade:
            return []
        sign = 1 if kind == "settled" else -1
        total = trade["contract"]["body"]["offer"]["total"]
        return [{"txn": cid, "acct": acct, "delta": sign * delta,
                 "ts": trade[kind][f"{kind}_at"]}
                for acct, delta in moves(total).items()]

    def check_times(self):
        last = 0
        for number, record in enumerate(self.records, 1):
            data = record["data"]
            times = {"contract": lambda: [data["body"]["created_at"]],
                     "routing": lambda: [data["at"]],
                     "event": lambda: [data[f"{data['event']}_at"]],
                     }.get(record["type"], lambda: [])()
            for at in times:
                need(at >= last, f"{number}번째 줄: 시각이 뒤로 감")
                last = at

    def check_ledger(self):
        running, posted = dict.fromkeys(ACCOUNTS, 0), []
        for number, record in enumerate(self.records, 1):
            if record["type"] != "ledger":
                continue
            cid, data = record["contract_id"], record["data"]
            trade, where = self.trades[cid], f"{number}번째 줄"
            refund = data is trade.get("reversal")
            entries = self.entries(cid, trade,
                                   "refunded" if refund else "settled")
            if not refund:
                trade["before"] = dict(running)
            for entry in entries:
                running[entry["acct"]] += entry["delta"]
            posted.append(cid)
            total = sum(running.values())
            need(total == 0, f"{where}: 잔고 합이 0이 아님")
            expected = {"entries": entries, "balances": running, "sum": total}
            if refund:
                expected["before"] = trade["before"]
                expected["check"] = self.refund_line(cid, trade, running,
                                                     posted)
            need(same(data, expected), f"{where}: 장부 줄이 다시 계산한 것과 다름")
        return f"잔고 {running}, 합 {sum(running.values())}"

    def refund_line(self, cid, trade, running, posted):
        title, after, before = ("환불 후 user·seller 잔고 = 거래 전", running,
                                trade["before"])
        if any(other != cid for other in posted[posted.index(cid):]):
            title = ("환불 후 이 계약의 user·seller 합 = 거래 전 "
                     "(사이에 다른 거래가 있어 계약별 합으로 비교)")
            after = before = dict.fromkeys(ACCOUNTS, 0)
        need(after == before, f"{cid}: 환불 뒤 잔고가 거래 전과 다름")
        pairs = ", ".join(f"{n} {after[n]} = {before[n]}" for n in ACCOUNTS)
        return f"{title}: {pairs} → 일치"

    CHECKS = (
        ("파일", check_file), ("sha256", check_sha256), ("키", check_key),
        ("mandate", check_mandate), ("줄 형식", check_lines),
        ("앞줄 해시", check_chain), ("순서·상태 전이", check_order),
        ("합의문", check_agreement), ("계약·해시", check_contract),
        ("계약 인증 태그", check_auth_tags), ("라우팅", check_routing),
        ("이벤트·태그", check_events), ("시각", check_times),
        ("장부·합 0·환불", check_ledger),
    )

    def run(self):
        good = True
        for name, check in self.CHECKS:
            if not good:
                print(f"FAIL {name}: 앞 검사가 실패해 확인하지 못함")
                continue
            try:
                detail = check(self)
            except Fail as error:
                good, detail = False, str(error)
            except Exception as error:  # 어떤 입력에도 예외로 끝나지 않는다
                good, detail = False, f"형식 오류 ({type(error).__name__})"
            print(("PASS " if good else "FAIL ") + name
                  + (f": {detail}" if detail else ""))
        print("PASS" if good else "FAIL")
        return 0 if good else 1


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("log")
    parser.add_argument("--mandate", required=True)
    parser.add_argument("--sha256")
    parser.add_argument("--key-env")
    args = parser.parse_args(argv)
    return Verifier(args.log, args.mandate, args.sha256, args.key_env).run()


if __name__ == "__main__":
    sys.exit(main())
