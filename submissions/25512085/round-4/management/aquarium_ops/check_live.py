"""Read-only December 13 acceptance check on Aquarium. Prints only aggregates.
Run with the client runtime and the release directory on sys.path, in the first
24 hours after recovery. Requires the independent feeds to have caught up.
"""
from collections import Counter
import datetime as dt
import hashlib
import io
import json
import statistics
import time
import ast

from release import P, A, W, R, K
from onj_kpi import read, rows, checkout
from onj_accounts import resolve, performance
from onj_advice import cap_args
from supply_guard import inspect_journal

START = 1797093649
ARCHIVE = "0b712b85b0d10f15c0ce673519d209099ee199c65121ebdc218f1e5255c1d379"


def validate():
    now = time.time()
    print("Inventory, supply, conversation, settlement checks",dt.datetime.now().astimezone().isoformat())
    assert 0 < now-START < 86400
    assert hashlib.sha256((R/"archive"/(ARCHIVE+".jsonl")).read_bytes()).hexdigest()==ARCHIVE
    raw = (P/"market_input/supply_batch_progress.jsonl").read_bytes()
    report, _ = inspect_journal(raw, now)
    assert report["size"] < 1048576 and not report["pending"]
    meta = read(P/"tools/.active/supply_batch.json")
    assert meta["version"] == 5
    src = (P/"tools/.versions/supply_batch"/meta["bundle_sha"]/"logic.py").read_bytes()
    parser = next(x for x in ast.parse(src).body if isinstance(x,ast.FunctionDef) and x.name=="_journal_state")
    scope = dict(json=json,_USAGE_MAX_BYTES=1048576)
    exec(compile(ast.Module([parser],type_ignores=[]),"journal-v5","exec"),scope)
    _,quotes,pending,_ = scope["_journal_state"](io.BytesIO(raw),[4,0,0])
    assert not pending and len(quotes)==report["pays"]
    print("PASS original archive verified, v5 bytes, unique payments, pending",len(raw),len(quotes),len(pending))
    purchases = [r for r in map(json.loads,raw.splitlines()) if r["stage"]=="pay" and r["window"][1]>=START]
    assert purchases and not any(r["sku"] in ("G831b99a0","Gee8c9d75") for r in purchases)
    state = read(R/"ledger_costed.json")
    assert state["first"] <= now-86400 and now-state["through"]<600
    ledger = [r for r in state["ours"] if r["ts"]>=START]
    ledger = resolve(P,ledger,rows(P/"logs/checkout_audit.jsonl",START-125,4<<20))
    supplies = [r for r in ledger if r["kind"]=="supply"]
    paid=Counter((r["sku"],r["wei"]) for r in purchases)
    actual=Counter((r["sku"],(r["total"]+(r.get("storage") or 0)+(r.get("fees") or 0))*10**15) for r in supplies)
    print("Journal and market supply counts",len(purchases),len(supplies))
    assert paid==actual, "Check time of last ledger sync against journal before investigating"
    print("PASS supply count, merchandise and gross debit",len(supplies),sum(r["total"] for r in supplies),
          sum(r["wei"] for r in purchases)//10**15)
    cat = read(A/"market-control/shop_catalog.json")
    live = read(A/"market-control/live_inventory.json")
    assert 0<=now-cat["generated_at"]<90 and 0<=now-live["updated_at"]<100
    assert not (live["unknown_grade_skus"] or live["grade_count_mismatch_skus"])
    expected = {(r["sku"],r["grade"]):r["quantity"] for r in cat["rows"]}
    found = {(r["sku"],g):r["grade_"+g.lower()] for r in live["items"] for g in "ABC" if r["grade_"+g.lower()]}
    assert expected == found and sum(found.values()) == live["total_units"] == cat["total_units"]
    print("PASS every SKU and grade, units",live["total_skus"],live["grade_totals"],live["total_units"])
    talk=[r for r in rows(P/"logs/talk.jsonl",START,16<<20) if r.get("from") and r["from"]!="손님-체험"]
    busy=sum(str(r.get("reply")).startswith("확인하는 데 조금 시간이 걸리고") for r in talk)
    print("Since recovery, replies, median seconds, timeouts",len(talk),statistics.median(r["elapsed_ms"] for r in talk)/1000,busy)
    ready = 1797095472  # 02:11:12 KST, first wake after second restart
    steady = [r for r in talk if r["ts"]-r["elapsed_ms"]/1000>=ready]
    if steady:
        print("Requests starting after morning wake, count, median seconds, timeouts",len(steady),
              statistics.median(r["elapsed_ms"] for r in steady)/1000,
              sum(str(r.get("reply")).startswith("확인하는 데 조금 시간이 걸리고") for r in steady))
    batches = [r["outcome"]["result"] for r in rows(P/"logs/react.jsonl",START,8<<20)
               if r.get("action")=="supply_batch" and r.get("outcome")]
    print("Batches with purchases, successful no-ops, blocked",
          sum(r.get("ok") and r.get("confirmed_total_credits",0)>0 for r in batches),
          sum(r.get("ok") and r.get("confirmed_total_credits",0)==0 for r in batches),
          sum(not r.get("ok") for r in batches))
    signed={r["jwt_sha256"]:r["price"] for r in rows(P/"logs/checkout_audit.jsonl",START,2<<20)}
    delivered={checkout(r):r["checkout"] for r in talk if checkout(r)}
    matches=[s for s in ledger if s["kind"]=="settle" and s.get("checkout_hash") in delivered]
    assert all(signed.get(o["jwt_sha256"])==o["price"] for o in delivered.values())
    assert matches and all(s["amount"]==delivered[s["checkout_hash"]]["price"] for s in matches)
    print("PASS signature, attachment and ledger price, counts",len(signed),len(delivered),len(matches))
    start2=dt.datetime(2026,12,13,13,56,48,tzinfo=dt.timezone(dt.timedelta(hours=9))).timestamp()
    after=[r for r in talk if r["ts"]-r["elapsed_ms"]/1000>=start2]
    recent={checkout(r) for r in after if checkout(r)}
    issued={r["jwt_sha256"] for r in rows(P/"logs/checkout_audit.jsonl",start2,2<<20)}
    confirmed=[s for s in matches if s["checkout_hash"] in recent]
    print("Since 13:56:48 KST, signed, attached, confirmed",len(issued),len(recent),len(confirmed))
    print("After change, mature conversions exclude last 4 minutes",performance(after,ledger,now,checkout)[0])
    print("After change, supply entries and goods cost",len([r for r in supplies if r["ts"]>=start2]),
          sum(r["total"] for r in supplies if r["ts"]>=start2))
    kpi=read(A/"store-presence/owner-summary.json")
    assert now-kpi["generated_at"]<240 and not kpi["pending"] and kpi["stock_current"]
    visits=read(A/"customer-flow/flow.json")["windows"]["24h"]
    assert visits["our_buy"]<=kpi["sales"]
    print("24h visits, attached sessions, store visits with purchase, receipts",
          visits["total_visits"],visits["quoted_total"],visits["our_buy"],kpi["sales"])
    print("24h revenue, net estimate, collected storage, expired cost, estimated carry/h",
          kpi["revenue"],kpi["net"],kpi["storage"],kpi["expired"],kpi["carry"])
    print("PASS fresh owner feed, no unconfirmed payments")
    assert kpi["private_unknown"]==0
    assert kpi["network_waiting"]==0
    assert kpi["network_total"]==kpi["network_actual"]
    print("PASS supply receipts, confirmed network expense and next marginal allowance",
          kpi["network_confirmed"], kpi["network_actual"], kpi["network_next"])
    assert kpi["period_net"]==kpi["net"]+kpi["storage"]-kpi["storage_estimate"]
    print("PASS 24h sealed confirmed, unresolved, allocated storage and period estimate",
          kpi["private_confirmed"],kpi["private_unknown"],kpi["storage_estimate"],kpi["period_net"])
    plan=kpi["plan"]
    args=cap_args(P,{},now)
    assert plan["active"] and all(0<=x["cap"]<=x["base"] for x in plan["targets"])
    assert all(x["sku"] in args["exclude_skus"] for x in plan["clearance"])
    assert all(x["sku"] in args["exclude_skus"] for x in plan["targets"] if not x["cap"] and x["source"]=="owner")
    print("PASS quantity bounds, clearance exclusions. Lines, excluded, overrides, hourly clearance carry",
          len(plan["targets"]),len(args["exclude_skus"]),len(args["qty_override"]),sum(x["hourly"] for x in plan["clearance"]))
    for file in [W/"ops_watchdog.py", W/"restock_demand_review.py", W/"customer_flow_feed.py",
                 W/"onj_accounts.py",W/"onj_economy.py",W/"onj_network.py",K/"onj_advice.py",
                 W/"onj_kpi.py",K/"agent_kit.py",K/"market_kit.py",K/"onj_stock.py",K/"onj_turn.py",K/"onj_service.py",
                 K/"onj_prices.py",K/"harness_bdi.py",K/"harness_tool_linter.py",K/"harness_tool_router.py",
                 A/"market-board/index.html",A/"customer-flow/index.html",A/"store-presence/index.html",
                 A/"store-presence/visitors.js"]:
        print(file.relative_to(P.parent).as_posix(),hashlib.sha256(file.read_bytes()).hexdigest()[:16])


if __name__=="__main__":
    validate()
