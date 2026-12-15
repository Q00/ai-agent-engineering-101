"""Service recovery extension of the original a2a_info@13 dispatcher.

Authored by OpenAI Codex GPT-6.2 Sol. The original dispatcher remains pinned,
and its payment verification, signing, and refund paths continue to run.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from types import ModuleType

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


BASE = Path("codex-r4/a2a-info-13-frozen.py")
BASE_SHA = "84e0eca3a0211e80772ed78f2ba3c166902ba0125577e7153b06cc5bb13de0cd"
PRICE_POLICY = Path("codex-r4/price_policy.py")
PRICE_SHA = "6e101702c38d47b3f2c68c860dc0198fd1d7557e311c2753dc4a71fed127118f"
RECOVERY_POLICY = Path("codex-r4/service-recovery-policy.json")
RATE_BPS = 100
MAX_CREDITS = 1000
MAX_OUTSTANDING_PER_POOL = 20
LIFETIME = 7 * 86400
AUTH_WINDOW = 60
HEX_64 = re.compile(r"[0-9a-f]{64}\Z")
ED25519_SIGNATURE = re.compile(r"[0-9a-f]{128}\Z")
GRANT_FIELDS = {
    "action", "op", "request_ref", "snapshot_sha256", "snapshot_observed_at", "snapshot_valid_until",
    "selection_zero", "coverage_complete", "product_inquiry", "right", "at", "signature",
}
RECOVERY_SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery_grant (
    request_ref TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES account(key),
    anonymous INTEGER NOT NULL CHECK(anonymous IN (0,1)),
    snapshot_sha256 TEXT NOT NULL,
    issued_at REAL NOT NULL,
    expires_at REAL NOT NULL CHECK(expires_at>issued_at)
);
CREATE INDEX IF NOT EXISTS recovery_grant_owner ON recovery_grant(owner,issued_at);
CREATE TABLE IF NOT EXISTS recovery_use (
    grant_ref TEXT PRIMARY KEY REFERENCES recovery_grant(request_ref),
    sale_id TEXT NOT NULL UNIQUE REFERENCES sale(id),
    amount INTEGER NOT NULL CHECK(amount BETWEEN 1 AND 1000)
);
CREATE TABLE IF NOT EXISTS recovery_dispatch (
    request_ref TEXT PRIMARY KEY,
    attempted_at REAL NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN (
        'unverified_right','service_recovery_unavailable',
        'service_recovery_already_active','service_recovery_granted'
    ))
);
"""
PENDING_SALES = ("issued", "cancel_requested", "paid", "missing")
NO_RECOVERY = "현재 서비스 회복 할인을 발급할 수 없습니다."
HELD_RECOVERY = (
    "이전 결제권에 서비스 회복 할인이 예약되어 있습니다. 해당 결제 상태를 먼저 확인해 주세요. "
    "같은 할인은 다른 결제권에 중복 적용되지 않습니다."
)


def read_policy(path, limit):
    with open(path, "rb", opener=_private_opener) as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("unexpected service recovery file")
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("service recovery policy permissions")
        raw = source.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("service recovery file exceeded limit")
        return json.loads(raw)


def _private_opener(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def valid_grant_request(details, now):
    if (
        set(details) != GRANT_FIELDS or details["op"] != "grant"
        or details["selection_zero"] is not True or details["coverage_complete"] is not True
        or details["product_inquiry"] is not True
        or any(not isinstance(details[key], str) or not HEX_64.fullmatch(details[key])
               for key in ("request_ref", "snapshot_sha256"))
        or not isinstance(details["signature"], str) or not ED25519_SIGNATURE.fullmatch(details["signature"])
        or type(details["at"]) not in (int, float) or not 0 <= now - details["at"] <= AUTH_WINDOW
        or type(details["snapshot_observed_at"]) not in (int, float)
        or type(details["snapshot_valid_until"]) not in (int, float)
        or not 0 <= details["snapshot_observed_at"] <= details["at"] <= now < details["snapshot_valid_until"] <= 10**11
        or (details["right"] is not None and not isinstance(details["right"], str))
    ):
        return False
    policy = read_policy(RECOVERY_POLICY, 4096)
    if (
        not isinstance(policy, dict)
        or set(policy) != {"schema", "enabled", "verify_key"}
        or policy["schema"] != "r4-service-recovery-policy-v1"
        or policy["enabled"] is not True
        or not isinstance(policy["verify_key"], str) or not HEX_64.fullmatch(policy["verify_key"])
    ):
        return False
    fields = {key: value for key, value in details.items() if key != "signature"}
    raw = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(policy["verify_key"]))
    try:
        public_key.verify(bytes.fromhex(details["signature"]), raw)
    except InvalidSignature:
        return False
    return True


def grant_metadata(expires_at):
    return {
        "rate_bps": RATE_BPS, "max_credits": MAX_CREDITS, "expires_at": expires_at,
        "uses": 1,
    }


def active_recovery(db, owner, now):
    return db.execute("""
        SELECT g.request_ref,g.expires_at FROM recovery_grant g
        LEFT JOIN recovery_use u ON u.grant_ref=g.request_ref
        WHERE g.owner=? AND g.expires_at>? AND u.grant_ref IS NULL
        ORDER BY g.issued_at LIMIT 1
    """, (owner, now)).fetchone()


def held_recovery(db, owner):
    return db.execute("""
        SELECT 1 FROM recovery_grant g
        JOIN recovery_use u ON u.grant_ref=g.request_ref
        JOIN sale s ON s.id=u.sale_id
        WHERE g.owner=? AND s.status IN (?,?,?,?) LIMIT 1
    """, (owner, *PENDING_SALES)).fetchone() is not None


def recovery_context(db, owner, now):
    if not owner:
        return {"service_recovery": None, "service_recovery_held": False}
    active = active_recovery(db, owner, now)
    return {"service_recovery": grant_metadata(active["expires_at"]) if active else None,
            "service_recovery_held": held_recovery(db, owner)}


def recovery_balance(db, owner, now):
    state = recovery_context(db, owner, now)
    benefit = state["service_recovery"]
    if benefit:
        korean_time = timezone(timedelta(hours=9))
        expires = datetime.fromtimestamp(benefit["expires_at"], korean_time).strftime("%Y-%m-%d %H:%M KST")
        return (
            f" 서비스 회복 할인 1%(최대 1,000 크레딧)가 {expires}까지 남아 있습니다. "
            "다음 구매 시 같은 권리코드를 사용해 주세요.",
            state,
        )
    if state["service_recovery_held"]:
        return " " + HELD_RECOVERY, state
    return "", None


def reserve_recovery(db, grant, sale_id, amount):
    db.execute("INSERT INTO recovery_use VALUES(?,?,?)", (grant["request_ref"], sale_id, amount))


def recovery_charge(db, sale_id):
    row = db.execute("SELECT amount FROM recovery_use WHERE sale_id=?", (sale_id,)).fetchone()
    return row["amount"] if row else 0


def issue_recovery(db, details):
    result = _dispatcher["decision_result"]
    with _dispatcher["atomic"](db):
        now = _dispatcher["time"].time()
        try:
            if not valid_grant_request(details, now):
                return result("service_recovery_unavailable", NO_RECOVERY)
        except (OSError, ValueError, TypeError, KeyError):
            return result("service_recovery_unavailable", NO_RECOVERY)
        request_ref = details["request_ref"]
        previous = db.execute("SELECT outcome FROM recovery_dispatch WHERE request_ref=?", (request_ref,)).fetchone()
        if previous:
            if previous["outcome"] == "unverified_right":
                return result("unverified_right", _dispatcher["DENIED"])
            if previous["outcome"] == "service_recovery_unavailable":
                return result("service_recovery_unavailable", NO_RECOVERY)
            return result("service_recovery_already_dispatched",
                          "이 문의의 할인 발급 결과는 이전 응답에서 확인해 주세요.")
        response = issue_first_recovery(db, details, now)
        db.execute("INSERT INTO recovery_dispatch VALUES(?,?,?)", (request_ref, now, response["outcome"]))
        return response


def issue_first_recovery(db, details, now):
    result = _dispatcher["decision_result"]
    key_of = _dispatcher["key_of"]
    right = details["right"]
    owner = key_of(right)
    if right is not None and (not owner or not db.execute(
        "SELECT 1 FROM account WHERE key=?", (owner,)
    ).fetchone()):
        return result("unverified_right", _dispatcher["DENIED"])
    if owner:
        active = active_recovery(db, owner, now)
        if active:
            return result("service_recovery_already_active",
                          "기존 권리코드에 다음 구매 1% 할인(최대 1,000 크레딧)이 남아 있습니다. "
                          "구매 시 같은 권리코드를 비공개로 사용해 주세요.",
                          {"service_recovery": grant_metadata(active["expires_at"])})
        if held_recovery(db, owner):
            return result("service_recovery_unavailable", HELD_RECOVERY)
        if db.execute("""
            SELECT 1 FROM recovery_grant WHERE owner=? AND issued_at>? LIMIT 1
        """, (owner, now - LIFETIME)).fetchone():
            return result("service_recovery_unavailable", NO_RECOVERY)
    # Protect a separate pool for accounts with a market-verified purchase.
    anonymous = owner is None or not db.execute("""
        SELECT 1 FROM sale
        WHERE owner=? AND status IN ('settled','refunded') AND settled IS NOT NULL
        LIMIT 1
    """, (owner,)).fetchone()
    outstanding = db.execute("""
        SELECT count(*) FROM recovery_grant g
        LEFT JOIN recovery_use u ON u.grant_ref=g.request_ref
        LEFT JOIN sale s ON s.id=u.sale_id
        WHERE g.anonymous=? AND (
            (u.grant_ref IS NULL AND g.expires_at>?) OR s.status IN (?,?,?,?)
        )
    """, (int(anonymous), now, *PENDING_SALES)).fetchone()[0]
    if outstanding >= MAX_OUTSTANDING_PER_POOL:
        return result("service_recovery_unavailable", NO_RECOVERY)
    new_code = None
    if owner is None:
        new_code = _dispatcher["secrets"].token_urlsafe(32)
        owner = key_of(new_code)
        db.execute("INSERT INTO account VALUES(?,?)", (owner, now))
    expires = now + LIFETIME
    db.execute("INSERT INTO recovery_grant VALUES(?,?,?,?,?,?)",
               (details["request_ref"], owner, int(anonymous), details["snapshot_sha256"], now, expires))
    data = {"service_recovery": grant_metadata(expires)}
    hint = "구매 시 기존 권리코드를 사용해 주세요."
    if new_code:
        data["right_code"] = new_code
        hint = (f"구매 시 권리코드 {new_code} 를 사용해 주세요. 코드는 비공개로 보관해 주세요. "
                "분실한 코드는 이름이나 메시지 ID로 복구할 수 없습니다.")
    return result("service_recovery_granted",
                  "발급 뒤 7일 동안 다음 구매에 쓸 수 있는 1% 할인(최대 1,000 크레딧)을 드립니다. "
                  "판매 최저가 범위에서 한 번 적용되며 대기 할인과 기존 마일리지를 함께 사용할 수 있습니다. "
                  f"{hint}", data)


# Every replacement must match exactly once in the pinned version.
# Keep the changes adjacent to the original transaction and receipt code.
REPLACEMENTS = (
    (
        '    db.executescript(SCHEMA + price_policy.SCHEMA)',
        '    db.executescript(SCHEMA + price_policy.SCHEMA + RECOVERY_SCHEMA)',
    ),
    (
        'def checkout_response(sale, code=None):',
        '''def checkout_response(db, sale, now, code=None):
    recovery = recovery_charge(db, sale["id"])
    waiting_discount = sale["discount"] - recovery
    recovery_note = ""
    if not recovery:
        if active_recovery(db, sale["owner"], now):
            recovery_note = "이 결제권에는 서비스 회복 할인이 적용되지 않았습니다. 할인은 만료 시각까지 남아 있습니다. "
        elif held_recovery(db, sale["owner"]):
            recovery_note = HELD_RECOVERY + " "''',
    ),
    (
        '''        f"대기할인 {sale['discount']:,}, 마일리지 사용 {sale['spent']:,} credits."
        f"{credentials} 정산·인도 확인 뒤 적립됩니다. "''',
        '''        f"대기할인 {waiting_discount:,}, 서비스 회복 할인 {recovery:,}, "
        f"마일리지 사용 {sale['spent']:,} credits. "
        f"{recovery_note}{credentials} 정산·인도 확인 뒤 적립됩니다. "''',
    ),
    (
        '''         "unit": sale["unit"], "grade": sale["grade"], "warranty_hours": 48},''',
        '''         "unit": sale["unit"], "grade": sale["grade"], "warranty_hours": 48,
         "wait_discount_credits": waiting_discount, "recovery_discount_credits": recovery},''',
    ),
    (
        '                    return checkout_response(existing)',
        '                    return checkout_response(db, existing, now)',
    ),
    (
        '''        if owner:
            reallocate_debt(db, owner, now)
        spent = min(balance(db, owner, now) if owner else 0, base - discount - floor)''',
        '''        recovery_grant = active_recovery(db, owner, now) if owner else None
        recovery_discount = 0
        if recovery_grant:
            full_recovery = min(base * RATE_BPS // 10000, MAX_CREDITS)
            if full_recovery <= base - discount - floor:
                recovery_discount = full_recovery
        discount += recovery_discount
        if owner:
            reallocate_debt(db, owner, now)
        spent = min(balance(db, owner, now) if owner else 0, base - discount - floor)''',
    ),
    (
        '''        if launch_loss:
            price_policy.reserve(db,sale_id,policy,launch_loss,now)''',
        '''        if recovery_discount:
            reserve_recovery(db, recovery_grant, sale_id, recovery_discount)
        if launch_loss:
            price_policy.reserve(db,sale_id,policy,launch_loss,now)''',
    ),
    (
        '''        return checkout_response(one(db, "SELECT * FROM sale WHERE id=?", sale_id), new_code)''',
        '''        return checkout_response(db, one(db, "SELECT * FROM sale WHERE id=?", sale_id),
                                 now, new_code)''',
    ),
    (
        '''        return respond("결제 중단 의사를 기록했습니다. 발급된 결제권을 시장에서 회수할 수 없으니 송금하지 마세요. "
                       "재고와 혜택 예약은 이미 시작된 결제까지 확인한 뒤 처리합니다.")''',
        '''        recovery_note = " " + HELD_RECOVERY if recovery_charge(db, sale["id"]) else ""
        return respond("결제 중단 의사를 기록했습니다. 발급된 결제권을 시장에서 회수할 수 없으니 송금하지 마세요. "
                       "재고와 혜택 예약은 이미 시작된 결제까지 확인한 뒤 처리합니다." + recovery_note)''',
    ),
    (
        '''            debt = reallocate_debt(db, owner, now)
            return respond(f"사용 가능한 마일리지 {balance(db, owner, now):,} credits. "
                           f"다음 적립에서 상계할 금액 {debt:,} credits.")''',
        '''            debt = reallocate_debt(db, owner, now)
            recovery_note, recovery_data = recovery_balance(db, owner, now)
            return respond(f"사용 가능한 마일리지 {balance(db, owner, now):,} credits. "
                           f"다음 적립에서 상계할 금액 {debt:,} credits.{recovery_note}", recovery_data)''',
    ),
    (
        '''    """Only the managed broker constructs this private tool invocation."""
    owner = key_of(details.get("right"))''',
        '''    """Only the managed broker constructs this private tool invocation."""
    if details.get("action") == "service_recovery_grant":
        return issue_recovery(db, details)
    owner = key_of(details.get("right"))''',
    ),
    (
        '''                "transfer_reference_present": bool(tx_hash(details.get("payment")))}''',
        '''                "transfer_reference_present": bool(tx_hash(details.get("payment"))),
                **recovery_context(db, owner, now)}''',
    ),
)


def load_pinned(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise RuntimeError(f"pinned R4 source changed: {path.name}")
    return raw.decode("utf-8")


def load_dispatcher():
    source = load_pinned(BASE, BASE_SHA)
    before, marker, after = source.partition("PRICE_POLICY_SHA256 = ")
    _, imported, rest = after.partition("import price_policy\n")
    if not marker or not imported:
        raise RuntimeError("pinned dispatcher price policy import changed")
    source = before + rest
    policy = ModuleType("r4_recovery_price_policy")
    exec(compile(load_pinned(PRICE_POLICY, PRICE_SHA), str(PRICE_POLICY), "exec"), vars(policy))
    for old, new in REPLACEMENTS:
        if source.count(old) != 1:
            raise RuntimeError("pinned dispatcher replacement did not match exactly once")
        source = source.replace(old, new, 1)
    namespace = {
        "__name__": "r4_recovery_dispatcher", "__file__": str(BASE), "price_policy": policy,
        "RECOVERY_SCHEMA": RECOVERY_SCHEMA, "RATE_BPS": RATE_BPS, "MAX_CREDITS": MAX_CREDITS,
        "HELD_RECOVERY": HELD_RECOVERY, "issue_recovery": issue_recovery,
        "active_recovery": active_recovery, "held_recovery": held_recovery,
        "recovery_context": recovery_context, "recovery_balance": recovery_balance,
        "reserve_recovery": reserve_recovery, "recovery_charge": recovery_charge,
    }
    exec(compile(source, str(BASE), "exec"), namespace)
    return namespace


_dispatcher = load_dispatcher()

def run(args, kit):
    return _dispatcher["run"](args, kit)
