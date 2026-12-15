"""Shared clearance floor for grade-C stock with a protected recovery profile."""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat


BASE = Path("codex-r4/a2a-info-14-frozen.py")
BASE_SHA = "c28add85bea995e7968037b33058d6c55ce383e54e02dd4814aca8aed77a6bce"
PROFILE = Path("codex-r4/c-clearance-profile.json")
ORIGINALS = "_r4_clearance_original_pricing"
ACTIVE = "_r4_clearance_active"
RECOVERY_BPS = "_r4_clearance_recovery_bps"
_issuer = None
_dispatcher = None


def profile_opener(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate C-clearance profile keys")
    return fields


def clearance_recovery_bps(root):
    path = root / PROFILE
    try:
        if path.resolve(strict=True) != path:
            return None
        with open(path, "rb", opener=profile_opener) as source:
            info = os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_nlink != 1 or info.st_mode & 0o077 or not 0 < info.st_size <= 1024):
                return None
            raw = source.read(1025)
        record = json.loads(raw, object_pairs_hook=unique_fields) if len(raw) <= 1024 else None
    except (OSError, ValueError, RuntimeError):
        return None
    if not isinstance(record, dict) or record.get("enabled") is not True:
        return None
    if record.get("schema") == "r4-c-clearance-profile.v1" and set(record) == {"schema", "enabled"}:
        return 10000
    if (record.get("schema") == "r4-c-clearance-profile.v2"
            and set(record) == {"schema", "enabled", "cost_recovery_bps"}
            and type(record["cost_recovery_bps"]) is int and record["cost_recovery_bps"] == 5000):
        return 5000
    if (record.get("schema") == "r4-inventory-liquidation.v1"
            and set(record) == {"schema", "enabled", "cost_recovery_bps"}
            and type(record["cost_recovery_bps"]) is int and record["cost_recovery_bps"] == 1000):
        return 1000
    return None


def clearance_grade(unit, recovery_bps):
    return unit["grade"] in ("A", "B", "C") if recovery_bps == 1000 else unit["grade"] == "C"


def clearance_allowance(unit, recovery_bps):
    cost = unit["cost"]
    return cost - (cost * recovery_bps + 9999) // 10000


def install_clearance_pricing(namespace, *, root=None):
    """Bind read-only price arithmetic without loading the issuer or its archives."""
    root = Path.cwd() if root is None else Path(root).absolute()
    original_terms, original_preferred = namespace.setdefault(
        ORIGINALS, (namespace["price_terms"], namespace["preferred_sale_price"])
    )
    recovery_bps = clearance_recovery_bps(root)
    enabled = recovery_bps is not None
    namespace[ACTIVE] = enabled
    namespace[RECOVERY_BPS] = recovery_bps
    if not enabled:
        namespace["price_terms"] = original_terms
        namespace["preferred_sale_price"] = original_preferred
        return False

    def price_terms(unit, bps, network, allowance=0):
        if clearance_grade(unit, recovery_bps):
            allowance = clearance_allowance(unit, recovery_bps)
        return original_terms(unit, bps, network, allowance)

    def preferred_sale_price(unit, terms, bps, network, *, launch=False):
        if not clearance_grade(unit, recovery_bps):
            return original_preferred(unit, terms, bps, network, launch=launch)
        clearance = price_terms(unit, bps, network)
        if clearance is None:
            raise ValueError("inventory cannot cover its liquidation floor")
        return clearance[1]

    namespace["price_terms"] = price_terms
    namespace["preferred_sale_price"] = preferred_sale_price
    return True


def previous_wait_price(unit, terms, bps, network, launch, discount, recovery_bps, original_pricing):
    original_terms, original_preferred = original_pricing
    healthy = original_terms(unit, bps, network)
    if recovery_bps == 10000:
        candidates = [original_preferred(unit, terms, bps, network, launch=launch)]
    else:
        candidates = []
        if healthy is not None:
            policy = original_preferred.__globals__["price_policy"]
            candidates.extend((policy.preferred(healthy[0], healthy[1], unit["cost"], "C", launch), healthy[1]))
        # The voucher binds the exact discount and SKU. Recover its possible gross interval.
        candidates.append(max(1, discount * 100, terms[1] + discount))
    return next((gross for gross in candidates if gross // 100 == discount
                 and terms[1] + discount <= gross <= terms[0]), None)


WAIT_PRICE = '''        wait_discount=(proposed or preferred_sale_price(first,terms_by_unit[first["unit"]],bps,network,
                                                         launch=bool(policy)))//100'''
WAIT_MAKE = 'return wait_for_sku(db, market, sku, owner, now, wait_discount, commit)'
WAIT_BLOCK = '''if clearance_wait_blocked:
{indent}    return decision_result("unavailable", "현재 재고는 예약 중입니다. 재고정리 가격에 대기할인을 더 적용할 여유가 없어 새 대기코드를 발급할 수 없습니다.")
{indent}return wait_for_sku(db, market, sku, owner, now, wait_discount, commit)'''
WAIT_REPLACEMENTS = (
    (WAIT_PRICE, '''        wait_gross=proposed or preferred_sale_price(first,terms_by_unit[first["unit"]],bps,network,
                                                         launch=bool(policy))
        wait_discount=wait_gross//100
        clearance_wait_blocked=(_r4_clearance_active and clearance_grade(first,_r4_clearance_recovery_bps)
                                and wait_gross-wait_discount<terms_by_unit[first["unit"]][1])'''),
    ('            if ticket:\n                return respond("현재 재고의 앞선 결제를 확인 중입니다. 대기코드를 유지해 주세요.")\n            ' + WAIT_MAKE,
     '            if ticket:\n                return respond("현재 재고의 앞선 결제를 확인 중입니다. 대기코드를 유지해 주세요.")\n            ' + WAIT_BLOCK.format(indent='            ')),
    ('        if front and front["key"] != ticket_key:\n            ' + WAIT_MAKE,
     '        if front and front["key"] != ticket_key:\n            ' + WAIT_BLOCK.format(indent='            ')),
    ('            offers.append((unit,(gross,terms[1])))', '''            if (_r4_clearance_active and clearance_grade(unit,_r4_clearance_recovery_bps) and proposed is None and ticket
                    and gross//100 != ticket["discount"]):
                legacy=previous_wait_price(unit,terms,bps,network,bool(policy),ticket["discount"],
                                           _r4_clearance_recovery_bps,_r4_clearance_original_pricing)
                if legacy is not None:
                    gross=legacy
            offers.append((unit,(gross,terms[1])))'''),
    ('        if launch_loss>price_policy.per_deal(unit["cost"],budget,policy):', '''        liquidation=_r4_clearance_recovery_bps in (5000,1000) and clearance_grade(unit,_r4_clearance_recovery_bps)
        allowed_loss=(clearance_allowance(unit,_r4_clearance_recovery_bps) if liquidation
                      else price_policy.per_deal(unit["cost"],budget,policy))
        if launch_loss>allowed_loss:'''),
    ('        if launch_loss:\n            price_policy.reserve(db,sale_id,policy,launch_loss,now)', '''        if launch_loss and liquidation:
            audit(db,now,"inventory_liquidation_sale_issued" if _r4_clearance_recovery_bps==1000 else "c_clearance_sale_issued",sale_id, acquisition_recovery_bps=_r4_clearance_recovery_bps)
        elif launch_loss:
            price_policy.reserve(db,sale_id,policy,launch_loss,now)'''),
)


def load_dispatcher():
    """Keep the genuine recovery issuer and refresh the profile for each invocation."""
    global _issuer, _dispatcher
    if _dispatcher is None:
        path = Path.cwd() / BASE
        if path.resolve(strict=True) != path:
            raise RuntimeError("unsafe a2a_info@14 path")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != BASE_SHA:
            raise RuntimeError("a2a_info@14 source changed")
        source = raw.decode("utf-8")
        eager = "\n_dispatcher = load_dispatcher()\n"
        if source.count(eager) != 1:
            raise RuntimeError("pinned recovery dispatcher entrypoint changed")
        issuer = {"__name__": "r4_c_clearance_recovery", "__file__": str(path)}
        exec(compile(source.replace(eager, "\n_dispatcher = None\n", 1), str(path), "exec"), issuer)
        issuer["REPLACEMENTS"] += WAIT_REPLACEMENTS
        dispatcher = issuer["load_dispatcher"]()
        issuer["_dispatcher"] = dispatcher
        dispatcher.update(clearance_allowance=clearance_allowance, previous_wait_price=previous_wait_price, clearance_grade=clearance_grade)
        _issuer, _dispatcher = issuer, dispatcher
    install_clearance_pricing(_dispatcher)
    return _dispatcher


def run(args, kit):
    return load_dispatcher()["run"](args, kit)
