"""Signed introductions; goods remain the partner's, fees are incoming transfers only."""
import base64
import hashlib
import json
import math
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct

SCHEMA = "r4.referral.v1"
MARKET = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io"
CHAIN = 450815
DB = Path("state/r4-referrals/referrals.sqlite3")
BASE = {"schema", "action", "actor", "broker", "nonce", "expires_at"}
EXTRA = {
    "partner": {"shop", "url", "fee_bps", "fee_cap", "agreement_until"},
    "offer": {"shop", "sku", "unit", "grade", "price_credits", "certificate"},
    "introduce": {"offer_id", "allow_share"},
    "settle": {"referral_id", "seq"},
    "paid": {"referral_id", "tx_hash"},
    "status": {"referral_id"},
}
SQL = """
CREATE TABLE IF NOT EXISTS partner(wallet TEXT PRIMARY KEY,shop TEXT,url TEXT,until REAL,body TEXT);
CREATE TABLE IF NOT EXISTS offer(partner TEXT,unit TEXT,id TEXT UNIQUE,until REAL,body TEXT,PRIMARY KEY(partner,unit));
CREATE TABLE IF NOT EXISTS referral(id TEXT PRIMARY KEY,buyer TEXT,partner TEXT,unit TEXT,created REAL,until REAL,offer TEXT,invoice TEXT,signature TEXT,seq INTEGER UNIQUE,paid_tx TEXT UNIQUE,UNIQUE(buyer,partner,unit));
CREATE TABLE IF NOT EXISTS replay(id TEXT PRIMARY KEY,digest TEXT,response TEXT);
"""


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canon(value)).hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def address(value):
    require(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", value), "invalid_address")
    return value.lower()


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, "invalid_integer")
    return value


def verify(body, signature, signer):
    raw = base64.b64decode(signature, validate=True)
    recovered = Account.recover_message(encode_defunct(primitive=canon(body)), signature=raw)
    require(address(recovered) == address(signer), "invalid_signature")


class Network:
    def __init__(self):
        self.end = time.monotonic() + 10
        self.client = httpx.Client(trust_env=False, follow_redirects=False)

    def close(self):
        self.client.close()

    def timeout(self):
        left = self.end - time.monotonic()
        require(left > 0, "network_budget_exhausted")
        return min(3, left)

    def get(self, path):
        require(path.startswith("/api/"), "invalid_market_path")
        response = self.client.get(MARKET + path, timeout=self.timeout())
        response.raise_for_status()
        require(len(response.content) <= 8_000_000, "market_response_too_large")
        return response.json()

    def rpc(self, method, params):
        require(method in {"eth_chainId", "eth_getTransactionByHash", "eth_getTransactionReceipt", "eth_blockNumber"}, "read_only_rpc")
        response = self.client.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=self.timeout())
        response.raise_for_status()
        data = response.json()
        require(not data.get("error"), "rpc_error")
        return data.get("result")

    def shop(self, name):
        data = self.get("/api/shops")
        require(data.get("round") == 4, "wrong_market_round")
        rows = [r for r in data["shops"] if r.get("name") == name]
        require(len(rows) == 1, "shop_not_registered")
        return rows[0]


@contextmanager
def open_db():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not DB.is_symlink() and DB.parent.resolve() == DB.absolute().parent, "invalid_state_path")
    db = sqlite3.connect(DB, timeout=1)
    DB.chmod(0o600)
    db.row_factory = sqlite3.Row
    db.executescript(SQL)
    try:
        yield db
    finally:
        db.close()


def describe(kit):
    return {"schema": SCHEMA, "status": "available", "broker": kit.address("shop"),
            "fee_bps": 100, "fee_cap_credits": 1000, "fee_due": "only_after_verified_market_settlement",
            "goods_payment": "buyer_pays_partner_directly", "customer_data": "signed_buyer_opt_in_only",
            "public_offers": "partner_signed_nonbinding_not_a_stock_reservation",
            "signing": "base64 EIP191 over sorted compact UTF8 JSON; each write includes schema, action, actor, broker, nonce, expires_at",
            "actions": ["describe", "partner", "offer", "discover", "introduce", "settle", "paid", "status"],
            "signed_common_fields": sorted(BASE), "action_fields": {k:sorted(v) for k,v in EXTRA.items()},
            "request_ttl_seconds":300, "offer_ttl_seconds":120, "introduction_ttl_seconds":1800,
            "nonce_format":"16..64 letters, digits, underscore or hyphen; unique per actor and action",
            "service_fee_is_market_goods_sale": False}


def active_partner(db, wallet, now):
    row = db.execute("SELECT * FROM partner WHERE wallet=? AND until>?", (wallet, now)).fetchone()
    require(row is not None, "partner_agreement_required")
    return row


def partner(db, body, network, now):
    integer(body["fee_bps"], 100, 100)
    integer(body["fee_cap"], 1000, 1000)
    integer(body["agreement_until"], math.floor(now) + 1, math.floor(now) + 7 * 86400)
    registered = network.shop(body["shop"])
    require(address(registered["pubkey"]) == body["actor"] and registered["url"].rstrip("/") == body["url"].rstrip("/"), "registered_shop_mismatch")
    require(body["url"].startswith("https://") and "@" not in body["url"], "https_partner_required")
    with db:
        db.execute("INSERT OR REPLACE INTO partner VALUES(?,?,?,?,?)", (body["actor"], body["shop"], body["url"].rstrip("/"), body["agreement_until"], canon(body).decode()))
    return {"status": "partner_accepted", "fee_bps": 100, "fee_cap_credits": 1000}


def offer(db, body, network, now):
    agreement = active_partner(db, body["actor"], now)
    require(body["shop"] == agreement["shop"], "partner_name_mismatch")
    require(body["expires_at"] <= now + 120, "offer_ttl_exceeds_120s")
    require(re.fullmatch(r"[FG][0-9a-fA-F]{8}", body["sku"]) and re.fullmatch(r"u-[0-9a-f]{12}", body["unit"]), "invalid_stock_reference")
    require(body["grade"] in ("A", "B", "C"), "invalid_grade")
    integer(body["price_credits"], 1, 10**9)
    registered = network.shop(body["shop"])
    require(address(registered["pubkey"]) == body["actor"] and registered["url"].rstrip("/") == agreement["url"], "partner_registration_changed")
    cert = body["certificate"]
    require(isinstance(cert, dict) and set(cert) == {"cert", "sig"}, "invalid_certificate")
    facts = cert["cert"]
    require(all(facts.get(k) == body[k] for k in ("sku", "unit", "shop")), "certificate_stock_mismatch")
    chain = network.get("/api/chain")
    require(chain["chain_id"] == CHAIN, "wrong_chain")
    verify(facts, cert["sig"], chain["market_address"])
    require(facts.get("expires_at") is None or facts["expires_at"] > now, "expired_food")
    catalog = network.get("/api/catalog")
    products = [p for p in catalog if p.get("sku") == body["sku"]]
    require(len(products) == 1, "catalog_product_required")
    product = products[0]
    value = {"id": digest(body), "partner": body["actor"], "shop": agreement["shop"], "url": agreement["url"],
             "sku": body["sku"], "unit": body["unit"], "grade": body["grade"], "price_credits": body["price_credits"],
             "until": min(body["expires_at"], agreement["until"]), "fee_bps": 100, "fee_cap": 1000,
             "stock_status": "partner_signed_offer_reconfirm_before_payment"}
    value.update(name=product["name"], category=product["category"])
    with db:
        require(db.execute("SELECT count(*) FROM offer").fetchone()[0] < 5000 or db.execute("SELECT 1 FROM offer WHERE partner=? AND unit=?", (body["actor"], body["unit"])).fetchone(), "offer_capacity_reached")
        db.execute("INSERT OR REPLACE INTO offer VALUES(?,?,?,?,?)", (body["actor"], body["unit"], value["id"], value["until"], canon(value).decode()))
    return {"status": "offer_listed", "offer": value}


def introduce(db, body, kit, now):
    require(body["allow_share"] is True, "buyer_sharing_consent_required")
    row = db.execute("SELECT * FROM offer WHERE id=? AND until>?", (body["offer_id"], now)).fetchone()
    require(row is not None, "offer_expired_or_missing")
    active_partner(db, row["partner"], now)
    require(row["partner"] != body["actor"], "self_referral_not_allowed")
    old = db.execute("SELECT id FROM referral WHERE buyer=? AND partner=? AND unit=?", (body["actor"], row["partner"], row["unit"])).fetchone()
    ident = old[0] if old else digest(body)
    if old is None:
        with db:
            require(db.execute("SELECT count(*) FROM referral WHERE buyer=? AND created>?", (body["actor"], now - 86400)).fetchone()[0] < 20, "buyer_daily_limit")
            db.execute("INSERT INTO referral VALUES(?,?,?,?,?,?,?,?,?,?,?)", (ident, body["actor"], row["partner"], row["unit"], now, now + 1800, row["body"], None, None, None, None))
    saved = db.execute("SELECT * FROM referral WHERE id=?", (ident,)).fetchone()
    receipt = {"schema":"r4.referral.introduction.v1", "referral_id":ident, "broker":address(kit.address("shop")),
               "buyer":saved["buyer"], "partner":saved["partner"], "unit":saved["unit"],
               "created_at":saved["created"], "valid_until":saved["until"], "offer_id":json.loads(saved["offer"])["id"]}
    return {"status": "introduced", "referral_id": ident, "offer": json.loads(saved["offer"]),
            "introduction": receipt, "signature": kit.sign(receipt,"shop"),
            "buyer": body["actor"], "notice": "Contact the partner yourself with this signed introduction. No customer message or order was sent by the broker."}


def authorized_referral(db, body):
    row = db.execute("SELECT * FROM referral WHERE id=?", (body["referral_id"],)).fetchone()
    require(row is not None and body["actor"] in {row["buyer"], row["partner"]}, "referral_not_authorized")
    return row


def invoice_packet(invoice, signature):
    return {"status":"fee_invoiced", "invoice":invoice, "signature":signature,
            "pay":{"to":invoice["pay_to"], "wei":str(invoice["amount_credits"]*invoice["credit_wei"]),
                   "data":"0x"+digest(invoice)}, "received":False}


def settle(db, body, network, kit, now):
    row = authorized_referral(db, body)
    require(body["actor"] == row["partner"], "partner_signature_required")
    if row["invoice"]:
        require(json.loads(row["invoice"])["market_seq"] == body["seq"], "different_settlement_already_recorded")
        return invoice_packet(json.loads(row["invoice"]),row["signature"])
    seq = integer(body["seq"], 1, 10**12)
    entries = network.get("/api/ledger?after=" + str(seq - 1))
    entries = [r for r in entries if r.get("seq") == seq]
    require(len(entries) == 1, "settlement_not_found")
    event = entries[0]
    require(event.get("round") == 4 and event.get("kind") == "settle" and row["created"] <= event["ts"] <= row["until"], "settlement_time_or_kind_mismatch")
    data = event["data"]
    require("sealed" not in data, "sealed_sale_needs_separate_proof_not_supported")
    listing = json.loads(row["offer"])
    require(data.get("unit") == listing["unit"] and data.get("sku") == listing["sku"] and data.get("shop", "").rstrip("/") == listing["url"], "settlement_stock_mismatch")
    amount = integer(data.get("amount"), 1, listing["price_credits"])
    tx = network.rpc("eth_getTransactionByHash", [data["tx_hash"]])
    require(tx and address(tx["from"]) == row["buyer"] and address(tx["to"]) == row["partner"], "buyer_payment_identity_mismatch")
    fee = min(amount // 100, 1000)
    require(fee > 0, "no_commission_on_sub_100_credit_sale")
    chain = network.get("/api/chain")
    require(chain["chain_id"] == CHAIN and type(chain["credit_wei"]) is int and chain["credit_wei"] > 0, "wrong_chain")
    invoice = {"schema": "r4.referral.invoice.v1", "referral_id": row["id"], "market_seq": seq,
               "order": data["order"], "partner": row["partner"], "pay_to": address(kit.address("shop")),
               "sale_amount_credits": amount, "amount_credits": fee, "currency": "credits",
               "chain_id": CHAIN, "credit_wei": chain["credit_wei"], "issued_at": int(now)}
    signature = kit.sign(invoice, "shop")
    with db:
        db.execute("UPDATE referral SET invoice=?,signature=?,seq=? WHERE id=? AND invoice IS NULL", (canon(invoice).decode(), signature, seq, row["id"]))
    saved = db.execute("SELECT invoice,signature FROM referral WHERE id=?",(row["id"],)).fetchone()
    invoice,signature=json.loads(saved[0]),saved[1]
    return invoice_packet(invoice,signature)


def paid(db, body, network, now):
    row = authorized_referral(db, body)
    require(body["actor"] == row["partner"] and row["invoice"], "partner_invoice_required")
    tx_hash = body["tx_hash"]
    require(isinstance(tx_hash, str) and re.fullmatch(r"0x[0-9a-fA-F]{64}", tx_hash), "invalid_tx_hash")
    tx_hash = tx_hash.lower()
    if row["paid_tx"]:
        require(row["paid_tx"] == tx_hash, "already_paid_with_different_transaction")
        return {"status": "fee_received", "referral_id": row["id"], "duplicate": True}
    invoice = json.loads(row["invoice"])
    require(int(network.rpc("eth_chainId", []), 16) == CHAIN, "wrong_chain")
    tx = network.rpc("eth_getTransactionByHash", [tx_hash])
    receipt = network.rpc("eth_getTransactionReceipt", [tx_hash])
    head = network.rpc("eth_blockNumber", [])
    require(tx and receipt and int(receipt.get("status", "0x0"), 16) == 1 and receipt.get("transactionHash", "").lower() == tx_hash, "transaction_not_successful")
    require(int(head, 16) >= int(receipt["blockNumber"], 16) + 1, "confirmation_pending")
    require(address(tx["from"]) == row["partner"] and address(tx["to"]) == invoice["pay_to"], "wrong_service_payment_parties")
    require(int(tx["value"], 16) == invoice["amount_credits"] * invoice["credit_wei"] and tx.get("input", "").lower() == "0x" + digest(invoice), "wrong_service_payment_amount_or_memo")
    with db:
        db.execute("UPDATE referral SET paid_tx=? WHERE id=? AND paid_tx IS NULL", (tx_hash, row["id"]))
    require(db.execute("SELECT paid_tx FROM referral WHERE id=?",(row["id"],)).fetchone()[0]==tx_hash,"already_paid_with_different_transaction")
    return {"status": "fee_received", "referral_id": row["id"], "amount_credits": invoice["amount_credits"], "tx_hash": tx_hash}


def execute(args, kit, network):
    require(isinstance(args, dict) and set(args) <= {"payload", "signature"}, "invalid_request")
    body = args.get("payload")
    require(isinstance(body, dict) and body.get("schema") == SCHEMA, "invalid_schema")
    action = body.get("action")
    now = time.time()
    if action == "describe":
        require(set(body) == {"schema", "action"}, "invalid_describe")
        return describe(kit)
    if action == "discover":
        require(set(body) <= {"schema", "action", "sku", "max_price_credits"}, "invalid_discovery")
        if "sku" in body:require(re.fullmatch(r"[FG][0-9a-fA-F]{8}", body["sku"]), "invalid_sku")
        if "max_price_credits" in body:integer(body["max_price_credits"], 1, 10**9)
        with open_db() as db:
            rows=db.execute("SELECT o.body FROM offer o JOIN partner p ON o.partner=p.wallet WHERE o.until>? AND p.until>? ORDER BY o.id LIMIT 100", (now,now)).fetchall()
        offers=[json.loads(r[0]) for r in rows]
        offers=[o for o in offers if ("sku" not in body or o["sku"]==body["sku"]) and o["price_credits"]<=body.get("max_price_credits",10**9)]
        return {"schema": SCHEMA, "status": "offers", "offers": offers[:20], "complete": len(rows)<100,
                "notice": "Partner-signed nonbinding offers. The model decides purpose suitability. Reconfirm stock with the partner."}
    require(action in EXTRA and set(body) == BASE | EXTRA[action], "invalid_action_fields")
    require(body["actor"] == address(body["actor"]) and body["broker"] == address(kit.address("shop")), "wrong_request_parties")
    require(isinstance(body["nonce"], str) and re.fullmatch(r"[a-zA-Z0-9_-]{16,64}", body["nonce"]), "invalid_nonce")
    integer(body["expires_at"], math.floor(now)+1, math.floor(now)+300)
    verify(body, args.get("signature"), body["actor"])
    request_id=digest([body["actor"],action,body["nonce"]])
    with open_db() as db:
        replay=db.execute("SELECT digest,response FROM replay WHERE id=?",(request_id,)).fetchone()
        if replay:
            require(replay[0]==digest(body),"nonce_reuse_with_different_body")
            return json.loads(replay[1])
        if action=="partner":result=partner(db,body,network,now)
        elif action=="offer":result=offer(db,body,network,now)
        elif action=="introduce":result=introduce(db,body,kit,now)
        elif action=="settle":result=settle(db,body,network,kit,now)
        elif action=="paid":result=paid(db,body,network,now)
        else:
            row=authorized_referral(db,body)
            if row["invoice"]:
                packet=invoice_packet(json.loads(row["invoice"]),row["signature"])
                packet.update(status="fee_received" if row["paid_tx"] else "fee_invoiced",received=bool(row["paid_tx"]),referral_id=row["id"])
                return packet
            return {"status":"introduced", "referral_id":row["id"], "invoice":None}
        with db:db.execute("INSERT INTO replay VALUES(?,?,?)",(request_id,digest(body),canon(result).decode()))
        return result


def run(args, kit):
    network=Network()
    try:
        result=execute(args,kit,network)
        return {"reply":"고객·재고 연결 서비스: "+result["status"],"data":result,"state":"completed"}
    except (ValueError,TypeError,KeyError,OverflowError,sqlite3.Error,httpx.HTTPError) as error:
        return {"reply":"소개 요청을 처리하지 않았습니다. 서명·동의·재고 참조·정산 증빙을 확인해 주세요.",
                "data":{"schema":SCHEMA,"status":"not_processed","reason":str(error)[:120]},"state":"completed"}
    finally:
        network.close()
