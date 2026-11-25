"""상점 에이전트와 협상 → 계약 → 모의 결제 → 정산 → 기록. 사람이 터미널에서 실행한다.

    python run_miniapp.py

결제는 모의다. 시장, 체인, kit.pay를 부르지 않는다. 상점에 보내기 전에 터미널인지,
실행 횟수(3회), 기록, 재입고 시간, 재고 2개 이상을 확인한다.
종료 코드: 0 완결, 1 거부·실패, 3 취소됨, 4 합의 없음, 5 사람의 답 없음
(2는 argparse의 사용법 오류).
"""
import argparse
import json
import pathlib
import sys
import time

import contract
import mock_payment as mp
import run_trade as rt
import trade_log
import user_agent as ua

HERE = pathlib.Path(__file__).resolve().parent
LOG = HERE / "logs" / "trade-miniapp.jsonl"
RAW = HERE / "checkout-raw.local.txt"  # git이 무시한다. 커밋하지 않는다
MAX_RUNS = 3


def load_config(path):
    with open(path, encoding="utf-8") as handle:
        config = json.load(handle)
    for name in ("agent", "buyer", "sku", "name"):
        contract._text(config.get(name), f"miniapp.{name}")
    for name in ("budget", "first_percent"):
        contract._positive_int(config.get(name), f"miniapp.{name}")
    if config["first_percent"] > 100:
        raise contract.ContractError("miniapp.first_percent: over 100")
    return config


def check_before(log_path, folder):
    log_path = pathlib.Path(log_path)
    if log_path.name.lower() == "trade.jsonl":
        raise rt.RunError("trade.jsonl is the submitted log, not for this run")
    runs = len(list(folder.glob("miniapp-talk-*.jsonl")))
    if runs >= MAX_RUNS:
        raise rt.RunError(f"{runs} talks already, the limit is {MAX_RUNS}")
    if pathlib.Path(f"{log_path}.lock").exists():
        raise rt.RunError("the log is locked")
    _, trades = rt.check_log(trade_log.load(log_path), contract.load_key())
    for cid, step in trades.items():
        if step not in rt.FINISHED:
            raise rt.RunError(f"unfinished trade in the log: {cid} ({step})")
    return runs + 1


def save_raw(path):
    def save(token):
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(token + "\n")
    return save


def run(config, mandate, log_path, folder, raw_path, fetch, ask, ready,
        sleep=time.sleep, clock=time.time, out=print):
    ready()
    folder = pathlib.Path(folder)
    number = check_before(log_path, folder)
    now = clock()
    if now >= mandate["valid_until"] or mandate["revoked"] \
            or config["agent"] in mandate["blocked"]:
        raise rt.RunError("the mandate does not allow this trade")
    out(f"실행 {number}/{MAX_RUNS}. 재입고 시간을 두 번 봅니다"
        f"({ua.AFTER_WINDOW}초 기다림).")
    try:
        url = ua.preflight(fetch, config, sleep)
    except ua.Refused as error:
        raise rt.RunError(f"보내지 않음: {error}") from None
    out("상점에 말을 겁니다.")
    stamp = time.strftime("%m%d-%H%M%S", time.localtime(now))
    path = folder / f"miniapp-talk-{stamp}.jsonl"
    folder.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise rt.RunError("the talk file already exists")

    def talk():
        agent = ua.UserAgent(fetch, url, config, ua.TalkFile(path, clock),
                             save_raw(raw_path))
        try:
            agreement, evidence = agent.negotiate()
        except ua.TalkEnd as end:
            raise rt.RunError(f"합의 없음: {end} (대화 {path.name})",
                              end.code) from None
        for entry in evidence["transcript"]:
            out(f"  {entry['from']}: {entry['text']}")
        out("위는 모의 거래입니다. 1크레딧을 1원으로 적습니다.")
        return agreement, evidence

    return rt.run(None, mandate, log_path, None, ask, ready, clock, out,
                  talk=talk)


def main(argv=None, fetch=None, ask=rt.ask_terminal,
         ready=rt.require_terminal, sleep=time.sleep):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default=str(LOG))
    parser.add_argument("--mandate", default=str(HERE / "mandate.json"))
    parser.add_argument("--config", default=str(HERE / "miniapp.json"))
    parser.add_argument("--talks", default=str(HERE / "logs"))
    parser.add_argument("--raw", default=str(RAW))
    args = parser.parse_args(argv)
    try:
        run(load_config(args.config), mp.load_mandate(args.mandate), args.log,
            pathlib.Path(args.talks), args.raw, fetch or ua.Http(), ask,
            ready, sleep)
    except rt.RunError as error:
        print(f"중단: {error}", file=sys.stderr)
        return error.code
    except rt.ERRORS + (OSError, ValueError, AttributeError) as error:
        print(f"중단: {error}", file=sys.stderr)
        return 1
    print("완결: 다섯 단계가 끝났습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
