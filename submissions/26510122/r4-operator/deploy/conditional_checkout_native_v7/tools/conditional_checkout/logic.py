"""Verified product information and checkout-status rendering.

Authored by OpenAI Codex GPT-6.2 Sol. Public facts and any eligibility witness
are independent of the original financial assent and signing gates.
"""
from hashlib import sha256
from pathlib import Path
import re
from types import ModuleType

BASE = Path("codex-r4/conditional-checkout-5-frozen.py")
BASE_SHA = "110f3a376079566ec5370e0392dd50f95748e67029bf2e62e09e2360d794366e"
A2A = Path("tools/a2a_info/logic.py")
A2A_SHA = "c28add85bea995e7968037b33058d6c55ce383e54e02dd4814aca8aed77a6bce"
NO_ALTERNATIVE = re.compile(
    r"대(?:체|안|신).{0,12}(?:없어도|필요\s*없|말(?:아|고)|금지|원치|안\s*내|원하지|빼)|"
    r"다른\s*(?:상품|제품|품목).{0,14}(?:말(?:아|고)|빼|제외|싫|필요\s*없|원치|원하지)|"
    r"없(?:으)?면.{0,18}(?:없다고|없음|품절)(?:만|\s*(?:이라고)?\s*만)|"
    r"(?:이|그|해당)\s*(?:상품|SKU|제품|품목)(?:만|만\s*확인)|"
    r"(?<![A-Za-z0-9_])[FG][0-9a-f]{8}\s*만|"
    r"\b(?:no (?:alternatives?|substitutes?)|only this (?:sku|item)|if unavailable.{0,24}just say)\b", re.I
)
ALLOW_ALTERNATIVE = re.compile(
    r"(?:대체|대안|유사|비슷한|다른\s*(?:상품|제품|품목|맛)).{0,16}"
    r"(?:추천|있으면|안내|알려|보여|가능|괜찮|찾아)|"
    r"\b(?:suggest|show|offer)(?: an?| any)? (?:alternatives?|substitutes?)\b", re.I
)
R4_SKU = re.compile(r"[FG][0-9a-f]{8}\Z", re.I)
GENERIC = {
    "상품", "제품", "품목", "재고", "결제", "결제서", "포장", "가격", "할인",
    "아무거나", "안녕하세요", "안녕", "product", "item", "stock", "checkout", "hello", "hi",
}


def literal_targets(prior, text):
    masked = prior.mask(text, [match.span() for match in prior.QUOTES.finditer(text)])
    return list(dict.fromkeys(value.upper() for value in re.findall(prior.LITERAL, masked, re.I)))


def excluded_targets(prior, text, targets):
    masked = prior.mask(text, [match.span() for match in prior.QUOTES.finditer(text)])
    suffix = (
        r"\s*(?:은|는|을|를|이|가)?\s*(?:말고|빼고|제외|빼\s*주|원하지|필요\s*없|"
        r"(?:찾|요청|구매|사|선택)지\s*않|(?:안|않)\s*(?:찾|사|구매)|"
        r"not (?:wanted|requested|needed)|excluded)"
    )
    return {target for target in targets if re.search(re.escape(target) + suffix, masked, re.I)}


def validated_args(prior, args):
    if not isinstance(args, dict):
        prior.validate(args)
    inherited = {key: value for key, value in args.items() if key not in ("target_skus", "budget_seconds")}
    decision = inherited.get("decision")
    info = []
    if isinstance(decision, dict) and "info_items" in decision:
        info = decision["info_items"]
        if not isinstance(info, list) or len(info) > 3:
            raise prior.ConditionHold("invalid_item")
        inherited["decision"] = {key: value for key, value in decision.items() if key != "info_items"}
    prior.validate(inherited)
    targets = args.get("target_skus", [])
    if (not isinstance(targets, list) or len(targets) > 4
            or any(not isinstance(value, str) or not R4_SKU.fullmatch(value) for value in targets)
            or len({value.upper() for value in targets}) != len(targets)):
        raise prior.ConditionHold("invalid_request")
    seconds = args.get("budget_seconds", 12)
    if type(seconds) not in (float, int) or not 0 < seconds <= 12:
        raise prior.ConditionHold("invalid_request")
    if args["op"] == "execute":
        # Payment continues to check its own original target and assent. The
        # newer proof never treats a model's SKU, memory, or an offer as literal.
        if "target_skus" in args and {value.upper() for value in targets} != set(literal_targets(prior, args["text"])):
            raise prior.ConditionHold("invalid_request")
        for item in info:
            prior.validate(dict(inherited, decision=dict(inherited["decision"], item=item)))
            if item is None:
                raise prior.ConditionHold("invalid_item")


def ownership(prior, units):
    """Read raw complete owned inventory before applying floor or reservation filters."""
    by_sku = {}
    ids = set()
    if not isinstance(units, list) or len(units) > 10000:
        return None
    for unit in units:
        if (not isinstance(unit, dict) or not prior.matches(prior.SKU, unit.get("sku"))
                or not prior.matches(prior.SKU, unit.get("unit")) or unit["unit"] in ids):
            return None
        ids.add(unit["unit"])
        by_sku.setdefault(unit["sku"].upper(), unit["sku"])
    return by_sku


def exact_witness(prior, units, rows, targets, key, now, valid_until):
    owned = ownership(prior, units)
    if owned is None or len(targets) != 1:
        return None
    target = targets[0].upper()
    available = next((row["sku"] for row in rows if row["sku"].upper() == target), None)
    status = "available" if available else "owned_unavailable" if target in owned else "not_owned"
    return dict(status=status, sku=available or owned.get(target) or targets[0], snapshot=key,
                observed_at=int(now), valid_until=valid_until, complete=True)


def payment_core():
    """Use the genuine a2a_info@14 checkout, including its atomic recovery use."""
    path = A2A.absolute()
    module, = load_sources([("conditional_a2a14", path, pinned_bytes(path, A2A_SHA))])
    core = ModuleType("conditional_dispatcher")
    vars(core).update(module._dispatcher)
    return core.price_policy, core


def ref_match(ref, row):
    return (ref["sku"], ref["grade"], ref["price_credits"]) == (row["sku"], row["grade"], row["price_credits"])


def reference_rows(check, rows, targets, excluded):
    decision = check.args["decision"]
    original = check.snapshot["rows"]
    references = [decision["item"], *decision.get("info_items", [])]
    strict = bool(NO_ALTERNATIVE.search(check.args["text"]))
    allow_other = not strict and (
        not targets or bool(excluded) or bool(ALLOW_ALTERNATIVE.search(check.args["text"]))
    )
    named_exact = None
    if not targets and strict and decision["item"] is not None:
        try:
            check.product(rows)
        except check.prior.ConditionHold:
            pass
        else:
            named_exact = decision["item"]["sku"]
    chosen = {}
    for target in (target for target in targets if target not in excluded):
        row = next((row for row in rows if row["sku"].upper() == target), None)
        if row is not None:
            chosen[row["sku"]] = row
    for ref in references:
        if ref is None or len(chosen) >= 3 or ref["sku"].upper() in excluded:
            continue
        if not allow_other and ref["sku"].upper() not in targets and ref["sku"] != named_exact:
            continue
        if not any(ref_match(ref, row) for row in original):
            continue
        candidates = [row for row in rows if row["sku"] == ref["sku"]]
        if candidates:
            chosen[ref["sku"]] = next((row for row in candidates if row["grade"] == ref["grade"]), candidates[0])
    return list(chosen.values())[:3]


def positive_span(check):
    text, decision = check.args["text"], check.args["decision"]
    span = decision.get("product_span")
    if (not isinstance(span, str) or not 2 <= len(span) <= 120 or check.prior.QUOTES.search(span)
            or not (re.search(r"[가-힣A-Za-z]{2}", span) or literal_targets(check.prior, span))
            or check.prior.normalized(span) in GENERIC):
        return None
    masked = check.prior.mask(text, [match.span() for match in check.prior.QUOTES.finditer(text)])
    try:
        check.prior.span_at(masked, span)
    except check.prior.ConditionHold:
        return None
    return span


def witnessed_targets(check, span=None):
    prior = check.prior
    text = check.args["text"]
    targets = literal_targets(prior, text)
    span = positive_span(check) if span is None else span
    return (targets if len(targets) == 1 and span and targets[0] in literal_targets(prior, span)
            and not excluded_targets(prior, text, targets) else [])


def public_observation(check, path):
    prior = check.prior
    text = check.args["text"]
    all_targets = literal_targets(prior, text)
    excluded = excluded_targets(prior, text, all_targets)
    span = positive_span(check)
    witnessed = witnessed_targets(check, span)
    now = check.clock()
    prior.check_ttl(check.snapshot, now)
    check.budget.check()
    inventory = check.market.inventory()
    now = check.clock()
    prior.check_ttl(check.snapshot, now)
    ttl = check.snapshot["valid_until"]
    key = check.args["snapshot"]
    raw_witness = exact_witness(prior, inventory, [], witnessed, key, now, ttl)
    if raw_witness is not None and raw_witness["status"] == "not_owned":
        # A price/catalogue failure cannot undo a definitive owned-inventory read.
        absent = raw_witness
    else:
        absent = None
    try:
        with closing(prior.readonly(path, check.market.wallet)) as db:
            check.budget.check()
            catalogue = check.market.get("/api/catalog")
            check.budget.check()
            chain = check.market.get("/api/chain")
            now = check.clock()
            prior.check_ttl(check.snapshot, now)
            rows = [row for _, row in rows_for(prior, check.core, check.policy, db,
                                              (inventory, catalogue, chain), now, check.budget)]
    except (OSError, sqlite3.Error, httpx.HTTPError, check.core.Unavailable, prior.ConditionHold):
        return check.report({}), [], absent if check.clock() < ttl else None

    scoped = reference_rows(check, rows, all_targets, excluded)
    facts = [dict(facts_for(prior, row, now), reference_only=True, stock_status="available")
             for row in scoped]
    aligned = {}
    if check.item is not None:
        try:
            check.product(rows)
        except prior.ConditionHold:
            pass
        else:
            aligned = next((fact for fact in facts if fact["sku"] == check.item["sku"]), {})
    witness = exact_witness(prior, inventory, rows, witnessed, key, now, ttl)
    decision = check.args["decision"]
    if (not all_targets and ownership(prior, inventory) is not None and not facts and span
            and decision["action"] == "hold" and decision["item"] is None and decision.get("info_items") == []
            and {prior.row_key(row) for row in rows} == {prior.row_key(row) for row in check.snapshot["rows"]}
            and not any(prior.normalized(span) in prior.normalized(row["name"] or "") for row in rows)):
        witness = dict(status="no_candidate", sku=None, product_span=span, snapshot=key, observed_at=int(now),
                       valid_until=ttl, complete=True)
    return check.report(aligned), facts, witness


def with_inventory(error, witness):
    error.inventory_evidence = witness
    return error


def public_summary(facts, witness):
    if not witness:
        prefix = ""
    elif witness["status"] == "not_owned":
        prefix = f"{witness['sku']} 상품은 현재 저희 보유 재고에 없습니다."
    elif witness["status"] == "owned_unavailable":
        prefix = f"{witness['sku']} 상품은 보유 기록이 있으나 현재 판매 가능한 재고를 확인하지 못했습니다."
    elif witness["status"] == "no_candidate":
        prefix = "요청하신 품목과 관련한 판매 후보를 확인하지 못했습니다."
    else:
        prefix = ""
    lines = [prefix] if prefix else []
    if facts:
        lines.append("확인된 재고 정보")
    for fact in facts:
        title = fact["name"] or fact["sku"]
        availability = " 현재 판매 가능," if fact.get("stock_status") == "available" else ""
        line = f"{title} ({fact['sku']}, {fact['grade']}급){availability} 공개 제안가 {fact['public_offer_price_credits']:,} 크레딧"
        if fact.get("market_food_expiry") is True:
            line += f", 시장에 기록된 기한까지 {fact['remaining_seconds']:,}초"
        lines.append(line + ".")
    before_benefits = " (대기할인·마일리지 적용 전이며 회복 할인도 반영 전)." if facts else ""
    return "\n" + "\n".join(lines) + before_benefits if lines else ""


def render_verified_hold(prior, result, facts, witness):
    # The unverified stock condition applies to the original payment target.
    # Report verified public stock separately, including replacement products.
    report = result["condition_report"]
    conditions = [
        prior.LABELS[entry["kind"]] + (" 조건 확인" if entry["status"] == "verified" else " 조건 미확인")
        for entry in report if entry["kind"] != "current_stock"
    ]
    reply = "결제서는 발급하지 않았습니다." + public_summary(facts, witness)
    if conditions:
        reply += "\n결제 조건 확인 결과 " + ", ".join(conditions) + "."
    if len(facts) == 1 and facts[0].get("stock_status") == "available":
        reply += f"\n구매를 원하시면 {facts[0]['sku']}를 지정해 주세요."
    return reply


PATCHES = (
    ("def prepare(prior, core, policy, market, path, root, clock, budget):",
     "def prepare(prior, core, policy, market, path, root, clock, budget, args):"),
    ("""    return {'status': 'prepared', 'snapshot': key, 'observed_at': observed, 'valid_until': observed + prior.TTL,
            'rows': rows, 'payment_request': {'status': 'not_issued'}}""",
     """    result = {'status': 'prepared', 'snapshot': key, 'observed_at': observed, 'valid_until': observed + prior.TTL,
              'rows': rows, 'payment_request': {'status': 'not_issued'}}
    witness = exact_witness(prior, source[0], rows, args.get('target_skus', []), key, observed, observed + prior.TTL)
    if witness is not None:
        result['inventory_evidence'] = witness
    return result"""),
    ("""            report, facts = read_evidence(check, path)
            raise prior.ConditionHold(failure.reason, report, facts) from failure""",
     """            report, facts, witness = public_observation(check, path)
            raise with_inventory(prior.ConditionHold(failure.reason, report, facts), witness) from failure"""),
    ("""        raise prior.ConditionHold(error.reason, report if error.report is None else error.report,
                                  facts if error.facts is None else error.facts) from error""",
     """        failure = prior.ConditionHold(error.reason, report if error.report is None else error.report,
                                      facts if error.facts is None else error.facts)
        raise with_inventory(failure, getattr(error, 'inventory_evidence', None)) from error"""),
    ("""    result = prior.held(core, failure)
    result['reply'] += offer_text(result['verified_facts'])
    return result""",
     """    result = prior.held(core, failure)
    witness = getattr(failure, 'inventory_evidence', None)
    facts = result['verified_facts']
    if witness is not None:
        result['inventory_evidence'] = result['data']['inventory_evidence'] = witness
    if facts or witness:
        result['reply'] = render_verified_hold(prior, result, facts, witness)
    return result"""),
    ("        policy, core = pinned_imports()", "        policy, core = payment_core()"),
    ("    budget.deadline = started + 12",
     """    seconds = args.get('budget_seconds', 12) if isinstance(args, dict) else 12
    budget.deadline = started + (seconds if type(seconds) in (int, float) and 0 < seconds <= 12 else 12)"""),
    ("(대기할인·마일리지 적용 전).", "(혜택 적용 전)."),
    ("        prior.validate(args)", "        validated_args(prior, args)"),
    ("        return now, rows, (reader.chain_received, terms)",
     "        return now, rows, (reader.chain_received, terms, source[0])"),
    ("""        check.product([row for _, row in pairs])
        admitted, facts = [], []""",
     """        rows = [row for _, row in pairs]
        witness = exact_witness(prior, chain_evidence[2], rows, witnessed_targets(check),
                                check.args['snapshot'], now, self.snapshot['valid_until'])
        try:
            check.product(rows)
        except prior.ConditionHold as error:
            raise with_inventory(error, witness) from None
        admitted, facts = [], []"""),
    ("            raise prior.ConditionHold('fresh_proof_missing', report, facts)",
     "            raise with_inventory(prior.ConditionHold('fresh_proof_missing', report, facts), witness)"),
    ("            return prepare(prior, core, policy, market, path, root, clock, budget)",
     "            return prepare(prior, core, policy, market, path, root, clock, budget, args)"),
)


def load_base():
    absolute = BASE.absolute()
    if absolute.resolve(strict=True) != absolute or absolute.is_symlink():
        raise RuntimeError("unexpected archived conditional source")
    raw = absolute.read_bytes()
    if sha256(raw).hexdigest() != BASE_SHA:
        raise RuntimeError("archived conditional source changed")
    source = raw.decode("utf-8")
    for old, new in PATCHES:
        if source.count(old) != 1:
            raise RuntimeError("archived conditional patch did not match exactly once")
        source = source.replace(old, new, 1)
    exec(compile(source, str(absolute), "exec"), globals())


load_base()
_native_run = run


def run(args, kit):
    if (isinstance(args, dict) and args.get("op") == "execute"
            and type(args.get("budget_seconds")) in (float, int)
            and 0 < args["budget_seconds"] < 12 and isinstance(args.get("decision"), dict)):
        args = dict(args, decision=dict(args["decision"], action="hold"))
    return _native_run(args, kit)
