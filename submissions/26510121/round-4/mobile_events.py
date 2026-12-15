"""Round 4 operator alerts derived from official ledger and local read-only state."""

from base64 import urlsafe_b64encode
from contextlib import closing
from hashlib import sha256
import json
import logging
import sqlite3
import time
from urllib.request import urlopen

from rank_watch import OWN_KEY, RUNTIME, get, tail_seq
from shop.settlement import stored_stock_claims


SHOP = OWN_KEY.removeprefix("@")
MINUTES_PENDING = 15
DATABASE = RUNTIME / "negotiation" / "state.sqlite3"
STATUS = RUNTIME.parent / "app" / "objective-status.json"
LEDGER_BATCH = 500


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def atomic_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def notice(key, at, title, body):
    return {"id": key, "at": at, "title": title, "body": body}


def checkouts(since, database=DATABASE):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        rows = db.execute(
            """SELECT DISTINCT o.id, o.state, r.unit_id, d.jwt
               FROM checkout_delivery d JOIN operation o ON o.id=d.operation_id
               JOIN reservation r ON r.operation_id=o.id
               WHERE o.epoch='4' AND o.kind='sale' AND o.expires_at>=?""", (since,)
        ).fetchall()
    result = {}
    for operation, state, unit, token in rows:
        claims = stored_stock_claims(operation, unit, token, SHOP)
        if claims:
            digest = urlsafe_b64encode(sha256(token.encode()).digest()).rstrip(b"=").decode()
            result[digest] = (state, claims)
    return result


def payment_events(rows, orders, aliases, paid):
    for row in rows:
        if row.get("round") != 4 or row.get("kind") != "settle":
            continue
        data = row["data"]
        digest = data.get("checkout_hash")
        if digest not in orders and str(data.get("shop", "")).rstrip("/") not in aliases:
            continue
        if digest:
            paid[digest] = row["ts"]
        item = str(data.get("sku") or data.get("item") or "구매 주문")[:80]
        amount = data.get("amount")
        detail = f"{item} · {amount:,} credits" if type(amount) is int else item
        yield notice(f"sale:{row['seq']}", row["ts"], "구매 정산 완료",
                     f"{detail} · 시장 원장 #{row['seq']}")


def checkout_events(orders, paid, since, now):
    for digest, (state, claims) in orders.items():
        if digest in paid or claims["iat"] < since:
            continue
        detail = f"{claims['item'][:80]} · {claims['price']:,} credits"
        if state == "released":
            yield notice(f"released:{digest}", now, "결제서 종료 · 정산 미확인", detail)
        elif state == "pending" and now - claims["iat"] >= MINUTES_PENDING * 60:
            yield notice(f"pending:{digest}", claims["iat"] + MINUTES_PENDING * 60, "결제서 정산 대기",
                         f"{detail} · 발급 후 {MINUTES_PENDING}분 동안 정산이 확인되지 않았습니다.")


def ledger_events(state, orders):
    latest = tail_seq()
    cursor = state.get("cursor")
    if cursor is None:
        state["cursor"] = latest
        return []
    if latest < cursor:
        raise ValueError("ledger cursor moved backwards")
    if latest == cursor:
        return []
    rows = get(f"/api/ledger?after={cursor}")[:LEDGER_BATCH]
    rows = [row for row in rows if row["seq"] <= latest]
    if not rows or any(row["seq"] != cursor + i for i, row in enumerate(rows, 1)):
        raise ValueError("ledger sequence gap")
    cards = get("/api/shops")["shops"]
    aliases = {SHOP, OWN_KEY, *state.get("aliases", [])}
    aliases.update(claims["shop_url"].rstrip("/") for _, claims in orders.values())
    for card in cards:
        if OWN_KEY in {card.get("handle"), card.get("github")} or SHOP in {
            card.get("nickname"), card.get("name"), card.get("github"), card.get("handle")
        }:
            if card.get("url"):
                aliases.add(card["url"].rstrip("/"))
    state["aliases"] = sorted(aliases)
    events = list(payment_events(rows, orders, aliases, state["paid"]))
    state["cursor"] = rows[-1]["seq"]
    return events


def local_app_health():
    with urlopen("http://127.0.0.1:8800/", timeout=3) as response:
        return response.status == 200


def monitor_cycle(path, subscriber, send, now=None):
    now = time.time() if now is None else now
    state = read_json(path) or {"started": now, "paid": {}, "seen": {}, "outbox": {}, "health": {}}
    events = []

    def checked(key, label, collect):
        try:
            result = collect()
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
            failures = min(state["health"].get(key, 0) + 1, 4)
            state["health"][key] = failures
            if failures == 3:
                logging.warning("Mobile monitor source unavailable (%s, %s)", key, type(error).__name__)
                events.append(notice(f"problem:{key}:{int(now)}", now, "상점 운영 점검 필요", label))
            return None
        state["health"][key] = 0
        return result

    cutoff = max(state["started"], now - 7 * 86400)
    orders = checked("database", "상점 결제 기록에 접근할 수 없습니다.", lambda: checkouts(cutoff))
    ledger = checked("ledger", "시장 정산 원장 조회가 연속 3회 실패했습니다.",
                     lambda: ledger_events(state, orders or {}))
    if ledger is not None:
        events.extend(ledger)
        if orders is not None:
            events.extend(checkout_events(orders, state["paid"], cutoff, now))
    checked("miniapp", "상점 미니앱이 연속 3회 응답하지 않았습니다.", local_app_health)
    objective = checked("objective", "순위 검증 현황 파일을 읽을 수 없습니다.", lambda: read_json(STATUS))
    if objective and (alert := objective.get("alert")):
        events.append(notice(alert["id"], alert["at"], "순위 예측 검증 기준 도달",
                             f"미래 순위 쌍 일치율 {alert['rate']:.1%} · 미니앱에서 세부 지표 확인"))

    if subscriber:
        for event in events:
            if event["at"] >= subscriber["since"] and event["id"] not in state["seen"]:
                state["seen"][event["id"]] = now
                state["outbox"][event["id"]] = {
                    "event": event, "next": now, "attempts": 0, "device": subscriber["device"]
                }
    # Preserve unsent notices and the ledger cursor before touching the push service.
    state["paid"] = {key: at for key, at in state["paid"].items() if key in (orders or {}) or now - at < 86400}
    state["seen"] = {key: at for key, at in state["seen"].items() if now - at < 7 * 86400}
    atomic_json(path, state)
    for key, entry in list(state["outbox"].items()):
        if not subscriber or entry["device"] != subscriber["device"] or now - entry["event"]["at"] > 21600:
            del state["outbox"][key]
        elif now >= entry["next"]:
            result = send(subscriber, entry["event"])
            if result != "retry":
                del state["outbox"][key]
            else:
                entry["attempts"] += 1
                entry["next"] = now + min(1800, 30 * 2 ** min(entry["attempts"], 6))
        else:
            continue
        atomic_json(path, state)
