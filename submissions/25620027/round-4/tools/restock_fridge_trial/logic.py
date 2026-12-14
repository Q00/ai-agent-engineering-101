"""Owner-approved one-unit appliance exceptions using the existing marketplace payment path."""
import hashlib
import json

import httpx

FRIDGE = "G4e4eabdb"
SKU = FRIDGE
DRYER = "G84e88e11"
CAPS = {"G82f7c287":26000, "G59e3e5ff":100000, "G7f82f04e":190000, FRIDGE:400000, DRYER:430000}
FLOOR = 3800 * 10**18
RPC = "https://rpc-testnet.maroo.io"
MARKER = "appliance-trial-1128.json"
LEGACY = "refrigerator-trial-1128.json"
STOP = {"accepted","pending","received","already_present"}


def marks(root,read):
    current=read(root/MARKER,{})
    previous=read(root/LEGACY,{})
    if FRIDGE not in current and previous:
        current[FRIDGE]=previous
    return current


def exempted(root,read,row):
    if row["sku"] not in CAPS:return False
    saved=marks(root,read).get(row["sku"],{})
    return bool(saved.get("tx_hash") and row.get("tx_hash")==saved["tx_hash"])


def filter_plan(ctx,result):
    for key in ("plan","confirmed","floor","regular","trial"):
        ctx[key]=[item for item in ctx[key] if item[0] not in CAPS]
    for key in ("booked","demand"):
        for sku in CAPS:ctx.get(key,{}).pop(sku,None)
    brake=ctx["brake"]
    brake["primary_ab"]=[r for r in brake.get("primary_ab",[]) if r.get("sku") not in CAPS]
    if "orders" in brake.get("long_stock",{}):
        brake["long_stock"]["orders"]=[p for p in brake["long_stock"]["orders"] if p[0] not in CAPS]
    result["plan"]=[r for r in result.get("plan",[]) if r["sku"] not in CAPS]


def price_valid(sku,catalog,rows):
    retail=catalog.get("list_price")
    if catalog.get("kind")!="goods" or type(retail) is not int:return False
    actual=[r for r in rows if isinstance(r,dict) and r.get("sku")==sku and r.get("grade") in ("A","B")]
    return (len(actual)==2 and {r["grade"] for r in actual}=={"A","B"}
            and all(type(r.get("price")) is int and 0<r["price"]<=retail for r in actual))


def check(payload,market,cap,gas_fits):
    total=payload.get("total")
    fees=[payload.get(k) for k in ("goods","storage","forum_fees")]
    if type(total) is not int or not 0<total<=cap or any(type(n) is not int or n<0 for n in fees) or sum(fees)!=total:
        return "price_cap"
    units=payload.get("units")
    if not isinstance(units,list) or len(units)!=1 or not isinstance(units[0],dict) or units[0].get("grade") not in ("A","B"):
        return "grade_rejected"
    pay,quote=payload.get("pay"),payload.get("quote")
    if not isinstance(pay,dict) or not isinstance(quote,str):return "invalid_contract"
    try:
        wei=int(pay["wei"])
        if (wei!=total*int(market["credit_wei"]) or pay["to"].casefold()!=market["market_address"].casefold()
                or pay["data"]!="0x"+hashlib.sha256(quote.encode()).hexdigest()):
            return "invalid_contract"
        if not gas_fits(pay["to"],wei,pay["data"]):return "wallet_floor"
    except (ValueError,TypeError,KeyError,AttributeError,httpx.HTTPError):
        return "wallet_or_contract_unavailable"
    return None


def own(data,name):
    return str(data.get("shop") or "").casefold()==str(name).casefold()


def sales_anchor(fridge,public,name,shop_urls):
    if fridge.get("settled_at"):return fridge["settled_at"]
    tx=fridge.get("tx_hash")
    if fridge.get("state")!="received" or fridge.get("grade") not in ("A","B") or not tx:return None
    units={v for v in fridge.get("units",[]) if isinstance(v,str)}
    for r in public:
        data=r.get("data") or {}
        if (r.get("kind")=="supply" and data.get("sku")==FRIDGE and data.get("tx_hash")==tx
                and own(data,name) and data.get("qty")==1):
            units.update(v for v in data.get("units",[]) if isinstance(v,str))
    if len(units)!=1:return None
    fridge["units"]=sorted(units)
    for r in public:
        data=r.get("data") or {}
        seller=str(data.get("shop") or "").rstrip("/").casefold()
        if (r.get("kind")=="settle" and data.get("sku")==FRIDGE and data.get("unit") in units
                and seller in shop_urls and type(r.get("ts")) in (int,float)):
            return r["ts"]
    return None


def fits_quote(rpc,address,to,wei,data):
    def value(method,*params):
        r=rpc(RPC,json={"jsonrpc":"2.0","id":1,"method":method,"params":list(params)},timeout=3)
        r.raise_for_status()
        return int(r.json()["result"],16)
    balance=value("eth_getBalance",address,"pending")
    gas=value("eth_estimateGas",{"from":address,"to":to,"value":hex(wei),"data":data})
    price=value("eth_gasPrice")
    return balance-wei-max(205*10**15,gas*12//10*price*2)>=FLOOR


def rate_retry(response,attempt_state,pending,now,end):
    if response.status_code!=429 or attempt_state!="attempted" or pending:
        return None
    try:wait=response.json().get("wait")
    except (ValueError,AttributeError):return None
    if type(wait) in (int,float) and 0<=wait<=10 and now+wait+.8<end-25:
        return wait+.8
    return None


def attempt(result,ctx,root,get,post,rpc,kit,observer,clock,pause):
    read,save=ctx["ops"]["read"],ctx["ops"]["save"]
    if (root/'close-liquidation.json').is_file():
        import runpy
        close=runpy.run_path('tools/shop_checkout_pricing/logic.py')
        if close['l4_stop'](root,clock()):return marks(root,read)
        ctx={**ctx,'coin':close['l4_guarded_coin'](root,ctx['coin'])}
    marker=root/MARKER
    state=marks(root,read)
    if ctx["blocked"] or result.get("error"):
        return state
    slot,end=ctx["slot"],ctx["end"]
    if clock()>=end-25:return state
    owner_prices=read(root/"owner-prices.json",[])
    catalog={r["sku"]:r for r in ctx["catalog"]}
    existing={u["sku"] for u in get("/api/inventory")["units"] if u.get("status","stock")=="stock"}
    fridge=state.get(FRIDGE,{})
    if fridge:
        shops={str(u).rstrip("/").casefold() for u in (kit.name,kit.shop_url,*(ctx["basis"].get("aliases") or []))}
        anchor=sales_anchor(fridge,ctx["public"],kit.name,shops)
        if anchor:fridge["settled_at"]=anchor
        save(marker,state)
    for sku,cap in sorted(CAPS.items(),key=lambda item:item[1]):
        if sku==DRYER and not fridge.get("settled_at"):continue
        old=state.get(sku,{})
        if old.get("state") in STOP or old.get("slot")==slot:continue
        scope=root/"home-pay"/sku
        pending=scope/"supply-payment.json"
        if pending.is_file():break
        if sku in existing:
            state[sku]={"state":"already_present","at":int(clock()),"slot":slot,"sku":sku}
            save(marker,state)
            continue
        if not price_valid(sku,catalog.get(sku,{}),owner_prices):continue
        wait=max(0,ctx["state"].get("last_quote",0)+10.2-clock())
        if clock()+wait>=end-25:break
        if wait:pause(wait)
        record={"state":"attempted","at":int(clock()),"slot":slot,"sku":sku}
        state[sku]=record
        save(marker,state)
        ctx["state"]["last_quote"]=clock()
        save(ctx["file"],ctx["state"])
        def guarded(body):
            response=post(body)
            if body.get("sku")!=sku or response.status_code!=402:return response
            payload=response.json()
            reason=check(payload,ctx["market"],cap,lambda to,w,d:fits_quote(rpc,kit.address("shop"),to,w,d))
            units=payload.get("units")
            grades=[v.get("grade") for v in units if isinstance(v,dict)] if isinstance(units,list) else []
            record.update(state="rejected" if reason else "accepted",reason=reason,total=payload.get("total"),grades=grades)
            save(marker,state)
            if observer:
                try:observer["observe_response"](root,slot,int(clock()),body,response.status_code,payload)
                except (OSError,ValueError,KeyError,TypeError):pass
            return httpx.Response(422,json={"error":reason}) if reason else response
        receipt=ctx["coin"]["supply"](guarded,get,kit,scope,{"sku":sku,"qty":1},cap,clock,pause)
        retry=rate_retry(receipt,record["state"],pending.is_file(),clock(),end)
        if retry is not None:
            pause(retry)
            ctx["state"]["last_quote"]=clock()
            save(ctx["file"],ctx["state"])
            receipt=ctx["coin"]["supply"](guarded,get,kit,scope,{"sku":sku,"qty":1},cap,clock,pause)
        if receipt.status_code==200:
            actual=receipt.json()
            units=actual.get("units",[])
            grade=units[0].get("grade") if len(units)==1 and isinstance(units[0],dict) else None
            record.update(state="received",tx_hash=actual["tx_hash"],at=int(clock()),grade=grade,
                          units=[u["unit"] for u in units if isinstance(u,dict) and isinstance(u.get("unit"),str)])
            save(marker,state)
            ctx["policy"]["remember_costs"](ctx["basis"],units)
            save(root/"restock-cost-basis.json",ctx["basis"])
        elif pending.is_file():
            record["state"]="pending"
            save(marker,state)
            break
        else:
            try:reason=receipt.json().get("error")
            except (ValueError,AttributeError):reason=None
            if record["state"]=="attempted" or record["state"]=="accepted" and receipt.status_code==422:
                record.update(state="rejected",reason=reason or f"http_{receipt.status_code}")
        save(marker,state)
    return state


def run(args,kit):
    return {"supported":"authorized appliance A/B one-unit exception"}
