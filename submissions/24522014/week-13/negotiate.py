"""규칙으로 하는 작은 협상. LLM도 키도 쓰지 않아 누가 돌려도 결과가 같다.

week-06의 구매자·판매자 협상을 본떠 새로 쓴 것이고 week-06을 import하지 않는다.
각 에이전트는 오간 메시지와 자기 한도만 본다. 실제라면 한도는 서로에게도, 로그에도
보이지 않아야 한다. scenarios.json에 양쪽 한도가 함께 있는 것은 누구나 다시 돌려
같은 결과를 얻어야 하는 실습이기 때문이다.
"""
import copy
import json

import contract

SCENARIO_KEYS = {"buyer", "seller", "item", "quantity", "max_rounds",
                 "buyer_agent", "seller_agent"}
AGREEMENT_KEYS = {"parties", "item", "quantity", "unit_price", "total",
                  "messages"}
MESSAGE_KEYS = {"round", "from", "kind", "unit_price", "quantity", "text"}
MAX_ROUNDS = 100


class NegotiationError(Exception):
    """시나리오나 합의문을 거부한 이유를 문장으로 담는다."""


def _refuse(reason):
    raise NegotiationError(reason)


def _check(function, *args):
    try:
        return function(*args)
    except contract.ContractError as error:
        raise NegotiationError(str(error)) from None


class _Agent:
    role = None

    def __init__(self, first, limit, step, quantity):
        self._price = first
        self._limit = limit
        self._step = step
        self._quantity = quantity

    def respond(self, messages):
        mine = [m["unit_price"] for m in messages if m["from"] == self.role]
        theirs = [m["unit_price"] for m in messages if m["from"] != self.role]
        price = self._concede(mine[-1]) if mine else self._price
        if theirs and self._good(theirs[-1], price):
            return self._message(messages, "accept", theirs[-1])
        stuck = (mine and price == mine[-1]
                 and len(theirs) > 1 and theirs[-1] == theirs[-2])
        if stuck:  # 나도 상대도 더 움직이지 않는다
            return self._message(messages, "end", price)
        return self._message(messages, "counter" if messages else "offer",
                             price)

    def _message(self, messages, kind, price):
        text = {"offer": f"개당 {price}원에 {self._quantity}개 사고 싶습니다.",
                "counter": f"개당 {price}원이면 하겠습니다.",
                "accept": f"개당 {price}원에 합의합니다.",
                "end": "조건이 맞지 않아 협상을 끝냅니다."}[kind]
        return {"round": len(messages) // 2 + 1, "from": self.role,
                "kind": kind, "unit_price": price,
                "quantity": self._quantity, "text": text}


class BuyerAgent(_Agent):
    role = "buyer"

    def _concede(self, last):
        return min(last + self._step, self._limit)

    def _good(self, offered, price):
        return offered <= price


class SellerAgent(_Agent):
    role = "seller"

    def _concede(self, last):
        return max(last - self._step, self._limit)

    def _good(self, offered, price):
        return offered >= price


def check_scenario(scenario):
    _check(contract._keys, scenario, SCENARIO_KEYS, "scenario")
    for name in ("buyer", "seller", "item"):
        _check(contract._text, scenario[name], f"scenario.{name}")
    if scenario["buyer"] == scenario["seller"]:
        _refuse("scenario: buyer and seller are the same")
    for name in ("quantity", "max_rounds"):
        _check(contract._positive_int, scenario[name], f"scenario.{name}")
    if scenario["max_rounds"] > MAX_ROUNDS:
        _refuse("scenario.max_rounds: too many")
    for role, limit in (("buyer", "highest"), ("seller", "lowest")):
        agent = scenario[f"{role}_agent"]
        where = f"scenario.{role}_agent"
        _check(contract._keys, agent, {"first", limit, "step"}, where)
        for name in agent:
            _check(contract._positive_int, agent[name], f"{where}.{name}")
    if scenario["buyer_agent"]["first"] > scenario["buyer_agent"]["highest"]:
        _refuse("scenario.buyer_agent: first is over highest")
    if scenario["seller_agent"]["first"] < scenario["seller_agent"]["lowest"]:
        _refuse("scenario.seller_agent: first is under lowest")
    return scenario


def load_scenario(path, name):
    try:
        with open(path, encoding="utf-8") as handle:
            scenarios = json.load(handle)
    except (OSError, ValueError, RecursionError) as error:
        _refuse(f"scenario: cannot read ({type(error).__name__})")
    if type(scenarios) is not dict or name not in scenarios:
        _refuse("scenario: unknown name")
    return check_scenario(scenarios[name])


def negotiate(scenario):
    """(합의문 또는 None, 메시지 목록)을 돌려준다."""
    check_scenario(scenario)
    b, s = scenario["buyer_agent"], scenario["seller_agent"]
    quantity = scenario["quantity"]
    agents = (BuyerAgent(b["first"], b["highest"], b["step"], quantity),
              SellerAgent(s["first"], s["lowest"], s["step"], quantity))
    messages = []
    for turn in range(scenario["max_rounds"] * 2):
        message = agents[turn % 2].respond(copy.deepcopy(messages))
        messages.append(message)
        if message["kind"] == "end":
            return None, messages
        if message["kind"] == "accept":
            price = message["unit_price"]
            agreement = {
                "parties": {"buyer": scenario["buyer"],
                            "seller": scenario["seller"]},
                "item": scenario["item"], "quantity": quantity,
                "unit_price": price, "total": price * quantity,
                "messages": messages,
            }
            return check_agreement(agreement), messages
    return None, messages


def check_agreement(agreement):
    """합의문이 메시지와 맞는지 확인한다."""
    names = AGREEMENT_KEYS
    if type(agreement) is dict and "evidence_hash" in agreement:
        # 실제 대화에서 나온 합의만 갖는 선택 키 (PLAN.md 14절)
        names = names | {"evidence_hash"}
        _check(contract._hex64, agreement["evidence_hash"],
               "agreement.evidence_hash")
    _check(contract._keys, agreement, names, "agreement")
    _check(contract._keys, agreement["parties"], {"buyer", "seller"},
           "agreement.parties")
    for role in ("buyer", "seller"):
        _check(contract._text, agreement["parties"][role],
               f"agreement.parties.{role}")
    _check(contract._text, agreement["item"], "agreement.item")
    for name in ("quantity", "unit_price", "total"):
        _check(contract._positive_int, agreement[name], f"agreement.{name}")
    if agreement["total"] != agreement["quantity"] * agreement["unit_price"]:
        _refuse("agreement.total: not quantity * unit_price")
    messages = agreement["messages"]
    if type(messages) is not list or len(messages) < 2:
        _refuse("agreement.messages: not a list of two or more")
    for i, message in enumerate(messages):
        where = f"agreement.messages[{i}]"
        _check(contract._keys, message, MESSAGE_KEYS, where)
        _check(contract._text, message["text"], f"{where}.text")
        _check(contract._positive_int, message["unit_price"],
               f"{where}.unit_price")
        expected = {"round": i // 2 + 1,
                    "from": ("buyer", "seller")[i % 2],
                    "kind": "offer" if i == 0 else
                            "accept" if i == len(messages) - 1 else "counter",
                    "quantity": agreement["quantity"]}
        for name, value in expected.items():
            if type(message[name]) is not type(value) \
                    or message[name] != value:
                _refuse(f"{where}.{name}: not the expected value")
    if not (messages[-1]["unit_price"] == messages[-2]["unit_price"]
            == agreement["unit_price"]):
        _refuse("agreement.unit_price: not the accepted price")
    return agreement
