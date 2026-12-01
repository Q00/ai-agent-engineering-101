"""완결된 거래 하나를 전액 환불한다. 기록에는 덧붙이기만 한다.

    python refund.py --contract-id wk13-... --reason "사유"

강의에는 환불을 누가 승인하는지 규칙이 없다. 그래서 이유만 refunded 이벤트에 남긴다.
종료 코드: 0 환불되고 검산이 일치, 1 거부·실패 (2는 argparse의 사용법 오류).
"""
import argparse
import sys
import time

import contract
import mock_payment as mp
import run_trade as rt
import state
from trade_log import TradeLog

WHY_NOT = {
    "evidence": "the trade is unfinished",
    "negotiation": "the trade is unfinished", "contract":
    "the trade is unfinished", "created": "the trade is unfinished",
    "routing": "the trade is unfinished", "cancelled":
    "the trade was cancelled", "refunded": "the trade is already refunded",
    "ledger": "the ledger has entries but there is no settled event, "
              "a person must look",
}


def refund(log_path, contract_id, reason, clock=time.time, out=print):
    """환불하고 검산 한 줄을 돌려준다. 못 하면 예외를 내고 아무것도 적지 않는다."""
    key = contract.load_key()
    with TradeLog(log_path) as log:
        ledger, trades = rt.check_log(log.records, key)
        if contract_id not in trades:
            raise rt.RunError("refund: unknown contract id")
        step = trades[contract_id]
        if step not in ("paid", "settled"):
            raise rt.RunError(f"refund: {WHY_NOT[step]}")
        own = [r for r in log.records if r["contract_id"] == contract_id]
        wrapper = next(r["data"] for r in own if r["type"] == "contract")
        events = [r["data"] for r in own if r["type"] == "event"]
        before = {name: ledger.balance(name) for name in mp.ACCOUNTS}
        trade = state.Trade.resume(wrapper, events, ledger, key)
        event = trade.refund(reason, clock())
        if step == "settled":
            data = rt.refund_data(ledger, contract_id)
            line = data["check"]
            if data["sum"] != 0 or not line.endswith("→ 일치"):
                raise rt.RunError(f"refund: check failed: {line}")
            log.append("ledger", contract_id, data)
            out(f"반대 항목: {[(e['acct'], e['delta']) for e in data['entries']]}")
            out(f"잔고     : {data['balances']}, 합 {data['sum']}")
        else:
            after = {name: ledger.balance(name) for name in mp.ACCOUNTS}
            line = rt.check_line("정산 전 환불, 움직인 돈 없음, 잔고 그대로",
                                 after, before)
        log.append("event", contract_id, event)
        out(f"기록     : refunded ({event['reason']})")
        out(f"검산     : {line}")
        return line


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract-id", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--log", default=str(rt.HERE / "logs" / "trade.jsonl"))
    args = parser.parse_args(argv)
    try:
        line = refund(args.log, args.contract_id, args.reason)
    except (rt.RunError, OSError) + rt.ERRORS as error:
        print(f"중단: {error}", file=sys.stderr)
        return 1
    return 0 if line.endswith("→ 일치") else 1


if __name__ == "__main__":
    sys.exit(main())
