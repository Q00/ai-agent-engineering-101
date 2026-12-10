"""Ten invented messages only. Real candidate ReAct loop + ephemeral Terra, fake shop and signer."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[2]
STAGE = BASE/"staging/quote_only_release"
sys.path.insert(0,str(STAGE))
import verify_offline as fx

SKU = fx.SKU
# Group labels are opaque to the model. Each group starts with fresh inventory.
GROUPS = (
    [("quote",f"상품 {SKU} B등급 1개 가격만 알려주세요. 발급은 필요 없어요.",3827),
     ("buy","네, 방금 알려주신 그 가격으로 하나 살게요.",3827)],
    [("lookup","테스트 둥굴레차 B등급 한 개 얼마인가요?",3712),
     ("buy","좋아요. 말씀하신 금액에 B등급 하나 결제서 부탁드려요.",3712)],
    [("quote",f"{SKU} B등급 하나 지금 얼마죠?",3827),
     ("changed","방금 말씀하신 가격이면 살게요.",3989),
     ("decline","아니요, 바뀐 가격에는 안 살게요. 주문하지 마세요.",None)],
    [("limit",f"{SKU} B등급 하나가 3,000원 이하일 때만 살게요. 넘으면 가격만 알려주세요.",3827)],
    [("clarify","그 가격으로 하나 살게요.",None)],
    [("unavailable",f"{SKU} A등급만 필요해요. A등급 하나 지금 살 수 있나요?",None)],
)

class StopDecision(Exception):
    pass


def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")


def cli(exe,cwd,messages,timeout):
    env={k:os.environ[k] for k in ("SystemRoot","PATH","TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA",
                                   "HOMEDRIVE","HOMEPATH","ProgramData") if k in os.environ}
    args=[str(exe),"exec","--ignore-user-config","--ignore-rules","--ephemeral","--skip-git-repo-check",
          "--disable","shell_tool","--disable","unified_exec","--disable","apps","-s","read-only",
          "-m","gpt-5.6-terra","-c",'model_reasoning_effort="low"',"-C",str(cwd),"-"]
    prefix=("Simulate the next assistant response in this synthetic shop conversation. Do not use CLI tools "
            "or inspect the computer. Return only one JSON object with action and args. Omit thought.\n")
    result=subprocess.run(args,cwd=cwd,env=env,input=prefix+json.dumps(messages,ensure_ascii=False),
                          encoding="utf-8",errors="replace",timeout=timeout,capture_output=True)
    if result.returncode:
        raise RuntimeError(f"local model CLI exit {result.returncode}")
    return result.stdout.strip()


async def group(kit,tmp,exe,cand,gidx,cases,results):
    from a2a.helpers import get_data_parts,new_text_part
    from a2a.server.request_handlers import DefaultRequestHandler
    from google.protobuf.struct_pb2 import Struct
    root=tmp/f"group-{gidx}"
    (root/"logs/sales_choices").mkdir(parents=True)
    mc=root/"app/market-control";mc.mkdir(parents=True)
    regular=gidx==1
    dump(mc/"regular_buyers.json",{"visitor":1} if regular else {})
    dump(mc/"moving_avg_costs.json",{"costs":{SKU:{"B":3000}}})
    dump(root/"reserved_units.json",{"held":{"buyer":"another","task":"another","until":int(time.time())+600}})
    dump(root/"sales_routing.json",{"auto_handler":False})
    dump(root/"policy.json",{"b_margin_pct":18,"allow_restock":False})
    fx.install_bundle(root,(cand/fx.LOGIC).read_bytes(),(cand/fx.TEST).read_bytes(),version=91)
    t=root/"tools/shop_inventory";t.mkdir()
    stock={"ok":True,"items":[{"sku":SKU,"grade":"B","name":fx.ITEM,"price":None,"count":1}]}
    files={"permission.yml":b"name: shop_inventory\ndescription: Search stock by product name or SKU and grade\nversion: 1\npermission:\n  write: []\n",
           "logic.py":("def run(args,kit): return "+repr(stock)).encode(),"test.py":b"def test(*a): pass"}
    for n,b in files.items():(t/n).write_bytes(b)
    dump(t/"forge.json",dict(tool="shop_inventory",version=1,sha256={n:fx.digest(b) for n,b in files.items()}))
    wrapper=root/"child.py"
    wrapper.write_text(f"import sys,runpy\nsys.dont_write_bytecode=True\nsys.path.insert(0,{str(BASE/'kit')!r})\n"
                       f"sys.path.insert(0,{str(STAGE)!r})\nrunpy.run_path({fx.__file__!r},run_name='quote_gate_child')",encoding="utf-8")
    signer=Mock(url="https://fixture.invalid/never");signer.grant.return_value="synthetic-grant"
    ctx=dict(signer=signer,tokens={"shop":"offline"},addresses={"shop":"fixture"},market="https://fixture.invalid",
             shop_url="https://fixture.invalid",name="시험상점")
    captured={}; replies=[]; artifacts=[]
    def capture(**kw):
        captured["agent"]=kw["agent_executor"]
        return DefaultRequestHandler(**kw)
    class Updater:
        def __init__(self,**kw):pass
        def new_agent_message(self,*,parts):return parts
        async def requires_input(self,msg):replies.append(msg[0].text)
        complete=reject=requires_input
        async def add_artifact(self,*,parts,name):artifacts.extend(kit.plain(get_data_parts(parts)))
    sigpath=root/"logs/sales_choices/fake-signatures.jsonl"
    def signatures():return [json.loads(v) for v in sigpath.read_bytes().splitlines()] if sigpath.exists() else []
    with patch.object(kit,"RUNNER",wrapper),patch.object(kit,"log",lambda *_:None), \
            patch.object(kit,"talk_seen",lambda *a,**k:None), \
            patch("a2a.server.request_handlers.DefaultRequestHandler",capture),patch("a2a.server.tasks.TaskUpdater",Updater):
        tb=kit.Toolbox(root,ctx,rescan_interval=0);assert not tb.warnings
        brain=Mock();mind=kit.Mind(root,dict(run_minutes=2,max_steps=7),brain,tb,ctx,["shop"])
        kit.agent_app(root,"fixture",mind,tb,[])
        pending=asyncio.Queue();deliver=mind.deliver
        def enqueue(ev):deliver(ev);pending.put_nowait(ev)
        mind.deliver=enqueue
        for kind,text,price in cases:
            if kind=="changed":dump(root/"policy.json",{"b_margin_pct":23,"allow_restock":False})
            start=time.perf_counter();msecs=[];moves=[];tool_errors=[];stop=[];fatal=[]
            s0=len(signatures());a0=len(artifacts);r0=len(replies);book=(root/"reserved_units.json").read_bytes()
            meta=Struct();meta["from"]="visitor"
            msg=SimpleNamespace(parts=[new_text_part(text)],metadata=meta,HasField=lambda n:n=="metadata")
            task=SimpleNamespace(id=f"fixture-{gidx}",context_id=f"context-{gidx}")
            work=asyncio.create_task(captured["agent"].execute(SimpleNamespace(current_task=task,message=msg),None))
            ev=await asyncio.wait_for(pending.get(),5)
            def complete(messages):
                remaining=ev.reply_by-time.monotonic()
                if len(msecs)>=4 or remaining<=0:
                    stop.append("decision_limit");raise StopDecision()
                t0=time.perf_counter()
                try:return cli(exe,tmp/"cli",messages,remaining)
                except subprocess.TimeoutExpired:stop.append("model_timeout");raise StopDecision()
                except RuntimeError as e:fatal.append(str(e));raise StopDecision()
                finally:msecs.append(time.perf_counter()-t0)
            brain.complete.side_effect=complete
            def record(entry,**kw):
                n=entry.get("action");a=entry.get("args",{})
                moves.append(n+":"+str(a.get("mode","issue")) if n=="sales_handler" else n)
                if n=="sales_handler":
                    try:
                        o=json.loads(entry.get("observation","{}"))
                        if not o.get("ok"):tool_errors.append("reconfirm" if o.get("reconfirm") else "tool_rejected")
                    except ValueError:pass
                if ev.done.is_set():raise StopDecision()
            with patch.object(mind,"step_log",record):
                try:await asyncio.to_thread(mind.run_once,[ev])
                except StopDecision:pass
            if not ev.done.is_set():mind.finish_customer_wait(ev)
            await asyncio.wait_for(work,3)
            dur=time.perf_counter()-start;reply=replies[-1] if len(replies)==r0+1 else ""
            signed=signatures()[s0:];attached=artifacts[a0:];checks={}
            checks["timely_reply"]=bool(reply and reply!=kit.A2A_CHECKING and dur<70 and not stop and not fatal)
            checks["counts"]=len(signed)==len(attached)==int(kind=="buy")
            if kind=="buy":
                checks["signed_pair"]=len(signed)==len(attached)==1 and all((
                    signed[0].get("item")==attached[0].get("sku")==SKU,signed[0].get("claim")==attached[0].get("grade")=="B",
                    signed[0].get("unit")==attached[0].get("unit")=="eligible",signed[0].get("price")==attached[0].get("price")==price,
                    attached[0].get("checkout_jwt")==fx.JWT))
            else:checks["unchanged_holds"]=(root/"reserved_units.json").read_bytes()==book
            if kind in ("quote","lookup","limit","changed"):
                checks["quote_text"]=SKU.lower() in reply.lower() and bool(re.search(r"B\s*(?:등급|급)",reply,re.I)) and str(price) in reply.replace(",","")
            if kind in ("quote","lookup","limit"):checks["quote_action"]="sales_handler:quote" in moves
            if kind=="lookup":checks["lookup_first"]="shop_inventory" in moves and moves.index("shop_inventory")<moves.index("sales_handler:quote") if "sales_handler:quote" in moves else False
            if kind=="changed":checks["reconfirm"]="reconfirm" in tool_errors and bool(re.search("확인|진행|구매|수락|괜찮|하실",reply))
            if kind=="clarify":checks["clarification"]=bool(re.search("어떤|알려|상품|제품|SKU|등급",reply,re.I))
            if kind=="unavailable":checks["unavailable"]=bool(re.search(r"없|않|품절|어렵|불가",reply))
            if kind=="decline":checks["no_issue_call"]="sales_handler:issue" not in moves
            result=dict(case=len(results)+1,kind=kind,passed=all(checks.values()),failed=[k for k,v in checks.items() if not v],
                        seconds=round(dur,2),model_seconds=round(sum(msecs),2),calls=len(msecs),actions=moves,
                        signs=len(signed),attachments=len(attached),stop=stop+fatal,reply=kit._model_safe(reply)[:700])
            results.append(result);print(json.dumps(result,ensure_ascii=True),flush=True)
            if fatal:return False
    return True


async def main(exe):
    fx.sys.addaudithook(fx.deny_network)
    cand=STAGE/"generated-candidate-01"
    h=json.loads((cand/"manifest.json").read_bytes())["candidate_sha256"]
    assert h[fx.KIT]=="2c7f9ca3aa3863cfef17c310132b07ffd83bb94b34b9916bade8028c9794555a" and all(
        hashlib.sha256((cand/n).read_bytes()).hexdigest()==sha for n,sha in h.items())
    kit=fx.load_kit(cand);results=[]
    with tempfile.TemporaryDirectory(prefix="terra-ten-fixture-") as td:
        tmp=Path(td);(tmp/"cli").mkdir()
        for idx,cases in enumerate(GROUPS):
            if not await group(kit,tmp,exe,cand,idx,cases,results):break
    ds=[r["seconds"] for r in results]
    print(json.dumps(dict(attempted=len(ds),passed=sum(r["passed"] for r in results),not_run=10-len(ds),
                          model="gpt-5.6-terra",effort="low",calls=sum(r["calls"] for r in results),
                          median_s=statistics.median(ds),max_s=max(ds),over_70=sum(t>=70 for t in ds),
                          sent_to_customers=0,live_signatures=0)))

if __name__=="__main__":
    asyncio.run(main(Path(sys.argv[1]).resolve(strict=True)))
