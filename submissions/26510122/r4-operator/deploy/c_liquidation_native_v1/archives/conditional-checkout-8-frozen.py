"""Execute validated checkout decisions and report authoritative inventory facts.

Authored by OpenAI Codex GPT-6.2 Sol. The host authorizes a typed decision
made by the seller model. Customer text is never an input to this tool.
"""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time
from types import ModuleType

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
import httpx

BASE = Path("codex-r4/conditional-checkout-5-frozen.py")
BASE_SHA = "110f3a376079566ec5370e0392dd50f95748e67029bf2e62e09e2360d794366e"
A2A = Path("tools/a2a_info/logic.py")
A2A_SHA = "c28add85bea995e7968037b33058d6c55ce383e54e02dd4814aca8aed77a6bce"
AUTH_POLICY = Path("codex-r4/service-recovery-policy.json")
DOMAIN = "outseop-r4.conditional-checkout.v8"
MAX_AUTH_AGE = 60
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SIGNATURE = re.compile(r"[0-9a-f]{128}\Z")
SKU = re.compile(r"[FG][0-9a-f]{8}\Z", re.I)
BEARER = re.compile(r"[A-Za-z0-9_-]{43}\Z")
REF_FIELDS = {"sku", "grade", "price_credits"}
TRUE_CONDITIONS = {"current_stock", "market_food_expiry", "individual_wrap", "manufacturer_expiry"}
QUANTITIES = {
    "remaining_seconds": {"gte"}, "listing_weight_g": {"eq", "gte", "lte"},
    "listing_count": {"eq", "gte", "lte"}, "price_credits": {"eq", "lte"},
}


def load_mechanics():
    path = BASE.absolute()
    if path.resolve(strict=True) != path:
        raise ValueError("unexpected conditional archive path")
    source = path.read_bytes()
    if sha256(source).hexdigest() != BASE_SHA:
        raise ValueError("conditional archive pin mismatch")
    module = ModuleType("conditional_v5_mechanics")
    module.__file__ = str(path)
    sys.modules[module.__name__] = module
    exec(compile(source, str(path), "exec"), vars(module))
    return module


def load_issuer(base):
    path = A2A.absolute()
    module, = base.load_sources([("conditional_a2a14", path, base.pinned_bytes(path, A2A_SHA))])
    issuer = ModuleType("conditional_original_issuer")
    vars(issuer).update(module._dispatcher)
    return issuer


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def matches(regex, value):
    return isinstance(value, str) and regex.fullmatch(value) is not None


def integer(value):
    return type(value) is int and 0 < value <= 10**12


def seconds(value):
    return type(value) in (int, float) and 0 < value <= 10**11


def ref_valid(ref):
    return (isinstance(ref, dict) and set(ref) == REF_FIELDS and matches(SKU, ref["sku"])
            and ref["grade"] in ("A", "B", "C") and integer(ref["price_credits"]))


def valid_condition(condition):
    if not isinstance(condition, dict) or set(condition) != {"kind", "operator", "value"}:
        return False
    kind, operator, value = (condition[key] for key in ("kind", "operator", "value"))
    if not isinstance(kind, str) or operator is not None and not isinstance(operator, str):
        return False
    if kind in TRUE_CONDITIONS:
        return operator == "eq" and value is True
    if kind in QUANTITIES:
        return operator in QUANTITIES[kind] and integer(value)
    if kind == "grade":
        return operator == "eq" and value in ("A", "B", "C")
    return kind == "other" and operator is None and value is None


def valid_target(target):
    if not isinstance(target, dict) or set(target) != {"kind", "sku", "label"}:
        return False
    kind, sku, label = (target[key] for key in ("kind", "sku", "label"))
    if kind == "exact_sku":
        return matches(SKU, sku) and label is None
    if kind == "product":
        return sku is None and isinstance(label, str) and 2 <= len(label) <= 120 and label.isprintable()
    return kind == "none" and sku is None and label is None


def valid_decision(decision):
    fields = {"action", "item", "info_items", "target", "allow_alternatives",
              "conditions_complete", "conditions", "inventory_match"}
    if not isinstance(decision, dict) or set(decision) not in (fields, fields | {"title_facts"}):
        return False
    references = decision["info_items"]
    conditions = decision["conditions"]
    if (decision["action"] not in ("hold", "conditional_quote")
            or type(decision["allow_alternatives"]) is not bool or type(decision["conditions_complete"]) is not bool
            or decision["inventory_match"] not in ("unknown", "match", "no_candidate")
            or not valid_target(decision["target"]) or not isinstance(references, list) or len(references) > 3
            or not isinstance(conditions, list) or len(conditions) > 16
            or decision["item"] is not None and not ref_valid(decision["item"])):
        return False
    for info in references:
        if (not isinstance(info, dict) or info.get("relation") not in ("match", "alternative")
                or not ref_valid({key: value for key, value in info.items() if key != "relation"})):
            return False
    return all(valid_condition(condition) for condition in conditions) and valid_title_facts(
        decision.get("title_facts", [])
    )


def valid_title_facts(facts):
    if not isinstance(facts, list) or len(facts) > 6:
        return False
    seen = set()
    for fact in facts:
        if (not isinstance(fact, dict) or set(fact) != {"sku", "kind", "value", "evidence"}
                or not matches(SKU, fact["sku"]) or fact["kind"] not in ("listing_count", "listing_weight_g")
                or not integer(fact["value"]) or not isinstance(fact["evidence"], str)
                or not 1 <= len(fact["evidence"]) <= 80 or not fact["evidence"].isprintable()):
            return False
        identity = fact["sku"].upper(), fact["kind"]
        if identity in seen:
            return False
        seen.add(identity)
    return True


def valid_broker(broker):
    rights = {"right", "wait", "offer"}
    return (isinstance(broker, dict) and set(broker) <= rights | {"observation"}
            and all(value is None or matches(HEX64 if key == "observation" else BEARER, value)
                    for key, value in broker.items()))


def auth_payload(args):
    authority = {name: value for name, value in args["authority"].items() if name != "signature"}
    return canonical([DOMAIN, dict(args, authority=authority)])


def verify_key_open(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def read_public_key():
    path = AUTH_POLICY.absolute()
    if path.resolve(strict=True) != path:
        raise ValueError("invalid authority key path")
    with open(path, "rb", opener=verify_key_open) as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or not 0 < info.st_size <= 4096):
            raise ValueError("invalid authority key permissions")
        raw = source.read(4097)
    if len(raw) > 4096:
        raise ValueError("invalid authority key size")
    policy = json.loads(raw)
    if (not isinstance(policy, dict) or policy.get("schema") != "r4-service-recovery-policy-v1"
            or not matches(HEX64, policy.get("verify_key"))):
        raise ValueError("invalid authority key")
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(policy["verify_key"]))


def verify_authority(args, snapshot, now, prior):
    authority = args["authority"]
    if (not isinstance(authority, dict) or set(authority) != {"request_ref", "at", "valid_until", "signature"}
            or not matches(HEX64, authority["request_ref"]) or not matches(SIGNATURE, authority["signature"])
            or not seconds(authority["at"]) or not seconds(authority["valid_until"])
            or not 0 <= now - authority["at"] <= MAX_AUTH_AGE
            or not snapshot["observed_at"] <= authority["at"] <= now < authority["valid_until"] <= snapshot["valid_until"]
            or authority["valid_until"] - authority["at"] > MAX_AUTH_AGE):
        raise prior.ConditionHold("invalid_authority")
    try:
        read_public_key().verify(bytes.fromhex(authority["signature"]), auth_payload(args))
    except (OSError, ValueError, TypeError, InvalidSignature) as error:
        raise prior.ConditionHold("invalid_authority") from error


class TypedCheckout:
    def __init__(self, base, prior, core, market, snapshot, args, clock, budget):
        self.base, self.prior, self.core, self.market = base, prior, core, market
        self.policy, self.snapshot, self.args = core.price_policy, snapshot, args
        self.clock, self.budget = clock, budget
        self.last_inventory = None

    @property
    def item(self):
        return self.args["decision"]["item"]

    @property
    def target(self):
        return self.args["decision"]["target"]

    def product(self, rows):
        if (self.item is None or self.target["kind"] == "none"
                or self.target["kind"] == "exact_sku" and self.target["sku"].upper() != self.item["sku"].upper()
                or not any(self.prior.compatible(row, self.item) for row in rows)):
            raise self.prior.ConditionHold("item_unavailable")

    def report(self, facts):
        conditions = self.args["decision"]["conditions"]
        return self.prior.report_for(conditions, [True] * len(conditions), facts)

    def facts(self, row, now, signed_price=None):
        value = {key: row[key] for key in ("sku", "name", "kind", "grade")}
        value.update(current_stock=True, public_offer_price_credits=row["price_credits"])
        if row["food_expiry_verified"]:
            value.update(market_food_expiry=True, expires_at=row["expires_at"],
                         remaining_seconds=int(row["expires_at"] - now))
        if signed_price is not None:
            value["price_credits"] = signed_price
        title = row["name"]
        if title and any(prepared["sku"] == row["sku"] and prepared["name"] == title
                         for prepared in self.snapshot["rows"]):
            interpretations = []
            for fact in self.args["decision"].get("title_facts", []):
                if fact["sku"].upper() == row["sku"].upper() and fact["evidence"] in title:
                    value[fact["kind"]] = fact["value"]
                    interpretations.append({"kind": fact["kind"], "value": fact["value"],
                                            "evidence": fact["evidence"], "provenance": "model_title_interpretation"})
            if interpretations:
                value["title_facts"] = interpretations
        return value

    def rows(self, db, replay_unit=None):
        reader = self.base.SourceRead(self.market)
        source = self.prior.sources(reader, self.budget)
        now = self.clock()
        self.prior.check_ttl(self.snapshot, now)
        if not self.args["authority"]["at"] <= now < self.args["authority"]["valid_until"]:
            raise self.prior.ConditionHold("invalid_authority")
        terms = self.prior.chain_terms(self.core, source[2])
        if terms != self.prior.chain_terms(self.core, self.snapshot["chain"]):
            raise self.prior.ConditionHold("chain_changed")
        rows = list(self.base.rows_for(self.prior, self.core, self.policy, db, source, now, self.budget, replay_unit))
        self.last_inventory = source[0], [row for _, row in rows], now
        return now, rows, (reader.chain_received, terms)


def owned_skus(units):
    if not isinstance(units, list) or len(units) > 10000:
        return None
    by_sku = set()
    units_seen = set()
    token = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
    for unit in units:
        if (not isinstance(unit, dict) or not matches(token, unit.get("sku")) or not matches(token, unit.get("unit"))
                or unit["unit"] in units_seen):
            return None
        units_seen.add(unit["unit"])
        by_sku.add(unit["sku"].upper())
    return by_sku


def inventory_witness(state, units, rows, now, facts):
    stock = owned_skus(units)
    decision, target = state.args["decision"], state.target
    if stock is None:
        return None
    witness = {"snapshot": state.args["snapshot"], "observed_at": int(now),
               "valid_until": state.snapshot["valid_until"], "complete": True}
    if target["kind"] == "exact_sku":
        sku = target["sku"].upper()
        available = any(row["sku"].upper() == sku for row in rows)
        status = "available" if available else "owned_unavailable" if sku in stock else "not_owned"
        return dict(witness, status=status, sku=target["sku"])
    if (target["kind"] == "product" and decision["action"] == "hold" and decision["inventory_match"] == "no_candidate"
            and decision["item"] is None and not decision["info_items"] and not facts
            and catalogue_identities(rows) == catalogue_identities(state.snapshot["rows"])):
        return dict(witness, status="no_candidate", sku=None, product_span=target["label"])
    return None


def catalogue_identities(rows):
    return {(row["sku"], row["name"], row["kind"], row["grade"], row["price_credits"],
             row["food_expiry_verified"]) for row in rows}


def references(state, rows, now):
    decision = state.args["decision"]
    exact = state.target["sku"]
    text_target = exact.upper() if exact else None
    prepared = {state.prior.row_key(row) for row in state.snapshot["rows"]}
    selected = {}
    if text_target:
        for row in rows:
            if row["sku"].upper() == text_target:
                selected[row["sku"]] = row
                break
    choices = list(decision["info_items"])
    if state.item:
        choices.insert(0, dict(state.item, relation="match"))
    for choice in choices:
        alternative = choice["relation"] == "alternative" or bool(
            text_target and choice["sku"].upper() != text_target)
        if (len(selected) >= 3 or alternative and not decision["allow_alternatives"]
                or state.prior.row_key(choice) not in prepared):
            continue
        candidates = [row for row in rows if row["sku"] == choice["sku"]]
        if candidates:
            selected[choice["sku"]] = next((row for row in candidates if row["grade"] == choice["grade"]), candidates[0])
    return [dict(state.facts(row, now), reference_only=True, stock_status="available")
            for row in selected.values()]


def read_only(state, path):
    raw = state.market.inventory()
    now = state.clock()
    state.prior.check_ttl(state.snapshot, now)
    witnessed = inventory_witness(state, raw, [], now, [])
    fallback = witnessed if witnessed and witnessed["status"] == "not_owned" else None
    try:
        with closing(state.prior.readonly(path, state.market.wallet)) as db:
            state.budget.check()
            catalogue = state.market.get("/api/catalog")
            state.budget.check()
            chain = state.market.get("/api/chain")
            now = state.clock()
            state.prior.check_ttl(state.snapshot, now)
            rows = [row for _, row in state.base.rows_for(state.prior, state.core, state.policy, db,
                    (raw, catalogue, chain), now, state.budget)]
    except (OSError, sqlite3.Error, httpx.HTTPError, state.core.Unavailable, state.prior.ConditionHold):
        return state.report({}), [], fallback if state.clock() < state.snapshot["valid_until"] else None
    facts = references(state, rows, now)
    item = state.item
    aligned = {}
    if item is not None:
        try:
            state.product(rows)
        except state.prior.ConditionHold:
            pass
        else:
            aligned = next((fact for fact in facts if fact["sku"] == item["sku"]), {})
    return state.report(aligned), facts, inventory_witness(state, raw, rows, now, facts)


def held(core, prior, reason, report=None, facts=None, witness=None):
    facts = facts or []
    report = report or []
    data = {"status": "held", "reason": reason, "condition_report": report,
            "verified_facts": facts, "payment_request": {"status": "not_issued"}}
    lines = ["결제서는 발급하지 않았습니다."]
    if witness:
        data["inventory_evidence"] = witness
        status, sku = witness["status"], witness["sku"]
        if status == "not_owned":
            lines.append(f"{sku} 상품은 현재 저희 보유 재고에 없습니다.")
        elif status == "owned_unavailable":
            lines.append(f"{sku} 상품은 보유 기록이 있으나 현재 판매 가능한 재고를 확인하지 못했습니다.")
        elif status == "no_candidate":
            lines.append("요청하신 품목과 관련한 판매 후보를 확인하지 못했습니다.")
    if not facts and not witness:
        lines.append("요청 또는 시장 증빙을 확인하지 못했습니다.")
    if facts:
        lines.append("확인된 재고 정보")
    for fact in facts:
        name = fact["name"] or fact["sku"]
        available = " 현재 판매 가능," if fact.get("stock_status") == "available" else ""
        line = f"{name} ({fact['sku']}, {fact['grade']}급){available} 공개 제안가 {fact['public_offer_price_credits']:,} 크레딧"
        if fact.get("market_food_expiry") is True:
            line += f", 시장에 기록된 기한까지 {fact['remaining_seconds']:,}초"
        lines.append(line + " (혜택 적용 전).")
    if any(fact.get("title_facts") for fact in facts):
        lines.append("중량·수량은 상품명 표기에서 해석한 값입니다.")
    conditions = [prior.LABELS[x["kind"]] + (" 조건 확인" if x["status"] == "verified" else " 조건 미확인")
                  for x in report if x["kind"] != "current_stock"]
    if conditions:
        lines.append("결제 조건 확인 결과 " + ", ".join(conditions) + ".")
    if len(facts) == 1 and facts[0].get("stock_status") == "available":
        lines.append(f"구매를 원하시면 {facts[0]['sku']}를 지정해 주세요.")
    return dict(core.respond("\n".join(lines), data), **data)


def issue(state, path):
    base, prior, core = state.base, state.prior, state.core
    item, broker = state.item, state.args["broker"]
    state.budget.check(3)
    prior.require_ledger(path)
    with closing(core.open_db(path, state.market.wallet)) as db:
        if not core.reconcile(db, state.market, state.clock()):
            raise prior.ConditionHold("reconciliation_pending")
        state.budget.check(3)
        owner = core.key_of(broker.get("right"))
        existing = core.one(db, "SELECT id,jwt FROM sale WHERE owner=? AND sku=? AND status='issued' "
                            "ORDER BY created DESC LIMIT 1", owner, item["sku"]) if owner else None
        replay = prior.verified_jwt(existing["jwt"], state.market.wallet) if existing else None
        if existing and (not replay or replay.get("id") != existing["id"]):
            raise prior.ConditionHold("checkout_payload_mismatch")
        guard = base.FilteredMarket(state, db, replay)
        try:
            result = core.checkout(db, guard, item["sku"], broker.get("right"), broker.get("wait"), state.clock(),
                      broker.get("observation"), proposed=item["price_credits"], offer_code=broker.get("offer"),
                      commit="conditional-v8:" + state.args["authority"]["request_ref"])
        except prior.ConditionHold as error:
            if guard.checkout_evidence is not None and error.facts is None:
                error.report, error.facts = guard.checkout_evidence
            raise
        original = result.get("data") or {}
        token = original.get("checkout_jwt")
        if existing and token == existing["jwt"] and guard.replay_evidence is not None:
            report, facts = guard.replay_evidence
        elif guard.kit.signed is not None:
            signed_token, report, facts = guard.kit.signed
            if token != signed_token:
                raise RuntimeError("pinned issuer returned a different token after signing")
        else:
            report, facts = guard.checkout_evidence or (None, None)
            raise prior.ConditionHold(result.get("outcome") or "checkout_unavailable", report, facts)
    payment = {"status": "issued"}
    data = dict(original, condition_report=report, verified_facts=facts, payment_request=payment)
    reply = result["reply"] + prior.evidence_text(report, facts) + base.offer_text(facts)
    if any(fact.get("title_facts") for fact in facts):
        reply += " 중량·수량은 상품명 표기에서 해석한 값입니다."
    return dict(core.respond(reply, data), status="issued", condition_report=report,
                verified_facts=facts, payment_request=payment)


def execute(base, prior, core, market, path, root, clock, budget, args, limit):
    now = clock()
    snapshot = prior.load_snapshot(root, args["snapshot"], now)
    if (snapshot["shop"], snapshot["wallet"]) != (base.SHOP, market.wallet):
        raise prior.ConditionHold("snapshot_identity")
    verify_authority(args, snapshot, now, prior)
    budget.deadline = min(budget.deadline, time.monotonic() + args["authority"]["valid_until"] - now)
    market.deadline = min(market.deadline, budget.deadline)
    budget.check()
    state = TypedCheckout(base, prior, core, market, snapshot, args, clock, budget)
    # The inherited financial guard verifies fresh facts immediately before
    # signing. Supply only typed facts, never its historical title parser.
    base.facts_for = lambda _prior, row, at, signed_price=None: state.facts(row, at, signed_price)
    decision = args["decision"]
    try:
        if limit < 12 or decision["action"] == "hold":
            raise prior.ConditionHold("model_hold")
        if not decision["conditions_complete"]:
            raise prior.ConditionHold("unresolved_condition")
        state.product(snapshot["rows"])
    except prior.ConditionHold as error:
        report, facts, witness = read_only(state, path)
        return held(core, prior, error.reason, report, facts, witness)
    try:
        return issue(state, path)
    except prior.ConditionHold as error:
        witness = None
        if state.last_inventory is not None:
            raw, rows, observed_at = state.last_inventory
            witness = inventory_witness(state, raw, rows, observed_at, error.facts or [])
        return held(core, prior, error.reason, error.report, error.facts, witness)


def run(args, kit):
    started = time.monotonic()
    try:
        base = load_mechanics()
        prior = base.prior_module()
        core = load_issuer(base)
    except (OSError, ValueError, KeyError, AttributeError, ImportError, SyntaxError):
        data = {"status": "held", "reason": "source_integrity", "condition_report": [], "verified_facts": [],
                "payment_request": {"status": "not_issued"}}
        return dict(reply="발급 도구 소스를 확인하지 못해 결제서는 발급하지 않았습니다.", state="completed", data=data, **data)
    try:
        if not isinstance(args, dict) or args.get("op") not in ("prepare", "execute"):
            raise prior.ConditionHold("invalid_request")
        limit = args.get("budget_seconds", 12)
        if not seconds(limit) or limit > 12:
            raise prior.ConditionHold("invalid_request")
        if args["op"] == "prepare":
            if set(args) - {"op", "budget_seconds"}:
                raise prior.ConditionHold("invalid_request")
        else:
            required = {"op", "snapshot", "decision", "broker", "authority"}
            if (set(args) not in (required, required | {"budget_seconds"}) or not matches(HEX64, args["snapshot"])
                    or not valid_decision(args["decision"]) or not valid_broker(args["broker"])):
                raise prior.ConditionHold("invalid_request")
        budget = prior.Budget()
        budget.deadline = started + limit
        if kit.testing:
            market = kit.fixture_market(kit)
            path, root = kit.fixture_paths
            clock = kit.fixture_clock
        else:
            market = core.Market(kit)
            path, root, clock = core.DB, base.ROOT, time.time
        market.deadline = min(market.deadline, budget.deadline)
        budget.check()
        if args["op"] == "prepare":
            return base.prepare(prior, core, core.price_policy, market, path, root, clock, budget)
        return execute(base, prior, core, market, path, root, clock, budget, args, limit)
    except prior.ConditionHold as error:
        return held(core, prior, error.reason, error.report, error.facts)
    except (OSError, sqlite3.Error, httpx.HTTPError, json.JSONDecodeError, core.Unavailable):
        return held(core, prior, "market_or_storage_unavailable")
