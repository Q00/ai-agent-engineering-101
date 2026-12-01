"""거래의 상태 기계. 상태는 저장하지 않고 이벤트를 재생해 계산한다.

허용한 전이만 허용하고 나머지는 거부한다 (week-13.html 407줄).
"""
import copy

import contract
import mock_payment as mp

# 지금 상태 → 다음에 올 수 있는 이벤트(= 다음 상태). None은 이벤트가 없는 상태다.
TRANSITIONS = {
    None: ("created",),
    "created": ("paid", "cancelled"),
    "paid": ("settled", "refunded"),
    "settled": ("refunded",),
    "cancelled": (),
    "refunded": (),
}


class StateError(Exception):
    """전이나 기록을 거부한 이유를 문장으로 담는다."""


def _refuse(reason):
    raise StateError(reason)


def _check(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except (mp.PaymentError, contract.ContractError) as error:
        raise StateError(str(error)) from None


def next_state(state, kind):
    if state is not None and (type(state) is not str
                              or state not in TRANSITIONS):
        _refuse("state: unknown state")
    if type(kind) is not str or kind not in mp.EVENT_KEYS:
        _refuse("state: unknown event kind")
    if kind not in TRANSITIONS[state]:
        _refuse(f"state: {state} -> {kind} is not allowed")
    return kind


def replay(events, wrapper, key):
    """이벤트 목록이 이 계약의 올바른 기록인지 확인하고 상태를 돌려준다.

    마지막 이벤트가 통째로 빠진 것은 목록만으로는 알 수 없다.
    """
    _check(mp._key, key)
    body = _check(contract.verify, wrapper, key)
    contract_hash = contract.digest(body)
    if type(events) is not list or not events:
        _refuse("replay: events is empty or not a list")
    state, last = None, body["created_at"]
    for number, item in enumerate(events, 1):
        event = _check(mp.verify_event, item, key)
        if event["contract_id"] != body["contract_id"]:
            _refuse(f"replay: event {number} names another contract id")
        if event["contract_hash"] != contract_hash:
            _refuse(f"replay: event {number} names another contract hash")
        if event["amount"] != body["offer"]["total"]:
            _refuse(f"replay: event {number} names another amount")
        state = next_state(state, event["event"])
        at = event[f"{state}_at"]
        if at < last:
            _refuse(f"replay: event {number} goes back in time")
        last = at
    return state


class Trade:
    """계약, 이벤트, 장부를 묶는다. 모든 검사가 끝난 뒤에만 이벤트를 더한다."""

    def __init__(self, wrapper, ledger, now, key):
        self._wrapper = copy.deepcopy(wrapper)
        self._ledger = ledger
        self._key = key
        self._events = []
        self._append("created", now)

    @classmethod
    def resume(cls, wrapper, events, ledger, key):
        """저장된 이벤트로 거래를 이어 간다. 올바른 기록일 때만 만든다."""
        replay(events, wrapper, key)
        trade = cls.__new__(cls)
        trade._wrapper = copy.deepcopy(wrapper)
        trade._ledger = ledger
        trade._key = key
        trade._events = copy.deepcopy(events)
        return trade

    @property
    def events(self):
        return copy.deepcopy(self._events)

    @property
    def state(self):
        return replay(self._events, self._wrapper, self._key)

    def _commit(self, event):
        # 지금 목록에 더한 것이 올바른 기록일 때만 더한다
        candidate = self._events + [event]
        replay(candidate, self._wrapper, self._key)
        self._events = candidate

    def _append(self, kind, now, **extra):
        self._commit(_check(mp.make_event, kind, self._wrapper, now,
                            self._key, **extra))
        return copy.deepcopy(self._events[-1])

    def cancel(self, reason, now):
        return self._append("cancelled", now, reason=reason)

    def pay(self, mandate, now, approve):
        """paid 또는 cancelled 이벤트를 더하고 돌려준다.

        라우팅 거절과 사람의 거부(정확히 False)는 cancelled다. True도 False도
        아닌 답은 거부하고 거래는 created에 남는다.
        """
        next_state(self.state, "paid")  # 두 번째 결제는 묻기 전에 거부
        decision, reason = _check(mp._route, self._wrapper, mandate, now,
                                  self._key)
        if decision == "reject":
            return self._append("cancelled", now, reason=f"routing: {reason}")
        answers = []

        def ask(summary):
            answers.append(approve(summary))
            return answers[0]
        try:
            event = mp.pay(self._wrapper, mandate, now, self._key, ask)
        except mp.PaymentError as error:
            if answers and answers[0] is False:
                return self._append("cancelled", now,
                                    reason=f"person declined: {reason}")
            raise StateError(str(error)) from None
        self._commit(event)
        return copy.deepcopy(event)

    def settle(self, now):
        next_state(self.state, "settled")
        return self._move(mp.settle_and_receipt, self._events[-1], now)

    def refund(self, reason, now):
        """전액 환불. 정산 전이면 장부 항목 없이 refunded가 된다."""
        next_state(self.state, "refunded")
        return self._move(mp.refund_and_receipt, self._events[-1], reason, now)

    def _move(self, function, *args):
        # 장부 복사본에서 먼저 해 보고, 기록까지 맞을 때만 진짜 장부에 적는다
        trial = mp.Ledger.from_entries(self._ledger.entries)
        event = _check(function, trial, self._wrapper, *args, self._key)
        replay(self._events + [event], self._wrapper, self._key)
        self._commit(_check(function, self._ledger, self._wrapper, *args,
                            self._key))
        return copy.deepcopy(event)
