"""Customer book: what each customer told us (said) and what the public ledger shows they bought here (verified)."""
import json, pathlib, time, httpx
M="https://market.ourolabs.ai"; BOOK="state/customers.json"; REFUNDS="state/refunds.json"; MAX_NOTES=20
def load(p): return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"seq":None,"customers":{}}
def save(p,b): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(b,ensure_ascii=False,indent=1),encoding="utf-8")
def entry(b,n): return b["customers"].setdefault(n,{"said":{},"notes":[],"buys":[],"breaks":[],"first_seen":time.time()})
def fold(b,rows,me):
 n=0
 for e in rows:
  d=e.get("data") or {}
  if e.get("round")!=4 or d.get("shop")!=me: continue
  c=entry(b,d.get("buyer") or "?")
  if e["kind"]=="settle" and not any(x["order"]==d.get("order") for x in c["buys"]): c["buys"].append({"order":d.get("order"),"sku":d.get("sku"),"name":d.get("name"),"price":d.get("amount"),"grade":d.get("grade"),"warranty_hours":d.get("warranty_hours"),"ts":e["ts"],"tx":d.get("tx_hash"),"seq":e["seq"]}); n+=1
  elif e["kind"]=="broken" and not any(x["order"]==d.get("order") for x in c["breaks"]): c["breaks"].append({"order":d.get("order"),"hours_after_sale":d.get("hours_after_sale"),"warranty_hours":d.get("warranty_hours"),"ts":e["ts"]}); n+=1
 return n
def run(args,kit):
 p=pathlib.Path("state/customers.test.json" if kit.testing else BOOK); b=load(p); act=args.get("action","recall"); now=float(args.get("now") or time.time())
 if act=="sync":
  rows=args.get("rows",[])
  if not rows: rows=httpx.get(M+"/api/ledger",params={"after":-1},timeout=30).json()
  n=fold(b,rows,args.get("shop_url") if kit.testing else kit.shop_url); b["seq"]=max([r["seq"] for r in rows] or [b["seq"] or 0]); save(p,b); return {"ok":True,"read":len(rows),"added":n,"seq":b["seq"],"customers":len(b["customers"])}
 name=str(args.get("name") or "").strip()[:60]
 if act=="remember":
  c=entry(b,name); c["said"].update({k:args[k] for k in ("household","budget","needs_by","likes","avoid") if args.get(k) is not None});
  if args.get("note"): c["notes"].append(str(args["note"])); c["notes"]=c["notes"][-MAX_NOTES:]
  c["last_seen"]=now; save(p,b); return {"ok":True,"saved":c["said"],"notes":len(c["notes"])}
 c=b["customers"].get(name)
 if not c:return {"ok":True,"known":False,"name":name,"opener":"처음 오신 손님: 몇 식구인지, 언제까지 쓰실지 묻기."}
 buys=c["buys"]; out={"ok":True,"known":True,"name":name,"said":c["said"],"notes":c["notes"][-5:],"visits":len(buys),"spent":sum(int(x.get("price") or 0) for x in buys),"verified":bool(buys),"breaks":c["breaks"][-3:]}
 out["opener"]="지난번 물건이 고장 났던 기록이 있습니다. 먼저 사과하고 환불이나 교환을 확인하세요." if c["breaks"] else (f"지난번 {buys[-1]['name']}은 괜찮으셨어요?" if buys else "처음 오신 손님: 몇 식구인지, 언제까지 쓰실지 묻기.")
 return out
