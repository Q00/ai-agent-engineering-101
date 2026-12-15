"""In-memory runtime check. No market, model, credentials or real orders."""
import json
import sys
import threading
import time
import types
from tempfile import TemporaryDirectory

from release import R, K
from shop_patch import components


def verify(installed=False):
    modules = {}
    paths = [K / (name+".py") for name in (
        "onj_prices", "onj_stock", "onj_turn", "harness_bdi", "harness_tool_linter",
        "harness_tool_router", "agent_kit")]
    files = [(p,p.read_bytes(),None) for p in paths] if installed else components()
    for path, raw, _ in files:
        m = types.ModuleType(path.stem)
        sys.modules[m.__name__] = m
        m.__file__ = str(path)
        modules[path.stem] = m
        exec(compile(raw, path.name, "exec"), m.__dict__)
    a, p, s, t = [modules[n] for n in ("agent_kit","onj_prices","onj_stock","onj_turn")]
    now = int(time.time())
    limited = t.supply_limits({"exclude_skus":["G00000001"],"qty_override":{"G5e1cf31d":2}}, 1797093130)
    assert limited["exclude_skus"] == ["G00000001","G831b99a0","Gee8c9d75"]
    assert limited["qty_override"] == {"G5e1cf31d":1,"G5c96ee78":1}
    assert "qty_override" not in t.supply_limits({},1797181201)
    with TemporaryDirectory(dir=R) as work:
        root = R / work
        dest = root / "app/market-control"
        dest.mkdir(parents=True)
        (root/"logs").mkdir()
        p.bind(root)
        unit = dict(unit="demo1", name="fixture", sku="G00000001", grade="A", kind="food",
                    cost=2000, list_price=3500, cert={}, hours_left=42)
        goods = dict(unit, unit="demo2", sku="G00000002", grade="C", kind="goods", cost=11000, list_price=30000)
        policy = dict(goods_clearance_prices={"G00000002":11500})
        snap, cat = s.project_units([unit, goods], {}, policy, {}, {}, p, now)
        assert cat["total_skus"] == 2 and cat["rows"][1]["sell_price"] == 11500
        s.publish(dest/"shop_catalog.json", cat)
        s.publish(dest/"regular_buyers.json", {"guest":1})
        assert modules["harness_bdi"].extract_bdi(root)["belief"]["stock_current"]
        v16 = dict(ok=True,result=dict(ok=True,items=[dict(query="fixture",items=[dict(sku=unit["sku"],grade="A",price=1)])]))
        assert t.menu(root, v16, "guest")["result"]["items"][0]["items"][0]["price"] == cat["rows"][0]["regular_price"]
        cat.update(generated_at=now-300)
        s.publish(dest/"shop_catalog.json",cat)
        assert not t.menu(root,v16)["ok"]
        assert not modules["harness_bdi"].extract_bdi(root)["belief"]["stock_current"]
        print("PASS stock, BDI freshness, regular price, goods clearance and stale quote")
        mind = a.Mind.__new__(a.Mind)
        mind.root, mind.pending_lock, mind.roles = root, threading.Lock(), ["shop"]
        mind.liveness = None
        ev = a.Event("a2a", "guest", "fixture", {}, "test-task")
        ev.claim = "guest"
        ev.reply_by = time.monotonic()+55
        mind.pending = {ev.id:ev}
        args = dict(sku=unit["sku"],grade="A",quantity=1,agreed_price=2500,task_id=ev.task)
        data = dict(checkout_jwt="eyJfake.fake.fake",until=now+120,sku=unit["sku"],unit=unit["unit"],grade="A",price=2500)
        hold = {k:data[k] for k in ("sku","price","grade","until")}
        hold.update(task=ev.task,buyer="guest")
        s.publish(root/"reserved_units.json",{unit["unit"]:hold})
        calls = []
        def call(name, args, **kw):
            assert kw["manager_waiting"]()["task_id"] == ev.task
            calls.append(args["price"])
            return dict(ok=True,result=dict(reply="fixture",state="input_required",data=data))
        mind.toolbox = types.SimpleNamespace(call=call)
        assert not mind._sales_call("sales_handler",dict(args,price=2499),[ev])["ok"]
        assert not mind._sales_call("sales_handler",dict(args,task_id="other"),[ev])["ok"]
        assert not calls
        out = mind._sales_call("sales_handler",args,[ev])
        assert out.get("attached") and ev.answer["data"] == data and calls == [2500], out
        assert not mind._sales_call("sales_handler",args,[ev])["ok"] and calls == [2500]
        assert "eyJfake" not in (root/"logs/react.jsonl").read_text("utf8")
        assert mind.reply(dict(to=ev.id,checkout_ref="wrong")).startswith("error:")
        print("PASS exact task, price conflict, existing reservation, single attachment, no replay")
        for issue in ("deadline", "expired", "reserved-by-other"):
            ev = a.Event("a2a","guest","fixture",{},"test-task")
            ev.claim = "guest"
            ev.reply_by = time.monotonic() + (1 if issue=="deadline" else 55)
            mind.pending = {ev.id:ev}
            data["until"] = int(time.time()) + (-1 if issue=="expired" else 120)
            hold.update(until=data["until"],buyer="other" if issue=="reserved-by-other" else "guest")
            s.publish(root/"reserved_units.json",{unit["unit"]:hold})
            rejected = mind._sales_call("sales_handler", args, [ev])
            assert not rejected["ok"] and not ev.done.is_set()
            assert "eyJfake" not in json.dumps(rejected)
        assert calls == [2500]*3
        print("PASS short deadline before issuer, expired output, other buyer's reservation")
