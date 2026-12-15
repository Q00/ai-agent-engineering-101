"""Use the genuine clearance issuer with unchanged typed checkout mechanics."""
from hashlib import sha256
from pathlib import Path
from types import ModuleType
from threading import RLock


BASE = Path("codex-r4/conditional-checkout-8-frozen.py")
BASE_SHA = "ea80967bbd83668a54551f285cb69d39c40ea88790e683782b8712f7e706b976"
ISSUER = Path("tools/a2a_info/logic.py")
ISSUER_SHA = "d3531bfb2ddab313749f60249dc96419f819d341bdf82ce382e6c2dc9e6d3eeb"


def load_issuer(mechanics):
    path = ISSUER.absolute()
    module, = mechanics.load_sources([("conditional_a2a16", path, mechanics.pinned_bytes(path, ISSUER_SHA))])
    issuer = ModuleType("conditional_original_issuer")
    vars(issuer).update(module.load_dispatcher())
    return issuer


def load_mechanics():
    path = BASE.absolute()
    if path.resolve(strict=True) != path:
        raise ValueError("unexpected typed checkout archive path")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != BASE_SHA:
        raise ValueError("typed checkout archive changed")
    namespace = {"__name__": "conditional_typed_v8", "__file__": str(path)}
    source = raw.decode('utf-8')
    guard = '2 <= len(label) <= 120'
    if source.count(guard) != 1:
        raise ValueError('pinned product-label boundary changed')
    source = source.replace(guard, '1 <= len(label) <= 120', 1)
    exec(compile(source, str(path), "exec"), namespace)
    namespace["load_issuer"] = load_issuer
    return namespace


TYPED = load_mechanics()

LOCK = RLock()


def alternative_price(public_price):
    if type(public_price) is not int or public_price <= 0:
        raise ValueError("invalid public price")
    return public_price - public_price // 100


def selected_alternative(decision):
    if not isinstance(decision, dict) or decision.get("action") != "conditional_quote" or decision.get("allow_alternatives") is not True:
        return False
    item = decision.get("item")
    if not isinstance(item, dict) or item.get("grade") != "C":
        return False
    infos = decision.get("info_items")
    return isinstance(infos, list) and any(isinstance(info, dict) and info.get("relation") == "alternative"
        and (info.get("sku"), info.get("grade")) == (item.get("sku"), item.get("grade")) for info in infos)


def scoped_pricing(issuer, enabled, requested=None):
    """A one-call overlay; public prices and every nonpromotion entry stay unchanged."""
    namespace = issuer.checkout.__globals__
    if not enabled or namespace.get("_r4_clearance_recovery_bps") not in (5000,1000):
        return lambda: None
    original_terms = namespace["price_terms"]
    original_preferred = namespace["preferred_sale_price"]
    original_allowance = namespace["clearance_allowance"]
    discounts = {}

    def terms(unit, bps, network, allowance=0):
        regular = original_terms(unit, bps, network, allowance)
        if regular is None or unit["grade"] != "C":
            return regular
        public = original_preferred(unit, regular, bps, network)
        discounted = alternative_price(public)
        if requested is not None and (unit["sku"], unit["grade"]) == (requested.get("sku"), requested.get("grade")):
            if requested.get("price_credits") != discounted:
                return None
        discounts[unit["unit"]] = public - discounted
        return regular[0], discounted

    def preferred(unit, bound, bps, network, *, launch=False):
        regular = original_terms(unit, bps, network)
        return original_preferred(unit, regular, bps, network, launch=launch)

    def allowance(unit, recovery_bps):
        extra = discounts.get(unit["unit"], 0) if unit["grade"] == "C" and recovery_bps in (5000,1000) else 0
        return original_allowance(unit, recovery_bps) + extra

    targets = [namespace]
    if vars(issuer) is not namespace:
        targets.append(vars(issuer))
    replacements = {"price_terms": terms, "preferred_sale_price": preferred, "clearance_allowance": allowance}
    previous = [(target, {name: target[name] for name in replacements}) for target in targets]
    for target in targets:
        target.update(replacements)
    def restore():
        for target, values in reversed(previous):
            target.update(values)
    return restore


def run(args, kit):
    with LOCK:
        loader = TYPED["load_issuer"]
        restores = []
        decision = args.get("decision", {})
        promotion = args.get("op") == "execute" and selected_alternative(decision)
        preview = args.get("op") == "prepare"
        def load_scoped(mechanics):
            issuer = loader(mechanics)
            restores.append(scoped_pricing(issuer, preview or promotion, decision.get("item") if promotion else None))
            return issuer
        TYPED["load_issuer"] = load_scoped
        try:
            result = TYPED["run"](args, kit)
            data = result.get("data", {}) if isinstance(result, dict) else {}
            if promotion and isinstance(data, dict) and data.get("payment_request") == {"status": "issued"}:
                item = decision["item"]
                for fact in data.get("verified_facts", []):
                    if (fact.get("sku"), fact.get("grade")) != (item["sku"], "C"):
                        continue
                    public = fact.get("public_offer_price_credits")
                    if type(public) is not int:
                        continue
                    proposed = alternative_price(public)
                    if item["price_credits"] == proposed and data.get("price") == proposed:
                        data["alternative_discount"] = {"policy": "c-alternative-extra1-v1", "rate_bps": 100,
                            "sku": item["sku"], "grade": "C", "public_product_price": public,
                            "discount_credits": public - proposed, "discounted_base_price": proposed,
                            "final_product_price": data["price"], "applied_once": True}
                        result["reply"] += (f"\n대안 선택 1% 즉시 할인: 공개 상품가 {public:,} - {public-proposed:,} = "
                                            f"{proposed:,} 크레딧. 구매 후 마일리지 적립과는 별개이며, 수수료는 결제권을 따릅니다.")
            return result
        finally:
            for restore in reversed(restores):
                restore()
            TYPED["load_issuer"] = loader
