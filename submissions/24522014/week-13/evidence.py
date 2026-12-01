"""상점 에이전트와 나눈 대화와 checkout payload를 확인한다 (PLAN.md 14절).

data = {"agent", "transcript": [{"from", "text", "state"}],
        "checkout": {"payload", "sha256"}}
대화는 구매자부터 번갈아 나오고 끝의 글들이 합의문 메시지와 같아야 한다. checkout은
payload와 원문의 SHA-256만 있어서 지갑 서명은 여기서 확인하지 못한다.
"""
import re

import contract

BUYER_PRICE = re.compile(r"(G[0-9a-f]{8}) ([0-9]{1,12})에 살게요")
SELLER_PRICE = re.compile(r"([0-9]{1,12})크레딧")
ITEM = re.compile(r"(.+) \((G[0-9a-f]{8})\)", re.DOTALL)
MAX_MESSAGES = 6  # 한 실행에서 보내는 메시지 수


def buyer_offer(text):
    """구매자 글의 (SKU, 가격). 하나가 아니면 None."""
    found = BUYER_PRICE.findall(text)
    return (found[0][0], int(found[0][1])) if len(found) == 1 else None


def seller_price(text):
    """상점 글의 가격. 하나가 아니면 None (추측하지 않는다)."""
    found = SELLER_PRICE.findall(text)
    return int(found[0]) if len(found) == 1 else None


def _need(condition, reason):
    if not condition:
        raise contract.ContractError(f"evidence: {reason}")


def check_shape(data):
    contract._keys(data, {"agent", "transcript", "checkout"}, "evidence")
    contract._text(data["agent"], "evidence.agent")
    talk = data["transcript"]
    _need(type(talk) is list and 2 <= len(talk) <= 2 * MAX_MESSAGES
          and len(talk) % 2 == 0, "transcript length")
    for i, entry in enumerate(talk):
        contract._keys(entry, {"from", "text", "state"}, "evidence.transcript")
        contract._text(entry["text"], "evidence.transcript.text")
        state = "sent" if i % 2 == 0 else \
            "completed" if i == len(talk) - 1 else "input_required"
        _need(entry["from"] == ("buyer", "seller")[i % 2], "turn")
        _need(entry["state"] == state, "state")
    checkout = data["checkout"]
    contract._keys(checkout, {"payload", "sha256"}, "evidence.checkout")
    contract._hex64(checkout["sha256"], "evidence.checkout.sha256")
    payload = checkout["payload"]
    _need(type(payload) is dict, "payload")
    for name in ("price", "iat"):
        contract._positive_int(payload.get(name), f"evidence.payload.{name}")
    contract._text(payload.get("item"), "evidence.payload.item")
    return data


def check(data, agreement):
    """대화, checkout, 합의문이 서로 맞는지. 어기면 ContractError."""
    check_shape(data)
    _need(agreement.get("evidence_hash") == contract.digest(data),
          "evidence_hash is not the evidence's hash")
    _need(agreement["parties"]["seller"] == data["agent"], "agent")
    _need(agreement["quantity"] == 1, "quantity")
    match = ITEM.fullmatch(agreement["item"])
    _need(match, "item is not 'name (sku)'")
    name, sku = match.groups()
    messages = agreement["messages"]
    tail = data["transcript"][-len(messages):]
    _need([m["text"] for m in messages] == [t["text"] for t in tail]
          and [m["from"] for m in messages] == [t["from"] for t in tail],
          "messages are not the end of the transcript")
    for m in messages:
        if m["from"] == "buyer":
            _need(buyer_offer(m["text"]) == (sku, m["unit_price"]),
                  "buyer's words")
        else:
            _need(m["text"].startswith(name + " ")
                  and seller_price(m["text"]) == m["unit_price"],
                  "seller's words")
    payload = data["checkout"]["payload"]
    _need(payload["item"] == sku, "checkout item")
    _need(payload["price"] == agreement["unit_price"], "checkout price")
    return data
