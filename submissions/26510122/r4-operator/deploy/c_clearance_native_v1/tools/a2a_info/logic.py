"""Shared C-grade clearance at the existing healthy price floor."""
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
_issuer = None
_dispatcher = None


def profile_opener(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate C-clearance profile keys")
    return fields


def clearance_enabled(root):
    path = root / PROFILE
    try:
        if path.resolve(strict=True) != path:
            return False
        with open(path, "rb", opener=profile_opener) as source:
            info = os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or not 0 < info.st_size <= 1024):
                return False
            raw = source.read(1025)
        record = json.loads(raw, object_pairs_hook=unique_fields) if len(raw) <= 1024 else None
    except (OSError, ValueError):
        return False
    return (isinstance(record, dict) and set(record) == {"schema", "enabled"}
            and record["schema"] == "r4-c-clearance-profile.v1" and record["enabled"] is True)


def install_clearance_pricing(namespace, *, root=None):
    """Read the profile once and bind the same healthy-floor policy on all quote paths."""
    root = Path.cwd() if root is None else Path(root).absolute()
    original_terms, original_preferred = namespace.setdefault(
        ORIGINALS, (namespace["price_terms"], namespace["preferred_sale_price"])
    )
    enabled = clearance_enabled(root)
    namespace[ACTIVE] = enabled
    if not enabled:
        namespace["price_terms"] = original_terms
        namespace["preferred_sale_price"] = original_preferred
        return False

    def price_terms(unit, bps, network, allowance=0):
        # Lazily armed launch-loss budgets never subsidize grade-C clearance.
        return original_terms(unit, bps, network, 0 if unit["grade"] == "C" else allowance)

    def preferred_sale_price(unit, terms, bps, network, *, launch=False):
        if unit["grade"] != "C":
            return original_preferred(unit, terms, bps, network, launch=launch)
        healthy = original_terms(unit, bps, network)
        if healthy is None:
            raise ValueError("C-grade inventory cannot cover its healthy floor")
        return healthy[1]

    namespace["price_terms"] = price_terms
    namespace["preferred_sale_price"] = preferred_sale_price
    return True


WAIT_PRICE = '''        wait_discount=(proposed or preferred_sale_price(first,terms_by_unit[first["unit"]],bps,network,
                                                         launch=bool(policy)))//100'''
WAIT_MAKE = 'return wait_for_sku(db, market, sku, owner, now, wait_discount, commit)'
WAIT_BLOCK = '''if clearance_wait_blocked:
{indent}    return decision_result("unavailable", "현재 재고는 예약 중입니다. C등급 정리 가격에 대기할인을 더 적용할 여유가 없어 새 대기코드를 발급할 수 없습니다.")
{indent}return wait_for_sku(db, market, sku, owner, now, wait_discount, commit)'''
WAIT_REPLACEMENTS = (
    (WAIT_PRICE, '''        wait_gross=proposed or preferred_sale_price(first,terms_by_unit[first["unit"]],bps,network,
                                                         launch=bool(policy))
        wait_discount=wait_gross//100
        clearance_wait_blocked=(_r4_clearance_active and first["grade"]=="C"
                                and wait_gross-wait_discount<terms_by_unit[first["unit"]][1])'''),
    ('            if ticket:\n                return respond("현재 재고의 앞선 결제를 확인 중입니다. 대기코드를 유지해 주세요.")\n            ' + WAIT_MAKE,
     '            if ticket:\n                return respond("현재 재고의 앞선 결제를 확인 중입니다. 대기코드를 유지해 주세요.")\n            ' + WAIT_BLOCK.format(indent='            ')),
    ('        if front and front["key"] != ticket_key:\n            ' + WAIT_MAKE,
     '        if front and front["key"] != ticket_key:\n            ' + WAIT_BLOCK.format(indent='            ')),
    ('            offers.append((unit,(gross,terms[1])))', '''            if (_r4_clearance_active and unit["grade"]=="C" and proposed is None and ticket
                    and gross//100 != ticket["discount"]):
                legacy=_r4_clearance_original_pricing[1](unit,terms,bps,network,launch=bool(policy))
                if legacy//100==ticket["discount"] and legacy-ticket["discount"]>=terms[1]:
                    gross=legacy
            offers.append((unit,(gross,terms[1])))'''),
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
        _issuer, _dispatcher = issuer, dispatcher
    install_clearance_pricing(_dispatcher)
    return _dispatcher


def run(args, kit):
    return load_dispatcher()["run"](args, kit)
