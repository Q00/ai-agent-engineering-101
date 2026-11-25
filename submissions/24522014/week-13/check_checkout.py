"""선택 도구: checkout 원문의 지갑 서명(EIP-191)을 확인한다. eth-account가 필요하다.

    python -B check_checkout.py checkout-raw.local.txt logs/trade-miniapp.jsonl

기록의 sha256·payload와 원문이 같은지, 서명자가 상점 지갑인지 본다. 원문은 커밋하지
않으므로 제3자는 이 확인을 되풀이할 수 없다. 대화 글은 서명된 것이 아니다.
종료 코드: 0 맞음, 1 아님, 4 eth-account 없음.
"""
import base64
import hashlib
import json
import sys

WALLET = "0xA50dF07015517b48b9395B426A8aC85C7396d9fe"


def recover(token):
    from eth_account import Account
    from eth_account.messages import encode_defunct
    head, body, signature = token.split(".")
    raw = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
    return Account.recover_message(
        encode_defunct(primitive=f"{head}.{body}".encode("ascii")),
        signature=raw)


def check(raw_path, log_path, recover=recover):
    with open(log_path, encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle]
    with open(raw_path, encoding="ascii") as handle:
        tokens = {hashlib.sha256(t.encode()).hexdigest(): t
                  for t in handle.read().split()}
    found = [r for r in records if r["type"] == "evidence"]
    good = bool(found)
    for record in found:
        checkout = record["data"]["checkout"]
        token = tokens.get(checkout["sha256"])
        reason = "원문 없음 (sha256이 같은 줄이 없음)"
        if token is not None:
            body = token.split(".")[1]
            payload = json.loads(base64.urlsafe_b64decode(
                body + "=" * (-len(body) % 4)))
            reason = "payload가 다름" if payload != checkout["payload"] else \
                "서명자가 상점 지갑이 아님" if recover(token) != WALLET else None
        print(f"{'FAIL' if reason else 'PASS'} {record['contract_id']}: "
              + (reason or f"서명자 {WALLET}"))
        good = good and reason is None
    return good


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__)
        return 2
    try:
        good = check(*args)
    except ImportError:
        print("eth-account가 없어 서명을 확인하지 못함")
        return 4
    except Exception as error:
        print(f"FAIL: {type(error).__name__}")
        return 1
    print("PASS" if good else "FAIL")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
