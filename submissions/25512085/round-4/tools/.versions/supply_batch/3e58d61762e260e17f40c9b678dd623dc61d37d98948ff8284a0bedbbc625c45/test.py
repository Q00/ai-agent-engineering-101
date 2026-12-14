import ast
import hashlib
import io
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace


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


def test(run,kit):
    parent=Path(__file__).resolve().parent
    baseline=Path("tools/supply_stock/logic.py").read_text(encoding="utf-8")
    hashes=guard_hashes((parent/"logic.py").read_text(encoding="utf-8"))
    assert len(hashes)==len(GUARDS) and hashes==guard_hashes(baseline)
    ns=run.__globals__
    assert run({},None)==ns["PAUSED"]  # Fixture disk policy; no mock around the guard.
    pause={"allow_restock":False}
    with overrides(ns,{"_doc":lambda path:pause}):
        assert run({"typo":True},None)==ns["PAUSED"]

    good,conflict,bad,failure,second,cash,after,held,repeat=[f"G{i:08x}" for i in range(1,10)]
    keys={s:(("food:milk" if s in (conflict,held) else s),s)
          for s in (good,conflict,bad,failure,second,cash,after,held,repeat)}
    credentials=SimpleNamespace(pay=None)
    balance=100
    transfers=[]
    attempts=[]
    history=io.BytesIO()
    usage=io.BytesIO()
    credit=ns["WEI"]
    fixed=ns["time"].time()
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
                return Response({})
            s=json["sku"]
            attempts.append(s)
            if s==failure:
                return Response({},503)
            return Response({"quote":{"quote_id":good if s==repeat else s},"units":[{"sku":s,"kind":"food",
                "grade":"C" if s==bad else "A","expires_at":fixed+172800}],
                "pay":{"to":s,"wei":str(credit*(70 if s==cash else 5))}},402)

    def get(c,path,h=None):
        if path=="/api/catalog":
            return [{"sku":s,"kind":"food"} for s in keys]
        return {"balance":balance,"units":list(owned)}

    def pay(to,wei,data,role):
        nonlocal balance
        transfers.append(to)
        balance-=wei//credit
        owned.append({"sku":to,"kind":"food","expires_at":fixed+172800})
        return "fixture-only"

    credentials.pay=pay
    rows=[(s,1,"auto") for s in (good,conflict,bad,failure,second,cash,after)]
    patches={"_doc":lambda path:policy,"_get":get,"_item_map":lambda:keys,
             "_window_matches":lambda *args:True,"open":lambda *a,**k:Journal(),
             "msvcrt":SimpleNamespace(locking=lambda *a:None,LK_NBLCK=0)}
    def record(f,row):
        f.seek(0,2)
        f.write((ns["json"].dumps(row)+"\n").encode())
    patches["_write_event"]=record
    # Mock only the shared lock/file; all item/cash/quote/payment sequencing is real.
    usage=SimpleNamespace(seek=lambda *args:None,fileno=lambda:0)
    with overrides(ns,patches):
        execute=lambda rows:ns["_execute"](Client(),{},credentials,history,(4,10,190),
                      ns["time"].monotonic()+90,rows,"verified",12)
        result=execute(rows)
        assert [r["reason"] for r in result["rows"]]==[
            "confirmed","one_sku_per_item","C_grade","quote_http_503","confirmed","cash_floor"]
        assert transfers==[good,second] and after not in attempts
        duplicate=execute(rows[:1])
        assert duplicate["rows"][0]["reason"]=="duplicate_sku_window"
        assert execute([(repeat,1,"auto")])["rows"][0]["reason"]=="duplicate_quote"
        assert transfers==[good,second]
        record(history,{"stage":"pay","window":[4,10,190],"sku":after,"quote":"uncertain","wei":credit})
        assert execute(rows)["blocked"]=="unresolved_prior_payment"
    return {"guard_hashes":len(hashes),"mock_only":True,"confirmed":2,
            "cases":["paused","normal","item_conflict","C_grade","cash_floor",
                     "partial_failure","duplicate_sku","duplicate_quote","uncertain_payment"]}
