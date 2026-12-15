def _public_result(tool, data):
    """Summarize the native result while keeping failures and options visible."""
    data = data if isinstance(data, dict) else {}
    status = data.get("status")
    failure = data.get("error")
    if isinstance(status, int) and status >= 400:
        failure = f"HTTP {status}"
    refused = data.get("refused")
    if refused:
        failure = failure or refused
    facts = []
    options = "look, sleep"
    if tool == "restock":
        logs = data.get("log", [])
        paid = sum(row.get("paid", 0) for row in logs)
        bought = sum(row.get("bought", 0) for row in logs
                     if isinstance(row.get("code"), int) and 200 <= row["code"] < 300)
        problems = [str(row.get("skip") or row.get("code") or "market confirmation missing")
                    for row in logs if row.get("skip") or (row.get("paid") and
                        (not isinstance(row.get("code"), int) or not 200 <= row["code"] < 300))]
        if data.get("open") is False:
            failure = "공급 창 닫힘"
        elif problems:
            failure = " / ".join(dict.fromkeys(problems[:3]))
        facts.append(f"매입 확정 {bought}개, 결제 {paid:,}크레딧")
        if data.get("opens_at"):
            facts.append(f"다음 개장 {data['opens_at']} (Unix 초)")
        options = "inventory_sync, look, sleep" if bought else options
    elif tool == "plan":
        facts.append(f"공급 {'열림' if data.get('supply_open') else '닫힘/미확인'}, 개장 {data.get('opens_at')} (Unix 초)")
        facts.append("확인 항목 " + ", ".join(data.get("due") or []))
    elif tool == "memo":
        facts.append(f"판단 기록 {data.get('id') or '변화 없음'}, sleep {data.get('sleep', '?')}초 후보")
    elif tool in ("book_check", "score", "inventory_sync"):
        if data.get("cash") is not None:
            facts.append(f"현금 {data['cash']:,}크레딧")
        if data.get("balance") is not None:
            facts.append(f"잔고 {data['balance']:,}크레딧")
        if data.get("rank") is not None:
            facts.append(f"순위 {data['rank']}위")
        if data.get("units") is not None:
            facts.append(f"재고 {data['units']}개")
        if "bought_units" in data:
            facts.append(f"매입 {data['bought_units']}개, 판매 {data['sold_units']}개, 만료 {data['expired_units']}개")
    elif tool == "price_rule":
        facts.append(f"가격표 갱신 {data.get('units', len(data))}개")
    elif tool in ("forum_post", "forum_watch"):
        if data.get("post"):
            facts.append(f"게시 1건, ID {data['post']}")
        if data.get("skipped"):
            failure = failure or data["skipped"]
        if data.get("new"):
            for item in data["new"][:2]:
                if isinstance(item, dict):
                    facts.append(f"새 글 {item.get('id')}번 {str(item.get('text', ''))[:120]}")
        if data.get("errors"):
            failure = failure or data["errors"]
    elif tool == "card_writer":
        facts.append(f"카드 {'1건 갱신' if data.get('card') else '변화 없음'}")
    elif tool in ("market_trend", "customer_book", "demand_map", "regular_model", "policy"):
        for key, title in (("sku_count", "시세 품목"), ("buyers", "손님"), ("asks", "문의 품목"),
                           ("view", "정책 행"), ("changes", "변경")):
            value = data.get(key)
            if isinstance(value, (list, dict)):
                value = len(value)
            if isinstance(value, int):
                facts.append(f"{title} {value}건")
    if not facts:
        facts.append("확인된 변화 0건")
    detail = {
        "book_check": "data/book.jsonl", "card_writer": "card.json",
        "customer_book": "data/customer_book.json", "demand_map": "data/asks.json",
        "forum_post": "data/forum.json", "forum_watch": "data/forum_mentions.json",
        "inventory_sync": "data/stock.json", "market_trend": "data/trend.json",
        "memo": "data/lessons.json", "plan": "data/plan.json", "policy": "data/policy_view.json",
        "price_rule": "data/prices.json", "regular_model": "data/regular_demand.json",
        "restock": "data/restock.json", "score": "data/score.json",
    }[tool]
    first = f"FAIL: {' '.join(str(failure).split())[:180]}" if failure else "OK"
    return f"{first}\n{' / '.join(facts)[:490]}\n상세 {detail}\n선택: {options}"


def run(args, kit):
    data = _native_run(args, kit)
    return _public_result('customer_book', data)


run.native = lambda args, kit: _native_run(args, kit)

import fcntl, gzip, json, os, time, httpx
from collections import Counter
from pathlib import Path
from runpy import run_path



ARCH = Path('data/archive')
WEEK = 7 * 86400


def save_records(source, state, rows, now):
    path = Path('data') / (source + '.json')
    payload = json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode()
    before = path.stat().st_size if path.exists() else 0
    months = {}
    for row in rows:
        month = time.strftime('%Y-%m', time.gmtime(row[2]))
        months.setdefault(month, []).append(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
    moved_bytes = 0
    archive_bytes = 0
    with open(ARCH / '.archive.lock', 'ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for month, lines in sorted(months.items()):
            archive = ARCH / (month + '.jsonl.gz')
            old = archive.read_bytes() if archive.exists() else b''
            existing = set(gzip.decompress(old).decode().splitlines(keepends=True))
            fresh = [line for line in dict.fromkeys(lines) if line not in existing]
            if fresh:
                data = ''.join(fresh).encode()
                compressed = gzip.compress(data, mtime=0)
                temp = ARCH / ('.' + month + '.tmp')
                with open(temp, 'wb') as fh:
                    fh.write(old)
                    fh.write(compressed)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(temp, archive)
                moved_bytes += len(data)
                archive_bytes += len(compressed)
        temp = ARCH / ('.' + source + '.tmp')
        with open(temp, 'wb') as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temp, path)
        first = ARCH / (source + '.first.json')
        event = {'ts': now, 'tool': source, 'rows': len(rows), 'bytes': moved_bytes,
                 'gzip_bytes_added': archive_bytes, 'before_bytes': before, 'after_bytes': len(payload)}
        if rows or not first.exists():
            with open(ARCH / 'events.jsonl', 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(event) + '\n')
        if not first.exists():
            temp = ARCH / ('.' + source + '.first.tmp')
            with open(temp, 'w', encoding='utf-8') as fh:
                json.dump(event, fh)
            os.replace(temp, first)

def trim_history(hist, now):
    recent, rows = {}, []
    occurrences = {}
    for buyer, history in hist.items():
        for record in history:
            ts = record[0]
            if ts >= now - WEEK:
                recent.setdefault(buyer, []).append(record)
                continue
            key = buyer, tuple(record)
            occurrence = occurrences.get(key, 0)
            occurrences[key] = occurrence + 1
            rows.append(['hist', buyer, ts, record, occurrence])
    return recent, rows


def _native_run(a, kit):
    if a.get('dry'):
        return update(a, kit)
    with open(ARCH / '.customer_book.lock', 'ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return update(a, kit)


def our_shop(data):
    return data.get("shop") in (
        "lee-sungsoo",
        "https://<shop-public-url>:8443",
        "https://<shop-public-url>:8443/",
    )


def recorded_sale(event, orders, hist, ours):
    data = event["data"]
    buyer = data.get("buyer") or (orders.get(data.get("order")) or [None])[0]
    if buyer:
        hist.setdefault(buyer, []).append([event["ts"], int(ours(data)), data.get("sku")])
    return bool(buyer)


def ingest_events(state, events, ours):
    for event in sorted(events, key=lambda row: row["seq"]):
        seq = event["seq"]
        if seq <= state["cursor"]:
            continue
        data = event.get("data") or {}
        if event["kind"] == "order" and data.get("order"):
            state["orders"][data["order"]] = [data.get("buyer"), event["ts"]]
        elif event["kind"] == "settle":
            if data.get("sealed") and ours(data):
                state["pending"][str(seq)] = event
            else:
                recorded_sale(event, state["orders"], state["hist"], ours)
        state["cursor"] = seq
        state["ledger_at"] = event["ts"]


def settle_pending(state, resolve, ours):
    for seq, event in list(state["pending"].items()):
        verified = resolve(event)
        if verified is not event and recorded_sale(verified, state["orders"], state["hist"], ours):
            del state["pending"][seq]


def regular_summary(state, now):
    buyers, next_purchases = {}, []
    last_own = None
    for buyer, history in state["hist"].items():
        history.sort(key=lambda row: row[0])
        gaps = [later[0] - earlier[0] for earlier, later in zip(history, history[1:])]
        own = [row for row in history if row[1]]
        if own:
            mean = sum(gaps) / len(gaps) if gaps else None
            buyers[buyer] = {
                "our_n": len(own), "all_n": len(history), "last_ts": history[-1][0],
                "skus": dict(Counter(row[2] for row in history if row[2])),
                "mean_gap_s": mean, "next_expected_ts": history[-1][0] + mean if mean is not None else None,
                "our_share": round(len(own) / len(history), 3),
            }
            last_own = max(last_own or 0, own[-1][0])
        next_purchases.extend(after[1] for before, after in zip(history, history[1:]) if before[1])
    return {"updated": now, "cursor": state["cursor"], "ledger_at": state["ledger_at"],
            "last_purchase_at": last_own, "pending_sealed": len(state["pending"]), "buyers": buyers,
            "summary": {"our_buyers": len(buyers),
                        "repeat_buyers": sum(row["our_n"] >= 2 for row in buyers.values()),
                        "retention": round(sum(next_purchases) / len(next_purchases), 3) if next_purchases else 0.0,
                        "pairs_from_us": len(next_purchases)}}


def update(a, kit):
    dry = a.get("dry") is True
    fixture = a.get("fixture", {}) if dry else {}
    path = Path("data/customer_book.json")
    old = fixture.get("old") if "old" in fixture else json.loads(path.read_text()) if path.is_file() else {}
    state = {
        "cursor": old.get("cursor", 0), "ledger_at": old.get("ledger_at"),
        "orders": old.get("orders", {}), "hist": old.get("hist", {}), "pending": old.get("pending", {}),
    }
    proof = run_path("../meta/agent/sealed_ledger.py")
    deadline = time.monotonic() + (10 if a.get("book_sync") else 24)
    if dry:
        ingest_events(state, fixture.get("events", ()), our_shop)
    else:
        for _ in range(100):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                response = httpx.get(kit.market + "/api/ledger", params={"after": state["cursor"]},
                                     timeout=min(remaining, 4))
                response.raise_for_status()
                events = response.json()
                if not isinstance(events, list):
                    break
                last = state["cursor"]
                ingest_events(state, events, our_shop)
                if len(events) < 500 or state["cursor"] == last:
                    break
            except (httpx.HTTPError, ValueError):
                break

    def resolve(event):
        if dry:
            reply = fixture.get("proofs", {}).get(str(event["seq"]))
            if reply is None:
                return event
            try:
                return proof["verify"](event, reply)
            except ValueError:
                return event
        def fetch(sequence):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            response = httpx.get(kit.market + "/api/ledger/sealed", params={"seq": sequence},
                                 headers={"Authorization": "Bearer " + kit.token("shop")},
                                 timeout=min(remaining, 2))
            response.raise_for_status()
            return response.json()
        try:
            return proof["hydrate"](event, ARCH / "sealed", fetch)
        except (TimeoutError, httpx.HTTPError, OSError, ValueError, KeyError, TypeError):
            return event

    settle_pending(state, resolve, our_shop)
    now = fixture.get("now", time.time())
    # Keep orders for unresolved private receipts even after the ordinary order horizon.
    pending_orders = {row["data"].get("order") for row in state["pending"].values()}
    last = state["ledger_at"] or now
    state["orders"] = {key: value for key, value in state["orders"].items()
                       if value[1] >= last - 7200 or key in pending_orders}
    state["hist"], archive = trim_history(state["hist"], now)
    regulars = regular_summary(state, now)
    if dry:
        return regulars
    save_records("customer_book", state, archive, now)
    temporary = ARCH / ".regulars.next"
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(regulars, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, Path("data/regulars.json"))
    return {"file": "data/regulars.json", "cursor": state["cursor"], "summary": regulars["summary"]}
