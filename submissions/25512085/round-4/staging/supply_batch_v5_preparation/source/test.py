import ast
import hashlib
import io
import socket
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace


CAP_PATH="app/market-control/moving_avg_costs.json"
STOCK_V8_LOGIC_SHA="0c5b5671d3b5862cae938be1d1036859118c4e97484b946aac272410545494f3"
INSPECT_SHA="5e6608cd6789f034a1718f7970ea1409a8d731677f5f5d18e77bd2826a13aa79"
PACK_SHA="46442be4eaf3d74d2333eca5d6eec45f440178e83bc742c81477f1e2989e57d8"


def test(run,kit):
    # Never use the caller's kit (even for a test-mode wallet).
    def no_network(*args,**kwargs):
        raise AssertionError("no network")
    original=socket.getaddrinfo,socket.socket
    socket.getaddrinfo=socket.socket=no_network
    try:
        return suite(run)
    finally:
        socket.getaddrinfo,socket.socket=original


def suite(run):
    ns=run.__globals__
    assert run({},None)["blocked"]=="allow_restock=false"
    gate=ns["pack_gate"]
    options={}
    examples=(("계란 40구",True),("계란 20구",False),("우유 190ml 24팩",True),
              ("두유 190ml 6팩",False),("갈비탕 750g×10",True),("우유 6입 x 3",True),
              ("사과 2kg",False),("사과 2.01kg",True),("생수 2L×6",False),
              ("생수 2L×12",False),("생수 500ml×24",True))
    for name,blocked in examples:
        actual=gate(name,"food","",options)
        assert actual["blocked"] is blocked,(name,actual)
    accepted=gate("계란 40구","food","",options,owner=True)
    assert accepted["over"] and not accepted["blocked"] and "예외" in accepted["warning"]
    unknown=gate("손두부","food","",options)
    assert not unknown["blocked"] and "파싱 불가" in unknown["warning"]
    assert gate("계란 40구","food","",{"pack_limits":{"egg_max_count":40}})["blocked"] is False
    inspect=ns["_inspect_quote_units"]
    clock=1800000000
    for kind,grade,hours,want in [
        ("food","C",48,False),("food","A",23,False),("food","B",24,True),
        ("goods","B",0,False),("goods","A",0,True)]:
        ok,_=inspect({"units":[dict(grade=grade,kind=kind,expires_at=clock+hours*3600)]},clock,expected_qty=1)
        assert ok is want
    text=Path(__file__).with_name("logic.py").read_text(encoding="utf-8")
    names={"pack_limits","pack_profile","pack_violations","pack_gate"}
    funcs={fn.name:ast.get_source_segment(text,fn) for fn in ast.parse(text).body
           if isinstance(fn,ast.FunctionDef) and fn.name in names}
    assert len(funcs)==4
    sha=hashlib.sha256("\n".join(funcs[k] for k in sorted(funcs)).encode()).hexdigest()
    assert sha==PACK_SHA
    baseline=baseline_test(run)
    assert gate("생수 2L","food","",options)["warning"] is None
    return {"shared_sha":sha,"pack_cases":len(examples)+4,"quote_cases":5,"payment_flow":baseline,"real_payments":0}


GUARDS=("_min_food_hours","_inspect_quote_units","item_key","_item_map","_item_conflict",
        "_item_block","_owner_approval","_goods_cap_block","_inventory_limits","_complete_supply")


def guard_hashes(source):
    return {fn.name:hashlib.sha256(ast.get_source_segment(source,fn).encode()).hexdigest()
            for fn in ast.parse(source).body if isinstance(fn,ast.FunctionDef) and fn.name in GUARDS}


@contextmanager
def overrides(ns,fixtures):
    prior=ns.copy()
    ns.update(fixtures)
    try:
        yield
    finally:
        ns.clear()
        ns.update(prior)


def baseline_test(run):
    parent=Path(__file__).resolve().parent
    stock=Path("tools/supply_stock/logic.py").read_bytes()
    assert hashlib.sha256(stock).hexdigest()==STOCK_V8_LOGIC_SHA,"stock v8 fixture SHA-256 mismatch"
    baseline=stock.decode("utf-8")
    hashes=guard_hashes((parent/"logic.py").read_text(encoding="utf-8"))
    original=guard_hashes(baseline)
    assert len(hashes)==len(GUARDS) and len(original)==len(GUARDS)
    # The worker pins the v8 stock bundle and copies only its logic.py. Verify
    # those exact bytes above, then compare the nine shared guards with v5.
    # v5 deliberately moves the food cap out of the batch quote unit inspector.
    assert {k for k in hashes if k!="_inspect_quote_units" and hashes[k]!=original[k]}==set()
    assert hashes["_inspect_quote_units"]==INSPECT_SHA
    ns=run.__globals__
    assert run({},None)==ns["PAUSED"]  # Fixture disk policy; no mock around the guard.
    pause={"allow_restock":False}
    with overrides(ns,{"_doc":lambda path:pause}):
        assert run({"typo":True},None)==ns["PAUSED"]

    good,conflict,bad,failure,second,cash,after,held,repeat,over=[f"G{i:08x}" for i in range(1,11)]
    keys={s:(("food:milk" if s in (conflict,held) else s),s+" 1팩")
          for s in (good,conflict,bad,failure,second,cash,after,held,repeat,over)}
    credentials=SimpleNamespace(pay=None)
    balance=100
    transfers=[]
    attempts=[]
    confirmations=[]
    history=io.BytesIO()
    usage=io.BytesIO()
    credit=ns["WEI"]
    fixed=1800000000
    elapsed=[0.0]
    policy={"allow_restock":True,"cash_floor_credits":30}
    owned=[{"sku":held,"kind":"food","expires_at":fixed+172800}]

    class Journal:
        def __enter__(self): return usage
        def __exit__(self,*args): pass

    class Response:
        def __init__(self,data,status=200):
            self.data=data;self.status_code=status;self.is_success=status==200
        def json(self): return self.data

    class Client:
        def post(self,path,json,headers):
            if "tx_hash" in json:
                assert json["tx_hash"]=="fixture-only"
                confirmations.append(json["tx_hash"])
                return Response({})
            s=json["sku"]
            attempts.append((s,elapsed[0]))
            if s==good and sum(q==good for q,_ in attempts)==1:
                return Response({"wait":12},429)
            if s==failure:
                return Response({},503)
            goods=6 if s==over else 5
            storage=65 if s==cash else 1
            return Response({"quote":{"quote_id":good if s==repeat else s},"units":[{"sku":s,"kind":"food",
                 "grade":"C" if s==bad else "A","expires_at":fixed+172800}],
                 "goods":goods,"storage":storage,"total":goods+storage,
                 "pay":{"to":s,"wei":str(credit*(goods+storage))}},402)

    def get(c,path,h=None):
        if path=="/api/catalog":
            return [{"sku":s,"kind":"food","list_price":5} for s in keys]
        return {"balance":balance,"units":list(owned)}

    def pay(to,wei,data,role):
        nonlocal balance
        assert to in keys and role=="shop"
        transfers.append(to)
        balance-=wei//credit
        owned.append({"sku":to,"kind":"food","expires_at":fixed+172800})
        return "fixture-only"

    credentials.pay=pay
    rows=[(held,1,"pinned")]+[(s,1,"auto") for s in (good,conflict,bad,over,failure,second,cash,after)]
    def sleep(s): elapsed[0]+=s
    owner={"updated_by":"owner","orders":[{"sku":after,"source":"owner","pinned":True,"min_hours":12}]}
    def cap_doc(costs):
        return {"updated_at":int(fixed)-1,"window_hours":24,"ttl_seconds":86400,
                "cap_multiplier":1.10,"costs":costs}
    def doc(path,*args,**kwargs):
        if path==CAP_PATH:
            return cap_doc({s:{"A":5,"B":5} for s in keys})
        if path=="policy.json":
            return policy
        assert path=="restock_owner_orders.json",path
        return owner
    patches={"_doc":doc,"_get":get,"_item_map":lambda:keys,
             "time":SimpleNamespace(monotonic=lambda:elapsed[0],time=lambda:fixed+elapsed[0],sleep=sleep),
             "_window_matches":lambda *args:True,"open":lambda *a,**k:Journal(),
             "msvcrt":SimpleNamespace(locking=lambda *a:None,LK_NBLCK=0)}
    def record(f,row):
        f.seek(0,2)
        f.write((ns["json"].dumps(row)+"\n").encode())
    patches["_write_event"]=record
    # Mock only the shared lock/file; all item/cash/quote/payment sequencing is real.
    usage=SimpleNamespace(seek=lambda *args:None,fileno=lambda:0)
    with overrides(ns,patches):
        execute=lambda rows,limit=4:ns["_execute"](Client(),{},credentials,history,(4,10,190),
                      ns["time"].monotonic()+125,rows,"verified",limit)
        assert ns["_owner_min_hours"](after,"pinned","food")==12
        assert ns["_owner_min_hours"](after,"auto","food") is None
        assert ns["_owner_min_hours"](good,"pinned","food") is None
        for sku,source,grade,h,expected in ((after,"pinned","B",12,True),(after,"pinned","A",11,False),
                (good,"pinned","A",23,False),(after,"auto","A",23,False),(after,"pinned","C",12,False)):
            unit={"grade":grade,"kind":"food","expires_at":fixed+h*3600}
            assert ns["_inspect_quote_units"]({"units":[unit]},fixed,cat_kind="food",
                      owner_min_hours=ns["_owner_min_hours"](sku,source,"food"))[0] is expected
        result=execute(rows)
        assert [r["reason"] for r in result["rows"]]==[
            "owner_target_stock_met","confirmed","one_sku_per_item","C_grade","goods_cost_above_list","quote_http_503","confirmed","cash_floor"]
        assert transfers==[good,second] and len(confirmations)==2 and all(x!=after for x,_ in attempts)
        assert attempts[:2]==[(good,0.0),(good,12.0)] and min(b-a for (_,a),(_,b) in zip(attempts,attempts[1:]))>=10
        assert result["rows"][1]["goods_credits"]==5 and result["rows"][1]["storage_credits"]==1
        duplicate=execute([(good,1,"auto")])
        assert duplicate["rows"][0]["reason"]=="duplicate_sku_window"
        assert execute([(repeat,1,"auto")])["rows"][0]["reason"]=="duplicate_quote"
        assert transfers==[good,second]
        class Slow429:
            calls=0
            def post(self,*a,**k):
                self.calls+=1
                return Response({"wait":60},429)
        c=Slow429()
        assert ns["_quote"](c,{},after,1,(4,10,190),elapsed[0]+30,[0],{})[1]=="quote_http_429"
        assert c.calls==1
        try: ns["_quote_cost"]({"goods":5,"storage":1,"total":6},7*credit,1,5)
        except ns["_NoPay"]: pass
        else: raise AssertionError("inconsistent amount accepted")
        record(history,{"stage":"pay","window":[4,10,190],"sku":after,"quote":"uncertain","wei":credit})
        assert execute(rows)["blocked"]=="unresolved_prior_payment"

    cmap_mock = {
        "sku_overrides": {"Ge7c7a1f6": "생활용품", "G51cdde1a": "생활용품", "G6ccdd589": "생활용품"},
        "groups": {"가전": ["이어폰", "충전기"], "가구": ["의자", "책상"], "생활용품": ["화장지", "수세미", "청소포"]},
    }
    inv_2_elec = {"units": [
        {"sku": "G11111111", "name": "블루투스 이어폰", "kind": "goods"},
        {"sku": "G11111111", "name": "블루투스 이어폰", "kind": "goods"},
    ]}
    pol9 = {"max_total_goods_units": 9, "goods_group_limits": {"가전": 2, "가구": 2, "생활용품": 6}}
    items_mock = {
        "G22222222": ("goods", "고속 충전기"),
        "Ge7c7a1f6": ("goods", "크리넥스 3겹 화장지"),
    }
    assert ns["_goods_limit_reason"](inv_2_elec, "G22222222", 1, pol9, items_mock, cmap_mock) == "goods_group_limit"
    assert ns["_goods_limit_reason"](inv_2_elec, "Ge7c7a1f6", 3, pol9, items_mock, cmap_mock) is None
    assert ns["_goods_limit_reason"](inv_2_elec, "Ge7c7a1f6", 7, pol9, items_mock, cmap_mock) == "goods_group_limit"
    inv_8_goods = {"units": [{"sku": f"G0000000{i}", "name": "화장지", "kind": "goods"} for i in range(6)]
                   + [{"sku": "G11111111", "name": "이어폰", "kind": "goods"}, {"sku": "G33333333", "name": "의자", "kind": "goods"}]}
    assert ns["_goods_limit_reason"](inv_8_goods, "G33333333", 2, pol9, {"G33333333": ("goods", "의자")}, cmap_mock) == "goods_limit"
    assert ns["_goods_limit_reason"](inv_8_goods, "G33333333", 1, pol9, {"G33333333": ("goods", "의자")}, cmap_mock) is None

    cap_results=food_cap_checks(ns,fixed,credit)
    return {"guard_hashes":len(hashes),"mock_only":True,"confirmed":2,"food_cap":cap_results,
            "cases":["paused","normal","item_conflict","C_grade","cash_floor",
                      "partial_failure","duplicate_sku","duplicate_quote","uncertain_payment",
                      "429_wait_retry","429_budget_stop","blocked_slots","storage_split","over_list",
                      "quote_total_integrity","owner_12h","owner_11h","default_23h",*cap_results]}


def food_cap_checks(ns,now,credit):
    sku="G12345678"
    policy={"allow_restock":True,"cash_floor_credits":30}
    results={}
    for label,goods,grade,averages,reason,expected in (
        ("cap_above",111,"A",(100,),"cost_above_cap",0),
        ("cap_drops_before_pay",105,"A",(100,90),"cost_above_cap",0),
        ("cap_exact",110,"A",(100,100),"confirmed",1),
        ("cap_normal",87,"B",(80,80),"confirmed",1),
    ):
        journal=io.BytesIO()
        stages,reads,quotes,pays,confirmations=[],[],[],[],[]
        locked=False
        quote={"quote":{"quote_id":"offline","units":[{"sku":sku,"grade":grade,"kind":"food",
                 "expires_at":now+172800}]},"goods":goods,"storage":7,"total":goods+7,
               "pay":{"to":"fixture-only","wei":str((goods+7)*credit)}}

        def doc(path,**kwargs):
            if path=="policy.json":
                return policy
            assert path==CAP_PATH and kwargs=={"cap":512*1024}
            assert not pays and not confirmations and stages==["start"] and len(quotes)==1
            assert locked is bool(reads)  # First on quote; second under the payment lock.
            avg=averages[len(reads)]
            reads.append(avg)
            return {"updated_at":int(now)-1,"window_hours":24,"ttl_seconds":86400,
                    "cap_multiplier":1.10,"costs":{sku:{grade:avg}}}

        def get(client,path,headers=None):
            if path=="/api/catalog":
                return [{"sku":sku,"kind":"food","list_price":500}]
            assert path=="/api/inventory"
            return {"balance":500,"units":[]}

        def post(path,json,headers):
            assert path=="/api/supply"
            if "tx_hash" in json:
                assert json=={"quote":quote["quote"],"tx_hash":"mock-tx"}
                assert locked and len(pays)==1
                confirmations.append(1)
                return ns["_Response"](200,"{}")
            assert json=={"sku":sku,"qty":1}
            quotes.append(1)
            return ns["_Response"](402,ns["json"].dumps(quote))

        def pay(to,wei,data,role):
            assert (to,wei,data,role)==("fixture-only",(goods+7)*credit,"0x","shop")
            assert locked and stages==["start","pay"] and tuple(reads)==averages
            pays.append(1)
            return "mock-tx"

        def record(stream,event):
            stages.append(event["stage"])
            stream.seek(0,2)
            stream.write((ns["json"].dumps(event)+"\n").encode())

        @contextmanager
        def locked_usage(path,*args,**kwargs):
            nonlocal locked
            assert path==ns["OWNER_GOODS_USAGE"] and not locked
            try:
                yield SimpleNamespace(seek=lambda *args:None,fileno=lambda:0)
            finally:
                locked=False

        def lock(fd,mode,length):
            nonlocal locked
            assert (fd,mode,length)==(0,0,1) and not locked and len(reads)==1
            locked=True

        with overrides(ns,{"_doc":doc,"_get":get,"_item_map":lambda:{sku:("food:fixture","fixture 1팩")},
                           "time":SimpleNamespace(time=lambda:now,monotonic=lambda:0),
                           "_window_matches":lambda *args:True,"open":locked_usage,"_write_event":record,
                           "msvcrt":SimpleNamespace(locking=lock,LK_NBLCK=0)}):
            result=ns["_execute"](SimpleNamespace(post=post),{},SimpleNamespace(pay=pay),journal,
                                  (4,10,190),125,[(sku,1,"auto")],"fixture",4)
        row,=result["rows"]
        assert row["reason"]==reason and row["status"]==("bought" if expected else "blocked")
        assert len(quotes)==1 and tuple(reads)==averages
        assert len(pays)==len(confirmations)==expected
        assert stages==(["start","pay","confirmed"] if expected else ["start"])
        assert result["confirmed_total_credits"]==(goods+7 if expected else 0)
        results[label]={"reason":reason,"mock_pay":len(pays),"mock_confirm":len(confirmations),"reads":len(reads)}
    return results
