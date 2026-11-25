"""협상 → 계약 → 결제 → 정산 → 기록을 한 프로세스에서 끝까지 한다.

    python run_trade.py --scenario auto
    python run_trade.py --scenario confirm     (터미널에서 사람이 y/n)

종료 코드: 0 다섯 단계 완결, 1 거부·실패, 3 취소됨, 4 협상 결렬, 5 사람의 답 없음
(2는 argparse의 사용법 오류).
"""
import argparse
import copy
import hashlib
import pathlib
import sys
import time

import contract
import mock_payment as mp
import negotiate as nego
import state
from trade_log import LogError, TradeLog

HERE = pathlib.Path(__file__).resolve().parent
# 기록에서 한 거래의 줄 순서. 끝까지 못 간 거래는 앞부분만 있다.
NEXT = {
    None: ("negotiation",), "negotiation": ("contract",),
    "contract": ("created",), "created": ("routing",),
    "routing": ("paid", "cancelled"), "paid": ("ledger",),
    "ledger": ("settled",), "settled": (), "cancelled": (),
}
ERRORS = (contract.ContractError, mp.PaymentError, state.StateError,
          nego.NegotiationError, LogError)


class RunError(Exception):
    """실행을 거부하거나 멈춘 이유와 종료 코드."""

    def __init__(self, reason, code=1):
        super().__init__(reason)
        self.code = code


# ---------- 기존 기록 확인 ----------

def ledger_data(ledger, contract_id):
    balances = {name: ledger.balance(name) for name in mp.ACCOUNTS}
    return {"entries": [e for e in ledger.entries if e["txn"] == contract_id],
            "balances": balances, "sum": sum(balances.values())}


def _expected_moves(amount):
    fee = mp.fee_of(amount)
    return [("user", -amount), ("seller", amount - fee), ("platform", fee)]


def check_log(records, key):
    """기록 전체를 다시 계산해 확인하고 (장부, {계약 ID: 마지막 단계})를 준다."""
    entries, trades = [], {}
    for record in records:
        where = f"log line {record['seq']}"
        cid, data = record["contract_id"], record["data"]
        step = record["type"]
        if step == "event":
            step = data.get("event")
            step = step if type(step) is str else "event"
        trade = trades.setdefault(cid, {"step": None, "events": []})
        if step not in NEXT[trade["step"]]:
            raise RunError(f"{where}: {step} cannot follow {trade['step']}")
        try:
            _check_line(record, step, trade, entries, key)
        except RunError as error:
            raise RunError(f"{where}: {error}") from None
        except ERRORS as error:
            raise RunError(f"{where}: {error}") from None
        trade["step"] = step
    ledger = mp.Ledger.from_entries(entries)
    if sum(ledger.balance(name) for name in mp.ACCOUNTS) != 0:
        raise RunError("ledger: the sum of all balances is not 0")
    return ledger, {cid: trade["step"] for cid, trade in trades.items()}


def _check_line(record, step, trade, entries, key):
    cid, data = record["contract_id"], record["data"]
    if step == "negotiation":
        trade["agreement"] = nego.check_agreement(data)
    elif step == "contract":
        body = contract.verify(data, key)
        agreement = trade["agreement"]
        if body["contract_id"] != cid:
            raise RunError("the contract names another contract id")
        if body["negotiation_hash"] != contract.digest(agreement):
            raise RunError("negotiation_hash is not the agreement's hash")
        if body["parties"] != agreement["parties"] or any(
                body["offer"][name] != agreement[name]
                for name in ("item", "quantity", "unit_price", "total")):
            raise RunError("the contract differs from the agreement")
        trade["wrapper"] = data
    elif step == "routing":
        contract._keys(data, {"decision", "reason", "at", "mandate"},
                       "routing")
        args = (trade["wrapper"], data["mandate"], data["at"], key)
        if data["decision"] != mp.route_payment(*args) \
                or data["reason"] != mp.routing_reason(*args):
            raise RunError("routing differs from a new calculation")
        if data["at"] < trade["events"][-1]["created_at"]:
            raise RunError("routing is earlier than the created event")
        trade["routing"] = data
    elif step == "ledger":
        amount = trade["wrapper"]["body"]["offer"]["total"]
        if type(data.get("entries")) is not list:
            raise RunError("ledger entries is not a list")
        ledger = mp.Ledger.from_entries(entries + data["entries"])
        if data != ledger_data(ledger, cid) or _types(data) != _types(
                ledger_data(ledger, cid)):
            raise RunError("ledger differs from a new calculation")
        if [(e["acct"], e["delta"]) for e in data["entries"]] \
                != _expected_moves(amount):
            raise RunError("ledger entries are not the settlement's")
        entries.extend(data["entries"])
        trade["posted_at"] = {e["ts"] for e in data["entries"]}
    else:
        trade["events"].append(data)
        state.replay(trade["events"], trade["wrapper"], key)
        routing = trade.get("routing")
        if step == "paid" and data["route"] != routing["decision"]:
            raise RunError("paid route differs from the routing line")
        if step in ("paid", "cancelled") \
                and data[f"{step}_at"] < routing["at"]:
            raise RunError(f"{step} is earlier than the routing line")
        if step == "cancelled" and not _cancel_fits(data["reason"], routing):
            raise RunError("cancelled reason differs from the routing line")
        if step == "settled" and trade["posted_at"] != {data["settled_at"]}:
            raise RunError("settled_at differs from the ledger entries")


def _cancel_fits(reason, routing):
    if routing["decision"] == "reject":
        return reason == f"routing: {routing['reason']}"
    # confirm은 사람이 거부했거나, 답을 기다리는 동안 판정이 거절로 바뀐 경우
    return routing["decision"] == "confirm" and reason in (
        f"person declined: {routing['reason']}", "routing: mandate expired")


def _types(data):
    return [type(data["sum"])] + [type(v) for v in data["balances"].values()]


# ---------- 사람 확인 ----------

def is_terminal(stream):
    if stream is None or not stream.isatty():
        return False
    if sys.platform != "win32":
        return True
    # Windows의 isatty는 NUL에도 True라서 진짜 콘솔인지 한 번 더 본다
    import ctypes
    import msvcrt
    from ctypes import wintypes
    query = ctypes.WinDLL("kernel32").GetConsoleMode
    query.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    try:
        handle = msvcrt.get_osfhandle(stream.fileno())
    except (OSError, ValueError):
        return False
    return bool(query(handle, ctypes.byref(wintypes.DWORD())))


def require_terminal():
    if not is_terminal(sys.stdin):
        raise RunError("confirm needs a person at a terminal", 5)


def ask_terminal(summary, limit, read=input):
    """y면 True, n이면 False. 세 번 다 다른 입력이면 답이 없는 것으로 멈춘다."""
    require_terminal()
    why = {"total is over auto_limit": "총액이 자율 한도를 넘습니다",
           "seller is not trusted": "신뢰 목록에 없는 판매자입니다"}
    print("\n[사람 확인이 필요한 결제]")
    print(f"  판매자   : {summary['seller']}")
    print(f"  물건     : {summary['item']} x {summary['quantity']}")
    print(f"  총액     : {summary['total']:,} {summary['currency']}")
    print(f"  자율 한도: {limit:,} {summary['currency']}")
    print(f"  이유     : {why.get(summary['reason'], summary['reason'])}")
    for _ in range(3):
        try:
            answer = read("결제할까요? (y/n): ")
        except (EOFError, KeyboardInterrupt):
            break
        if answer == "y":
            return True
        if answer == "n":
            return False
        print("  y 또는 n만 입력하세요.")
    raise RunError("no answer from a person", 5)


# ---------- 실행 ----------

def run(scenario, mandate, log_path, contract_id=None, ask=None,
        ready=None, clock=time.time, out=print):
    """거래 하나를 끝까지 하고 계약 ID를 돌려준다. 못 하면 RunError."""
    key = contract.load_key()
    with TradeLog(log_path) as log:
        ledger, trades = check_log(log.records, key)
        for cid, step in trades.items():
            if step not in ("settled", "cancelled"):
                out(f"알림: 끝나지 않은 거래가 기록에 있음: {cid} ({step}까지)")

        # 1. 협상
        agreement, messages = nego.negotiate(scenario)
        if agreement is None:
            raise RunError(f"no deal after {len(messages)} messages", 4)
        created_at = clock()
        agreement_hash = contract.digest(agreement)
        if contract_id is None:
            seed = contract.canonical({"created_at": created_at,
                                       "agreement": agreement_hash})
            contract_id = "wk13-" + hashlib.sha256(seed).hexdigest()[:16]
        if contract_id in trades:
            raise RunError("this contract id is already in the log")
        wrapper = contract.seal({
            "schema": contract.SCHEMA, "contract_id": contract_id,
            "created_at": created_at, "negotiation_hash": agreement_hash,
            "parties": agreement["parties"],
            "offer": {"item": agreement["item"],
                      "quantity": agreement["quantity"],
                      "unit_price": agreement["unit_price"],
                      "currency": contract.CURRENCY,
                      "total": agreement["total"]},
        }, key)
        # 사람에게 물을 수 없는 자리면 아무것도 적기 전에 멈춘다
        decision = mp.route_payment(wrapper, mandate, created_at, key)
        if decision == "confirm" and ready is not None:
            ready()
        log.append("negotiation", contract_id, agreement)
        out(f"1 협상  : {agreement['item']} x {agreement['quantity']}, "
            f"총 {agreement['total']:,}원 (메시지 {len(messages)}개)")

        # 2. 계약
        log.append("contract", contract_id, wrapper)
        out(f"2 계약  : {contract_id}")

        # 3. 결제
        trade = state.Trade(wrapper, ledger, clock(), key)
        log.append("event", contract_id, trade.events[-1])
        now = clock()
        decision = mp.route_payment(wrapper, mandate, now, key)
        reason = mp.routing_reason(wrapper, mandate, now, key)
        log.append("routing", contract_id,
                   {"decision": decision, "reason": reason, "at": now,
                    "mandate": copy.deepcopy(mandate)})
        out(f"3 라우팅: {decision} ({reason})")
        answer = None
        if decision == "confirm":
            if ask is None:
                raise RunError("confirm needs a person at a terminal", 5)
            answer = ask(_summary(wrapper, reason), mandate["auto_limit"])
            now = clock()  # 답을 기다린 뒤의 시각으로 다시 판정한다
        event = trade.pay(mandate, now, lambda summary: answer)
        log.append("event", contract_id, event)
        if event["event"] == "cancelled":
            raise RunError(f"cancelled: {event['reason']}", 3)
        out(f"  결제  : {event['amount']:,}원 ({event['route']})")

        # 4. 정산, 5. 기록
        settled = trade.settle(clock())
        data = ledger_data(ledger, contract_id)
        if data["sum"] != 0:
            raise RunError("ledger: the sum of all balances is not 0")
        log.append("ledger", contract_id, data)
        out(f"4 정산  : 잔고 {data['balances']}, 합 {data['sum']}")
        log.append("event", contract_id, settled)
        out(f"5 기록  : settled, 수수료 {settled['fee']:,}원")
        return contract_id


def _summary(wrapper, reason):
    body = wrapper["body"]
    return {"contract_id": body["contract_id"],
            "seller": body["parties"]["seller"], "reason": reason,
            **{name: body["offer"][name]
               for name in ("item", "quantity", "total", "currency")}}


def main(argv=None, ask=ask_terminal, ready=require_terminal):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--log", default=str(HERE / "logs" / "trade.jsonl"))
    parser.add_argument("--mandate", default=str(HERE / "mandate.json"))
    parser.add_argument("--scenarios", default=str(HERE / "scenarios.json"))
    parser.add_argument("--contract-id")
    args = parser.parse_args(argv)
    try:
        scenario = nego.load_scenario(args.scenarios, args.scenario)
        mandate = mp.load_mandate(args.mandate)
        run(scenario, mandate, args.log, args.contract_id, ask, ready)
    except RunError as error:
        print(f"중단: {error}", file=sys.stderr)
        return error.code
    except ERRORS + (OSError,) as error:
        print(f"중단: {error}", file=sys.stderr)
        return 1
    print("완결: 다섯 단계가 끝났습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
