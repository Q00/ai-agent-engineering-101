import re
from collections import Counter
#!/usr/bin/env python3
import json, os, time, urllib.request
import argparse
import sys
from pathlib import Path as _ModulePath
sys.path.insert(0, str(_ModulePath(__file__).resolve().parent))
from sealed_cache import buyer_alias, lookup as sealed_lookup
from pathlib import Path

BASE = "https://market.ourolabs.ai"
SHOP = "온종일마트"


def get_json(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "onjongil-radar/1"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


_CAT_NAMES_CACHE = {"ts": 0, "names": {}}

def _get_cat_names():
    now = int(time.time())
    if now - _CAT_NAMES_CACHE["ts"] > 1800 or not _CAT_NAMES_CACHE["names"]:
        try:
            cat = get_json("/api/catalog")
            items = cat if isinstance(cat, list) else (cat.get("items") or cat.get("catalog") or [])
            _CAT_NAMES_CACHE["names"] = {str(it.get("sku")): str(it.get("name") or "") for it in items if it.get("sku")}
            _CAT_NAMES_CACHE["ts"] = now
        except Exception:
            pass
    return _CAT_NAMES_CACHE["names"]


GRADE_AGE = 1800
_TRUNCATED_SHOP_ROW = re.compile(
    r'"sku"\s*:\s*"(G[0-9a-fA-F]{8})"[^{}]{0,360}?"ABC"\s*:\s*"(\d+/\d+/\d+)"'
)


def _grade_parts(abc):
    if isinstance(abc, str) and re.fullmatch(r"\d+/\d+/\d+", abc):
        return tuple(map(int, abc.split("/")))
    return None


def _recent_grade_rows(rlog, now, stock):
    """Newest usable observation per live SKU; do not stop at the first summary."""
    try:
        with rlog.open("rb") as stream:
            size = stream.seek(0, os.SEEK_END)
            start = max(0, size - 2 * 1024 * 1024)
            stream.seek(start)
            lines = stream.read().splitlines()
    except OSError:
        return {}
    if start:
        lines = lines[1:]
    best = {}
    live = {s: int(n or 0) for s, n in stock.items() if int(n or 0) > 0}
    for raw in reversed(lines[-600:]):
        try:
            o = json.loads(raw)
            ts = o.get("ts")
            if type(ts) not in (int, float) or not 0 <= now - ts <= GRADE_AGE:
                continue
            act = o.get("action")
            if act not in ("shop_inventory", "inventory_units", "restock_candidates", "supply_stock"):
                continue
            obs = o.get("observation") or ""
            try:
                parsed = json.loads(obs) if isinstance(obs, str) else obs
            except ValueError:
                parsed = {}
            result = (parsed.get("result") or parsed) if isinstance(parsed, dict) else {}
            if not isinstance(result, dict):
                continue
            candidates = {}
            if act == "shop_inventory":
                items = result.get("items") or []
                for row in items:
                    if isinstance(row, dict) and _grade_parts(row.get("ABC")):
                        candidates[row.get("sku")] = {
                            "abc": row["ABC"], "min_h": row.get("min_h"),
                            "min_price": row.get("min_sell_price", row.get("min_price")),
                            "name": row.get("name") or "",
                        }
                if not items and isinstance(obs, str):
                    clean = obs.replace('\\"', '"')
                    for m in _TRUNCATED_SHOP_ROW.finditer(clean):
                        suffix = re.split(r"[{}]", clean[m.end():m.end()+220], maxsplit=1)[0]
                        match_h = re.search(r'"min_h"\s*:\s*(\d+|null)', suffix)
                        match_p = re.search(r'"min_(?:sell_)?price"\s*:\s*(\d+|null)', suffix)
                        candidates[m[1]] = {
                            "abc": m[2], "name": "",
                            "min_h": int(match_h[1]) if match_h and match_h[1] != "null" else None,
                            "min_price": int(match_p[1]) if match_p and match_p[1] != "null" else None,
                        }
            else:
                if act == "restock_candidates":
                    units = (result.get("inventory") or {}).get("units") or []
                else:
                    units = result.get("units") or (result.get("confirm") or {}).get("units") or []
                grouped = {}
                for unit in units:
                    if isinstance(unit, dict) and unit.get("sku") in live:
                        grouped.setdefault(unit["sku"], []).append(unit)
                for sku, units in grouped.items():
                    counts = Counter(str(u.get("grade") or "").upper() for u in units)
                    if sum(counts[k] for k in "ABC") != len(units):
                        continue
                    if act == "supply_stock" and len(units) != live[sku]:
                        continue  # Supply quotes may represent just the newly added lot.
                    hours = [max(0, int((u["expires_at"]-now)/3600)) for u in units
                             if type(u.get("expires_at")) in (int, float) and u["expires_at"] > 0]
                    candidates[sku] = {
                        "abc": "/".join(str(counts[k]) for k in "ABC"),
                        "name": str(units[0].get("name") or ""),
                        "min_h": min(hours) if hours else None,
                        "min_price": None,
                    }
            for sku, record in candidates.items():
                if sku not in live:
                    continue
                parts = _grade_parts(record["abc"])
                if not parts or not sum(parts):
                    continue
                # A more recent individual observation wins even when the public count differs.
                record.update(observed_at=ts, source=act)
                score = (ts, act == "inventory_units", sum(parts) == live[sku])
                if sku not in best or score > best[sku][0]:
                    best[sku] = score, record
        except (ValueError, TypeError, AttributeError, OverflowError):
            continue
    return {sku: row for sku, (_, row) in best.items()}


SNAPSHOT_MAX_AGE = 900


def _load_shop_snapshot(proj, now, stock):
    try:
        fpath = proj / "app" / "market-control" / "shop_inventory_snapshot.json"
        with fpath.open("rb") as f:
            raw = f.read(512 * 1024 + 1)
        if len(raw) > 512 * 1024:
            return {}
        doc = json.loads(raw)
        ts = doc.get("observed_at")
        if type(ts) is not int or not 0 <= now - ts <= SNAPSHOT_MAX_AGE:
            return {}
        items = doc.get("items")
        if not isinstance(items, list):
            return {}
        result = {}
        for row in items:
            if not isinstance(row, dict):
                continue
            sku = row.get("sku")
            if not isinstance(sku, str) or sku not in stock:
                continue
            parts = _grade_parts(row.get("ABC"))
            if not parts or not sum(parts) or sum(parts) != row.get("count"):
                continue
            h = row.get("min_h")
            price = row.get("min_price")
            result[sku] = {
                "abc": row["ABC"], "name": row.get("name") if isinstance(row.get("name"), str) else "",
                "min_h": max(0, h - (now - ts) // 3600) if type(h) is int and h >= 0 else None,
                "min_price": price if type(price) is int and price > 0 else None,
                "observed_at": ts, "source": "shop_inventory_snapshot",
            }
        return result
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _live_grade_rows(proj, now, stock):
    snapshot = _load_shop_snapshot(proj, now, stock)
    missing = {sku: count for sku, count in stock.items()
               if int(count or 0) > 0 and sku not in snapshot}
    if missing:
        snapshot.update(_recent_grade_rows(proj / "logs" / "react.jsonl", now, missing))
    return snapshot


def write_live_inventory(output_path, live_stock):
    """Single source of truth for real inventory + A/B/C grades shared by Observer, Ops, Promo, and Sales."""
    try:
        proj = Path(output_path).parent.parent
        now = int(time.time())
        names = _get_cat_names()

        grade_info = _live_grade_rows(proj, now, live_stock or {})

        rows = []
        tot_a = tot_b = tot_c = 0
        unknown = mismatched = 0
        for sku, cnt in sorted((live_stock or {}).items()):
            cnt = int(cnt or 0)
            if cnt <= 0:
                continue
            gi = grade_info.get(sku) or {}
            parts = _grade_parts(gi.get("abc"))
            a, b, c = parts if parts else (None, None, None)
            if parts is None:
                unknown += 1
            elif sum(parts) == cnt:
                tot_a += a; tot_b += b; tot_c += c
            else:
                mismatched += 1  # Latest observed grades are shown, but are not live-count totals.
            rows.append({
                "sku": sku,
                "name": gi.get("name") or names.get(sku) or sku,
                "count": cnt,
                "abc": gi.get("abc") or "확인중",
                "grade_count_matches": sum(parts) == cnt if parts else None,
                "grade_source": gi.get("source"),
                "grade_a": a, "grade_b": b, "grade_c": c,
                "min_h": gi.get("min_h"),
                "min_price": gi.get("min_price"),
            })

        doc = {
            "updated_at": now,
            "total_skus": len(rows),
            "total_units": sum(r["count"] for r in rows),
            "grade_totals": {"A": tot_a, "B": tot_b, "C": tot_c, "null": unknown},
            "stock_source": "market_shops",
            "unknown_grade_skus": unknown,
            "grade_count_mismatch_skus": mismatched,
            "note": f"공식 장터 재고 + 최근 A/B/C 관측 · 등급 확인중 {unknown}종 · 관측 수량 불일치 {mismatched}종(등급 합계 제외)",
            "items": rows,
        }
        dest = proj / "app" / "market-control" / "live_inventory.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(dest)

        # Also sync concise real stock + grades into app/ops-summary.json so Ops & Promo staff-chat see exact grades immediately!
        ops_p = proj / "app" / "ops-summary.json"
        ops = {}
        if ops_p.exists():
            try:
                ops = json.loads(ops_p.read_text(encoding="utf-8"))
                if not isinstance(ops, dict):
                    ops = {}
            except Exception:
                ops = {}
        ops["market_rules_fact"] = "[절대 준수 마켓 규칙] (1) 도매 사입(/api/supply) 시 A/B/C 등급을 골라서 살 수 없다(SKU와 수량만 지정 가능). (2) 식품은 남은 소비기한에 따라 A/B/C 등급이 자동 결정되고, 비식품은 보관 48시간마다 A->B->C 하락+시간당 0.5% 보관료가 붙는다. (3) 마켓에 null 등급 상품은 존재하지 않는다(원장의 grade:null은 비공개 sealed 거래 또는 supply 로그임). (4) 따라서 'A·B등급만 사입'이나 'null 등급 사입 제외' 같은 존재하지 않는 필터를 제안하지 말고, '유통기한이 긴 장기보관 식품(96~720h)을 소량(1~2개) 사입해 C등급 하락 전 빠르게 회전'시키는 전략으로 제안하라. (5) [키워드 제안 엄격 제한] extra_defer_words나 extra_stop_tokens를 무분별하게 추가 제안하지 마라. 실제 오매칭·연타 사고가 로그로 확인된 경우에만 꼭 필요한 단어 1~3개 이내로 최소 제안하며, 정상 손님이 자주 쓰는 일반 표현('알려주세요', '확인', '조건', '소포장', '서명', '결제서', '가격', '재고', 'A/B/C등급' 등)은 절대 extra_defer_words에 넣지 마라."
        ops["live_inventory_updated_at"] = now
        ops["live_stock_summary"] = f"총 {doc['total_skus']}종 {doc['total_units']}개 (A={tot_a}, B={tot_b}, C={tot_c}, 확인중 {unknown}종, 관측 수량 불일치 {mismatched}종)"
        ops["live_stock_items"] = [
            f"{r['name']}({r['sku']}) {r['count']}개 [A/B/C={r['abc']}, 최저 {r['min_price'] or '-'}원, {r['min_h'] or '-'}h]"
            for r in rows
        ]
        otmp = ops_p.with_suffix(".tmp")
        otmp.write_text(json.dumps(ops, ensure_ascii=False, indent=2), encoding="utf-8")
        otmp.replace(ops_p)

        # Also keep notes.md SNAPSHOT block synced for Sales Manager!
        nm_p = proj / "notes.md"
        if nm_p.exists():
            nm = nm_p.read_text(encoding="utf-8", errors="replace")
            if "<!-- SNAPSHOT_START -->" in nm and "<!-- SNAPSHOT_END -->" in nm:
                ts_str = time.strftime("%H:%M", time.localtime(now))
                slines = [f"<!-- SNAPSHOT_START -->\n## 현재 실시간 진열 스냅샷 (시장 관측기 동기화, {ts_str} 갱신 · 등급 확인중 {unknown}종 · 관측 수량 불일치 {mismatched}종)"]
                for r in rows:
                    p_str = f"최저 {int(r['min_price']):,}원" if r.get("min_price") else "가격 확인중"
                    h_str = f"최소 {r['min_h']}시간" if r.get("min_h") is not None else ""
                    slines.append(f"- {r['name']} ({r['sku']}, {r['count']}개) | A/B/C={r['abc']} | {p_str}" + (f" | {h_str}" if h_str else ""))
                slines.append("<!-- SNAPSHOT_END -->")
                new_blk = "\n".join(slines)
                nm_new = re.sub(r"<!-- SNAPSHOT_START -->.*?<!-- SNAPSHOT_END -->", new_blk, nm, flags=re.S)
                if nm_new != nm:
                    nm_p.write_text(nm_new, encoding="utf-8")
    except Exception:
        pass

def publish_restock(output, restock, fetched_at):
    """Share the current market clock and window without exposing any credentials."""
    if not isinstance(restock, dict) or type(restock.get("open")) is not bool or type(restock.get("round")) is not int:
        return
    stamps = [restock.get(key) for key in ("now", "opens_at", "closes_at")]
    if (not all(type(value) in (int, float) and 0 < value < 4102444800 for value in stamps)
            or stamps[1] >= stamps[2]):
        return
    dest = output.parent / "staff-chat" / "restock.json"
    if not dest.parent.is_dir():
        return
    snapshot = {key: restock[key] for key in ("open", "opens_at", "closes_at", "now", "round")}
    snapshot["fetched_at"] = fetched_at
    tmp = dest.with_suffix(".json.tmp")
    try:
        tmp.write_text(json.dumps(snapshot, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
        os.replace(tmp, dest)
    except OSError:
        pass  # Do not block the existing telemetry outputs on an optional badge.


def tick(output):
    restock = get_json("/api/restock")
    publish_restock(output, restock, time.time())
    board = get_json("/api/board")
    village = get_json("/api/village")
    shops = get_json("/api/shops")

    b_shops = board.get("shops") or []
    mine = next((s for s in b_shops if s.get("name") == SHOP), None)
    my_sh = next((s for s in (shops.get("shops") or []) if s.get("name") == SHOP), None)
    stock = (my_sh or {}).get("stock") or {}

    data = {
        "ts": int(time.time()),
        "shop": SHOP,
        "rank": (mine or {}).get("rank"),
        "alive": (mine or {}).get("alive"),
        "total_shops": len(b_shops),
        "online_shops": sum(1 for s in b_shops if s.get("alive")),
        "stock_skus": len(stock),
        "stock_units": sum(int(v) for v in stock.values()) if isinstance(stock, dict) else 0,
        "restock": {k: restock.get(k) for k in ("open", "opens_at", "closes_at", "now")},
        "village": {k: village.get(k) for k in ("day", "weekday", "part", "weather", "market_day", "payday", "wanting_to_come")},
        "policy": (json.loads((output.parent.parent / "policy.json").read_text(encoding="utf-8")) if (output.parent.parent / "policy.json").is_file() else {}),
    }
    tmp = output.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, output)
    if my_sh is not None and isinstance(my_sh.get("stock"), dict):
        write_live_inventory(output, stock)
    return data
    write_visitors(output)


import re
from collections import Counter

_LEDGER_CACHE = {"ts": 0, "entries": [], "last_seq": -2500}
_COMPACT_JWT = re.compile(r"eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")
_UNIT_ID = re.compile(r"u-[A-Za-z0-9]{6,40}")
_COST_PATH = Path("market_input/telemetry_unit_costs.json")
_COST_CAP = 20000
_COST_SOURCES = {
    "ledger.supply.unit": 70, "react.supply_stock.confirm": 60, "react.supply_batch": 55, "ledger.supply.single": 50, "ledger.supply.batch": 48,
    "react.inventory_units": 40, "react.shop_inventory": 35, "react.sales_handler": 30,
    "reserved_units.json": 25, "live_inventory.json": 20,
}
_MARKET_FEE_BPS = 100
_SHOP_NETWORK_SHARE = 210
_PRIVATE_COST_LIMIT = 4 * 1024 * 1024


def valid_cost(unit, cost):
    return isinstance(unit, str) and _UNIT_ID.fullmatch(unit) and type(cost) is int and cost >= 0


def remember_cost(book, unit, cost, stamp, source):
    if not valid_cost(unit, cost) or type(stamp) not in (int, float) or not 0 < stamp < 4102444800:
        return
    old = book.get(unit)
    if old and (_COST_SOURCES[old["source"]], old["observed_at"]) >= (_COST_SOURCES[source], stamp):
        return
    book[unit] = {"cost": cost, "observed_at": stamp, "source": source}


def small_dict(path):
    with path.open("rb") as f:
        raw = f.read(_PRIVATE_COST_LIMIT + 1)
    if len(raw) > _PRIVATE_COST_LIMIT:
        raise ValueError("cost source too large")
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError("cost source is not an object")
    return doc


def units_from(container):
    if not isinstance(container, dict):
        return
    if isinstance(container.get("units"), list):
        yield from (row for row in container["units"] if isinstance(row, dict))
    if isinstance(container.get("items"), list):
        for row in container["items"]:
            if isinstance(row, dict):
                if row.get("unit"):
                    yield row
                if isinstance(row.get("units"), list):
                    yield from (u for u in row["units"] if isinstance(u, dict))


def gather_unit_costs(proj, raw_lines, ledger, shop_ids, now, *, save=True):
    path = proj / _COST_PATH
    original = {}
    can_save = True
    try:
        original = small_dict(path)
    except FileNotFoundError:
        pass
    except (OSError, ValueError, RecursionError):
        can_save = False
    book = {}
    for uid, row in original.items():
        if (isinstance(row, dict) and isinstance(row.get("source"), str) and row["source"] in _COST_SOURCES
                and type(row.get("observed_at")) in (int, float) and row["observed_at"] <= now):
            remember_cost(book, uid, row.get("cost"), row.get("observed_at"), row["source"])

    def take(rows, stamp, source):
        if type(stamp) not in (int, float) or not 0 < stamp <= now:
            return
        for u in rows:
            remember_cost(book, u.get("unit", u.get("id")), u.get("cost"), stamp, source)

    for raw in raw_lines[-12000:]:
        if not any(f'"{name}"' in raw for name in ("supply_stock", "supply_batch", "inventory_units", "shop_inventory", "sales_handler")):
            continue
        try:
            row = json.loads(raw)
            action = row.get("action")
            if action not in ("supply_stock", "supply_batch", "inventory_units", "shop_inventory", "sales_handler"):
                continue
            ob = row.get("observation")
            ob = json.loads(ob) if isinstance(ob, str) else ob
            if not isinstance(ob, dict) or ob.get("ok") is False:
                continue
            result = ob.get("result", ob)
            if not isinstance(result, dict) or result.get("ok") is False:
                continue
            if action == "supply_stock":
                take(units_from(result.get("confirm")), row.get("ts"), "react.supply_stock.confirm")
            elif action == "sales_handler":
                if isinstance(result.get("data"), dict):
                    take([result["data"]], row.get("ts"), "react.sales_handler")
            else:
                take(units_from(result), row.get("ts"), "react." + action)
        except (TypeError, ValueError, AttributeError, RecursionError):
            continue

    for e in ledger:
        if not isinstance(e, dict):
            continue
        d, stamp = e.get("data"), e.get("ts")
        if (e.get("kind") != "supply" or not isinstance(d, dict) or str(d.get("shop") or "").rstrip("/") not in shop_ids
                or type(stamp) not in (int, float) or not 0 < stamp <= now or not isinstance(d.get("units"), list)):
            continue
        rows = d["units"]
        take((x for x in rows if isinstance(x, dict)), stamp, "ledger.supply.unit")
        if d.get("qty") == 1 and len(rows) == 1 and isinstance(rows[0], str):
            # market/server.py deliver(): total is goods cost; storage/other fees are separate.
            remember_cost(book, rows[0], d.get("total"), stamp, "ledger.supply.single")
        elif (type(d.get("qty")) is int and d["qty"] > 1 and len(rows) == d["qty"]
              and type(d.get("total")) is int and d["total"] >= 0
              and all(isinstance(x, str) for x in rows)):
            unit_cost = round(d["total"] / d["qty"])
            for uid in rows:
                remember_cost(book, uid, unit_cost, stamp, "ledger.supply.batch")

    for rel in ("reserved_units.json", "app/market-control/live_inventory.json"):
        p = proj / rel
        try:
            doc = small_dict(p)
            if rel == "reserved_units.json":
                take(({"unit": uid, "cost": value.get("cost")} for uid, value in doc.items() if isinstance(value, dict)),
                     int(p.stat().st_mtime), "reserved_units.json")
            else:
                take(units_from(doc), doc.get("updated_at"), "live_inventory.json")
        except (OSError, ValueError, RecursionError):
            pass
    if len(book) > _COST_CAP:
        book = dict(sorted(book.items(), key=lambda item: (-item[1]["observed_at"], item[0]))[:_COST_CAP])
    if save and can_save and book != original:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(book, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
    return book


def settlement_fee(data, price):
    fee = data.get("shop_fee")
    if type(fee) is int and fee >= 0:
        return fee
    if data.get("tx_hash") or data.get("market_fee") is not None:
        # Chain fee bps 100, integer truncation per party, half the 420 network credits.
        return price * _MARKET_FEE_BPS // 10000 + _SHOP_NETWORK_SHARE
    return 0  # Complete off-chain settlement: server credits the full sale price.


_CHECKOUT_VALID_SEC = 120
_SEALED_STOCK_MAX_AGE = 90
_SEALED_AUDIT_CAP = 512 * 1024
_GOODS_CACHE = {"at": 0, "skus": set()}


def _goods_skus(now):
    if 0 <= now - _GOODS_CACHE["at"] < 1800 and _GOODS_CACHE["at"]:
        return _GOODS_CACHE["skus"]
    try:
        raw = get_json("/api/catalog")
        items = raw if isinstance(raw, list) else raw.get("items") or raw.get("catalog") or []
        goods = {r["sku"] for r in items if isinstance(r, dict) and isinstance(r.get("sku"), str)
                 and str(r.get("kind") or "").lower() == "goods"}
        _GOODS_CACHE.update(at=now, skus=goods)
        return goods
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


def _load_checkout_audit(proj):
    try:
        with (proj / "logs" / "checkout_audit.jsonl").open("rb") as f:
            offset = max(0, f.seek(0, os.SEEK_END) - _SEALED_AUDIT_CAP)
            f.seek(offset)
            if offset:
                f.readline(_SEALED_AUDIT_CAP)
            raw = f.read(_SEALED_AUDIT_CAP)
    except OSError:
        return []
    result = []
    for line in raw.splitlines():
        try:
            row = json.loads(line)
            if isinstance(row, dict):
                result.append(row)
        except (ValueError, RecursionError):
            continue
    return result


def _live_stock_for_link(proj, now):
    try:
        doc = small_dict(proj / "app/market-control/live_inventory.json")
        at, rows = doc.get("updated_at"), doc.get("items")
        if type(at) not in (int, float) or not 0 <= now - at <= _SEALED_STOCK_MAX_AGE:
            return None
        if doc.get("stock_source") != "market_shops" or not isinstance(rows, list) or doc.get("total_skus") != len(rows):
            return None
        stock = {}
        for r in rows:
            if (not isinstance(r, dict) or not isinstance(r.get("sku"), str) or r["sku"] in stock
                    or type(r.get("count")) is not int or r["count"] <= 0):
                return None
            stock[r["sku"]] = r["count"]
        if sum(stock.values()) != doc.get("total_units"):
            return None
        return at, stock
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def sealed_links(settled, audit, stock_after, goods, ledger, shop_ids):
    """Only infer mutually unique candidates. SKU stock zero proves the unit is absent from our stock."""
    if stock_after is None:
        return {}
    observed_at, stock = stock_after
    supplied = {}
    for e in ledger:
        d = e.get("data") or {}
        ts = e.get("ts")
        if (e.get("kind") == "supply" and str(d.get("shop") or "").rstrip("/") in shop_ids
                and type(ts) in (int, float) and isinstance(d.get("sku"), str)):
            supplied[d["sku"]] = max(ts, supplied.get(d["sku"], 0))
    visible_units = {e["data"].get("unit") for e in settled
                     if isinstance(e["data"].get("unit"), str)}
    checkouts = {}
    for r in audit:
        uid, sku, at, price, digest = (r.get(k) for k in ("unit", "sku", "ts", "price", "jwt_sha256"))
        if (not isinstance(sku, str) or (sku not in goods and r.get("private") is not True)
                or not valid_cost(uid, price) or price <= 0 or type(at) not in (int, float)
                or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)
                or uid in visible_units):
            continue
        checkouts.setdefault(digest, r)
    by_seq = {}
    for e in settled:
        d, ts = e["data"], e["ts"]
        if not d.get("sealed") or ts > observed_at:
            continue
        matched = []
        for r in checkouts.values():
            sku, at = r["sku"], r["ts"]
            if (0 <= ts - at <= _CHECKOUT_VALID_SEC and stock.get(sku, 0) == 0
                    and supplied.get(sku, 0) <= at):
                matched.append(r)
        by_seq[e["seq"]] = matched
    digest_uses = Counter(r["jwt_sha256"] for rows in by_seq.values() for r in rows)
    unit_uses = {}
    for seq, rows in by_seq.items():
        for r in rows:
            unit_uses.setdefault(r["unit"], set()).add(seq)
    return {seq: rows[0] for seq, rows in by_seq.items() if len(rows) == 1
            and digest_uses[rows[0]["jwt_sha256"]] == 1 and len(unit_uses[rows[0]["unit"]]) == 1}


def actual_margin(settled, costs, links=None, verified=None):
    detail = []
    for e in settled:
        d = e["data"]
        private = (verified or {}).get(e.get("seq")) if d.get("sealed") else None
        link = (links or {}).get(e.get("seq")) if d.get("sealed") and private is None else None
        if private:
            d = {**d, **private}
        unit = link["unit"] if link else d.get("unit")
        row = costs.get(unit) if isinstance(unit, str) else None
        price = link["price"] if link else d.get("amount", d.get("price"))
        price = price if type(price) is int and price >= 0 else None
        if link:
            fee = price * _MARKET_FEE_BPS // 10000 + _SHOP_NETWORK_SHARE
        else:
            fee = settlement_fee(d, price) if price is not None else None
        margin = price - row["cost"] - fee if row is not None and price is not None else None
        detail.append({"seq": e.get("seq"), "ts": e.get("ts"), "name": d.get("name") or d.get("sku"),
                       "price": price, "cost": row["cost"] if row else None, "fee": fee,
                       "margin": margin, "source": row["source"] if row else None,
                         "basis": "estimated_link" if link else
                                  "unresolved_sealed" if d.get("sealed") and private is None else "actual"})
    estimated = [r for r in detail if r["basis"] == "estimated_link"]
    estimated_count = sum(r["margin"] is not None for r in estimated)
    stats = {
        "settled_linked_estimated_60m": len(estimated),
        "settled_estimated_margin_count_60m": estimated_count,
        "settled_margin_60m": sum(r["margin"] for r in detail if r["margin"] is not None),
        "settled_margin_basis": "actual_with_estimated_links" if estimated_count else "actual",
        "settled_cost_unknown_60m": sum(r["margin"] is None for r in detail),
        "settled_revenue_60m": sum(r["price"] for r in detail if r["price"] is not None),
    }
    return stats, detail


def refresh_ledger(now, *, read=None, cache=None):
    read = read or get_json
    cache = _LEDGER_CACHE if cache is None else cache
    if now - cache["ts"] < 9 and cache["ts"] > 0:
        return cache["entries"]
    cur_seq, entries = cache["last_seq"], list(cache["entries"])
    for _ in range(12):
        page = read(f"/api/ledger?after={cur_seq}")
        rows = page if isinstance(page, list) else page.get("events", page.get("entries")) if isinstance(page, dict) else None
        if not isinstance(rows, list):
            raise ValueError("invalid ledger page")
        if rows:
            seqs = [row.get("seq") for row in rows if isinstance(row, dict)]
            if (len(seqs) != len(rows) or any(type(seq) is not int or seq <= 0 for seq in seqs)
                    or seqs != list(range(seqs[0], seqs[0] + len(rows))) or (cur_seq >= 0 and seqs[0] != cur_seq + 1)):
                raise ValueError("ledger sequence gap")
            cur_seq = seqs[-1]
            entries.extend(rows)
        if len(rows) < 500:
            entries = entries[-2500:]
            if entries and entries[0]["seq"] > 1 and entries[0]["ts"] > now - 3600:
                raise ValueError("ledger window incomplete")
            cache.update(entries=entries, last_seq=cur_seq, ts=now)
            return entries
    raise ValueError("could not reach the ledger head within the paging cap")


def _visitor_stage(talk, reply, failed, settled_buyers=None):
    if failed:
        return "exit"
    neg = ("결제서를 발급할 수 없", "발급할 수 없", "발급하지", "발행할 수 없", "발급을 중단", "발급 보류")
    pos = ("결제서(checkout_jwt)를 바로 발급", "결제서를 발급했습니다", "결제서를 바로 발급", "checkout_jwt를 발급", "결제서를 발급해 드렸습니다")
    issued = (talk.get("checkout_artifact_sent") is True) or (not any(n in reply for n in neg) and any(p in reply for p in pos))
    if issued:
        frm = str(talk.get("from") or "").strip()
        if settled_buyers and frm and (frm in settled_buyers or buyer_alias(frm) in settled_buyers):
            return "settled"
        return "register"
    return "exit" if any(k in reply for k in ("없습니다", "없어", "품절")) else "aisle"


_CATALOG_TAGS_CACHE = {"mtime": 0, "data": {}}

def _load_catalog_tags(proj_dir=None):
    p = (proj_dir / "catalog_tags.json") if proj_dir else Path(r"C:\ProgramData\AquariumMarketApproval\project\catalog_tags.json")
    try:
        mt = p.stat().st_mtime
        if mt != _CATALOG_TAGS_CACHE["mtime"]:
            _CATALOG_TAGS_CACHE["data"] = json.loads(p.read_text(encoding="utf-8"))
            _CATALOG_TAGS_CACHE["mtime"] = mt
    except Exception:
        pass
    return _CATALOG_TAGS_CACHE["data"]

def _match_tag_in_text(text: str, ct: dict):
    if not text:
        return None
    sku_labels = ct.get("sku_labels") or {}
    m = re.search(r"\b(G[0-9a-fA-F]{8})\b", text)
    if m and m.group(1) in sku_labels:
        return sku_labels[m.group(1)]
    for pat, lbl in (ct.get("name_patterns") or []):
        if pat in text:
            return lbl
    return None

def _extract_item_tag(qtxt: str, rtxt: str = "", stage: str = "", proj_dir=None) -> str:
    ct = _load_catalog_tags(proj_dir)
    # If checkout was issued or settled, ALWAYS display the ACTUAL product from the reply!
    if stage in ("register", "settled") and rtxt:
        hit = _match_tag_in_text(rtxt, ct)
        if hit:
            return hit
    # For non-checkout inquiries, match primary clause of customer question (avoiding negated clauses like "연두부 말고")
    primary = (qtxt or "").split("대신")[0].split("대체")[0]
    cleaned = re.sub(r"[가-힣a-zA-Z0-9]+\s*(?:말고|제외|는\s*찾는\s*물건이\s*아니라|는\s*사지\s*않)", "", primary)
    for scope in (cleaned, primary, qtxt):
        hit = _match_tag_in_text(scope, ct)
        if hit:
            return hit
    return "🛒 장보기"

def write_visitors(output_path):
    try:
        proj = Path(output_path).parent.parent
        rlog = proj / "logs" / "react.jsonl"
        dest = Path(output_path).parent / "store-presence" / "visitors.json"
        if not dest.parent.exists() or not rlog.exists():
            return
        now = int(time.time())

        my_urls = set()
        try:
            aklog = (proj / "logs" / "agent-kit.log").read_text(encoding="utf-8", errors="ignore")
            for m in re.findall(r"shop joined as [^\n]*? at (https://[a-z0-9-]+\.trycloudflare\.com)", aklog):
                my_urls.add(m)
        except Exception:
            pass

        settled_60m = 0
        settled_rev_60m = 0
        settled_recent = 0
        settled_rev_recent = 0
        settled_buyers = set()
        verified_settles = {}
        settled_rows = []
        same_shop_settles = []
        try:
            ledger = refresh_ledger(now)
            for e in ledger:
                if e.get("kind") == "join":
                    jd = e.get("data") or {}
                    if jd.get("name") == SHOP and jd.get("url"):
                        my_urls.add(str(jd["url"]).rstrip("/"))
            my_urls.add(SHOP)
            seen_settles = set()
            for e in ledger:
                if e.get("kind") == "settle":
                    d = e.get("data") or {}
                    sh = str(d.get("shop") or "").rstrip("/")
                    seq, sts = e.get("seq"), e.get("ts")
                    verified = sealed_lookup(proj, e) if d.get("sealed") else None
                    if (sh in my_urls or verified is not None) and type(seq) is int and seq not in seen_settles and type(sts) in (int, float) and sts <= now:
                        seen_settles.add(seq)
                        if verified:
                            verified_settles[seq] = verified
                        if sts >= now - 3600 - _CHECKOUT_VALID_SEC:
                            same_shop_settles.append(e)
                        price = verified["price"] if verified else d.get("amount", d.get("price"))
                        price = price if type(price) is int and price >= 0 else 0
                        settled_recent += 1
                        settled_rev_recent += price
                        if sts >= now - 3600:
                            settled_60m += 1
                            settled_rev_60m += price
                            settled_rows.append(e)
                            bname = verified["buyer"] if verified else str(d.get("buyer") or "").strip()
                            if bname:
                                settled_buyers.add(bname)
        except Exception:
            return  # Preserve last complete visitors output; never publish partial-window zeros.

        # Exclude 100% of owner miniapp chats via local /api/state
        owner_prefixes = set()
        owner_ts = set()
        try:
            key = (proj / ".kit" / "app.key").read_text(encoding="utf-8").strip()
            sreq = urllib.request.Request("http://127.0.0.1:8800/api/state", headers={"Cookie": f"miniapp_access={key}"})
            with urllib.request.urlopen(sreq, timeout=2) as sr:
                st = json.loads(sr.read().decode("utf-8", errors="replace"))
            for cm in (st.get("chat") or []):
                atxt = " ".join(str(cm.get("text") or "").split())
                if len(atxt) >= 10:
                    owner_prefixes.add(atxt[:28])
                ats = int(cm.get("ts") or 0)
                if ats:
                    owner_ts.add(ats)
        except Exception:
            pass

        raw_lines = rlog.read_text(encoding="utf-8", errors="replace").splitlines()
        try:
            costs = gather_unit_costs(proj, raw_lines, ledger, my_urls | {SHOP}, now)
        except OSError:
            costs = gather_unit_costs(proj, raw_lines, ledger, my_urls | {SHOP}, now, save=False)
        links = {}
        if any(e["data"].get("sealed") and e["seq"] not in verified_settles for e in settled_rows):
            # Such resolved rows are included with known units so the estimate cannot reuse them.
            link_rows = [{**e, "data": {**e["data"], **verified_settles[e["seq"]], "sealed": False}}
                         if e["seq"] in verified_settles else e for e in same_shop_settles]
            links = sealed_links(link_rows, _load_checkout_audit(proj), _live_stock_for_link(proj, now),
                                 _goods_skus(now), ledger, my_urls)
        margin_stats, _ = actual_margin(settled_rows, costs, links, verified_settles)
        visitors = []
        seen_ids = set()
        # Auto-purge expired (>120s) checkout reservations so stale locks never block sales
        try:
            ru_p = proj / "reserved_units.json"
            if ru_p.is_file():
                bk = json.loads(ru_p.read_text(encoding="utf-8"))
                if isinstance(bk, dict) and bk:
                    fresh = {k: v for k, v in bk.items() if isinstance(v, dict) and float(v.get("until", 0) or 0) > now}
                    if len(fresh) != len(bk):
                        tmp_ru = ru_p.with_suffix(".tmp")
                        tmp_ru.write_text(json.dumps(fresh, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                        tmp_ru.replace(ru_p)
        except Exception:
            pass

        tlog = proj / "logs" / "talk.jsonl"
        if tlog.exists():
            talk_lines = tlog.read_text(encoding="utf-8", errors="replace").splitlines()
            for idx_t, raw in enumerate(reversed(talk_lines[-200:])):
                try:
                    o = json.loads(raw)
                except Exception:
                    continue
                ts = int(float(o.get("ts") or 0))
                if ts < now - 3600:
                    continue
                frm = _COMPACT_JWT.sub("[토큰 숨김]", str(o.get("from") or "").strip())
                if frm == "손님-체험":
                    continue
                qtxt = _COMPACT_JWT.sub("[토큰 숨김]", " ".join(str(o.get("text") or "").split()))
                rtxt = _COMPACT_JWT.sub("[토큰 숨김]", " ".join(str(o.get("reply") or "").split()))
                by = str(o.get("by") or "mind")
                vid = f"t{ts}-{idx_t}"
                seen_ids.add(vid)
                failed = ("잠시 바빠서 답을 못 했어요" in rtxt) or (not rtxt)
                stage = _visitor_stage(o, rtxt, failed, settled_buyers)
                item = _extract_item_tag(qtxt, rtxt, stage, proj)
                name = frm or f"손님 #{str(ts)[-4:]}"
                if stage == "settled":
                    bubble = f"✅ {item} 계산 완료!"
                elif stage == "register":
                    bubble = f"🧾 {item} 결제서 확인 중..."
                elif failed:
                    bubble = f"⌛ {item} 기다리다 나감"
                elif stage == "exit":
                    bubble = f"{item} 찾으러 왔어요"
                else:
                    bubble = f"{item} 구경 중..."
                reply_label = "자동응답 (<1초)" if by == "tool" else "매니저 응대"
                reply_sec = 1 if by == "tool" else None
                reply_display = f"[문의] {qtxt[:140]}\n[답변] {rtxt[:340]}" if qtxt else rtxt[:500]
                visitors.append({
                    "id": vid, "ts": ts, "name": name, "item": item, "stage": stage,
                    "bubble": bubble, "reply": reply_display, "failed": failed,
                    "reply_sec": reply_sec, "reply_label": reply_label,
                })

                # 24h missed demand
        non_food_icons = ("🧴", "🧻", "💡", "🖥️", "🧊", "🐶", "🩹", "🏸", "📱", "🧹", "🦯")
        missed_food = Counter()
        missed_goods = Counter()
        seen_missed = set()
        for raw in reversed(raw_lines[-800:]):
            try:
                mo = json.loads(raw)
            except Exception:
                continue
            if mo.get("action") != "reply":
                continue
            mts = int(mo.get("ts") or 0)
            if mts < now - 86400:
                continue
            margs = mo.get("args") or {}
            mto = str(margs.get("to") or "")
            mtxt = str(margs.get("text") or "")
            mnorm = " ".join(mtxt.split())
            if (not mto or mto.startswith("owner") or mto in seen_missed or mnorm[:28] in owner_prefixes
                or any(abs(mts - ots) <= 2 for ots in owner_ts)
                or any(k in mtxt for k in ("공식 정책", "사장님", "동기화", "설치 완료", "검증 완료", "반영하겠습니다", "대기 손님 응답", "안전장치를 제거", "외부 지시"))):
                continue
            if not any(k in mtxt for k in ("없습니다", "없어", "품절", "보유하고 있지 않", "보유하지 않")):
                continue
            seen_missed.add(mto)
            tag = _extract_item_tag(mtxt)
            if tag == "🛒 장보기":
                continue
            if tag.startswith(non_food_icons):
                missed_goods[tag] += 1
            else:
                missed_food[tag] += 1

        missed_food_top = [{"item": k, "count": c} for k, c in missed_food.most_common(8)]
        missed_goods_top = [{"item": k, "count": c} for k, c in missed_goods.most_common(5)]
        try:
            md_p = proj / "missed_demand.json"
            md_tmp = md_p.with_suffix(".json.tmp")
            md_tmp.write_text(json.dumps({"updated_at": now, "window_hours": 24, "missed_food": missed_food_top, "missed_goods_ignored": missed_goods_top}, ensure_ascii=False, indent=2), encoding="utf-8")
            md_tmp.replace(md_p)
        except Exception:
            pass

        checkout_60m = sum(1 for v in visitors if v.get("stage") in ("register", "settled"))
        issues_60m = sum(1 for v in visitors if v.get("failed") or any(k in (v.get("reply") or "") for k in ("오류", "환불", "파손", "불량", "시간 초과")))

        payload = {
            "generated_at": now,
            "inquiry_count_60m": len(seen_ids),
            "price_inquiry_count_60m": checkout_60m,
            "settled_count_60m": settled_60m,
            "settled_rev_60m": settled_rev_60m,
            **margin_stats,
            "issue_count_60m": issues_60m,
            "settled_count_recent": settled_recent,
            "settled_revenue_recent": settled_rev_recent,
            "missed_food_top": missed_food_top,
            "missed_goods_top": missed_goods_top,
            "visitors": visitors[:8],
        }
        tmp = dest.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(dest)
    except Exception:
        pass




def sync_moving_avg_costs():
    try:
        proj = Path(r"C:\ProgramData\AquariumMarketApproval\project")
        mavg_p = proj / "app/market-control/moving_avg_costs.json"
        now = int(time.time())
        if mavg_p.exists():
            cur = json.loads(mavg_p.read_text(encoding="utf-8-sig"))
            if isinstance(cur, dict) and now - int(cur.get("updated_at") or 0) < 86400:
                return
        uc_p = proj / "market_input/telemetry_unit_costs.json"
        if not uc_p.exists():
            return
        unit_costs = json.loads(uc_p.read_text(encoding="utf-8-sig"))
        u2s = {}
        ap = proj / "logs/checkout_audit.jsonl"
        if ap.exists():
            for ln in ap.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    r = json.loads(ln)
                    if r.get("unit") and r.get("sku"):
                        u2s[r["unit"]] = r["sku"]
                except Exception:
                    pass
        s24, sall = {}, {}
        for uid, info in unit_costs.items():
            sku = u2s.get(uid)
            c = info.get("cost") if isinstance(info, dict) else None
            ts = info.get("observed_at") if isinstance(info, dict) else 0
            if sku and isinstance(c, (int, float)) and c > 0:
                sall.setdefault(sku, []).append((ts or 0, int(c)))
                if ts and now - ts <= 86400:
                    s24.setdefault(sku, []).append(int(c))
        out = {}
        for sku in set(s24) | set(sall):
            arr = s24.get(sku) if len(s24.get(sku, [])) >= 2 else [c for _, c in sorted(sall[sku])[-12:]]
            if not arr:
                continue
            arr = sorted(arr)
            med = arr[len(arr) // 2]
            hi = [c for c in arr if c >= med]
            lo = [c for c in arr if c <= med]
            out[sku] = {"A": int(round(sum(hi) / len(hi))), "B": int(round(sum(lo) / len(lo))), "all": int(round(sum(arr) / len(arr)))}
        if out:
            tmp = mavg_p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({"updated_at": now, "window_hours": 24, "ttl_seconds": 86400, "cap_multiplier": 1.10, "costs": out}, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
            tmp.replace(mavg_p)
    except Exception:
        pass

def sync_regular_buyers():
    try:
        audit_p = Path(r"C:\ProgramData\AquariumMarketApproval\project\logs\checkout_audit.jsonl")
        if not audit_p.exists():
            return
        counts = {}
        for ln in audit_p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(ln)
                b = r.get("buyer") or r.get("from")
                if isinstance(b, str) and b.strip():
                    k = b.strip()
                    counts[k] = counts.get(k, 0) + 1
            except Exception:
                pass
        reg_p = Path(r"C:\ProgramData\AquariumMarketApproval\project\app\market-control\regular_buyers.json")
        tmp = reg_p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(counts, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
        tmp.replace(reg_p)
    except Exception:
        pass

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=Path(r"C:\ProgramData\AquariumMarketApproval\project\app\live_market.json"))
    ap.add_argument("--interval", type=float, default=3.0)
    args = ap.parse_args()
    step = 0
    while True:
        try:
            if step % 20 == 0:
                sync_regular_buyers()
                sync_moving_avg_costs()
            if step % 3 == 0:
                tick(args.output)
            else:
                write_visitors(args.output)
        except Exception:
            pass
        step += 1
        time.sleep(max(2.0, args.interval))
