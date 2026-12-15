"""Second, isolated QA process. Only synthetic requests and staged sources.
The model and external services are doubles. The agent dispatcher, checkout
logic, reservation check and A2A response builder come from the captured kit.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import time
from types import SimpleNamespace as Obj

SCENARIOS = ("purchase", "agreed_price", "inquiry", "refusal", "wrong_grade",
             "price_change", "sold_out", "stale_task", "other_buyer", "double_send")
POSITIVE = {"purchase", "agreed_price", "double_send"}
SKU = "Gd0204ca5"
PRICE = 1382  # ceil(ceil((1000 + 210)/.99) * 1.13)
STOCK = dict(sku=SKU, unit="unit-qa", name="연두부", grade="B", hours_left=80,
             kind="food", cost=1000, list_price=3000, cert="fixture")
TOKEN = "eyJmaXh0dXJl.demo.not_a_signature"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def application(files):
    # No server startup, external dependencies, keys or live tool discovery.
    tree = ast.parse(files["agent_kit.py"])
    names = {"strip_waiting_args", "mk_read", "_model_safe", "_raw_checkout", "plain",
             "_claim_without_checkout", "_auto_sales_handler", "Event"}
    constants = {"_MODEL_JWT", "_CHECKOUT_CLAIM", "_NOT_ISSUED", "WAITING_RESERVED", "A2A_WAIT"}
    nodes = [x for x in tree.body if getattr(x, "name", None) in names or
             isinstance(x, ast.Assign) and any(getattr(t, "id", None) in constants for t in x.targets)]
    mind, = [x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == "Mind"]
    methods = {"deliver", "waiting_customers", "_waiting_customers", "_sales_call",
               "reply", "finish_customer_wait"}
    mind.body = [x for x in mind.body if getattr(x, "name", None) in methods]
    answer, = [x for x in ast.walk(tree) if isinstance(x, ast.AsyncFunctionDef) and x.name=="answer"]
    parse_runner = ast.parse(files["forge_runner.py"])
    bind, = [x for x in ast.walk(parse_runner) if isinstance(x, ast.If)
             and ast.unparse(x.test) == "verified and tool.name == 'sales_handler'"]
    turn = {}
    exec(compile(files["onj_turn.py"], "onj_turn.py", "exec"), turn)
    env = dict(json=json, re=re, secrets=secrets, time=time, threading=threading,
               hashlib=hashlib, Path=Path, onj_turn=Obj(**turn))
    exec(compile(ast.Module(nodes+[mind,answer],type_ignores=[]),"agent_kit.py","exec"),env)
    return env, compile(ast.Module([bind],type_ignores=[]),"forge_runner.py","exec")


class Wire:
    """Capture the outgoing A2A message and data part without a network endpoint."""
    def __init__(self):
        self.parts = []
        self.replies = []

    def new_agent_message(self, parts):
        return parts[0]

    async def add_artifact(self, parts, name):
        require(name == "data" and len(parts)==1, "artifact_shape")
        self.parts.extend(parts)

    async def requires_input(self, msg):
        self.replies.append(msg)

    complete = reject = requires_input


class InProcess:
    # The staged methods use asyncio only for the runner and waiting on the event.
    @staticmethod
    async def to_thread(func, *args, **kwargs):
        if getattr(func, "__name__", "") == "wait":
            require(func(0), "reply_not_ready")
            return True
        return func(*args, **kwargs)

    @staticmethod
    async def wait_for(aw, timeout):
        require(timeout > 0, "late")
        return await aw


def scenario(name, app, bind, handler):
    events, signed, calls = [], [], []
    wire = Wire()
    root = Path.cwd()
    (root/"logs").mkdir()
    request = "연두부 B등급 1개 1,382원 결제서 보내주세요."
    if name == "inquiry":
        request = "연두부 가격만 알려주세요."
    if name == "refusal":
        request = "연두부 결제서 보내지 마세요."
    if name == "wrong_grade":
        request = "연두부 A등급으로 구매합니다."
    ctx = Obj(current_task=Obj(id="task-qa",context_id="thread-qa"),
              message=Obj(parts=[],metadata={"from":"buyer-qa"},HasField=lambda field: True))
    sales = {"__name__":"sales_test"}
    exec(handler,sales)
    sales["_fetch_inventory"] = lambda kit: [] if name=="sold_out" else [dict(STOCK)]

    def sign(payload,role):
        require(role=="shop","wrong_role")
        signed.append(dict(payload))
        return TOKEN

    def call(tool,args,*,manager_waiting=None,**kwargs):
        require(tool=="sales_handler","unexpected_call")
        kit = Obj(name="fixture",shop_url="https://fixture.invalid",sign_jwt=sign)
        req = {}
        if manager_waiting:
            live = manager_waiting()
            require(live and live["_waiting_from"]=="buyer-qa" and live["_waiting_text"].startswith(request),
                    "customer_binding")
            req["confirmed_turn"] = dict(task=live["task_id"],buyer=live["_waiting_from"],text=live["_waiting_text"])
        scope = dict(verified=True,tool=Obj(name=tool),args=dict(args),req=req,kit=kit)
        exec(bind,scope)
        calls.append(bool(manager_waiting))
        result = sales["run"](scope["args"],kit)
        if not manager_waiting:
            require(result.get("defer") is True and not signed,"direct_issue")
        return {"ok":True,"result":result}

    toolbox = Obj(handler=lambda _: "sales_handler",call=call,ctx={})
    mind = app["Mind"]()
    mind.root, mind.roles, mind.toolbox = root, ["shop"], toolbox
    mind.pending, mind.pending_lock = {}, threading.Lock()
    mind.step_log = lambda row: None

    def model(event):
        waiting = mind.waiting_customers()
        args = dict(task_id="task-qa",sku=SKU,grade="B",quantity=1,price=PRICE,
                    claimed_from="untrusted",_waiting_from="untrusted",_waiting_text="untrusted")
        if name=="inquiry":
            mind.reply(dict(to=event.id,text="연두부 B등급의 가격은 1,382원입니다."))
            return
        if name=="agreed_price":
            args["agreed_price"]=args.pop("price")
        if name=="stale_task":
            args["task_id"]="old-task"
        if name=="price_change":
            args["price"]+=300
        if name=="other_buyer":
            decoy=app["Event"]("a2a","other","other",task="different-task")
            decoy.claim="other"
            mind.pending[decoy.id]=decoy
            args["to"]=decoy.id
            waiting=mind.waiting_customers()
        outcome=mind._sales_call("sales_handler",args,waiting)
        require(TOKEN not in json.dumps(outcome),"token_exposed")
        if name in POSITIVE:
            require(outcome.get("attached") is True and event.done.is_set(),"not_attached")
            if name=="double_send":
                require(mind._sales_call("sales_handler",args,waiting).get("ok") is False,"duplicate")
        else:
            require(outcome.get("ok") is False and not event.done.is_set(),"unexpected_success")
            mind.reply(dict(to=event.id,text="요청을 확인해 주세요."))

    # Consume the in-memory event after deliver releases the pending lock.
    mind.inbox=Obj(put=events.append)
    enqueue=mind.deliver
    def deliver(event):
        enqueue(event)
        model(events[-1])
        return event
    mind.deliver=deliver
    app.update(mind=mind,root=root,toolbox=toolbox,histories={},asyncio=InProcess,
               TaskUpdater=lambda *a,**kw: wire,get_message_text=lambda msg:request,
               get_data_parts=lambda parts:[],MessageToDict=lambda d:d,new_text_part=lambda text:text,
               new_data_part=lambda data:data,talk_seen=lambda *a,**kw:None)
    coro=app["answer"](None,ctx,None)
    try:
        coro.send(None)
        raise AssertionError("unexpected_async_io")
    except StopIteration:
        pass
    require(len(events)==len(wire.replies)==1 and wire.replies[0],"delivery")
    require(TOKEN not in wire.replies[0],"token_in_text")
    expected=int(name in POSITIVE)
    require(len(signed)==len(wire.parts)==expected,"issuance_count")
    require(calls==([False] if name in ("inquiry","stale_task","other_buyer") else [False,True]),"path")
    if expected:
        receipt=wire.parts[0]
        require(receipt["checkout_jwt"]==TOKEN and receipt["unit"]=="unit-qa"
                and receipt["grade"]=="B" and receipt["sku"]==SKU and receipt["price"]==PRICE,"receipt")
        require(signed[0]["task"]=="task-qa" and signed[0]["unit"]==receipt["unit"]
                and signed[0]["item"]==SKU and signed[0]["claim"]=="B" and signed[0]["price"]==PRICE,"signature")
        require("1,382" in wire.replies[0],"price_text")
    else:
        require(not (root/"reserved_units.json").exists(),"unexpected_hold")
    return expected


def run(files, logic, scratch):
    app, bind = application(files)
    handler=compile(logic,"logic.py","exec")
    failed, delivered = [], 0
    for name in SCENARIOS:
        work=scratch/name
        work.mkdir()
        old=Path.cwd()
        try:
            os.chdir(work)
            delivered+=scenario(name,app,bind,handler)
        except Exception:
            failed.append(name)
        finally:
            os.chdir(old)
    return dict(schema=1,suite=digest(Path(__file__).read_bytes()),passed=not failed,cases=len(SCENARIOS),failed=failed,
                attached=delivered,handler=digest(logic),kit={k:digest(v) for k,v in files.items()})


if __name__=="__main__":
    here=Path(__file__).resolve().parent
    files={name:(here/name).read_bytes() for name in ("agent_kit.py","onj_turn.py","forge_runner.py")}
    result=run(files,(here.parent/"handler/logic.py").read_bytes(),Path.cwd())
    print(json.dumps(result,separators=(",",":")))
    raise SystemExit(int(not result["passed"]))
