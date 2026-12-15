"""Candidate helpers; inlined into the pinned kit by build_candidate.py."""
_DELIVERY = "_onjongil_v90_first_delivery"
_RETRY_UNCONFIRMED = "이 대화에서 보낸 기존 결제서를 확인하지 못했습니다. 새 결제서 발급이나 예약 연장은 하지 않았습니다."
_RETRY_LATER = " 예약이 남아 있다면 기존 만료 이후에 재고와 구매 조건을 다시 확인해 주세요."
_RETRY_ACTIVE = "기존 예약은 최초 만료 시각까지 유지됩니다. 그 이후에 재고와 구매 조건을 다시 확인해 주세요."
_RETRY_ORIGINAL = "이 대화에서 앞서 받은 응답의 첨부 결제서를 확인해 주세요. 새 결제서를 보내거나 예약을 연장하지 않았습니다. "
_RETRY_PREVIOUS_ONLY = ("최초 예약에 대한 결제서는 이 대화의 이전 답변에 있습니다. "
                        "이번 메시지의 구매 조건이 같다고 확인한 것은 아닙니다. "
                        "기존 결제서의 상품과 금액을 확인해 주세요. 새 발급이나 예약 변경은 하지 않았습니다. ")
_RETRY_ONLY = re.compile(
    r"\s*(?:(?:기존|이전|원래|아까)\s*)?"
    r"(?:(?P<item>[^\s,;]+)\s+(?P<grade>[ABC])\s*등급\s*(?:1\s*개\s*)?"
    r"(?:unit=(?P<unit>[\w-]{1,128})\s+)?)?"
    r"(?:결제서|checkout)\s*(?:를|가|는)?\s*"
    r"(?:다시\s*(?:보내|첨부해|전송해)\s*(?:줘|주세요|주시겠어요|주실\s*수\s*있나요)?"
    r"|(?:재전송|재발급|재첨부)\s*(?:해\s*주세요|부탁드립니다)?"
    r"|어디\s*(?:있나요|있어요)|(?:안|못)\s*(?:보여요|받았어요))\s*[.!?]?\s*", re.I
)


def _same_retry_terms(text, live):
    match = _RETRY_ONLY.fullmatch(text)
    if not match:
        return False
    if match["item"] is None:
        return True
    unit, held = live
    item = match["item"].casefold()
    possible = {sku.casefold() for sku, aliases in _V90_SKU_KEYS
                if item == sku.casefold() or any(item == a.casefold() for a in aliases)}
    sku = held.get("sku")
    return (isinstance(sku, str) and possible == {sku.casefold()} and match["grade"].upper() == held.get("grade")
            and (match["unit"] is None or match["unit"] == unit))


def _live_hold(root, task, buyer):
    if not isinstance(buyer, str) or not buyer:
        return None
    book = mk_read(root / "reserved_units.json", {})
    if not isinstance(book, dict):
        return None
    now = time.time()
    matches = [(unit, h) for unit, h in book.items() if isinstance(h, dict)
               and h.get("task") == task and h.get("buyer") == buyer
               and type(h.get("until")) is int and h["until"] > now]
    return matches[0] if len(matches) == 1 else None


def _hold_identity(live):
    unit, h = live
    return (unit, h.get("sku"), h.get("grade"), h.get("price"), h["until"])


def _checkout_artifact(artifact):
    from google.protobuf.json_format import MessageToDict
    return any(_raw_checkout(MessageToDict(part)) for part in artifact.parts)


def _visible_task(result, allowed=None):
    """SDK task snapshots include all past artifacts. Never echo a stored checkout."""
    if not hasattr(result, "artifacts"):
        return result
    copy = type(result)()
    copy.CopyFrom(result)
    del copy.artifacts[:]
    copy.artifacts.extend(a for a in result.artifacts if a.artifact_id == allowed or not _checkout_artifact(a))
    return copy
