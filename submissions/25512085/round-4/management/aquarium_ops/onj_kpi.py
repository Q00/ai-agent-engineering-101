"""Aggregate owner-only figures. No wallet IDs, customers, JWTs or text in the display feed."""
import base64
import collections
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import time
import uuid

SHOP = "온종일마트"


def read(p):
    return json.loads(p.read_bytes())


def write(path, value):
    tmp = path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(",",":"), allow_nan=False), encoding="utf8")
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def checkout(row):
    code = (row.get("checkout") or {}).get("jwt_sha256")
    if not isinstance(code,str) or len(code)!=64:
        return None
    try:
        return base64.urlsafe_b64encode(bytes.fromhex(code)).decode().rstrip("=")
    except ValueError:
        return None


def rows(path, cutoff, cap):
    with path.open("rb") as f:
        f.seek(max(0, f.seek(0,2)-cap))
        if f.tell():
            f.readline()
        for line in f:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("ts",0) >= cutoff:
                yield row


def ledger(root, now, get):
    cache = read(root/"app/customer-flow/ledger_settle_cache.json")
    aliases = {k.rstrip("/") for k,s in cache["url_to_name"].items() if s==SHOP} | {SHOP}
    book = root.parent/"client-app/onj-release-1213/ledger_daily.json"
    start = now-86400
    state = read(book) if book.exists() else {}
    if not state or state["through"] < start:
        first = min((r["seq"] for r in cache["settles"] if r["ts"] >= start-3600),default=None)
        if not first:
            raise ValueError("missing market cursor")
        state = dict(seq=max(0,first-500),first=None,through=0,ours=[])
    curs = state["seq"]
    events = [r for r in state["ours"] if r["ts"]>=start]
    for _ in range(40):
        page = get("/api/ledger?after="+str(curs))
        page = page if isinstance(page,list) else page["events"]
        if not page:
            break
        for e in page:
            if e["seq"]!=curs+1:
                raise ValueError("market sequence gap")
            curs=e["seq"]
            state["first"]=state["first"] or e["ts"]
            state["through"]=e["ts"]
            d=e.get("data") or {}
            if e["kind"]=="join" and d.get("name")==SHOP:
                aliases.add(d["url"].rstrip("/"))
            if e["ts"]<start or str(d.get("shop","")).rstrip("/") not in aliases:
                continue
            kind=e["kind"]
            if kind not in ("expire","supply","settle"):
                continue
            events.append(dict(seq=curs,ts=e["ts"],kind=kind,
                               **{k:d[k] for k in ("sku","unit","quantity","qty","amount","shop_fee",
                                     "sealed","checkout_hash","cost","storage","total","fees") if k in d}))
        if len(page)<500:
            break
        time.sleep(.15)
    else:
        raise ValueError("incomplete market window")
    if not state["first"] or state["first"]>start or curs<cache["last_seq"]:
        raise ValueError("insufficient coverage")
    state.update(seq=curs,ours=events)
    write(book,state)
    return events


def summarize(events, costs):
    settled=[r for r in events if r["kind"]=="settle"]
    sales=[r for r in settled if type(r.get("amount")) is int and type(r.get("shop_fee")) is int]
    supply=[r for r in events if r["kind"]=="supply"]
    storage=sum(r.get("storage") or 0 for r in supply)
    expired=sum(r["cost"] for r in events if r["kind"]=="expire")
    revenue=sum(r["amount"] for r in sales)
    cost=[costs.get(r.get("unit"),{}).get("cost") for r in sales]
    missing=sum(type(x) is not int for x in cost)+len(settled)-len(sales)
    profit=None if missing else revenue-sum(r["shop_fee"] for r in sales)-sum(cost)-storage-expired-sum(r.get("fees") or 0 for r in supply)
    return dict(sales=len(settled),revenue=revenue,unknown=missing,storage=storage,expired=expired,
                net=profit,stock_in=sum(r["qty"] for r in supply),last_supply=max((r["ts"] for r in supply),default=0))


def metrics(root, events, now):
    app=root/"app"
    journal=root/"market_input/supply_batch_progress.jsonl"
    pending=set()
    try:
        log = journal.read_bytes()
    except PermissionError:
        log = None
    for raw in (log or b"").splitlines():
        r=json.loads(raw)
        if r["stage"]=="pay":
            pending.add(r["quote"])
        if r["stage"]=="confirmed":
            pending.discard(r["quote"])
    board=read(app/"market-board/board.json")
    market=read(app/"live_market.json")
    stock=read(app/"market-control/shop_catalog.json")
    live=read(app/"market-control/live_inventory.json")
    board_ok=0<=now-board["updated_at"]<300
    sync=(0<=now-stock["generated_at"]<100 and 0<=now-live["updated_at"]<100
          and stock["total_units"]==live["total_units"] and live["unknown_grade_skus"]==0)
    day=now-86400
    info=summarize(events,read(root/"market_input/telemetry_unit_costs.json"))
    talk=[r for r in rows(root/"logs/talk.jsonl",day,16<<20) if r.get("from") and r.get("from")!="손님-체험"]
    hour=[r for r in talk if r["ts"]>=now-3600]
    def timeout(r):
        return str(r.get("reply","")).startswith("확인하는 데 조금 시간이 걸리고")
    ts=[r["elapsed_ms"] for r in talk if type(r.get("elapsed_ms")) is int]
    trials=[r for r in rows(root/"logs/react.jsonl",day,8<<20) if r["action"]=="supply_batch"][-15:]
    failed=0
    for r in reversed(trials):
        if "batch_verification_failed" not in str(r.get("observation","")):
            break
        failed+=1
    info.update(generated_at=now,rank=market.get("rank") if now-market["ts"]<100 else None,
                shops=market.get("total_shops"),balance=board["me"].get("wallet_credits") if board_ok else None,
                stock_current=sync, skus=live["total_skus"],units=live["total_units"],
                carry=stock.get("estimated_goods_carry_per_hour") if sync else None,
                costly=[dict(name=x["name"][:34],hourly=x["hourly"]) for x in stock.get("goods_carry",[])[:3]] if sync else [],
                visitors=len({r["from"] for r in hour}),attachments=len({checkout(r) for r in hour if checkout(r)}),
                hour_settled=sum(x["kind"]=="settle" and x["ts"]>=now-3600 for x in events),
                hour_busy=sum(timeout(r) for r in hour), turns=len(talk),
                busy=sum(timeout(r) for r in talk),median_seconds=round(statistics.median(ts)/1000,1) if ts else None,
                delivered=len({checkout(r) for r in talk if checkout(r)}),
                signed=sum(1 for r in rows(root/"logs/checkout_audit.jsonl",day,2<<20)),
                pending=(len(pending) if log is not None else None),journal_pct=round(journal.stat().st_size/1048576*100,1),
                batch_errors=failed, last_batch=trials[-1]["ts"] if trials else 0)
    return info
