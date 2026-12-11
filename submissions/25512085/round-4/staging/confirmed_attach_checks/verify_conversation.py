"""Offline end-to-end probe: use only the offer actually shown to a synthetic buyer."""
import asyncio
import json
from pathlib import Path
import re
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

STAGE=Path(__file__).resolve().parents[1]/"quote_only_release"
sys.path.insert(0,str(STAGE))
import verify_offline as fx
from build_candidate import KIT, LOGIC, TEST, git_bytes

async def test(candidate,root,model_exe=None):
    from a2a.helpers import get_data_parts,new_message,new_text_part
    from a2a.server.request_handlers import DefaultRequestHandler
    def loopback_only(event,args):
        if event in ("socket.connect","socket.bind") and args[1][0]!="127.0.0.1":
            raise RuntimeError("non-loopback fixture socket")
    sys.addaudithook(loopback_only)
    kit=fx.load_kit(candidate)
    (root/"logs/sales_choices").mkdir(parents=True)
    (root/"app/market-control").mkdir(parents=True)
    (root/"app/market-control/moving_avg_costs.json").write_text(json.dumps({"costs":{fx.SKU:{"B":3000}}}))
    (root/"reserved_units.json").write_text(json.dumps({"held":{"buyer":"stock-fixture-owner","task":"held-stock-only","until":time.time()+900}}))
    (root/"policy.json").write_text('{"b_margin_pct":18}')
    (root/"sales_routing.json").write_text('{"auto_handler":false}')
    fx.install_bundle(root,(candidate/LOGIC).read_bytes(),(candidate/TEST).read_bytes(),version=92)
    runner=root/"fixture_child.py"
    (root/"runtime").mkdir();(root/"runtime/forge_runner.py").write_bytes(git_bytes("kit/forge_runner.py"))
    sigfile=root/"logs/sales_choices/fake-signatures.jsonl"
    def fake_signature(key,payload):
        with sigfile.open("a",encoding="utf-8") as f:f.write(json.dumps(payload)+"\n")
        return fx.JWT
    kit.mk.jwt_sign=fake_signature
    signer=kit.Signer({"shop":object()},root)
    stock=dict(sku=fx.SKU,unit="eligible",grade="B",name=fx.ITEM,kind="food",list_price=5000,cost=2700,hours_left=72,cert="fixture")
    runner.write_text(f"import sys,io,urllib.request\nsys.dont_write_bytecode=True\nsys.path.insert(0,{str(root/'runtime')!r})\n"
                      "import forge_runner\nurlopen=urllib.request.urlopen\n"
                      "def offline(req,*a,**k):\n"
                      f" if req.full_url=='https://fixture.invalid/api/inventory':return io.BytesIO({json.dumps({'units':[stock]}).encode()!r})\n"
                      f" if req.full_url.rstrip('/')=={signer.url.rstrip('/')!r}:return urlopen(req,*a,**k)\n"
                      " raise ValueError('non-fixture endpoint')\nurllib.request.urlopen=offline\nforge_runner.main()\n",encoding="utf-8")
    ctx=dict(tokens={"shop":"fixture"},addresses={"shop":"fixture"},shop_url="https://fixture.invalid",
             name="fixture",market="https://fixture.invalid",signer=signer)
    executor=[];texts=[];arts=[];inbox=asyncio.Queue();brain=Mock()
    gpt_times=[]
    if model_exe is not None:
        import runpy
        cli=runpy.run_path(str(STAGE.parent/"terra_smoke10/run.py"))["cli"]
        model_dir=root/"empty-cli";model_dir.mkdir()
    def capture(**kw):
        executor.append(kw["agent_executor"])
        return DefaultRequestHandler(**kw)
    class Updater:
        def __init__(self,**kw):pass
        def new_agent_message(self,*,parts):return parts
        async def requires_input(self,msg):texts.append(msg[0].text)
        complete=reject=requires_input
        async def add_artifact(self,*,parts,name):arts.extend(kit.plain(get_data_parts(parts)))
    with patch.object(kit,"RUNNER",runner),patch.object(kit,"log"),patch.object(kit,"talk_seen"), \
         patch("a2a.server.request_handlers.DefaultRequestHandler",capture),patch("a2a.server.tasks.TaskUpdater",Updater):
        tb=kit.Toolbox(root,ctx,rescan_interval=0);assert not tb.warnings
        mind=kit.Mind(root,dict(max_steps=4),brain,tb,ctx,["shop"])
        deliver=mind.deliver
        def enqueue(event):deliver(event);inbox.put_nowait(event)
        mind.deliver=enqueue
        kit.agent_app(root,"fixture",mind,tb,[])
        count=lambda:len(sigfile.read_bytes().splitlines()) if sigfile.exists() else 0
        async def turn(label,text,mode,expected,task="single",buyer="visitor",context="first"):
            msg=new_message(parts=[new_text_part(text)],task_id=task,context_id=context)
            msg.metadata["from"]=buyer
            c=SimpleNamespace(current_task=SimpleNamespace(id=task,context_id=context),message=msg)
            before=count(),len(arts),len(texts)
            started=time.perf_counter()
            work=asyncio.create_task(executor[0].execute(c,None))
            pending=asyncio.create_task(inbox.get())
            try:
                done,_=await asyncio.wait((work,pending),timeout=6,return_when=asyncio.FIRST_COMPLETED)
                if pending in done:
                    ev=pending.result()
                    calls=[]
                    def complete(messages):
                        if ev.done.is_set():return '{"action":"sleep","args":{"seconds":30}}'
                        if model_exe is not None:
                            if mode!="quote" or len(gpt_times)>=4:raise AssertionError("unexpected model call")
                            t=time.perf_counter()
                            try:return cli(model_exe,model_dir,messages,max(1,ev.reply_by-time.monotonic()))
                            finally:gpt_times.append(round(time.perf_counter()-t,3))
                        if not calls:
                            calls.append(1);move=dict(action="sales_handler",args=dict(task_id=task,sku=fx.SKU,grade="B",quantity=1,mode=mode,price=3827))
                        else:move=dict(action="reply",args=dict(to=ev.id,text="안내를 확인해 주세요."))
                        return json.dumps(move,ensure_ascii=False)
                    brain.complete.side_effect=complete
                    if not ev.done.is_set():await asyncio.wait_for(asyncio.to_thread(mind.run_once,[ev]),70 if model_exe else 12)
                await asyncio.wait_for(work,12)
            finally:
                if not pending.done():pending.cancel()
                if not work.done():work.cancel()
            signed=count()-before[0];attached=len(arts)-before[1];elapsed=time.perf_counter()-started
            assert len(texts)==before[2]+1 and elapsed<70
            print(json.dumps(dict(case=label,signed=signed,attached=attached,expected=expected,elapsed_s=round(elapsed,3))),flush=True)
            assert signed==attached==expected,label
            if expected:
                signed_payload=json.loads(sigfile.read_bytes().splitlines()[-1]); data=arts[-1]
                assert data["price"]==signed_payload["price"]==3827 and data["sku"]==signed_payload["item"]==fx.SKU
                assert data["grade"]==signed_payload["claim"]=="B" and data["unit"]==signed_payload["unit"]=="eligible"
                assert data["checkout_jwt"]==fx.JWT
            return texts[-1]
        async def quote(task="single"):
            text=await turn("quote",f"상품 {fx.SKU} B등급 한 개 가격만 알려주세요.","quote",0,task)
            assert fx.SKU.lower() in text.lower() and "3827" in text.replace(",",""), re.sub(r'[0-9a-f]{16}','[marker]',text)
            match=re.search(r'구매확정[ \t]+([0-9a-zA-Z_-]+)',text)
            assert match,"no usable customer-visible confirmation"
            return match.group()
        if model_exe is not None:
            try:
                phrase=await quote()
                before=len(gpt_times);assert before>0
                await turn("exact_accept",phrase,"issue",1)
                assert len(gpt_times)==before
                print(json.dumps(dict(synthetic_gpt="PASS",model="gpt-5.6-terra",quote_model_calls=before,
                                      acceptance_model_calls=0,model_seconds=gpt_times,original_cases=0)),flush=True)
            finally:
                signer.http.shutdown();signer.http.server_close()
            return
        await turn("unrelated_issue","안 살게요.","issue",0)
        phrase=await quote("other")
        await turn("different_task",phrase,"issue",0,"different")
        await turn("different_buyer",phrase,"issue",0,"other","someone-else")
        await turn("different_context",phrase,"issue",0,"other",context="other-context")
        phrase=await quote("conditional")
        await turn("conditional","3000원 이하면 살게요.","issue",0,"conditional")
        phrase=await quote("changed")
        (root/"policy.json").write_text('{"b_margin_pct":23}')
        await turn("price_changed",phrase,"issue",0,"changed")
        (root/"policy.json").write_text('{"b_margin_pct":18}')
        phrase=await quote()
        await turn("exact_accept",phrase,"issue",1)
        await turn("replayed_accept",phrase,"issue",0)
    signer.http.shutdown();signer.http.server_close()
    print("PASS: delivered offer, exact acceptance, declines, binding, changed price and replay; live calls=0")

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--synthetic-gpt",type=Path,help="Local Codex binary, only two invented turns; no corpus")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as td:asyncio.run(test(args.candidate.resolve(),Path(td),args.synthetic_gpt))
