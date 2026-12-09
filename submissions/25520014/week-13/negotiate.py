"""유저 에이전트와 판매자 에이전트의 흥정 (규칙 기반, 결정적).

같은 시나리오를 다시 돌리면 같은 흥정이 나온다. 그래야 제3자가 로그의 rounds를
그대로 다시 계산해 합의 가격을 확인할 수 있다 (verify.py가 replay()로 확인).
LLM 흥정을 붙이지 않은 이유는 RECORDER.md에 적었다.
"""

SCENARIOS = {
    # 먼저 정산해 두는 거래. 환불 검산이 0 -> 0이 되지 않게 거래 전 잔고를 만든다.
    "eggs": {"seller": "shop.inextro", "item": "계란 30구", "qty": 1,
             "list_price": 9800, "floor": 8000, "budget": 9500},
    # 한도 안, 신뢰 판매자 -> auto
    "rice": {"seller": "shop.inextro", "item": "햅쌀 10kg", "qty": 1,
             "list_price": 42000, "floor": 35000, "budget": 40000},
    # 한도 초과 -> confirm (사람 확인)
    "cooker": {"seller": "shop.inextro", "item": "전기밥솥 6인용", "qty": 1,
               "list_price": 189000, "floor": 160000, "budget": 185000},
    # 금지 판매자 -> reject
    "blocked": {"seller": "shop.flagged-scam", "item": "생수 2L x6", "qty": 2,
                "list_price": 6000, "floor": 4500, "budget": 6000},
}

TERMS = {"refund_window_hours": 24, "delivery": "pickup"}
MAX_ROUNDS = 8


def _r100(x: float) -> int:
    return int(round(x / 100.0)) * 100


def replay(s: dict) -> dict:
    """흥정을 처음부터 돌려 rounds와 결과를 돌려준다.

    판매자: 정가에서 시작해 매 라운드 (정가-하한)/4씩 내리되 하한 아래로는 안 간다.
    유저:   정가의 80%에서 시작해 매 라운드 (예산-첫 제안)/4씩 올리되 예산 위로는 안 간다.
    유저 제안이 판매자 직전 호가 이상이면 그 호가로 합의, 판매자 새 호가가 유저 제안 이상이고
    차이가 500 이하이며 하한 이상이면 유저 제안으로 합의.
    """
    ask = s["list_price"]
    step_s = _r100((s["list_price"] - s["floor"]) / 4)
    bid = _r100(s["list_price"] * 0.8)
    step_b = max(100, _r100((s["budget"] - bid) / 4))
    rounds = [{"round": 0, "by": "seller", "ask": ask}]
    for r in range(1, MAX_ROUNDS + 1):
        rounds.append({"round": r, "by": "buyer", "bid": bid})
        if bid >= ask:
            return {"deal": True, "unit_price": ask, "rounds": rounds,
                    "closed_by": "buyer accepts seller's ask"}
        new_ask = max(s["floor"], ask - step_s)
        if new_ask - bid <= 500 and bid >= s["floor"]:
            rounds.append({"round": r, "by": "seller", "accept": bid})
            return {"deal": True, "unit_price": bid, "rounds": rounds,
                    "closed_by": "seller accepts buyer's bid"}
        ask = new_ask
        rounds.append({"round": r, "by": "seller", "ask": ask})
        bid = min(s["budget"], bid + step_b)
    return {"deal": False, "unit_price": None, "rounds": rounds,
            "closed_by": f"no deal in {MAX_ROUNDS} rounds"}


def negotiate(name: str, buyer: str) -> dict:
    s = SCENARIOS[name]
    out = replay(s)
    result = {"scenario": name, "inputs": s, "buyer": buyer, **out}
    if out["deal"]:
        result["agreement"] = {
            "item": s["item"], "qty": s["qty"], "unit_price": out["unit_price"],
            "total": s["qty"] * out["unit_price"], "buyer": buyer,
            "seller": s["seller"], "terms": TERMS,
        }
    return result
