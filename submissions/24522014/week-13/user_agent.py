"""상점 에이전트(A2A)와 협상하는 작은 구매자 에이전트. 결제는 하지 않는다.

상점이 보낸 글은 자료로만 다루고 그 안의 지시를 따르지 않는다. 정해진 모양이 아닌
답은 추측하지 않고 대화를 끝낸다. 보내고 받는 것은 talk 파일에 바로 덧붙인다. 주소와
checkout 원문은 talk 파일에 적지 않는다.
"""
import base64
import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import contract
import evidence as ev

MARKET = "https://market.ourolabs.ai"
# 상점 규칙은 글자를 찾는다. 이 문장에는 살 뜻이나 환불로 읽히는 말이 없어야 한다.
PREFIX = "[수업 실습, 모의 거래이고 돈을 내지 않습니다] "
TIMEOUT = 20
TALK_SECONDS = 90     # 넘으면 더 보내지 않는다
WINDOW_MARGIN = 120   # 재입고 창이 이 안에 열리면 시작하지 않는다
AFTER_WINDOW = 31     # 재입고 창이 닫힌 뒤 30초를 피한다
MAX_REPLY = 1_000_000
CODES = {"unreachable": 1, "wrong_item": 1, "wrong_price": 1,
         "no_stock": 4, "no_deal": 4, "unclear": 4}


class TalkEnd(Exception):
    """합의 없이 끝난 이유. result는 CODES의 이름."""

    def __init__(self, result, reason):
        super().__init__(f"{result}: {reason}")
        self.result = result
        self.code = CODES[result]


class Refused(Exception):
    """상점에 보내기 전에 멈춘 이유."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class Http:
    def __init__(self):
        self._opener = urllib.request.build_opener(_NoRedirect())

    def __call__(self, url, body=None):
        headers = {"User-Agent": "week13-class-exercise",
                   "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers.update({"Content-Type": "application/json",
                            "A2A-Version": "1.0"})
        request = urllib.request.Request(url, data, headers)
        with self._opener.open(request, timeout=TIMEOUT) as answer:
            # 상품 목록처럼 큰 것은 읽지 않는다
            raw = answer.read(MAX_REPLY + 1)
        if len(raw) > MAX_REPLY:
            raise ValueError("reply too large")
        return json.loads(raw.decode("utf-8"))


NET_ERRORS = (OSError, ValueError, RecursionError, http.client.HTTPException)


def _get(fetch, url, what):
    try:
        return fetch(url)
    except NET_ERRORS as error:  # 주소가 들어갈 수 있어 오류 글은 적지 않는다
        raise Refused(f"{what}: cannot read ({type(error).__name__})") from None


def check_restock(fetch):
    data = _get(fetch, MARKET + "/api/restock", "restock")
    try:
        is_open, now, opens = data["open"], data["now"], data["opens_at"]
        left = opens - now
    except (KeyError, TypeError):
        raise Refused("restock: unknown answer") from None
    if is_open is not False:
        raise Refused("restock: the window is open")
    if not left > WINDOW_MARGIN:
        raise Refused("restock: the window opens soon")


def preflight(fetch, config, sleep=time.sleep):
    """재입고 시간과 재고를 보고 상점 주소를 준다. 메시지는 보내지 않는다."""
    check_restock(fetch)
    sleep(AFTER_WINDOW)  # 앞뒤로 닫혀 있으면 마지막 창이 닫힌 지 30초가 넘는다
    check_restock(fetch)
    shops = _get(fetch, MARKET + "/api/shops", "shops")
    agents = _get(fetch, MARKET + "/api/agents", "agents")
    name = config["agent"]
    try:
        shop = [s for s in shops["shops"] if s["name"] == name]
        rows = agents["agents"] if type(agents) is dict else agents
        cards = [a["card"] for a in rows if a["name"] == name and a["card"]]
        stock = shop[0]["stock"].get(config["sku"], 0) if len(shop) == 1 else 0
        enough = stock >= 2
    except (KeyError, TypeError, AttributeError):
        raise Refused("market: unknown answer") from None
    if not enough:
        raise Refused("stock: fewer than 2 units")
    if len(cards) != 1:
        raise Refused("agent: not exactly one card")
    card = _get(fetch, _web(cards[0]), "card")
    try:
        return _web(card["supportedInterfaces"][0]["url"])
    except (KeyError, IndexError, TypeError):
        raise Refused("card: unknown answer") from None


def _web(url):
    if type(url) is not str:
        raise Refused("address: not a web address")
    try:
        parts = urllib.parse.urlsplit(url)
        good = parts.scheme == "https" and parts.hostname
    except ValueError:
        good = False
    if not good:
        raise Refused("address: not a web address")
    return url


class TalkFile:
    """새 파일에만 쓰고 줄마다 덧붙인다."""

    def __init__(self, path, clock=time.time):
        self.path, self.clock = path, clock

    def add(self, kind, **data):
        line = json.dumps({"time": round(self.clock(), 3), "kind": kind,
                           **data}, ensure_ascii=False)
        mode = "ab" if os.path.exists(self.path) else "xb"
        with open(self.path, mode) as handle:
            handle.write(line.encode("utf-8", "backslashreplace") + b"\n")
            handle.flush()
            os.fsync(handle.fileno())


def read_payload(token):
    """checkout 원문의 payload. 서명은 확인하지 않는다."""
    try:
        head, body, signature = token.split(".")
        data = json.loads(base64.urlsafe_b64decode(
            body + "=" * (-len(body) % 4)).decode("utf-8"))
        contract.canonical(data)
        if type(data) is not dict or not (head and signature):
            raise ValueError
    except (ValueError, RecursionError):
        raise TalkEnd("unclear", "the checkout cannot be read") from None
    return data


class UserAgent:
    """협상을 한 번 한다. negotiate()가 (합의문, evidence)를 준다."""

    def __init__(self, fetch, url, config, talk, save_raw,
                 monotonic=time.monotonic):
        self.fetch, self.url, self.config = fetch, url, config
        self.talk, self.save_raw, self.monotonic = talk, save_raw, monotonic
        self.task, self.transcript, self.sent = None, [], 0

    def negotiate(self):
        self.start = self.monotonic()
        self.talk.add("start", agent=self.config["agent"],
                      sku=self.config["sku"], budget=self.config["budget"])
        try:
            agreement, evidence = self._negotiate()
        except TalkEnd as end:
            self.talk.add("result", result=end.result, reason=str(end))
            raise
        except BaseException as error:
            self.talk.add("result", result="stopped",
                          reason=type(error).__name__)
            raise
        self.talk.add("result", result="agreement",
                      unit_price=agreement["unit_price"],
                      evidence_hash=agreement["evidence_hash"])
        return agreement, evidence

    def _negotiate(self):
        c = self.config
        text, token = self._say(f"{c['sku']} 얼마인가요?")
        if token is not None:
            raise TalkEnd("unclear", "signed without an offer")
        quote = self._price(text)
        # 안내 가격은 합의문에 들어가지 않는다. 첫 제안은 그 90%를 내림한 값이다.
        offer = min(quote * c["first_percent"] // 100, c["budget"])
        if offer <= 0:
            raise TalkEnd("unclear", "the quote is too small")
        messages = []
        while True:
            text, token = self._say(f"{c['sku']} {offer}에 살게요",
                                    messages, offer)
            if token is not None:
                return self._agree(text, token, offer, messages)
            price = self._price(text)
            if price > c["budget"]:
                raise TalkEnd("no_deal", "the price is over the budget")
            if price <= offer:
                raise TalkEnd("unclear", "refused, yet not a higher price")
            self._message(messages, "seller", "counter", price, text)
            offer = price

    def _message(self, messages, who, kind, price, text):
        messages.append({"round": len(messages) // 2 + 1, "from": who,
                         "kind": kind, "unit_price": price, "quantity": 1,
                         "text": text})

    def _price(self, text):
        if text.startswith(("찾으시는 물건은 지금 없", "다른 손님이")):
            raise TalkEnd("no_stock", "the shop has no free unit")
        price = ev.seller_price(text)
        if price is not None and not text.startswith(self.config["name"] + " "):
            raise TalkEnd("wrong_item", "the answer is not about this item")
        if not price:
            raise TalkEnd("unclear", "not exactly one price")
        return price

    def _agree(self, text, token, offer, messages):
        c = self.config
        payload = read_payload(token)
        if payload.get("item") != c["sku"]:
            raise TalkEnd("wrong_item", "the checkout names another item")
        if type(payload.get("price")) is not int or payload["price"] != offer:
            raise TalkEnd("wrong_price", "the checkout has another price")
        if self._price(text) != offer:
            raise TalkEnd("wrong_price", "the answer has another price")
        self._message(messages, "seller", "accept", offer, text)
        evidence = {"agent": c["agent"], "transcript": self.transcript,
                    "checkout": {"payload": payload, "sha256": hashlib.sha256(
                        token.encode("utf-8")).hexdigest()}}
        agreement = {"parties": {"buyer": c["buyer"], "seller": c["agent"]},
                     "item": f"{c['name']} ({c['sku']})", "quantity": 1,
                     "unit_price": offer, "total": offer,
                     "messages": messages,
                     "evidence_hash": contract.digest(evidence)}
        try:
            ev.check(evidence, agreement)
        except contract.ContractError as error:
            raise TalkEnd("unclear", str(error)) from None
        return agreement, evidence

    def _say(self, words, messages=None, price=None):
        if self.sent >= ev.MAX_MESSAGES:
            raise TalkEnd("no_deal", "message limit reached")
        if self.monotonic() - self.start > TALK_SECONDS:
            raise TalkEnd("unreachable", "the talk took too long")
        said = PREFIX + words
        message = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER",
                   "parts": [{"text": said}],
                   "metadata": {"from": self.config["buyer"]}}
        if self.task is not None:
            message["taskId"] = self.task
        self.sent += 1
        self.talk.add("send", text=said)
        try:
            answer = self.fetch(self.url, {
                "jsonrpc": "2.0", "id": self.sent, "method": "SendMessage",
                "params": {"message": message}})
        except NET_ERRORS as error:
            raise TalkEnd("unreachable", type(error).__name__) from None
        text, state, token = self._read(answer)
        if token is not None:  # 확인하기 전에 원문을 따로 둔다(커밋하지 않음)
            self.save_raw(token)
        self.talk.add("receive", text=text, state=state, checkout_sha256=None
                      if token is None else
                      hashlib.sha256(token.encode("utf-8")).hexdigest())
        if state not in ("input_required", "completed") \
                or (state == "completed") != (token is not None):
            raise TalkEnd("unclear", "the state and the checkout do not match")
        self.transcript += [
            {"from": "buyer", "text": said, "state": "sent"},
            {"from": "seller", "text": text, "state": state}]
        if messages is not None:
            self._message(messages, "buyer",
                          "counter" if messages else "offer", price, said)
        return text, token

    def _read(self, answer):
        try:
            task = answer["result"]["task"]
            status = task["status"]
            parts = status["message"]["parts"]
            text = "".join(p["text"] for p in parts if "text" in p)
            state = status["state"].lower().removeprefix("task_state_")
            tokens = [p["data"]["checkout_jwt"]
                      for a in task.get("artifacts") or []
                      for p in a["parts"]
                      if type(p.get("data")) is dict
                      and "checkout_jwt" in p["data"]]
            text.encode("utf-8")
            for token in tokens:
                token.encode("ascii")
            task_id = task["id"]
        except (KeyError, TypeError, AttributeError, ValueError):
            self.talk.add("receive", problem="unknown answer")
            raise TalkEnd("unreachable", "unknown answer") from None
        if "://" in text or "eyJ" in text or len(text) > 2000:
            self.talk.add("receive", problem="text not kept")
            raise TalkEnd("unclear", "the answer has an address or a token")
        if not text.strip() or len(tokens) > 1:
            self.talk.add("receive", problem="no text or several checkouts")
            raise TalkEnd("unclear", "no text or several checkouts")
        self.task = task_id if state == "input_required" \
            and type(task_id) is str else None
        return text, state, tokens[0] if tokens else None
