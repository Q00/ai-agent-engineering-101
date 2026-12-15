"""Timed synthetic two-turn Mind.run_once. A callable model is optional; tool execution is always sandboxed.

No shop endpoint is started. No live signer, market, buyer data or project state is supplied.
Only actions and counts leave the fixture; no response bodies, JWTs or model messages are logged.
"""
import io
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock, patch

SKU = "G1234abcd"
PRICE = 3248


def child():
    import forge_runner
    import urllib.request
    def guard(event, _args):
        if event.startswith("socket."):
            raise AssertionError("offline synthetic child")
    sys.addaudithook(guard)
    unit = dict(unit="unit-one", sku=SKU, name="모의차", kind="food", grade="B", cost=2700,
                list_price=PRICE, hours_left=72, cert="fixture")
    def sign(kit, payload, role):
        assert role == "shop" and kit.waiting_manager and payload["price"] == PRICE
        with open("logs/sales_choices/signs", "a") as f:
            f.write("1\n")
        return "eyJmaXh0dXJl.bW9jaw." + payload["id"]
    with patch.object(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps([unit]).encode())), \
            patch.object(forge_runner.Kit, "sign_jwt", sign):
        forge_runner.main()


class StopTurn(Exception):
    pass


def bench(kit_dir, kit_file, logic, test, model=None, fixture_file=None):
    """logic/test are bytes; model(messages, timeout) must be an independently approved synthetic-only path."""
    import importlib.util
    kit_dir = Path(kit_dir).resolve()
    fixture_file = Path(fixture_file or __file__).resolve()
    sys.path.insert(0, str(kit_dir))
    spec = importlib.util.spec_from_file_location("timing_agent_kit", kit_file)
    kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit)
    import tool_versions as tv
    with tempfile.TemporaryDirectory(prefix="two-turn-quote-timing-") as td:
        root = Path(td)
        (root / "logs/sales_choices").mkdir(parents=True)
        (root / "policy.json").write_text('{"allow_restock":false}')
        stock = {"ok":True, "items":[{"sku":SKU,"grade":"B","name":"모의차","price":None}]}
        for name, source, ts, perm in [
                ("sales_handler",logic,test,"  write: [reserved_units.json, reserved_units.json.tmp, logs/sales_choices, logs/checkout_audit.jsonl]\n"
                 "  network: [market.ourolabs.ai]\n  identity: [shop]\n  wallet: [sign_jwt]\n  handles: [a2a]"),
                ("shop_inventory",("def run(args,kit): return " + repr(stock)).encode(),b"def test(*a): pass","  write: []")]:
            d = root/"tools"/name
            d.mkdir(parents=True)
            files = {"permission.yml":f"name: {name}\ndescription: synthetic {name}\npermission:\n{perm}\nversion: 91\n".encode(),
                     "logic.py":source, "test.py":ts}
            for n,b in files.items():
                (d/n).write_bytes(b)
            (d/"forge.json").write_bytes(tv.canonical(dict(tool=name,version=91,
                                            sha256={n:tv.digest(b) for n,b in files.items()})))
        wrapper = root/"child.py"
        wrapper.write_text(f"import sys,runpy\nsys.path.insert(0,{str(kit_dir)!r})\n"
                           f"runpy.run_path({str(fixture_file)!r})['child']()\n", encoding="utf-8")
        signer = Mock()
        signer.grant.return_value = None
        ctx = dict(signer=signer, tokens={"shop":"fixture"}, addresses={"shop":"fixture"},
                   market="https://market.ourolabs.ai", shop_url="https://fixture.invalid", name="모의상점")
        with patch.object(kit,"RUNNER",wrapper), patch.object(kit,"log",lambda *_:None):
            tb = kit.Toolbox(root,ctx,rescan_interval=0)
            assert not tb.warnings
            brain = Mock()
            mind = kit.Mind(root,dict(max_steps=8,run_minutes=2),brain,tb,ctx,["shop"])
            history, results = [], []
            countfile = root/"logs/sales_choices/signs"
            for number, text in enumerate((f"모의차 {SKU} B등급 1개 얼마예요?","그 가격에 살게요.")):
                calls, actions, times = [], [], {}
                before = len(countfile.read_text().splitlines()) if countfile.exists() else 0
                start = time.perf_counter()
                ev = kit.Event("a2a","fixture",text, task="fixture-order", history=history.copy())
                ev.claim, ev.reply_by = "fixture", time.monotonic()+kit.A2A_WAIT
                def complete(messages):
                    if len(calls)>=4 or time.monotonic()>=ev.reply_by:
                        raise StopTurn()
                    t = time.perf_counter()
                    if model is None:
                        if not calls:
                            args = dict(task_id=ev.task, sku=SKU, grade="B", quantity=1)
                            args.update({"price":PRICE} if number else {"mode":"quote"})
                            move = dict(action="sales_handler",args=args)
                        else:
                            obs = json.loads(messages[-1]["content"].split(":",1)[1].strip())
                            args = dict(to=ev.id,text=f"모의차 {SKU} B등급 1개 {PRICE:,}크레딧입니다.")
                            if number:
                                args["checkout_ref"] = obs["checkout_ref"]
                            else:
                                assert str(PRICE) in json.dumps(obs)
                            move = dict(action="reply",args=args)
                        out = json.dumps(move,ensure_ascii=False)
                    else:
                        try:
                            out = model(messages, max(1,ev.reply_by-time.monotonic()))
                        finally:
                            calls.append(time.perf_counter()-t)
                    if model is None:
                        calls.append(time.perf_counter()-t)
                    return out
                def observe(entry, **kw):
                    actions.append(entry.get("action"))
                    if ev.done.is_set():
                        raise StopTurn()
                def timed(run):
                    def call(n,*a,**kw):
                        begin = time.perf_counter()
                        try:
                            return run(n,*a,**kw)
                        finally:
                            key = "defer" if kw.get("handler_kind") else n
                            times[key]=times.get(key,0)+time.perf_counter()-begin
                    return call
                brain.complete.side_effect = complete
                with patch.object(tb,"call",timed(tb.call)), patch.object(mind,"step_log",observe):
                    direct = tb.call("sales_handler",dict(text=text,task_id=ev.task,claimed_from=ev.claim),
                                     handler_kind="a2a",deadline=ev.reply_by)
                    assert direct.get("result",{}).get("defer")
                    mind.deliver(ev)
                    try:
                        mind.run_once([ev])
                    except StopTurn:
                        pass
                dur = time.perf_counter()-start
                ans = mind.finish_customer_wait(ev) or {}
                after = len(countfile.read_text().splitlines()) if countfile.exists() else 0
                got = ans.get("data") or {}
                ok = bool(ans) and dur<kit.A2A_WAIT and after-before==number
                if not number:
                    ok = ok and not got.get("checkout_jwt") and str(PRICE) in ans["reply"].replace(",","")
                else:
                    ok = ok and got.get("price")==PRICE and got.get("sku")==SKU and bool(ans.get("checkout_ref"))
                results.append(dict(turn=number+1,passed=ok,total_s=round(dur,3),model_calls=len(calls),
                                    model_s=round(sum(calls),3),actions=actions,signatures=after-before,
                                    tool_s={k:round(v,3) for k,v in times.items()}))
                if not ok: break
                history.extend([{"them":text},{"you":ans["reply"],"data":kit._model_safe(ans.get("data"))}])
            return dict(model="scripted" if model is None else "actual",turns=results,
                        live_wallet=0,live_customer_messages=0)
