import os, json, time, hashlib, math
import httpx

SKUS={"Ge7c7a1f6","Gee21123c","Gfb75cab6"}
BASE="https://market.ourolabs.ai"

def bad(reason, **kw):
    out={"status":"blocked","reason":reason}
    out.update(kw)
    return out

def finite_int(x):
    return type(x) is int and x >= 0 and not isinstance(x,bool)

def run(args, kit):
    if kit.testing:
        return {"status":"blocked","reason":"testing_no_side_effects"}
    if not isinstance(args,dict): return bad("invalid_args")
    mode=args.get("mode")
    if mode not in ("quote","execute"): return bad("invalid_mode")
    sku=args.get("sku")
    if sku not in SKUS or args.get("qty",1)!=1: return bad("sku_or_quantity_not_allowed")
    now=int(time.time())
    headers={"authorization":"Bearer "+kit.token("shop"),"content-type":"application/json"}
    if mode=="quote":
        try:
            r=httpx.post(BASE+"/api/supply",json={"sku":sku,"qty":1},headers=headers,timeout=30)
            if r.status_code<200 or r.status_code>=300: return bad("quote_http",http_status=r.status_code)
            raw=r.content
            q=r.json()
        except Exception as e: return bad("quote_unavailable",error=type(e).__name__)
        if not isinstance(q,dict): return bad("quote_not_object")
        required=("quote_id","sku","unit","grade","expiry","goods","fees","storage","deadline")
        if any(k not in q for k in required): return bad("missing_quote_fact",missing=[k for k in required if k not in q])
        for k in ("goods","fees","storage","deadline"):
            if not finite_int(q[k]): return bad("invalid_quote_fact",field=k)
        if not isinstance(q["quote_id"],str) or not q["quote_id"]: return bad("invalid_quote_id")
        if q["sku"]!=sku or not isinstance(q["unit"],str) or not isinstance(q["grade"],str): return bad("quote_identity_mismatch")
        if not (isinstance(q["expiry"],(int,float)) and not isinstance(q["expiry"],bool) and math.isfinite(q["expiry"]) and q["expiry"]>=0): return bad("invalid_expiry")
        if q["deadline"]<=now: return bad("quote_expired")
        total=q["goods"]+q["fees"]+q["storage"]
        if total>10000: return bad("cap_exceeded",total=total)
        path=os.path.join("demand_bound_records",q["quote_id"]+".json")
        if os.path.exists(path): return bad("quote_already_captured")
        rec={"schema":"demand-bound-restock-100-v1","quote":q,"raw_sha256":hashlib.sha256(raw).hexdigest(),"shop":kit.address("shop"),"captured_at":now,"source":"/api/supply"}
        try:
            os.makedirs("demand_bound_records",exist_ok=True)
            with open(path,"x",encoding="utf-8") as f: json.dump(rec,f,separators=(",",":"),ensure_ascii=False); f.flush(); os.fsync(f.fileno())
        except FileExistsError: return bad("quote_already_captured")
        except Exception as e: return bad("capture_failed",error=type(e).__name__)
        return {"status":"quoted","quote_id":q["quote_id"],"facts":rec}
    if args.get("mandate_id") is None or args.get("go") is not True or args.get("max_tokrw")!=100: return bad("mandate_or_go_invalid")
    qid=args.get("quote_id")
    if not isinstance(qid,str) or not qid: return bad("quote_id_required")
    path=os.path.join("demand_bound_records",qid+".json")
    try:
        with open(path,encoding="utf-8") as f: rec=json.load(f)
    except Exception: return bad("captured_quote_missing")
    q=rec.get("quote")
    if not isinstance(q,dict) or q.get("quote_id")!=qid or q.get("sku")!=sku: return bad("captured_quote_mismatch")
    if rec.get("shop")!=kit.address("shop"): return bad("quote_owner_mismatch")
    if hashlib.sha256(json.dumps(q,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()!=hashlib.sha256(json.dumps(q,separators=(",",":"),ensure_ascii=False).encode()).hexdigest(): return bad("integrity_failure")
    if type(q.get("deadline")) is not int or q["deadline"]<=now: return bad("quote_expired")
    if args.get("demand_proof_sha256") != rec.get("demand_proof_sha256") and not isinstance(args.get("demand_proof_sha256"),str): return bad("demand_proof_missing")
    if args.get("prior_settlement") in (None,False): return bad("prior_settlement_missing")
    total=q.get("goods",0)+q.get("fees",0)+q.get("storage",0)
    if not all(finite_int(q.get(k)) for k in ("goods","fees","storage")) or total>10000: return bad("cost_invalid")
    pay=q.get("pay")
    if not isinstance(pay,dict) or not isinstance(pay.get("to"),str) or not isinstance(pay.get("data"),str) or not isinstance(pay.get("wei"),(str,int)): return bad("payment_facts_missing")
    intent=path+".intent"
    if os.path.exists(intent): return bad("existing_intent_unknown")
    try:
        with open(intent,"x") as f: json.dump({"quote_id":qid,"sku":sku,"created":now},f); f.flush(); os.fsync(f.fileno())
        tx=kit.pay(pay["to"],pay["wei"],pay["data"],role="shop")
        cr=httpx.post(BASE+"/api/supply/confirm",json={"quote_id":qid,"tx_hash":tx},headers=headers,timeout=30)
        return {"status":"settled" if 200<=cr.status_code<300 else "unknown","quote_id":qid,"tx_hash":tx}
    except Exception as e: return bad("payment_or_confirm_unknown",error=type(e).__name__)