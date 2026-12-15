"""Generate a complete, stock-reconciled regular forum summary."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import re

KST = timezone(timedelta(hours=9))
TITLE = "온종일마트 현재 재고 목록"
WARRANTY = "보증 조건은 매장에 오셔서 확인해 주세요."
CLEARANCE = re.compile(r"마감\s*특가|떨이")
MONEY = re.compile(r"[₩￦]|\d[\d,.]*\s*(?:만|천|백)?\s*(?:원(?!산)|크레딧)")
SKU = re.compile(r"G[0-9a-f]{8}", re.I)


def regular_drafts(catalog, stock, header, closing, safe, label, icons, now, limit=900, *, notices=None):
    groups, products = defaultdict(list), {}
    for row in catalog["rows"]:
        sku, group, name = (row[k] for k in ("sku", "group", "name"))
        qty, available = row["quantity"], row["available_quantity"]
        if (not SKU.fullmatch(sku) or not isinstance(group, str) or not isinstance(name, str)
                or type(qty) is not int or type(available) is not int or not 0 <= available <= qty):
            raise ValueError("invalid catalog row")
        p = products.setdefault(sku, [group, name, row["spec"], 0, 0])
        if p[:3] != [group, name, row["spec"]]:
            raise ValueError("inconsistent catalog SKU")
        p[3] += qty
        p[4] += available
    if (not isinstance(stock, dict) or any(
            not SKU.fullmatch(s) or type(q) is not int or q < 0 for s, q in stock.items())):
        raise ValueError("invalid public stock")
    if {s: q for s, (_, _, _, q, _) in products.items() if q} != {s: q for s, q in stock.items() if q}:
        raise ValueError("catalog is not yet reconciled to public stock")

    def clean(value):
        return (value and safe(value) and not re.search(r"보증|https?://", value)
                and not MONEY.search(value) and not CLEARANCE.search(value))

    manifest, names = {}, {}
    for sku, (group, name, specs, qty, available) in products.items():
        if not available:
            continue
        group = group if clean(group) and len(group) <= 24 else "기타"
        name = label(sku, name, specs)
        names[sku] = name if clean(name) else sku
        groups[group].append((sku, available))
        manifest[sku] = qty
    if not manifest:
        raise ValueError("no available stock")

    check_at = datetime.fromtimestamp(now - now % 900, KST).strftime("%m/%d %H:%M")
    for width in (64, 32, 22, 14, 9):
        shown = {sku: name if len(name) <= width else f"{name[:max(0, width-10)].strip()} {sku}".strip()
                 for sku, name in names.items()}
        lines = [f"{icons.get(group, '📦')} {group}: " + ", ".join(
            f"{shown[sku]} {qty}개" for sku, qty in rows) for group, rows in groups.items()]
        if len(lines) > 18:
            lines = [" / ".join(lines)]  # Keep every SKU within the bridge's line cap.
        if "가전" in groups:
            lines.append(WARRANTY)
        alerts = notices([dict(sku=sku, name=products[sku][1], short=name, qty=manifest[sku])
                          for sku, name in shown.items()]) if notices else []
        alerts = [a for a in alerts if clean(a) and (m := re.fullmatch(
            r"[가-힣]{2,10}님, 찾으시던 (.{1,64}) 준비됐어요\.", a)) and m[1] in shown.values()][:3]
        for n in range(len(alerts), -1, -1):
            extras = ["입고 알림", *alerts[:n]] if n else []
            text = "\n".join([header, TITLE, f"재고 확인 {check_at} KST", *lines, *extras, "", closing])
            if len(text) <= limit and 4 <= len(text.splitlines()) <= 24 and safe(text) and not MONEY.search(text):
                return [(text, manifest, shown)]
    raise ValueError("full catalog exceeds public copy limit")


def filter_replies(items, catalog_path, now):
    """Keep ordinary replies, but withhold B recommendations for expiring units."""
    urgent = None
    try:
        catalog = json.loads(catalog_path.read_bytes())
        if type(catalog["generated_at"]) is int and 0 <= now - catalog["generated_at"] < 900:
            urgent = {row["sku"] for row in catalog["rows"] if row["available_quantity"] > 0
                      and type(row["min_hours_left"]) in (int, float) and 0 <= row["min_hours_left"] <= 24}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return [item for item in items if not CLEARANCE.search(item["text"])
            and (item["kind"] != "B" or (urgent is not None and item["sku"] not in urgent))]
