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
import onj_accounts as accounts
import onj_network as network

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
    if not isinstance(code,str) or not accounts.HASH.fullmatch(code):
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


def shop_event(e, aliases):
    d=e.get("data") or {}
    if e["kind"]=="join" and d.get("name")==SHOP:
        aliases.add(d["url"].rstrip("/"))
    if str(d.get("shop","")).rstrip("/") not in aliases or e["kind"] not in ("expire","supply","settle"):
        return None
    row=dict(seq=e["seq"],ts=e["ts"],kind=e["kind"],
             **{k:d[k] for k in ("sku","unit","quantity","qty","amount","shop_fee",
                "sealed","checkout_hash","cost","storage","total","fees","skus") if k in d})
    if e["kind"]=="supply":
        row["tx_hash"]=d.get("tx_hash")
    return row


def backfill_exits(cache, aliases, start, get):
    """One-time migration of a 24h-only cache. Require coverage at both ends."""
    since=start-6*3600
    first=min((r["seq"] for r in cache["settles"] if r["ts"]>=since),default=None)
    if not first:
        raise ValueError("no historical cursor")
    cursor=max(0,first-500)
    covered=False
    history=[]
    aliases=set(aliases)
    for _ in range(12):
        page=get("/api/ledger?after="+str(cursor))
        page=page if isinstance(page,list) else page["events"]
        if not page:
            break
        for e in page:
            if e["seq"]!=cursor+1:
                raise ValueError("historical sequence gap")
            cursor=e["seq"]
            covered=covered or e["ts"]<=since
            if e["ts"]>=start:
                if not covered:
                    raise ValueError("insufficient historical coverage")
                return history
            row=shop_event(e,aliases)
            if row and e["ts"]>=since:
                history.append(row)
        time.sleep(.15)
    raise ValueError("incomplete historical window")


def ledger(root, now, get, book=None):
    cache = read(root/"app/customer-flow/ledger_settle_cache.json")
    aliases = {k.rstrip("/") for k,s in cache["url_to_name"].items() if s==SHOP} | {SHOP}
    book = book or root.parent/"client-app/onj-release-1213/ledger_costed.json"
    start = now-86400
    state = read(book) if book.exists() else {}
    fresh=state.get("version")!=3 or state["through"] < start
    if fresh:
        first = min((r["seq"] for r in cache["settles"] if r["ts"] >= start-39600),default=None)
        if not first:
            raise ValueError("missing market cursor")
        state = dict(version=3,seq=max(0,first-500),first=None,through=0,ours=[])
    # The active list remains exactly 24 hours. Keep a separate bounded slice for
    # yesterday's matching intervals, never feed it to the planner or conversion.
    since=start-6*3600
    history_from=max(since,state.get("history_from",start))
    history=[r for r in state.get("exited",[])+state["ours"] if since<=r["ts"]<start]
    if not fresh and "history_from" not in state:
        try:
            history=backfill_exits(cache,aliases,start,get)
            history_from=since
        except (OSError, ValueError, KeyError, TypeError, TimeoutError):
            # A missing comparison must not interrupt the active feed.
            history,history_from=[],start
    curs = state["seq"]
    prior = max([state.get("prior_charge",0)]+[r["ts"] for r in state["ours"] if r["ts"]<start
                and r["kind"]=="supply" and (r.get("storage") or 0)>0])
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
            row=shop_event(e,aliases)
            if not row:
                continue
            if e["ts"]<start:
                if row["kind"]=="supply" and (row.get("storage") or 0)>0:
                    prior=max(prior,e["ts"])
                if e["ts"]>=since:
                    history.append(row)
                continue
            events.append(row)
        if len(page)<500:
            break
        time.sleep(.15)
    else:
        raise ValueError("incomplete market window")
    if not state["first"] or state["first"]>start or curs<cache["last_seq"]:
        raise ValueError("insufficient coverage")
    network.reconcile(events)
    if fresh:
        history_from=max(since,state["first"])
    network.reconcile(history)
    state.update(seq=curs,ours=events,prior_charge=prior,exited=history,
                 history_from=history_from,window_start=start)
    write(book,state)
    audit=rows(root/"logs/checkout_audit.jsonl",start-125,4<<20) if any(e.get("sealed") for e in events) else ()
    return accounts.resolve(root, events, audit)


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
    fees=network.charges(supply)
    if profit is not None:
        profit-=fees["network_total"]
    return dict(**fees,sales=len(settled),revenue=revenue,unknown=missing,storage=storage,expired=expired,
                net=profit,stock_in=sum(r["qty"] for r in supply),last_supply=max((r["ts"] for r in supply),default=0),
                private_confirmed=sum(bool(r.get("verified_private")) for r in settled),
                private_unknown=sum(bool(r.get("sealed")) and not r.get("verified_private") for r in settled),
                margin=None if missing else revenue-sum(r["shop_fee"] for r in sales)-sum(cost))


def profit_windows(events, history, start, history_from, costs):
    """Separate new billed activity from the signed impact of leaving the 24h window."""
    def part(rows):
        s=summarize(rows,costs)
        return dict(sales=s["sales"],margin=s["margin"],storage=s["storage"],expired=s["expired"],
                    fees=sum(r.get("fees") or 0 for r in rows if r["kind"]=="supply"),
                    network=s["network_total"],waiting=s["network_waiting"],net=s["net"])
    current=part(events)
    result=[]
    for hours in (1,3,6):
        cutoff=start-hours*3600
        split=cutoff+86400
        new=part([e for e in events if e["ts"]>=split])
        left=impact=delta=None
        if history_from<=cutoff:
            removed=[e for e in history if cutoff<=e["ts"]<start]
            left=part(removed)
            if left["net"] is not None and not left["waiting"]:
                impact=-left["net"]
                # Each 24h total rounds the sum of receipt fees just once.
                previous=part(removed+[e for e in events if e["ts"]<split])
                if current["net"] is not None and previous["net"] is not None and not current["waiting"]:
                    delta=current["net"]-previous["net"]
        result.append(dict(hours=hours,recent=new,excluded=left,impact=impact,change=delta))
    return result


def metrics(root, events, now, book=None):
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
          and stock.get("source")=="authenticated_inventory" and stock["total_units"]==live["total_units"]
          and live["unknown_grade_skus"]==0 and live.get("grade_count_mismatch_skus")==0
          and {(r["sku"],r["grade"]):r["quantity"] for r in stock["rows"]}==
          {(r["sku"],g):r["grade_"+g.lower()] for r in live["items"] for g in "ABC" if r["grade_"+g.lower()]})
    day=now-86400
    costs=read(root/"market_input/telemetry_unit_costs.json")
    info=summarize(events,costs)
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
    cursor = read(book or root.parent/"client-app/onj-release-1213/ledger_costed.json")
    start=cursor.get("window_start",day)
    exited=cursor.get("exited",[])
    if any(e.get("sealed") for e in exited):
        audit=rows(root/"logs/checkout_audit.jsonl",start-6*3600-125,8<<20)
        exited=accounts.resolve(root,exited,audit)
    info["profit_windows"]=profit_windows(events,exited,start,cursor.get("history_from",start),costs)
    info["profit_asof"]=start+86400
    storage,tail=accounts.accrued(events,cursor.get("prior_charge"),now,info["carry"])
    info.update(storage_estimate=storage,storage_tail=tail,ledger_at=cursor["through"],
                period_net=None if storage is None or info["net"] is None else info["net"]+info["storage"]-storage,
                windows=accounts.performance(talk,events,now,checkout))
    try:
        import onj_economy
        info["plan"]=onj_economy.make_plan(root,events,now,info,talk,checkout)
    except (ValueError,TypeError,KeyError,AttributeError,OSError,ImportError) as exc:
        info["plan"]={"active":False,"error":type(exc).__name__}
    return info
