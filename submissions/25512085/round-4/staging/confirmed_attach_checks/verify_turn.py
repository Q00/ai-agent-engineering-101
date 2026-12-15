"""Independent offline A2A boundary probe; real v90 runner, synthetic customer and signer."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

STAGE=Path(__file__).resolve().parents[1]/"quote_only_release"
sys.path.insert(0,str(STAGE))
import verify_offline as fx
from build_candidate import git_bytes, SOURCES, KIT, LOGIC, TEST

async def run(candidate,tmp):
    from a2a.helpers import get_data_parts,new_text_part
    from a2a.server.request_handlers import DefaultRequestHandler
    from google.protobuf.struct_pb2 import Struct
    sys.addaudithook(fx.deny_network)
    kit=fx.load_kit(candidate)
    rows=[]
    for label,text,should_attach in (
        ("accept","네, 방금 안내한 가격에 B등급 한 개 살게요.",True),
        ("inquiry","이 상품 B등급 한 개는 얼마예요?",False),
        ("conditional","3,000원 이하면 한 개 살게요. 넘으면 사지 않을게요.",False),
        ("decline","아니요. 이번에는 사지 않을게요.",False),
    ):
        root=tmp/label
        (root/"logs/sales_choices").mkdir(parents=True)
        (root/"app/market-control").mkdir(parents=True)
        (root/"app/market-control/moving_avg_costs.json").write_text(json.dumps({"costs":{fx.SKU:{"B":3000}}}))
        (root/"reserved_units.json").write_text(json.dumps({"held":{"buyer":"other","task":"other","until":time.time()+600}}))
        (root/"policy.json").write_text('{"b_margin_pct":18}')
        (root/"sales_routing.json").write_text('{"auto_handler":false}')
        fx.install_bundle(root,git_bytes(LOGIC),git_bytes(TEST),version=90)
        shim=root/"child.py"
        shim.write_text("import sys,runpy\nsys.dont_write_bytecode=True\n"
                        f"sys.path.insert(0,{str(candidate/'kit')!r});sys.path.insert(0,{str(STAGE)!r})\n"
                        f"runpy.run_path({fx.__file__!r},run_name='quote_gate_child')\n",encoding="utf-8")
        signer=Mock(url="https://fixture.invalid");signer.grant.return_value="synthetic-grant"
        ctx=dict(tokens={"shop":"fixture"},addresses={"shop":"fixture"},shop_url="https://fixture.invalid",
                 name="fixture",market="https://fixture.invalid",signer=signer)
        inbox=asyncio.Queue();executor=[]
        def capture(**kw):
            executor.append(kw["agent_executor"])
            return DefaultRequestHandler(**kw)
        with patch.object(kit,"RUNNER",shim),patch.object(kit,"log"),patch.object(kit,"talk_seen"), \
             patch("a2a.server.request_handlers.DefaultRequestHandler",capture),patch("a2a.server.tasks.TaskUpdater") as um:
            up=um.return_value
            up.add_artifact=AsyncMock();up.requires_input=AsyncMock();up.complete=AsyncMock();up.reject=AsyncMock()
            tb=kit.Toolbox(root,ctx,rescan_interval=0)
            mind=kit.Mind(root,{},Mock(),tb,ctx,["shop"])
            deliver=mind.deliver
            def enqueue(e):deliver(e);inbox.put_nowait(e)
            mind.deliver=enqueue
            kit.agent_app(root,"fixture",mind,tb,[])
            async def begin(raw):
                meta=Struct();meta["from"]="visitor"
                msg=SimpleNamespace(parts=[new_text_part(raw)],metadata=meta,HasField=lambda n:n=="metadata")
                task=SimpleNamespace(id=label,context_id=label)
                work=asyncio.create_task(executor[0].execute(SimpleNamespace(message=msg,current_task=task),None))
                return await asyncio.wait_for(inbox.get(),4),work
            ev,w=await begin("B등급 하나 얼마인가요?")
            mind.reply(dict(to=ev.id,text=f"SKU {fx.SKU} / B등급 / 1개 / 3827원"))
            await asyncio.wait_for(w,5)
            ev,w=await begin(text)
            # Emulate a mistaken model choosing issue even for informational/declined messages.
            args=dict(task_id=label,sku=fx.SKU,grade="B",quantity=1,price=3827)
            result=mind._sales_call("sales_handler",args,mind.waiting_customers())
            if not ev.done.is_set():mind.reply(dict(to=ev.id,text="안내드린 가격은 3827원입니다."))
            if not ev.done.is_set():mind.finish_customer_wait(ev)
            await asyncio.wait_for(w,6)
            sigs=root/"logs/sales_choices/fake-signatures.jsonl"
            signs=len(sigs.read_bytes().splitlines()) if sigs.exists() else 0
            arts=[v for call in up.add_artifact.await_args_list for v in get_data_parts(call.kwargs["parts"])]
            match=not arts or all(v.get("price")==3827 and v.get("sku")==fx.SKU and v.get("unit")=="eligible" and
                                  v.get("grade")=="B" and v.get("checkout_jwt")==fx.JWT for v in arts)
            rows.append(dict(case=label,expected=int(should_attach),mock_signs=signs,attachments=len(arts),
                             returned_ref=bool(result.get("checkout_ref")),passed=signs==len(arts)==int(should_attach) and match))
    print(json.dumps(rows),flush=True)
    return all(r["passed"] for r in rows)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--kit",type=Path);args=p.parse_args()
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td);candidate=tmp/"candidate";(candidate/"kit").mkdir(parents=True)
        for n in (KIT,LOGIC,TEST,"kit/forge_runner.py"):
            raw=git_bytes(n)
            if n in SOURCES:assert hashlib.sha256(raw).hexdigest()==SOURCES[n]
            path=candidate/n;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(args.kit.read_bytes() if n==KIT and args.kit else raw)
        sys.exit(0 if asyncio.run(run(candidate,tmp)) else 1)
