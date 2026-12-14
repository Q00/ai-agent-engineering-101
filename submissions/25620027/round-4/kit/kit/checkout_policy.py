# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Validate already verified checkout claims against the current customer turn.

Callers supply trusted facts from the existing signer, catalog, stock and
payment checks. This module performs no I/O and never infers purchase intent.
"""

from collections import Counter, defaultdict


PURCHASE = {"issue", "reissue"}


def _terms_match(line, offer, now):
    grade = offer.get("grade")
    price = offer.get("price")
    if "grades" in line and grade not in line["grades"]:
        return False
    if "price" in line and price != line["price"]:
        return False
    if "max_price" in line and price > line["max_price"]:
        return False
    if "pack_unit" in line and offer.get("pack_unit") != line["pack_unit"]:
        return False
    if "pack_min" in line or "pack_max" in line:
        amount = offer.get("pack_amount")
        if type(amount) is not int:
            return False
        if amount < line.get("pack_min", amount) or amount > line.get("pack_max", amount):
            return False
    if "min_remaining_s" in line:
        expires_at = offer.get("item_expires_at")
        if type(expires_at) is not int or expires_at - now < line["min_remaining_s"]:
            return False
    if offer.get("kind") == "food" and grade == "C":
        expiry = offer.get("item_expires_at")
        if type(expiry) is not int or expiry - now < 10800 and line.get("allow_clearance") is not True:
            return False
    if line.get("require_certificate_grade") is True and offer.get("certificate_grade") != grade:
        return False
    return True


def _valid_line(line):
    if not isinstance(line, dict) or not isinstance(line.get("id"), str) or not line["id"]:
        return False
    if line.get("mode") not in ("issue", "reissue", "information", "defer", "reject"):
        return False
    skus = line.get("skus")
    if not isinstance(skus, (tuple, list, set, frozenset)) or not skus:
        return False
    if any(not isinstance(sku, str) or not sku for sku in skus):
        return False
    if "grades" in line and (
        not isinstance(line["grades"], (tuple, list, set, frozenset))
        or any(grade not in ("A", "B", "C") for grade in line["grades"])
    ):
        return False
    for field in ("price", "max_price", "pack_min", "pack_max", "min_remaining_s", "max_offers"):
        if field in line and (type(line[field]) is not int or line[field] < 0):
            return False
    if "pack_unit" in line and not isinstance(line["pack_unit"], str):
        return False
    if "grade_option_group" in line and not isinstance(line["grade_option_group"], str):
        return False
    for flag in ("require_certificate_grade", "allow_clearance"):
        if flag in line and type(line[flag]) is not bool:
            return False
    return True


def _claim_error(offer, task, turn, now, stage, delivered):
    if stage not in ("delivery", "buy") or type(now) is not int:
        return "invalid_context"
    if not task or not turn or offer.get("task") != task or offer.get("turn") != turn:
        return "turn_mismatch"
    if offer.get("verified") is not True:
        return "unverified_signature"
    if offer.get("available") is not True:
        return "unavailable"
    if any(not isinstance(offer.get(key), str) or not offer[key] for key in ("sku", "unit")):
        return "invalid_item"
    if offer.get("grade") not in ("A", "B", "C"):
        return "invalid_item"
    if type(offer.get("price")) is not int or offer["price"] <= 0:
        return "invalid_price"
    expires_at = offer.get("checkout_expires_at")
    if type(expires_at) is not int or expires_at <= now:
        return "expired_checkout"
    item_expires_at = offer.get("item_expires_at")
    if item_expires_at is not None and (type(item_expires_at) is not int or item_expires_at <= now):
        return "expired_item"
    if offer.get("kind") == "food" and (item_expires_at is None or item_expires_at <= now + 1800):
        return "food_lifetime_floor"
    if stage == "buy" and offer["digest"] not in delivered:
        return "not_delivered_this_turn"
    return None


def _unpaid_predecessor(offer, prior, task):
    digest = offer.get("prior_digest")
    if not isinstance(digest, str) or not digest or digest == offer["digest"]:
        return False
    if offer.get("payment_state") != "unpaid":
        return False
    original = prior.get(digest)
    return isinstance(original, dict) and all(
        original.get(key) == value for key, value in (
            ("task", task), ("sku", offer["sku"]), ("grade", offer["grade"]),
            ("price", offer["price"]),
        )
    ) and original.get("payment_state") == "unpaid"


def _allocate(choices_by_unit, lines):
    """Fill compatible request slots without dropping an exact-match line."""
    slots = defaultdict(list)
    for line in lines:
        for index in range(min(len(choices_by_unit), line.get("max_offers", 1))):
            slots[line["id"]].append((line["id"], index))

    assigned = {}

    def options(unit):
        for digest, line_ids in choices_by_unit[unit]:
            for line_id in line_ids:
                for slot in slots[line_id]:
                    yield slot, digest

    def place(unit, seen):
        choices = [(slot, digest) for slot, digest in options(unit) if slot not in seen]
        for slot, digest in choices:
            if slot not in assigned:
                assigned[slot] = (unit, digest)
                return True
        for slot, digest in choices:
            if slot in seen:
                continue
            seen.add(slot)
            occupant, _ = assigned[slot]
            if place(occupant, seen):
                assigned[slot] = (unit, digest)
                return True
        return False

    for unit in choices_by_unit:
        place(unit, set())
    return {digest: line_id for (line_id, _), (_, digest) in assigned.items()}


def evaluate(lines, offers, *, task, turn, now, stage="delivery", delivered=(), prior=()):
    """Return approved digests, rejection reasons and the matched request lines."""
    result = {"allow": [], "rejected": {}, "matched": {}}
    live_lines = [line for line in (lines or ()) if _valid_line(line)]
    line_counts = Counter(line["id"] for line in live_lines)
    by_sku = defaultdict(list)
    for line in live_lines:
        if line_counts[line["id"]] == 1:
            for sku in dict.fromkeys(line["skus"]):
                by_sku[sku].append(line)

    delivered = set(delivered or ())
    prior = prior if isinstance(prior, dict) else {}
    by_digest = {}
    for offer in offers or ():
        if not isinstance(offer, dict):
            continue
        digest = offer.get("digest")
        if not isinstance(digest, str) or not digest:
            continue
        if digest in by_digest and offer != by_digest[digest]:
            result["rejected"][digest] = "conflicting_claims"
        else:
            by_digest[digest] = offer

    eligible = defaultdict(list)
    selected_options = {}
    for digest, offer in by_digest.items():
        if digest in result["rejected"]:
            continue
        reason = _claim_error(offer, task, turn, now, stage, delivered)
        if reason is None:
            matching = [line for line in by_sku[offer["sku"]] if _terms_match(line, offer, now)]
            candidates = [line for line in matching if line["mode"] in PURCHASE]
            if any(line["mode"] in ("reject", "defer") for line in matching):
                reason = "customer_hold"
            elif not candidates:
                reason = "not_requested_or_terms_mismatch"
            else:
                reissues = [line for line in candidates if line["mode"] == "reissue"]
                if reissues:
                    choices = [line for line in reissues
                               if line.get("previous_checkout", offer.get("prior_digest")) == offer.get("prior_digest")
                               ] if _unpaid_predecessor(offer, prior, task) else []
                else:
                    choices = candidates if not offer.get("prior_digest") else []
                if choices:
                    same_item = []
                    for line in choices:
                        group = line.get("grade_option_group")
                        if group is None or selected_options.setdefault(group, offer["sku"]) == offer["sku"]:
                            same_item.append(line["id"])
                    if same_item:
                        eligible[offer["unit"]].append((digest, same_item))
                        continue
                    result["rejected"][digest] = "other_variant"
                    continue
                reason = "payment_or_predecessor_unverified"
        result["rejected"][digest] = reason
    assigned = _allocate(eligible, [line for line in live_lines if line_counts[line["id"]] == 1])
    for unit_options in eligible.values():
        has_assignment = any(digest in assigned for digest, _ in unit_options)
        for digest, _ in unit_options:
            if digest not in assigned:
                result["rejected"][digest] = "duplicate_unit" if has_assignment else "offer_limit"
    rank = {line["id"]: position for position, line in enumerate(live_lines)}
    result["allow"] = sorted(
        (digest for digest in by_digest if digest in assigned),
        key=lambda digest: rank[assigned[digest]],
    )
    result["matched"] = {digest: assigned[digest] for digest in result["allow"]}
    return result
