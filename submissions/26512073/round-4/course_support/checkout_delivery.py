"""Transport signed checkouts unchanged; this module never creates or pays for one."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading

import market_kit as mk


class CheckoutDelivery:
    def __init__(self, root, address):
        self.path = Path(root) / ".kit" / "checkout-delivery.json"
        self.address = address
        self.lock = threading.RLock()
        self.records = {}
        if self.path.exists():
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if saved.get("version") != 1 or not isinstance(saved.get("records"), dict):
                raise ValueError("invalid checkout delivery store; preserve and inspect it")
            self.records = saved["records"]
            for ref, token in self.records.items():
                if self.reference(token) != ref or mk.jwt_payload(token, address) is None:
                    raise ValueError("checkout delivery store failed signature validation")

    @staticmethod
    def reference(token):
        if not isinstance(token, str):
            raise ValueError("checkout token must be text")
        return "co-" + hashlib.sha256(token.encode("ascii")).hexdigest()[:24]

    def remember(self, token):
        if not isinstance(token, str) or len(token) > 32768:
            raise ValueError("invalid signed checkout")
        payload = mk.jwt_payload(token, self.address)
        if not isinstance(payload, dict) or not payload.get("unit") or not payload.get("item"):
            raise ValueError("checkout signature or unit is invalid")
        if type(payload.get("price")) is not int or payload["price"] <= 0:
            raise ValueError("invalid signed checkout price")
        ref = self.reference(token)
        with self.lock:
            if ref not in self.records:
                updated = dict(self.records, **{ref: token})
                self.path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as stream:
                        json.dump({"version": 1, "records": updated}, stream)
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(tmp, self.path)
                finally:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                self.records = updated
        return {"checkout_ref": ref, "sku": payload["item"], "unit": payload["unit"],
                "price": payload["price"]}

    def for_model(self, value, strict=True):
        """Replace opaque signed bytes with a short reference in model observations."""
        if isinstance(value, list):
            return [self.for_model(v, strict) for v in value]
        if not isinstance(value, dict):
            return value
        result = {k: self.for_model(v, strict) for k, v in value.items() if k != "checkout_jwt"}
        if "checkout_jwt" in value:
            try:
                result.update(self.remember(value["checkout_jwt"]))
            except ValueError:
                if strict:
                    raise
                result["checkout_delivery_error"] = "not verified as this shop's signed checkout"
        elif "checkout_ref" in result and (not isinstance(result["checkout_ref"], str)
                                          or self.records.get(result["checkout_ref"]) is None):
            if strict:
                raise ValueError("unknown checkout_ref from tool; return the signed checkout_jwt so the harness can store it")
            result.pop("checkout_ref", None)
            result["checkout_delivery_error"] = "unknown checkout reference"
        return result

    def outgoing(self, data, shop_url, checkout_ref=None, trusted_tool=False):
        if data is None and checkout_ref is None:
            return None
        if data is None:
            data = {}
        if not isinstance(data, dict):
            if checkout_ref is not None:
                raise ValueError("checkout data must be an object")
            return data
        data = dict(data)
        ref = checkout_ref or data.pop("checkout_ref", None)
        token = data.get("checkout_jwt")
        if token is not None:
            if trusted_tool:
                remembered = self.remember(token)["checkout_ref"]
            else:
                remembered = self.reference(token)
                if self.records.get(remembered) != token:
                    raise ValueError("do not retype signed tokens; send the stored checkout_ref")
            if ref is not None and ref != remembered:
                raise ValueError("checkout reference and token disagree")
            ref = remembered
        if ref is None:
            return data
        with self.lock:
            token = self.records.get(ref)
        if token is None:
            raise ValueError("unknown checkout_ref; use one returned by a verified tool")
        payload = mk.jwt_payload(token, self.address)
        if not payload or (shop_url is not None and payload.get("shop_url") != shop_url):
            raise ValueError("checkout is invalid or uses an old tunnel; reconcile it before reissuing")
        for key, expected in (("price", payload["price"]), ("sku", payload["item"]), ("unit", payload["unit"])):
            if key in data and data[key] != expected:
                raise ValueError(f"{key} disagrees with the signed checkout")
        data["checkout_jwt"] = token
        return data

    def for_tool(self, args):
        """Resolve references for payment-verification tools without model copying."""
        if isinstance(args, list):
            return [self.for_tool(v) for v in args]
        if not isinstance(args, dict):
            return args
        result = {k: self.for_tool(v) for k, v in args.items()}
        if "checkout_ref" in result or "checkout_jwt" in result:
            return self.outgoing(result, shop_url=None)
        return result

    def summary(self):
        """References are delivery evidence, not proof of payment, holds, or settlement."""
        with self.lock:
            items = list(self.records.items())[-12:]
        return [{"checkout_ref": ref, "unit": p.get("unit"), "sku": p.get("item"), "price": p.get("price")}
                for ref, token in items if (p := mk.jwt_payload(token, self.address))]
