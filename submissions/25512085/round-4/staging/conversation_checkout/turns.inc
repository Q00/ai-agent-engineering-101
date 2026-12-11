_QUOTE_TTL = 60
_ISSUE_MARGIN = 2
_CONFIRM = "구매확정 "
_NEW_QUOTE = "결제서를 발급하지 않았습니다. 이 대화에서 상품의 새 견적을 요청해 주세요."
_ISSUE_LOCK = threading.Lock()


def _terms(value):
    if not isinstance(value, dict):
        return None
    sku, grade, quantity, price = (value.get(k) for k in ("sku", "grade", "quantity", "price"))
    if (not isinstance(sku, str) or not re.fullmatch(r"G[0-9a-f]{8}", sku, re.I)
            or grade not in ("A", "B", "C") or type(quantity) is not int or quantity != 1
            or type(price) is not int or not 0 < price < 10**12):
        return None
    return dict(sku=sku, grade=grade, quantity=quantity, price=price)


def _quote_reply(quote):
    return (f"SKU {quote['sku']} / {quote['grade']}등급 / {quote['quantity']}개 / {quote['price']}원\n"
            f"구매를 원하시면 60초 안에 이 대화에 아래 한 줄만 회신해 주세요.\n{quote['confirm']}")


class CheckoutTurns:
    """Process-local state; all mutations and the signing decision share one lock."""
    def __init__(self):
        self.lock = threading.Lock()
        self.slots = {}
        self.markers = {}

    def new_marker(self):
        with self.lock:
            marker = secrets.token_hex(8)
            while marker in self.markers:
                marker = secrets.token_hex(8)
            self.markers[marker] = None
            if len(self.markers) > 4096:
                self.markers.pop(next(iter(self.markers)))
            return _CONFIRM + marker

    def confirmation_text(self, text):
        if not isinstance(text, str):
            return False
        if "구매확정" in text:
            return True
        with self.lock:
            return any(m.casefold() in self.markers for m in
                       re.findall(r"(?<![a-f0-9])[a-f0-9]{16}(?![a-f0-9])", text, re.I))

    def log_fields(self, claim, text, reply, quote):
        # Called before talk_seen, for both local logging and the existing market export.
        if quote:
            reply = reply.rsplit("\n", 1)[0]
        if self.confirmation_text(text):
            text = "[구매 확정 관련 원문 제외]"
        if self.confirmation_text(reply):
            reply = "[구매 확정 관련 응답 제외]"
        if self.confirmation_text(claim):
            claim = "[구매 확정 관련 표시값 제외]"
        return claim, text, reply

    def begin(self, key, buyer, message_id, text, single_text_part, deadline):
        with self.lock:
            now = time.monotonic()
            for old_key, slot in list(self.slots.items()):
                if not slot["active"] and slot["touched"] + 300 <= now:
                    del self.slots[old_key]
            if not all(isinstance(x, str) and 0 < len(x) <= 256
                       for x in (*key, buyer, message_id)):
                return None, None
            slot = self.slots.get(key)
            if slot is None:
                if len(self.slots) >= 4096:
                    return None, None
                slot = self.slots[key] = dict(buyer=buyer, active=None, quote=None, seen=set(), touched=now)
            if (buyer != slot["buyer"] or slot["active"] or message_id in slot["seen"]
                    or len(slot["seen"]) >= 256):
                return None, None
            slot["seen"].add(message_id)
            slot["touched"] = now
            lease = dict(key=key, buyer=buyer, message=message_id, text=text, deadline=deadline, used=False)
            slot["active"] = lease
            quote = slot["quote"]
            lease["superseded"] = quote is not None
            # The next accepted turn supersedes the offer, even if it is not a confirmation.
            slot["quote"] = None
            if (single_text_part and quote and quote["message"] != message_id
                    and quote["until"] > now and deadline - now > _ISSUE_MARGIN
                    and text == quote["confirm"]):
                lease["accepted"] = quote
                return lease, quote
            return lease, None

    def _live(self, lease):
        slot = self.slots.get(lease["key"])
        return bool(slot and slot["active"] is lease and time.monotonic() < lease["deadline"])

    def live(self, lease):
        with self.lock:
            return self._live(lease)

    def publish(self, lease, quote):
        with self.lock:
            if self._live(lease) and "accepted" not in lease:
                self.slots[lease["key"]]["quote"] = dict(
                    quote, message=lease["message"], until=time.monotonic() + _QUOTE_TTL)

    def finish(self, lease):
        if lease is not None:
            with self.lock:
                slot = self.slots.get(lease["key"])
                if slot and slot["active"] is lease:
                    slot.update(active=None, touched=time.monotonic())

    def cancel(self, key):
        with self.lock:
            slot = self.slots.get(key)
            if slot:
                slot.update(active=None, quote=None, touched=time.monotonic())

    def sign(self, lease, root, payload, perform):
        with self.lock:
            quote = lease["accepted"]
            now = time.monotonic()
            if (not self._live(lease) or lease["used"] or quote["until"] <= now
                    or lease["deadline"] - now <= _ISSUE_MARGIN
                    or not _checkout_matches(root, lease, payload)):
                raise PermissionError("purchase confirmation no longer signable")
            if time.monotonic() >= min(quote["until"], lease["deadline"] - _ISSUE_MARGIN):
                raise PermissionError("purchase confirmation expired during reservation check")
            lease["used"] = True  # never reuse even if the signer raises after producing a signature
            token = perform()
            lease["signed"] = (dict(payload), token)
            return token


def _checkout_matches(root, lease, payload):
    quote = lease["accepted"]
    unit, until = payload.get("unit"), payload.get("until")
    if (payload.get("task") != lease["key"][0] or payload.get("item") != quote["sku"]
            or payload.get("claim") != quote["grade"] or type(payload.get("price")) is not int
            or payload["price"] != quote["price"] or not isinstance(unit, str) or not unit
            or type(until) is not int or not time.time() + _ISSUE_MARGIN < until <= time.time() + 125):
        return False
    book = mk_read(root / "reserved_units.json", {})
    held = book.get(unit) if isinstance(book, dict) else None
    return isinstance(held, dict) and all(held.get(k) == v for k, v in {
        "buyer": lease["buyer"], "task": lease["key"][0], "sku": quote["sku"],
        "grade": quote["grade"], "price": quote["price"], "until": until,
    }.items())


def _issue_confirmed(toolbox, turns, lease, quote):
    failure = {"reply": _NEW_QUOTE, "state": "input_required"}
    # Serialize reservation writers in this kit process. Do not wait and risk a late signature.
    if not _ISSUE_LOCK.acquire(blocking=False):
        return failure
    try:
        task = lease["key"][0]
        buyer = lease["buyer"]
        deadline = min(lease["deadline"], quote["until"])

        def live():
            if turns.live(lease):
                return {"task_id": task, "claimed_from": buyer,
                        "_waiting_text": lease["text"], "_waiting_from": buyer}

        def guard(payload, perform):
            return turns.sign(lease, toolbox.root, payload, perform)

        out = toolbox.call("sales_handler", dict(_terms(quote), mode="issue", task_id=task,
                           claimed_from=buyer), deadline=deadline - _ISSUE_MARGIN,
                           manager_waiting=live, checkout_guard=guard)
        result = out.get("result") if out.get("ok") else None
        data = result.get("data") if isinstance(result, dict) else None
        with turns.lock:
            if not turns._live(lease) or not lease.get("signed") or not isinstance(data, dict):
                return failure
            payload, token = lease["signed"]
            if (not isinstance(token, str) or len(token) > 65536 or not _MODEL_JWT.fullmatch(token)
                    or not _checkout_matches(toolbox.root, lease, payload)
                    or any(data.get(k) != v for k, v in {
                        "checkout_jwt": token, "unit": payload["unit"], "until": payload["until"],
                        "sku": quote["sku"], "grade": quote["grade"], "price": quote["price"],
                    }.items())):
                return failure
            attachment = dict(checkout_jwt=token, unit=payload["unit"], until=payload["until"],
                              sku=quote["sku"], grade=quote["grade"], price=quote["price"])
            return {"reply": f"{quote['sku']} / {quote['grade']}등급 / 1개 / {quote['price']}원 결제서를 첨부했습니다.",
                    "state": "input_required", "data": attachment, "checkout_ref": payload["id"]}
    finally:
        _ISSUE_LOCK.release()
