"""Official market adapter for quotes, wallet calls, and confirmation recovery."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import sqlite3
import time

import httpx

from .assortment import assortment_plan, fill_open_window
from .competition import RETAIL_SNAPSHOT_SECONDS, current_retail_prices
from . import live
from .direct_checkout import LOYAL_BPS, sellable_prices
from .negotiation_bridge import local_direct_market, prepare_store
from .opportunity import recent_unfilled_requests
from .policy import Market
from .supply_payment import (
    begin_supply_transfer, pending_deliveries, reconcile_deliveries, record_supply_delivery, resume_supply,
)


READ_PATHS = {"catalog": "/api/catalog", "demand": "/api/demand", "restock": "/api/restock",
              "prices": "/api/supply-prices", "inventory": "/api/inventory"}
PLANNING_PATHS = ("/api/catalog", "/api/shops", "/api/ledger?after=-500", "/api/forum?role=buyer&limit=100")


VISIBLE_CHARS = 160
CLOSING = " · 물어보면 첫 답에 결제서"


def special_use(text):
    return re.search(r"교정장치|반려견|애견|유아용|업소용", text or "")


def short_label(name):
    """"한계란 난각번호 1번 계란 무항생제 유정란 20구" -> "계란 20구": the product word customers use and its size."""
    from . import lexicon
    from .direct_checkout import PRODUCT_ALIASES
    clean = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", name or "")
    tokens = re.findall(r"[가-힣A-Za-z]+", clean)
    # 12/3: a toothbrush holder ("칫솔꽂이 … 칫솔걸이 치약 면도기") was posted as "칫솔 5구"/"치약 5구" and a bin set
    # ("휴지통세트 13L") as "휴지 13L"; customers came for toothbrushes, toothpaste and tissues. Only a word the name
    # really names is a label; otherwise the product's own compound word is.
    terms = [t for t in lexicon.terms_in(clean) if lexicon.names_product(clean, t)]
    accessory = next((t for t in tokens if lexicon.ACCESSORY.search(t)), None)
    preferred = [t for t in terms if t in lexicon.PROMISABLE or t in PRODUCT_ALIASES]
    if accessory:
        word = accessory
    elif preferred or terms:
        word = (preferred or sorted(terms, key=len, reverse=True))[0]
        if not preferred or special_use(clean):
            whole = next((t for t in tokens if word in t and t != word and len(t) <= len(word) + 4), None)
            word = whole or word                               # "버블치약", not "치약"
    else:
        inside = [t for t in tokens if any(term in t for term in lexicon.terms_in(t))]
        word = inside[0] if inside else " ".join(clean.split()[:2])        # "휴지통세트"
    special = special_use(clean)
    if special and special.group(0) not in word:
        word = f"{special.group(0)}용 {word}"
    size = re.search(r"(\d+(?:\.\d+)?\s*(?:kg|g|ml|l|구|롤|개입|T))(?![a-z])", clean, re.I)
    return f"{word} {size.group(1).replace(' ', '')}" if size else word


NOTICE_MODES = {"stock": "지금 재고", "new": "새로 들어온 것", "deal": "기한 임박 특가", "popular": "요즘 잘 나가는 것",
                "clearance": "처분 특가(원가 이하)"}


CLEARANCE_LEAD_SALES = 5           # market sales in 24 h for an unsold stale unit to lead the clearance notice


def notice_skus(mode, rows, now):
    """SKUs for a notice format, best first: arrivals of the last 3 h, units under a day to expiry or a day on the
    shelf (priced lower), or what we sold most in 24 h."""
    from .direct_checkout import unit_age
    if mode == "new":
        fresh = sorted((unit_age(row, now), row["sku"]) for row in rows if unit_age(row, now) < 3 * 3600)
        return list(dict.fromkeys(sku for _, sku in fresh))
    if mode == "deal":
        due = sorted(((row.get("expires_at") or 4_102_444_800), row["sku"]) for row in rows
                     if (type(row.get("expires_at")) in (int, float) and row["expires_at"] - now < 24 * 3600)
                     or unit_age(row, now) >= 24 * 3600)
        return list(dict.fromkeys(sku for _, sku in due))
    if mode == "clearance":
        # 12/3: ~140k of stock nobody asked for (sneakers 45 h, spaghetti 9 days, a bin set, a toothbrush holder) is
        # priced at liquidation only when someone asks; this list puts those prices where households read
        # 12/7: oldest-first kept the head on stock no shop sells (늘보리, 오징어볼, 칫솔꽂이; 80 posts a day, no sale)
        # while 총각김치 (101 market sales a day), 요거트 and 연두부 sat unlisted under the market price. Now the stale
        # units the market buys lead, by the market's pace (demand model v2); units it never buys stay off the
        # notice and keep their liquidation price for whoever asks. Without demand data, oldest first as before.
        from .direct_checkout import stale_age
        # Lead: units the market clearly buys (5+ sales in 24 h) that we sold none of (요거트, 연두부, 된장 sat behind
        # 고등어 and 생수, which still sell to us); 늘보리 (3 a day) does not jump ahead of 총각김치.
        demand, ours = live.sku_demand(), live.own_sold()
        pace = lambda sku: (demand.get(sku) or {}).get("sales_h") or 0
        stuck = lambda sku: not ours.get(sku) and ((demand.get(sku) or {}).get("sales_24h") or 0) >= CLEARANCE_LEAD_SALES
        old = sorted(((not stuck(row["sku"]), -pace(row["sku"]), -unit_age(row, now), row["sku"]) for row in rows
                      if unit_age(row, now) >= stale_age() and (not demand or pace(row["sku"]) > 0)))
        return list(dict.fromkeys(sku for *_, sku in old))
    if mode == "popular":
        sold = live.own_sold()
        held = {row["sku"] for row in rows}
        return [sku for sku, _ in sorted(sold.items(), key=lambda kv: -kv[1]) if sku in held]
    return []


class WholesaleMarket:
    def __init__(self, kit):
        self.kit = kit
        self.base = kit.market.rstrip("/")

    def request(self, path, *, payload=None, authenticated=False, timeout=8):
        headers = {"accept": "application/json"}
        if authenticated:
            headers["authorization"] = "Bearer " + self.kit.token("shop")
        url = self.base + path
        try:
            if payload is None:
                response = httpx.get(url, headers=headers, timeout=timeout)
            else:
                response = httpx.post(url, headers=headers, json=payload, timeout=timeout)
        except httpx.HTTPError as error:
            return {"ok": False, "status": None, "error": type(error).__name__, "path": path}
        try:
            body = response.json()
        except ValueError:
            return {"ok": False, "status": response.status_code, "error": "invalid_response", "path": path}
        return {"ok": response.is_success, "status": response.status_code, "body": body}

    def plan(self, store=None):
        with ThreadPoolExecutor(max_workers=4) as reads:
            planning = [reads.submit(self.request, path) for path in PLANNING_PATHS]
            own_stock = reads.submit(self.inventory) if store is not None else None
            chain = reads.submit(self.request, "/api/chain") if store is not None else None
            results = [item.result() for item in planning]
            native = own_stock.result() if own_stock is not None else None
            rules = chain.result().get("body") if chain is not None else None
        data = []
        for path, result in zip(PLANNING_PATHS, results):
            if not result["ok"]:
                return {**result, "path": path}
            data.append(result["body"])
        now = int(time.time())
        inquiries = recent_unfilled_requests(store, "4", now) if store is not None else ()
        quoted_units = self.offerable_stock(store, native, rules, now) if native is not None else None
        surge = native.get("surge") if native else None
        plan = assortment_plan(catalog=data[0], shops=data[1], ledger=data[2], posts=data[3],
                               own_shop=self.kit.name, now=now, inquiries=inquiries, sellable_units=quoted_units,
                               surge=surge if isinstance(surge, list) else ())
        return {"ok": True, "candidates": plan}

    def quote(self, sku, quantity):
        requested = int(time.time())
        response = self.request("/api/supply", payload={"sku": sku, "qty": quantity}, authenticated=True)
        body = response.get("body")
        return {**response, "ok": response["status"] == 402 and isinstance(body, dict) and bool(body.get("quote")),
                "observed_at": requested}

    def inventory(self):
        response = self.request("/api/inventory", authenticated=True)
        body = response.get("body")
        return body if response["ok"] and isinstance(body, dict) and body.get("round") == 4 else None

    def offerable_stock(self, store, inventory, rules, now, skus=None):
        normalized = local_direct_market({"inventory": inventory, "chain": rules, "observed_at": now})
        if normalized is None or not isinstance(inventory.get("units"), list):
            return None
        if skus is None:
            skus = {u["sku"] for u in inventory["units"] if isinstance(u, dict) and isinstance(u.get("sku"), str)}
        market = Market(**normalized)
        store.expire_unsigned(now)
        units = []
        for sku in sorted(skus):
            options, _ = sellable_prices(store, market, inventory=inventory, observed_at=now, now=now, sku=sku)
            units.extend(row for _, row, _, _ in options)
        return units

    def public_offer(self, args, store):
        sku, grade, budget = (args.get(key) for key in ("sku", "grade", "budget"))
        thread = args.get("thread")
        if (not isinstance(sku, str) or not sku.isalnum() or grade not in (None, "A", "B", "C")
                or budget is not None and (type(budget) is not int or budget <= 0)):
            return {"action": "invalid_offer_request"}
        chain = self.request("/api/chain")
        inventory = self.inventory()
        now = int(time.time())
        normalized = local_direct_market({"inventory": inventory, "chain": chain.get("body"), "observed_at": now})
        if normalized is None or not chain["ok"]:
            return {"action": "unverified_inventory"}
        store.expire_unsigned(now)
        quotes, _ = sellable_prices(store, Market(**normalized), inventory=inventory, observed_at=now, now=now,
                                   sku=sku, grade=grade, budget=budget)
        if not quotes:
            listed = [row for row in inventory.get("units", []) if isinstance(row, dict) and row.get("sku") == sku]
            reserved = set(store.reserved_units(tuple(row["unit"] for row in listed if isinstance(row.get("unit"), str))))
            available = [row for row in listed if isinstance(row.get("unit"), str) and row["unit"] not in reserved
                         and (row.get("expires_at") is None or type(row["expires_at"]) in (int, float)
                              and row["expires_at"] > now)]
            retail = current_retail_prices(store, "4", now, market=Market(**normalized), rows=available)
            evidence = store.memory("4", "public_retail_evidence", now, RETAIL_SNAPSHOT_SECONDS, limit=1)
            status = "stock_unavailable"
            if available:
                status = "price_or_buyer_terms"
                if all(row["unit"] in retail and retail[row["unit"]]["price"] is None for row in available):
                    status = "above_market_price_ceiling" if evidence else "retail_evidence_stale"
            if type(thread) is int and thread > 0:
                store.observe("4", "forum_offer_rejected", f"{thread}:{now}", now, now, {"thread": thread})
            return {"action": "no_matching_offer", "sku": sku, "listed_units": len(listed),
                    "available_grades": sorted({row["grade"] for row in available if row.get("grade") in ("A", "B", "C")}),
                    "reason": status}
        price, unit, _, _ = min(quotes, key=lambda row: row[0])
        offer = {"action": "quote_available", "sku": sku, "grade": unit["grade"], "price": price,
                 "name": unit.get("name") or sku, "expires_at": unit.get("expires_at"), "observed_at": now}
        if budget is None:
            store.observe("4", f"public_offer:{sku.casefold()}:{price}", f"{now}:{unit['grade']}",
                          now, now, {"grade": unit["grade"]})
        return offer

    def price_list(self, args, store, *, limit=8):
        """A ready-to-post root notice listing up to 8 in-stock items, each at the price public_offer returns now
        (which records it, so forum_ops accepts the list). Requested SKUs first, then the rest of the shelf."""
        wanted = [sku for sku in args.get("skus") or () if isinstance(sku, str) and sku.isalnum()]
        inventory = self.inventory()
        rows = [row for row in (inventory.get("units", []) if isinstance(inventory, dict) else ())
                if isinstance(row, dict) and isinstance(row.get("sku"), str)]
        held = list(dict.fromkeys(row["sku"] for row in rows))
        now = int(time.time())
        # 12/2: leaders rotate "new arrivals", "ending soon" and "selling now" posts; the same list every time reads
        # as one post. A mode with too few items falls back to the whole shelf.
        mode = args.get("mode") if args.get("mode") in NOTICE_MODES else "stock"
        picked = notice_skus(mode, rows, now)
        if len(picked) >= 2:
            wanted, held = [*picked], [sku for sku in held if sku in picked]
        else:
            mode = "stock"
        # after the requested items, the shelf by the market's pace (demand model v2); stock nobody in the market
        # bought in 24 h (12/2: a 33,596-credit pair of sneakers) does not take a list slot
        demand = live.sku_demand()
        pace = lambda sku: (demand.get(sku) or {}).get("sales_h") or 0
        rest = sorted((sku for sku in held if sku not in wanted
                       and (not demand or (demand.get(sku) or {}).get("sales_24h"))), key=lambda sku: -pace(sku))
        order = [sku for sku in dict.fromkeys([*wanted, *rest]) if sku in held]
        items = []
        for sku in order:
            if len(items) >= limit:
                break
            offer = self.public_offer({"sku": sku}, store)
            if offer.get("action") == "quote_available":
                items.append(offer)
        if len(items) < 2:
            return {"action": "too_few_items", "items": len(items)}
        # 12/2: the official household reads the 10 newest shop posts and only their first 160 characters
        # (house/customer.py pile("shop", 10, 160)). The head is for people: short names, grade, price, as many
        # items as fit. The SKU codes with the same prices follow after 160 characters, where only forum_ops'
        # price check reads them.
        head = f"[{self.kit.name}] {NOTICE_MODES[mode]}: "
        shown = []
        for offer in items:
            piece = f"{short_label(offer['name'])} {offer['grade']} {offer['price']:,}원"
            if len(head) + len(" · ".join([*shown, piece])) > VISIBLE_CHARS - len(CLOSING):
                break
            shown.append(piece)
        listed = items[:len(shown)]
        visible = head + " · ".join(shown) + CLOSING
        codes = " ".join(f"{offer['sku']} {offer['price']:,} credits" for offer in listed)
        text = visible + " " * max(1, VISIBLE_CHARS - len(visible) + 1) + f"(확인코드 {codes}. 가격은 조회 시점.)"
        return {"action": "ready", "text": text[:2000], "items": len(listed), "mode": mode}

    def confirm(self, store, operation, confirmation):
        response = self.request("/api/supply", payload=confirmation, authenticated=True, timeout=20)
        body = response.get("body")
        if response["ok"]:
            if not isinstance(body, dict) or type(body.get("total")) is not int:
                return {**response, "ok": False, "error": "invalid_delivery_receipt"}
            record_supply_delivery(store, operation_id=operation, shop=self.kit.name,
                                   tx_hash=confirmation["tx_hash"], total=body["total"], verified_at=int(time.time()))
        return {**response, "operation_id": operation, "confirmation": confirmation}

    def pay(self, store, envelope):
        if (not isinstance(envelope, dict) or envelope.get("status") != 402
                or not isinstance(envelope.get("body"), dict) or type(envelope.get("observed_at")) is not int):
            return {"ok": False, "error": "invalid_quote_envelope"}
        body = envelope["body"]
        operation = f"supply:{body.get('quote')}"
        state = store.operation_status(operation)
        if state == "settled":
            return {"ok": False, "result": {"action": "settled", "operation_id": operation}}
        if state == "pending":
            confirmation = resume_supply(store, operation, self.kit.name, int(time.time()))
            if confirmation:
                return self.confirm(store, operation, confirmation)
            return {"ok": False, "result": {"action": "transfer_hash_unknown"}, "operation_id": operation}
        if Path(".runtime/wholesale_ops/pending.json").exists():
            return {"ok": False, "error": "legacy_pending_requires_ledger_reconciliation"}
        chain = self.request("/api/chain")
        if not chain["ok"] or not isinstance(chain["body"], dict) or chain["body"].get("from_round") != 4:
            return {"ok": False, "error": "chain_unavailable", "status": chain["status"]}
        rules = chain["body"]
        unit = int(rules["credit_wei"])
        result = begin_supply_transfer(
            store, body, shop=self.kit.name, now=int(time.time()), observed_at=envelope["observed_at"],
            pay=lambda to, wei, digest: self.kit.pay(to, wei, digest, role="shop"), p95_seconds=30,
            expected_to=rules["market_address"], max_wei=50_000 * unit, credit_wei=unit,
        )
        if result["action"] not in {"confirm", "await_receipt"}:
            return {"ok": False, "result": result}
        receipt = self.confirm(store, result["operation_id"], result["confirmation"])
        if not receipt["ok"] and result["action"] == "await_receipt":
            receipt["result"] = {"action": "await_receipt"}
        return receipt

    def recover(self, store, operation):
        now = int(time.time())
        report = {"action": "pending_supply", "operation_id": operation}
        confirmation = resume_supply(store, operation, self.kit.name, now)
        if not confirmation:
            return {**report, "reason": "transfer_hash_unknown"}
        if not store.claim_work("4", "restock", f"confirm:{self.kit.name}:{operation}", now, 30):
            return {**report, "reason": "confirmation_recently_requested"}
        prior = store.observation("4", "supply_confirmation_terminal", operation, now)
        status = prior["status"] if prior else self.confirm(store, operation, confirmation)["status"]
        if status in (404, 409):
            if not prior:
                store.observe("4", "supply_confirmation_terminal", operation, now, now, {"status": status})
            ledger = self.request("/api/ledger?after=-500")
            if ledger["ok"] and isinstance(ledger["body"], list):
                reconcile_deliveries(store, self.kit.name, pending_deliveries(store, self.kit.name), ledger["body"])
        if store.operation_status(operation) == "settled":
            return {"action": "supply_reconciled", "operation_id": operation}
        reason = "quote_unavailable" if status == 404 else "confirmation_not_verified"
        return {**report, "reason": reason, "status": status}


def run(args, kit):
    market = WholesaleMarket(kit)
    operation = args.get("op")
    try:
        if operation in READ_PATHS:
            return market.request(READ_PATHS[operation], authenticated=operation == "inventory")
        if operation == "assortment":
            return market.plan(prepare_store())
        if operation == "public_offer":
            return market.public_offer(args, prepare_store())
        if operation == "price_list":
            return market.price_list(args, prepare_store())
        if operation == "lexicon_refresh":
            # product-vocabulary upkeep: the model desk proposes synonyms, lexicon_learn keeps the valid ones
            from .lexicon_learn import refresh
            return refresh(kit)
        if operation == "quote":
            return market.quote(args.get("sku"), args.get("qty"))
        if operation == "pay":
            return market.pay(prepare_store(), args.get("quote"))
        if operation == "reconcile_supply":
            store = prepare_store()
            pending = store.pending_supply_operation("4", kit.name)
            return market.recover(store, pending) if pending else {"action": "no_pending_supply"}
        if operation == "fill_assortment":
            expected = args.get("opens_at")
            if expected is not None and (type(expected) is not int or expected <= 0):
                return {"action": "invalid_restock_window"}
            store = prepare_store()
            outcome = fill_open_window(
                lambda: market.plan(store), store, shop=kit.name, expected_open=expected,
                window=lambda: market.request("/api/restock").get("body"),
                quote=market.quote, pay=lambda envelope: market.pay(store, envelope),
                inventory=market.inventory,
                chain=lambda: market.request("/api/chain").get("body"),
                reconcile=lambda pending: market.recover(store, pending),
                offerable_stock=lambda inventory, rules, now, skus: market.offerable_stock(
                    store, inventory, rules, now, skus),
            )
            if expected is not None and outcome["action"] != "closed":
                now = int(time.time())
                try:
                    store.observe("4", "restock_outcome", f"{kit.name}:{expected}:{now}:{outcome['action']}",
                                  now, now, {"opens_at": expected, "action": outcome["action"],
                                             "arrivals": len(outcome.get("arrivals", [])),
                                             "checked": len(outcome.get("checked", [])), "status": outcome.get("status")})
                except sqlite3.OperationalError:
                    pass
            return outcome
        return {"ok": False, "error": "invalid_op"}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, OSError) as error:
        return {"ok": False, "error": type(error).__name__, "op": operation}
