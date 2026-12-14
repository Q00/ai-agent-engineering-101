"""Coordinate one waiting customer at a time. No signing or payment functions."""
import json
import time


def supply_limits(args, now):
    """Reduce only. Preserve all operator exclusions and the separate v5 policy gate."""
    values = dict(args)
    skip = values.get("exclude_skus", [])
    qty = values.get("qty_override", {})
    if not isinstance(skip, list) or not isinstance(qty, dict):
        return values  # v5 rejects these
    # Avoid replenishing high-carry clearance items while they are being sold.
    values["exclude_skus"] = skip + [k for k in ("G831b99a0", "Gee8c9d75") if k not in skip]
    # Limited 24-hour spoilage trial. Never increase an existing target.
    if now < 1797181200:
        caps = dict(qty)
        for sku in ("G5c96ee78", "G5e1cf31d"):
            if len(caps) < 12 and (sku not in caps or type(caps[sku]) is int and 1 <= caps[sku] <= 3):
                caps[sku] = 1
        values["qty_override"] = caps
    return values


def checkout_args(args):
    args = dict(args)
    if "agreed_price" in args:
        agreed = args.pop("agreed_price")
        if type(agreed) is not int or agreed < 1 or ("price" in args and args["price"] != agreed):
            raise ValueError("invalid or conflicting price")
        args["price"] = agreed
    return args


def finish_issued(mind, event, args, result, data, ref):
    """Return only the issuer's exact answer through Mind.reply's existing checks."""
    if (not isinstance(result.get("reply"), str) or not result["reply"]
            or result.get("state") != "input_required"
            or not event.claim or not event.task
            or args.get("sku") != data.get("sku")
            or args.get("grade") != data.get("grade")
            or args.get("quantity", 1) != 1
            or data.get("price") != args.get("price", data.get("price"))
            or not event.reply_by or event.reply_by <= time.monotonic()
            or event.done.is_set()):
        return None
    return mind.reply({"to": event.id, "checkout_ref": ref, "text": result["reply"],
                       "state": result["state"]})


def outcome(name, output):
    if name != "supply_batch" or not isinstance(output, dict):
        return {}
    fields = ("ok", "blocked", "confirmed_total_credits", "uncertain_total_credits")
    detail = output.get("result")
    if not isinstance(detail, dict):
        return {}
    return {"outcome": {"ok": output.get("ok") is True,
                         "result": {k: detail[k] for k in fields if k in detail}}}


def menu(root, output, buyer=None, ctx=None):
    """V16 identifies matching products. V90 snapshot determines the public quote."""
    if not isinstance(output, dict) or not output.get("ok"):
        return output
    for attempt in range(2):
        try:
            from onj_stock import get, refresh_once
            directory = root / "app/market-control"
            cat = get(directory / "shop_catalog.json")
            if cat.get("source") != "authenticated_inventory" or not 0 <= time.time()-cat["generated_at"] <= 65:
                raise ValueError("inventory refresh required")
            regular = bool(buyer and int(get(directory/"regular_buyers.json", {}).get(buyer, 0)) >= 1)
            prices = {(r["sku"], r["grade"]): r for r in cat["rows"] if r["available_quantity"] > 0}
            def clean(row):
                key = row.get("sku"), row.get("grade")
                matched = prices.get(key)
                if not matched:
                    return None
                price = matched.get("regular_price") if regular else matched["sell_price"]
                if type(price) is not int or price <= 0:
                    return None
                return dict(sku=key[0], grade=key[1], name=matched["name"], price=price,
                            sell_price=price, hours_left=matched["min_hours_left"],
                            available_quantity=matched["available_quantity"], size=str(row.get("size") or "")[:80])
            def compact(rows):
                out = {}
                for item in rows:
                    v = clean(item)
                    if v:
                        out[(v["sku"], v["grade"])] = v
                return list(out.values())
            result = output["result"]
            if result.get("ok") is not True:
                return output
            items = result["items"]
            if any("items" in x for x in items):
                adjusted = []
                for x in items:
                    found = compact(x["items"])
                    if x["items"] and not found:
                        raise ValueError("inventory changed")
                    n = sum(v["available_quantity"] for v in found)
                    adjusted.append(dict(query=x["query"], items=found, available_quantity=n,
                                         status=x.get("status"), requested_quantity=x.get("requested_quantity", 1)))
            else:
                adjusted = compact(items)
                if items and not adjusted:
                    raise ValueError("inventory changed")
            return dict(output, result=dict(ok=True, items=adjusted, regular=regular,
                                            pricing="sales_handler v90", observed_at=cat["generated_at"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            if attempt == 0 and ctx and refresh_once(root, ctx):
                continue
            return {"ok": False, "error": "재고와 가격 대조가 지연됩니다. 가격을 확정하거나 발급하지 말고 재확인을 안내하세요."}
