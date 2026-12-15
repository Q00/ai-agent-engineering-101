"""Private settlement projections; commitment checks use the published market format."""
import hashlib
import hmac
import json
from pathlib import Path
import re

MARKET = "https://market.ourolabs.ai"
CACHE = Path("data") / "sealed-cache"
HEX64 = re.compile(r"[a-f0-9]{64}")
TX = re.compile(r"0x[a-fA-F0-9]{64}")
ID = re.compile(r"[A-Za-z0-9_.:@-]{1,128}")
SKU = re.compile(r"G[a-fA-F0-9]{8}", re.I)


def buyer_alias(buyer):
    if not isinstance(buyer, str) or not buyer or len(buyer) > 160:
        return None
    return "sealed:" + hashlib.sha256(("aquarium-settlement-buyer-v1\0" + buyer).encode()).hexdigest()[:24]


def is_sealed(row):
    data = row.get("data") if isinstance(row, dict) else None
    return (isinstance(data, dict) and row.get("kind") == "settle"
            and type(row.get("seq")) is int and row["seq"] > 0
            and isinstance(data.get("sealed"), str) and HEX64.fullmatch(data["sealed"]))


def verify_sealed(public, response):
    if not is_sealed(public) or not isinstance(response, list) or len(response) != 1:
        return None
    reveal = response[0]
    if not isinstance(reveal, dict):
        return None
    ref = public["data"]
    data, salt = reveal.get("data"), reveal.get("salt")
    if (reveal.get("seq") != public["seq"] or reveal.get("kind") != "settle"
            or not isinstance(data, dict) or not isinstance(salt, str)
            or not re.fullmatch("[a-f0-9]{32}", salt) or reveal.get("sealed") != ref["sealed"]
            or not isinstance(ref.get("shop"), str) or not ref["shop"]
            or not isinstance(ref.get("order"), str) or not ref["order"]
            or data.get("shop") != ref["shop"] or data.get("order") != ref["order"]):
        return None
    try:
        raw = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError):
        return None
    if not hmac.compare_digest(hashlib.sha256(salt.encode("ascii") + raw).hexdigest(), ref["sealed"]):
        return None
    return data


def project_sealed(public, data):
    price, fee = data.get("amount"), data.get("shop_fee")
    if fee is None and not data.get("tx_hash") and data.get("market_fee") is None:
        fee = 0  # documented off-chain settlement; not a guessed on-chain fee
    obj = {"seq": public["seq"], "order": data.get("order"), "shop": data.get("shop"),
           "sku": data.get("sku"), "unit": data.get("unit"), "price": price, "shop_fee": fee,
           "buyer": buyer_alias(data.get("buyer")), "grade": data.get("grade"),
           "sealed": public["data"]["sealed"], "schema": 1}
    return obj if valid_projection(public, obj) else None


def valid_projection(public, obj):
    if not is_sealed(public) or not isinstance(obj, dict):
        return False
    ref = public["data"]
    return (
        set(obj) == {"seq", "order", "shop", "sku", "unit", "price", "shop_fee", "buyer", "grade", "sealed", "schema"}
        and obj["schema"] == 1 and obj["seq"] == public["seq"]
        and obj["order"] == ref.get("order") and isinstance(obj["order"], str) and bool(ID.fullmatch(obj["order"]))
        and obj["shop"] == ref.get("shop") and isinstance(obj["shop"], str)
        and obj["sealed"] == ref["sealed"]
        and isinstance(obj["sku"], str) and bool(SKU.fullmatch(obj["sku"]))
        and isinstance(obj["unit"], str) and bool(ID.fullmatch(obj["unit"]))
        and type(obj["price"]) is int and 0 < obj["price"] <= 10**10
        and type(obj["shop_fee"]) is int and 0 <= obj["shop_fee"] <= obj["price"]
        and isinstance(obj["buyer"], str) and bool(re.fullmatch(r"sealed:[a-f0-9]{24}", obj["buyer"]))
        and obj["grade"] in ("A", "B", "C", None)
    )


def lookup(project, row):
    if not is_sealed(row):
        return None
    path = project / CACHE / f"{row['seq']}.json"
    try:
        with path.open("rb") as f:
            raw = f.read(4097)
        doc = json.loads(raw) if len(raw) <= 4096 else None
        return doc if valid_projection(row, doc) else None
    except (ValueError, OSError, RecursionError):
        return None


def ledger_rows(doc):
    if isinstance(doc, dict):
        doc = doc.get("entries", doc.get("events", doc.get("ledger")))
    return [r for r in doc if isinstance(r, dict)] if isinstance(doc, list) else []


def own_settlements(project, doc, shop_url):
    for row in ledger_rows(doc):
        data = row.get("data")
        if row.get("kind") != "settle" or not isinstance(data, dict):
            continue
        if data.get("sealed"):
            cached = lookup(project, row)
            if cached:
                yield {**row, "data": {**data, **cached}, "basis": "actual"}
            elif data.get("shop") == shop_url:
                yield {**row, "basis": "unresolved_sealed"}
        elif shop_url and data.get("shop") == shop_url:
            yield {**row, "basis": "actual"}


def fetch_verified(row, get):
    """Caller provides a bounded GET transport with an injected shop identity."""
    if not is_sealed(row):
        return None
    return verify_sealed(row, get("/api/ledger/sealed", {"seq": row["seq"]}))


import json, time
import httpx

def run(args, kit):
    seq = str(args.get('ledger_seq', '')).strip()
    reason = str(args.get('reason', '')).strip()
    if not seq.isascii() or not seq.isdecimal() or len(seq) > 16 or not 0 < int(seq) < 2**53 or not reason:
        return {'ok': False, 'error': 'ledger_seq와 reason이 필요합니다'}
    seq = str(int(seq))
    try:
        with open('refunded.json', 'r', encoding='utf-8') as f:
            done = json.load(f)
        if not isinstance(done, dict):
            done = {}
    except Exception:
        done = {}
    if any(str(k).isascii() and str(k).isdecimal() and str(k).lstrip("0") == seq for k in done):
        return {'ok': False, 'error': '이미 환불 처리된 원장입니다', 'refund': done[seq]}
    if kit.testing:
        return {'ok': True, 'tested': True}
    if kit.market.rstrip("/") != MARKET:
        return {'ok': False, 'error': '지원하지 않는 장터'}
    with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as c:
        r = c.get(MARKET + '/api/ledger', params={'after': int(seq) - 1})
        r.raise_for_status()
        ledger = next((x for x in ledger_rows(r.json()) if x.get('seq') == int(seq)), None)
        if not isinstance(ledger, dict) or ledger.get("kind") != "settle" or not isinstance(ledger.get("data"), dict):
            return {'ok': False, 'error': '원장 기록을 찾지 못했습니다'}
        evidence = ledger["data"]
        if evidence.get("sealed"):
            def read_sealed(path, params):
                response = c.get(MARKET + path, params=params, headers={"Authorization": "Bearer " + kit.token("shop")})
                return response.json() if response.status_code == 200 else None
            evidence = fetch_verified(ledger, read_sealed)
            if evidence is None:
                return {'ok': False, 'error': '봉인 정산의 공개 커밋먼트를 검증할 수 없습니다'}
        order, txh = evidence.get('order'), evidence.get('tx_hash')
        gross, fee = evidence.get("amount"), evidence.get("shop_fee")
        if (not isinstance(order, str) or not order or not isinstance(txh, str) or not TX.fullmatch(txh)
                or type(gross) is not int or type(fee) is not int or not 0 <= fee < gross):
            return {'ok': False, 'error': '원장에 검증 가능한 order와 구매 결제 tx_hash가 모두 필요합니다'}
        chain_r = c.get(kit.market + '/api/chain')
        chain_r.raise_for_status()
        chain = chain_r.json()
        credit_wei = int(chain['credit_wei'])
        rpc = 'https://rpc-testnet.maroo.io'
        rpc_r = c.post(rpc, json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionByHash','params':[txh]})
        rpc_r.raise_for_status()
        tx = rpc_r.json().get('result')
    if not isinstance(tx, dict):
        return {'ok': False, 'error': '원결제 트랜잭션을 RPC에서 찾지 못했습니다'}
    sender = str(tx.get('from') or '').lower()
    recipient = str(tx.get('to') or '').lower()
    mine = kit.address('shop').lower()
    try:
        value = int(tx.get('value', '0x0'), 16)
    except Exception:
        return {'ok': False, 'error': '원결제 금액 형식이 올바르지 않습니다'}
    if (not re.fullmatch(r"0x[a-f0-9]{40}", sender) or recipient != mine or credit_wei <= 0
            or value != (gross - fee) * credit_wei):
        return {'ok': False, 'error': '원결제의 송금인·수취인·금액 검증에 실패했습니다'}
    actual = value // credit_wei
    refund_tx = kit.pay(sender, value, '0x', role='shop')
    done[seq] = {'at': int(time.time()), 'reason': reason, 'order': order, 'original_tx': txh, 'from': sender, 'credits': actual, 'refund_tx': refund_tx}
    with open('refunded.json', 'w', encoding='utf-8') as f:
        json.dump(done, f, ensure_ascii=False, sort_keys=True)
    return {'ok': True, 'ledger_seq': seq, 'order': order, 'to': sender, 'credits': actual, 'refund_tx': refund_tx}
