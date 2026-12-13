"""Run the actual dispatch loop with an offline model and a blocking fake batch."""
import json
import queue
import sys
import threading
import time
import types
from pathlib import Path
from tempfile import TemporaryDirectory
from release import R, K


def verify(installed=False):
    from ops2_shop import plan
    files = [(p,p.read_bytes(),None) for p in (K/"onj_advice.py",K/"onj_service.py",K/"agent_kit.py")] if installed else plan()
    for path,raw,_ in files:
        m=types.ModuleType(path.stem)
        m.__file__=str(path)
        sys.modules[m.__name__]=m
        exec(compile(raw,path.name,"exec"),m.__dict__)
    a=m
    a.log=lambda *args:None
    a.shop_restock_context=types.SimpleNamespace(sample=lambda root:{},inject=lambda s,p:s,observation=lambda n,o,r:(o,""),
            redact_historical_policy=a.shop_restock_context.redact_historical_policy)
    with TemporaryDirectory(dir=R) as d:
        root=Path(d)
        (root/"logs").mkdir()
        folder=root/"app/market-control"
        folder.mkdir(parents=True)
        row=dict(sku="G11111111",name="fixture product",grade="B",quantity=1,available_quantity=1,
                 sell_price=2000,regular_price=1940,min_hours_left=40,private_field="secret value")
        catalog=dict(rows=[row],source="authenticated_inventory",generated_at=int(time.time()))
        a.onj_stock.publish(folder/"shop_catalog.json",catalog)
        a.onj_stock.publish(folder/"regular_buyers.json",{"guest":1})
        sheet=a.onj_service.price_sheet(root,"guest")
        assert "1940" in sheet and "2000" not in sheet and "secret value" not in sheet
        assert "2000" in a.onj_service.price_sheet(root,"another")
        catalog["generated_at"]-=70
        a.onj_stock.publish(folder/"shop_catalog.json",catalog)
        assert not a.onj_service.price_sheet(root,"guest")
        catalog["generated_at"]=int(time.time())
        a.onj_stock.publish(folder/"shop_catalog.json",catalog)
        print("PASS customer-specific fresh prices, private fields excluded, stale quote omitted")
        from test_advice import make_fixture
        make_fixture(root,catalog)
        mind=a.Mind.__new__(a.Mind)
        mind.liveness=types.SimpleNamespace(observe=lambda *args,**kw:None,progress=lambda *args:None)
        mind.root,mind.roles,mind.pending_lock=root,["shop"],threading.Lock()
        mind.pending, mind.inbox, mind.agent, mind.app_tools={},queue.Queue(),dict(max_steps=8),{}
        mind.model_retry_until,mind.model_failures,mind.directory=0,0,{}
        mind.ctx=dict(addresses=dict(shop="fixture"),market="local",name="fixture")
        mind.approved_forge=types.SimpleNamespace(prompt=lambda offer:None,delivery_skip=lambda *args:None)
        ev=a.Event("a2a","guest","first customer",{},"task-1")
        ev.claim="guest"
        ev.reply_by=time.monotonic()+6
        human=a.Event("human","owner","ordinary")
        calls=[]
        turns=[]
        lookups=[]
        def complete(messages):
            assert "first customer" in messages[1]["content"] and "1940" in messages[1]["content"]
            assert "ordinary" not in messages[1]["content"]
            turns.append(True)
            if len(turns)==1:
                return json.dumps(dict(thought="",action="supply_batch",args={}))
            return json.dumps(dict(thought="",action="reply",args=dict(to=ev.id,state="completed",text="1940")))
        mind.model=types.SimpleNamespace(complete=complete)
        def blocking(name,args,**kwargs):
            if name=="shop_inventory":
                assert args=={"items":[]} and kwargs["deadline"]<=ev.reply_by
                lookups.append(name)
                return dict(ok=True,result=dict(ok=True,items=[row]))
            calls.append(name)
            assert name=="supply_batch" and len(calls)==1
            mind.deliver(human)
            mind.deliver(ev)
            assert ev.done.wait(4),"customer could not be answered until batch returned"
            return dict(ok=True,result=dict(ok=True,confirmed_total_credits=100))
        mind.toolbox=types.SimpleNamespace(call=blocking,stop_rescan=threading.Event(),tool_rows=lambda restrict:[])
        res=mind._sales_call("supply_batch",{},[])
        assert res["result"]["confirmed_total_credits"]==100 and calls==["supply_batch"]
        assert ev.answer["reply"]=="1940" and not mind.waiting_customers()
        assert mind.fresh()==[human] and len(turns)==2
        assert lookups==["shop_inventory"]
        print("PASS exactly one bounded live inventory lookup, no second call for the same customer")
        print("PASS answered while supply still blocked, no nested batch, pending owner message preserved")
        def failed(name,args):
            calls.append(name)
            raise RuntimeError("uncertain")
        mind.toolbox.call=failed
        try:
            mind._sales_call("supply_batch",{},[])
        except RuntimeError as error:
            assert str(error)=="uncertain"
        else:
            raise AssertionError("runner failure swallowed")
        assert len(calls)==2
        print("PASS one attempt on worker error, no automatic payment retry")
