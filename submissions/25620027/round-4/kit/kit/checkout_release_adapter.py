# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Staging-only seller entry-point transition from old text gates to item decisions."""

from adapter_checkout import delivery_gate


SOURCE = "r4_published_current_turn_v1"


def current_turn_gate(current, proofs):
    """Keep verified food facts with the per-item contract for final delivery."""
    raw_gate = delivery_gate(current, proofs)

    def run(claims):
        return {**raw_gate(claims), "permission_source": SOURCE,
                "purchase_requested": any(line["mode"] in ("issue", "reissue") for line in current.lines)}

    return run


LEGACY_BLOCK = '''    kept = [(o, token) for o, token in zip(offers, tokens) if o["digest"] in allowed
            and (not presentation or (o["digest"] in facts and
                 structure_state.p1_accepts_life({**facts[o["digest"]], "grade": o["grade"]},
                                                        request_text, stamp)))]'''

CURRENT_BLOCK = f'''    if isinstance(verdict, dict) and verdict.get("permission_source") == "{SOURCE}":
        verified = {{offer["digest"]: (offer, token) for offer, token in zip(offers, tokens)}}
        kept = [verified[digest] for digest in dict.fromkeys(verdict["allow"])
                if digest in verified and (not presentation or digest in facts)]
    else:
''' + "\n".join("    " + row for row in LEGACY_BLOCK.splitlines())

LEGACY_MESSAGE = '        report = f"{requested}: 요청하신 조건에 맞는 판매 가능 재고는 지금 없습니다."'
CURRENT_MESSAGE = f'''        if isinstance(verdict, dict) and verdict.get("permission_source") == "{SOURCE}":
            if verdict.get("purchase_requested"):
                report = "요청하신 조건에 맞는 결제서를 확인하지 못했습니다. 상품과 조건을 다시 확인해 주세요."
            else:
                report = "구매하실 품목을 고르시면 그 상품의 결제서를 요청해 주세요."
        else:
    ''' + LEGACY_MESSAGE


def stage_release(source):
    """Patch only the known seller serialization block, never a running release file."""
    if source.count(LEGACY_BLOCK) != 1 or source.count(LEGACY_MESSAGE) != 1:
        raise ValueError("the pinned checkout response shape is not present")
    source = source.replace(LEGACY_BLOCK, CURRENT_BLOCK).replace(LEGACY_MESSAGE, CURRENT_MESSAGE)
    signature = 'stamp=None, gate=None, request_text=None):\n'
    no_artifact = '    if not (tokens or malformed or inline):\n'
    visible = '    remaining = {o["sku"] for o,_ in kept}\n'
    claim = '    offers = [checkout_claim(token, digest) for token, (_, digest) in zip(tokens, checks)]\n'
    compose_input = ('        draft = structure_state.p1_clean_offer_lines(\n'
                     '            safe, {o["sku"] for o in offers}, remaining, request_text)\n')
    if any(source.count(anchor) != 1 for anchor in (signature, no_artifact, visible, claim, compose_input)):
        raise ValueError("the pinned current-turn presentation entry is missing")
    return (source.replace(signature, 'stamp=None, gate=None, request_text=None, turn_body=None):\n', 1)
            .replace(claim, '    claim_reader = checkout_claim\n'
                     '    if turn_body:\n'
                     '        from adapter_checkout import capture_verified_claim\n'
                     '        claim_reader = capture_verified_claim\n'
                     '    offers = [claim_reader(token, digest) for token, (_, digest) in zip(tokens, checks)]\n', 1)
            .replace(no_artifact, no_artifact +
                     '        if turn_body and (body := turn_body((), {})):\n'
                     '            return {**answer, "reply":body, "data":remove_checkout(data)}\n', 1)
            .replace(visible, '    current_turn_body = turn_body and isinstance(verdict, dict) and verdict.get("permission_source") == "'+SOURCE+'"\n'
                     '    if current_turn_body:\n'
                     '        current_body = turn_body(kept, verdict)\n'
                     '        if current_body and not kept:\n'
                     '            return {**answer, "reply":current_body, "data":cleaned or None}\n'
                     '        safe = current_body\n' + visible, 1)
            .replace(compose_input, '        draft = safe.splitlines() if current_turn_body else structure_state.p1_clean_offer_lines(\n'
                     '            safe, {o["sku"] for o in offers}, remaining, request_text)\n', 1))
