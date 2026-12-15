"""Exercise both routing settings in one unchanged production-revision kit process, offline."""
import asyncio
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "staging/quote_only_release"))
import verify_offline as fixture
from build_candidate import KIT, LOGIC, TEST, SOURCES, git_bytes


async def run(root, candidate):
    # asyncio creates its local wakeup socketpair before entering the coroutine.
    sys.addaudithook(fixture.deny_network)
    from a2a.helpers import new_text_part
    from a2a.server.request_handlers import DefaultRequestHandler
    from google.protobuf.struct_pb2 import Struct
    kit = fixture.load_kit(candidate)
    (root / "logs").mkdir(parents=True)
    (root / "reserved_units.json").write_text(json.dumps({"held":{"buyer":"other","task":"other",
                                                                "until":time.time()+300}}))
    fixture.install_bundle(root, (candidate/LOGIC).read_bytes(), (candidate/TEST).read_bytes())
    wrapper = root/"child.py"
    wrapper.write_text(f"import sys,runpy\nsys.dont_write_bytecode=True\nsys.path.insert(0,{str(candidate/'kit')!r})\n"
                       f"sys.path.insert(0,{str(BASE/'staging/quote_only_release')!r})\n"
                       f"runpy.run_path({fixture.__file__!r},run_name='quote_fixture_child')\n", encoding="utf-8")
    signer = Mock(url="https://fixture.invalid")
    signer.grant.return_value = "synthetic-grant"
    ctx = dict(tokens={"shop":"fixture"},addresses={"shop":"fixture"},market="https://fixture.invalid",
               shop_url="https://fixture.invalid",name="fixture",signer=signer)
    captured = {}
    def capture(**kw):
        captured["agent"] = kw["agent_executor"]
        return DefaultRequestHandler(**kw)
    with patch.object(kit,"RUNNER",wrapper), patch.object(kit,"log",lambda *_:None), \
            patch.object(kit,"talk_seen"), patch("a2a.server.request_handlers.DefaultRequestHandler",capture), \
            patch("a2a.server.tasks.TaskUpdater") as updater:
        from unittest.mock import AsyncMock
        updater.return_value.requires_input = AsyncMock()
        updater.return_value.add_artifact = AsyncMock()
        tb = kit.Toolbox(root,ctx,rescan_interval=0)
        assert not tb.warnings
        brain = Mock()
        mind = kit.Mind(root,{},brain,tb,ctx,["shop"])
        kit.agent_app(root,"fixture",mind,tb,[])
        inbox = asyncio.Queue()
        deliver, call = mind.deliver, tb.call
        events = []
        def queue(ev):
            events.append("pending")
            deliver(ev)
            inbox.put_nowait(ev)
        def tool(name,args,**kw):
            events.append("auto" if kw.get("handler_kind") else name)
            return call(name,args,**kw)
        mind.deliver, tb.call = queue, tool
        for setting,purchase in ((True,False),(False,False),(False,True)):
            (root/"sales_routing.json").write_text(json.dumps({"auto_handler":setting}))
            text = "B등급 한 개 구매합니다." if purchase else "안녕하세요."
            meta = Struct()
            meta["from"] = "fixture-buyer"
            message = SimpleNamespace(parts=[new_text_part(text)],metadata=meta,HasField=lambda n:n=="metadata")
            taskid = f"fixture-{setting}-{purchase}"
            context = SimpleNamespace(current_task=SimpleNamespace(id=taskid,context_id=taskid),message=message)
            events.clear()
            start = time.perf_counter()
            work = asyncio.create_task(captured["agent"].execute(context,None))
            ev = await asyncio.wait_for(inbox.get(),10)
            dispatch = time.perf_counter()-start
            assert events == (["auto","pending"] if setting else ["pending"])
            if not setting:
                assert ev.text == text
            def complete(messages):
                if ev.done.is_set():
                    return '{"action":"sleep","args":{"seconds":30}}'
                events.append("model")
                if purchase and "sales_handler" not in events:
                    move = dict(action="sales_handler",args=dict(task_id=taskid,sku=fixture.SKU,grade="B",quantity=1))
                else:
                    args = dict(to=ev.id,text="모의 응답입니다.")
                    if purchase:
                        observed = fixture.observation(messages)
                        if "checkout_ref" not in observed:
                            ev.done.set()
                            raise AssertionError(f"synthetic checkout missing: {observed.get('error')}")
                        args["checkout_ref"] = observed["checkout_ref"]
                    move = dict(action="reply",args=args)
                return json.dumps(move)
            brain.complete.side_effect = complete
            mind.run_once([ev])
            await asyncio.wait_for(work,10)
            assert bool((ev.answer.get("data") or {}).get("checkout_jwt")) == purchase
            assert events.count("sales_handler") == int(purchase)
            assert updater.return_value.add_artifact.await_count == int(purchase)
            print(json.dumps(dict(auto_handler=setting,purchase=purchase,path=events,
                                  to_pending_ms=round(dispatch*1000,1),
                                  total_ms=round((time.perf_counter()-start)*1000,1))))
        assert len((root/"logs/fake-signatures.jsonl").read_bytes().splitlines()) == 1
        print("PASS single process; auto off: inquiry signatures=0, purchase mock signatures=1, live calls=0")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        candidate = tmp/"baseline"
        for name in (KIT, LOGIC, TEST, "kit/forge_runner.py"):
            data = git_bytes(name)
            if name in SOURCES:
                assert hashlib.sha256(data).hexdigest() == SOURCES[name]
            path = candidate/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        asyncio.run(run(tmp/"fixture",candidate))
