"""Independent synthetic replay of the already-delivered, still-reserved checkout."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

stage=Path(__file__).resolve().parents[1]/"quote_only_release"
sys.path.insert(0,str(stage))
import verify_offline as fx
from build_candidate import KIT, LOGIC, TEST, git_bytes

async def run(cand,root,undelivered=False,tool_retry=False,initial_retry=None):
    from a2a.helpers import new_message,new_text_part,get_message_text,get_data_parts
    from a2a.server.events import EventQueue
    from a2a.server.request_handlers import DefaultRequestHandler
    from a2a.types import Task,TaskStatusUpdateEvent,TaskArtifactUpdateEvent
    sys.addaudithook(fx.deny_network)
    kit=fx.load_kit(cand)
    (root/"logs/sales_choices").mkdir(parents=True)
    (root/"sales_routing.json").write_text('{"auto_handler":false}')
    ledger=root/"reserved_units.json"
    ledger.write_text(json.dumps({"held":{"task":"other","buyer":"other","until":int(time.time())+700}}))
    fx.install_bundle(root,(cand/LOGIC).read_bytes(),(cand/TEST).read_bytes(),version=91)
    wrap=root/"child.py"
    wrap.write_text(f"import sys,runpy\nsys.dont_write_bytecode=True\nsys.path.insert(0,{str(cand/'kit')!r})\n"
                    f"sys.path.insert(0,{str(stage)!r})\nrunpy.run_path({str(fx.__file__)!r},run_name='quote_gate_child')\n",encoding="utf-8")
    signer=Mock(url="https://fixture.invalid");signer.grant.return_value="synthetic-grant"
    ctx=dict(tokens={"shop":"offline"},addresses={"shop":"fixture"},name="fixture",signer=signer,
             market="https://fixture.invalid",shop_url="https://fixture.invalid")
    capture=[];inbox=asyncio.Queue()
    def make_handler(**kwargs):
        capture.append(kwargs["agent_executor"])
        return DefaultRequestHandler(**kwargs)
    class Queue(EventQueue):
        def __init__(self):self.events=[]
        async def enqueue_event(self,event):
            if undelivered and isinstance(event,TaskArtifactUpdateEvent):
                raise OSError("fixture: original A2A attachment enqueue failed")
            self.events.append(event)
    with patch.object(kit,"RUNNER",wrap),patch.object(kit,"log"),patch("a2a.server.request_handlers.DefaultRequestHandler",make_handler):
        tb=kit.Toolbox(root,ctx,rescan_interval=0);assert not tb.warnings
        mind=kit.Mind(root,{},Mock(),tb,ctx,["shop"])
        orig=mind.deliver
        def deliver(e):orig(e);inbox.put_nowait(e)
        mind.deliver=deliver
        kit.agent_app(root,"fixture",mind,tb,[])
        task=Task(id="order",context_id="conversation")
        async def turn(text,first):
            msg=new_message([new_text_part(text)],task_id=task.id)
            msg.metadata["from"]="fixture-buyer"
            q=Queue();req=SimpleNamespace(current_task=task,message=msg)
            work=asyncio.create_task(capture[0].execute(req,q))
            wait=asyncio.create_task(inbox.get())
            try:
                done,_=await asyncio.wait((wait,work),timeout=5,return_when=asyncio.FIRST_COMPLETED)
                assert done,"no A2A event"
                if wait in done:
                    e=wait.result()
                    if first:
                        o=mind._sales_call("sales_handler",dict(task_id=task.id,sku=fx.SKU,grade="B",quantity=1),[e])
                        assert o.get("checkout_ref"),"fixture first purchase did not issue"
                        assert mind.reply(dict(to=e.id,text="첫 결제서입니다.",checkout_ref=o["checkout_ref"]))=="sent"
                    elif tool_retry and not e.done.is_set():
                        o=mind._sales_call("sales_handler",dict(task_id=task.id,sku=fx.SKU,grade="B",quantity=1),[e])
                        if not e.done.is_set():
                            args=dict(to=e.id,text="예약 상태 안내입니다.")
                            if o.get("checkout_ref"):args.update(text="결제서입니다.",checkout_ref=o["checkout_ref"])
                            mind.reply(args)
                    elif not e.done.is_set():
                        # Deliberately repeat the mistaken stock-only answer from the incident.
                        mind.reply(dict(to=e.id,text="일반 판매 재고가 없습니다."))
                try:await asyncio.wait_for(work,5)
                except OSError:
                    if not first or not undelivered:raise
            finally:
                for t in (wait,work):
                    if not t.done():t.cancel()
                await asyncio.gather(wait,work,return_exceptions=True)
            data=[];replies=[]
            for ev in q.events:
                if isinstance(ev,TaskArtifactUpdateEvent):
                    task.artifacts.append(ev.artifact)
                    data+=kit.plain(get_data_parts(ev.artifact.parts))
                if isinstance(ev,TaskStatusUpdateEvent) and ev.status.HasField("message"):
                    replies.append(get_message_text(ev.status.message))
                    task.history.append(ev.status.message)
            if first and undelivered and not replies:return "",data
            assert len(replies)==1
            return replies[0],data
        _,data=await turn("B등급 한 개 구매합니다.",True)
        if undelivered:assert not data
        else:assert len(data)==1 and data[0]["checkout_jwt"]==fx.JWT
        countfile=root/"logs/sales_choices/fake-signatures.jsonl"
        before=countfile.read_bytes()
        state=ledger.read_bytes();first=json.loads(state)["eligible"]
        assert len(before.splitlines())==1 and first["until"]>time.time()
        replies=[]
        for msg in (("같은 상품 한 개 살게요.",)*2 if tool_retry else (initial_retry or "결제서 재발급 부탁드립니다.","결제서를 다시 보내주세요.")):
            txt,new=await turn(msg,False)
            passed=(not new and countfile.read_bytes()==before and ledger.read_bytes()==state
                    and (tool_retry or ("재고가 없" not in txt and "결제서" in txt)))
            if undelivered:
                passed=passed and not any(s in txt for s in ("이미 첨부했","앞서 첨부한 결제서를 그대로","첨부된 결제서를 사용"))
            replies.append(passed)
            print(json.dumps(dict(ok=bool(passed),original_artifact_enqueued=not undelivered,new_signatures=len(countfile.read_bytes().splitlines())-1,
                                  new_artifacts=len(new),expiry_delta=json.loads(ledger.read_bytes())["eligible"]["until"]-first["until"],
                                  reply=txt),ensure_ascii=True))
        return all(replies)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path)
    p.add_argument("--undelivered",action="store_true",help="Force original SDK attachment enqueue failure")
    p.add_argument("--tool-retry",action="store_true",help="Repeat the issue tool call on the active reservation")
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);cand=root/"kit-input"
        for n in (KIT,LOGIC,TEST,"kit/forge_runner.py"):
            f=cand/n;f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes((args.candidate/n).read_bytes() if args.candidate and n!="kit/forge_runner.py" else git_bytes(n))
        print("kit_sha",hashlib.sha256((cand/KIT).read_bytes()).hexdigest())
        sys.exit(0 if asyncio.run(run(cand,root/"isolated-project",args.undelivered,args.tool_retry)) else 1)
