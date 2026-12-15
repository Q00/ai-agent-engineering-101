"""Exercise the actual SendMessage response path, without a listener, network, or real keys."""
import asyncio
import json
from pathlib import Path
import sys
import time
from unittest.mock import Mock,patch

stage=Path(__file__).resolve().parents[1]/"quote_only_release"
sys.path.insert(0,str(stage))
import verify_offline as fx
from build_candidate import LOGIC,TEST

async def run(cand,root,*,initial_retry):
    import httpx
    sys.addaudithook(fx.deny_network)
    kit=fx.load_kit(cand)
    (root/"logs/sales_choices").mkdir(parents=True)
    ledger=root/"reserved_units.json"
    ledger.write_text(json.dumps({"held":{"buyer":"other","task":"stock-only","until":int(time.time())+600}}))
    (root/"sales_routing.json").write_text('{"auto_handler":false}')
    fx.install_bundle(root,(cand/LOGIC).read_bytes(),(cand/TEST).read_bytes(),version=91)
    runner=root/"child.py"
    runner.write_text(f"import sys,runpy\nsys.dont_write_bytecode=True\nsys.path.insert(0,{str(cand/'kit')!r})\n"
                      f"sys.path.insert(0,{str(stage)!r});runpy.run_path({fx.__file__!r},run_name='quote_gate_child')\n",encoding="utf-8")
    signer=Mock(url="https://fixture.invalid");signer.grant.return_value="synthetic-grant"
    ctx=dict(tokens={"shop":"fixture"},addresses={"shop":"fixture"},market="https://fixture.invalid",
             shop_url="https://fixture.invalid",name="fixture",signer=signer)
    with patch.object(kit,"RUNNER",runner),patch.object(kit,"log"),patch.object(kit,"talk_seen"):
        tb=kit.Toolbox(root,ctx,rescan_interval=0);assert not tb.warnings
        mind=kit.Mind(root,{},Mock(),tb,ctx,["shop"])
        original=mind.deliver;turns=[]
        def model_double(e):
            original(e);turns.append(1)
            if len(turns)==1:
                v=mind._sales_call("sales_handler",dict(task_id=e.task,sku=fx.SKU,grade="B",quantity=1),[e])
                assert v.get("checkout_ref"),"fixture initial sale was not issued"
                assert mind.reply(dict(to=e.id,text="첫 결제서입니다.",checkout_ref=v["checkout_ref"]))=="sent"
            else:mind.reply(dict(to=e.id,text="일반 판매 재고가 없습니다."))
        mind.deliver=model_double
        app=kit.agent_app(root,"fixture",mind,tb,[None])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://fixture") as c:
            seq=0
            async def send(text,task=None):
                nonlocal seq
                seq+=1;msg=dict(messageId=f"fixture-{seq}",role="ROLE_USER",parts=[{"text":text}],metadata={"from":"visitor"})
                if task:msg["taskId"]=task
                resp=await c.post("/",headers={"A2A-Version":"1.0"},json=dict(jsonrpc="2.0",id=seq,method="SendMessage",params={"message":msg}))
                resp.raise_for_status()
                return resp.json()["result"]["task"]
            first=await send("B등급 한 개 살게요.")
            assert fx.JWT in json.dumps(first.get("artifacts"))
            book=ledger.read_bytes();until=json.loads(book)["eligible"]["until"];assert until>time.time()
            sigpath=root/"logs/sales_choices/fake-signatures.jsonl";assert len(sigpath.read_bytes().splitlines())==1
            successes=[]
            for wording in (initial_retry,"결제서를 다시 보내주세요."):
                out=await send(wording,first["id"]);text=" ".join(v.get("text","") for v in out["status"]["message"]["parts"])
                delta=json.loads(ledger.read_bytes())["eligible"]["until"]-until
                signs=len(sigpath.read_bytes().splitlines())-1;arts=len(out.get("artifacts",[]))
                pointed=any(w in text for w in ("앞서 받은","이전 응답","이전 답변","기존 답변","앞서 보낸","앞선 답변"))
                ok=pointed and signs==arts==delta==0 and book==ledger.read_bytes() and fx.JWT not in json.dumps(out) and len(turns)==1
                print(json.dumps(dict(ok=ok,points_to_original=pointed,new_signatures=signs,new_artifacts=arts,expiry_delta=delta)))
                successes.append(ok)
            return all(successes)
