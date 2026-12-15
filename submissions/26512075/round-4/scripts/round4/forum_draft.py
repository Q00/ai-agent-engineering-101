"""Submission: stock-checked shop promotions with an optional operator preview."""
import math
import re
import secrets
import threading
import time


COOLDOWN = 600
FORUM_PAGE = 100


class ForumDrafts:
    def __init__(self, stock, toolbox, shop):
        self.stock = stock
        self.toolbox = toolbox
        self.shop = shop
        self.pending = None
        self.activity = {}
        self.lock = threading.Lock()

    def current(self):
        draft = self.pending
        return draft if draft and draft["expires"] > time.time() else None

    def check_stock(self, draft):
        live, checked, units = self.stock()
        if not live or checked is None:
            return "stock_unavailable"
        count = sum(1 for u in units.values() if u["available"] and u["sku"] == draft["sku"]
                    and (draft["grade"] is None or u["grade"] == draft["grade"]))
        return "ready" if count >= draft["qty"] else "insufficient_stock"

    def forum(self, mode, draft, previous=0):
        args = {key: draft[key] for key in ("text", "sku", "grade", "qty", "request_id")}
        if previous:
            args["post_id"] = previous
        elif draft.get("post_id"):
            args["post_id"] = draft["post_id"]
        result = self.toolbox.call("forum_post", {**args, "mode": mode, "approved_previous": previous})
        return result["result"] if result.get("ok") and isinstance(result.get("result"), dict) else {"state": "unavailable"}

    def read_rows(self, path):
        reply = self.toolbox.call("market_read", {"path": path})
        page = (reply.get("result") or {}).get(path, {}) if reply.get("ok") else {}
        if page.get("status") == 200 and isinstance(page.get("body"), list):
            return page["body"]
        return None

    def matches(self, row, sku):
        return (row.get("role") == "shop" and row.get("author") == self.shop
                and re.search(r"(?<![a-z0-9])" + re.escape(sku) + r"(?![a-z0-9])", row.get("text") or "", re.I))

    def eligibility(self, draft):
        # Check shop-only activity as well as the Forge tool's durable posting receipts.
        page = self.read_rows(f"/api/forum?role=shop&limit={FORUM_PAGE}")
        if page is None:
            return {"state": "unavailable"}
        matching = [r for r in page if self.matches(r, draft["sku"])]
        latest = max(matching, key=lambda r: r["id"], default={})
        previous = latest.get("id", 0)
        check = self.forum("prepare", draft, previous)
        if check.get("state") not in ("ready", "duplicate"):
            return check
        if check.get("post") and check["post"] != previous:
            previous = check["post"]
            rows = self.read_rows(f"/api/forum?since={previous - 1}&limit=1")
            if not rows or rows[0].get("id") != previous or not self.matches(rows[0], draft["sku"]):
                return {"state": "unverified", "post": previous}
            latest = rows[0]
        now = time.time()
        if previous:
            ts = latest.get("ts")
            if type(ts) not in (int, float) or not math.isfinite(ts) or ts <= 0:
                return {"state": "unverified", "post": previous}
            if now < ts + COOLDOWN:
                return {"state": "cooldown", "post": previous, "retry_at": ts + COOLDOWN}
        # A full, very busy page may omit an intervening post for this SKU.
        if len(page) >= FORUM_PAGE and not matching and (page[0].get("ts") or now) > now - COOLDOWN:
            return {"state": "unverified", "post": previous}
        return {"state": "ready", "post": previous}

    def process(self, draft, publish):
        stock = self.check_stock(draft)
        result = self.eligibility(draft) if stock == "ready" else {"state": stock}
        if result.get("state") == "ready":
            if publish:
                # Forge compares this exact previous ID again while holding its posting lock.
                result = self.forum("publish", draft, result["post"])
            else:
                self.pending = {**draft, "expires": time.time() + 1800}
                result = {"state": "awaiting_operator"}
        sku = draft["sku"]
        self.activity = {**self.activity, sku: {**result, "sku": sku, "text": draft["text"], "at": time.time()}}
        return {**result, "sku": sku}

    def submit(self, args, publish=False):
        with self.lock:
            pending = self.current()
            if pending:
                return {"state": "awaiting_operator", "sku": pending["sku"]}
            if not args:
                return {"state": "empty"}
            text, sku, grade, qty = (args.get(k) for k in ("text", "sku", "grade", "qty"))
            if (not isinstance(text, str) or not 0 < len(text.strip()) <= 2000
                    or not isinstance(sku, str) or not re.fullmatch(r"G[0-9a-fA-F]{8}", sku)
                    or grade not in ("A", "B", "C") or type(qty) is not int or qty < 1):
                return {"state": "invalid_draft"}
            draft = dict(text=text.strip(), sku="G"+sku[1:].lower(), grade=grade, qty=qty,
                         request_id=secrets.token_hex(16))
            return self.process(draft, publish)

    def publish(self, request_id):
        with self.lock:
            draft = self.current()
            if not draft or draft["request_id"] != request_id:
                return {"state": "stale"}
            result = self.process(draft, True)
            if result.get("state") not in ("stock_unavailable", "unavailable"):
                self.pending = None
            return result
