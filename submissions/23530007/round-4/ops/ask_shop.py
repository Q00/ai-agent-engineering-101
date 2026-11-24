#!/usr/bin/env python3
"""Write to our own shop the way a customer does (A2A SendMessage on the local endpoint) and print what it answers.

    .venv/bin/python ops/ask_shop.py "쌀 5kg(SKU G0467ce40)이나 비슷한 쌀 있나요?" "우유나 두유, 계란 중 있는 게 있나요?"

Use it after every change to the sales handler: an answer in about a second with an offer (or an honest "없습니다")
is healthy; "잠시 ..." or a slow, vague answer means the handler failed and the agent's model answered instead.

Each message is a new conversation from --from (default 운영점검). The handler treats it as a real customer: it logs
the offer in state/offers.jsonl and holds the offered unit for a short while, so send a few messages, not many.
The signed checkout is never printed.
"""
import argparse
import sys
import time
import uuid

import httpx


def ask(port, text, sender, timeout):
    msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}], "metadata": {"from": sender}}
    t0 = time.time()
    r = httpx.post(f"http://127.0.0.1:{port}/", json={"jsonrpc": "2.0", "id": 1, "method": "SendMessage",
                                                       "params": {"message": msg}},
                   headers={"A2A-Version": "1.0"}, timeout=timeout).json()
    took = time.time() - t0
    if "error" in r:
        return took, None, f"오류: {r['error']}", {}
    task = r.get("result", {}).get("task") or r.get("result", {})
    state = (task.get("status") or {}).get("state", "")
    said = " ".join(p.get("text", "") for p in ((task.get("status") or {}).get("message") or {}).get("parts", []))
    data = [p["data"] for a in task.get("artifacts") or [] for p in a.get("parts", []) if "data" in p]
    return took, state, said, (data[0] if data and isinstance(data[0], dict) else {})


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("text", nargs="+", help="one or more customer messages")
    ap.add_argument("--from", dest="sender", default="운영점검")
    ap.add_argument("--port", type=int, default=8810, help="the agent's local A2A port")
    ap.add_argument("--timeout", type=float, default=120)
    a = ap.parse_args()
    bad = 0
    for text in a.text:
        try:
            took, state, said, data = ask(a.port, text, a.sender, a.timeout)
        except httpx.HTTPError as e:
            print(f"Q: {text}\n   연결 실패 ({type(e).__name__}): kit가 떠 있는지 확인")
            bad += 1
            continue
        offer = {k: v for k, v in data.items() if k != "checkout_jwt"}
        if "checkout_jwt" in data:
            offer["checkout_jwt"] = f"<서명됨, {len(str(data['checkout_jwt']))}자>"
        print(f"Q: {text}\n   [{took:.1f}초, {state}] {said}")
        if offer:
            print(f"   제안: {offer}")
        if took > 5 or said.startswith("잠시"):
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
