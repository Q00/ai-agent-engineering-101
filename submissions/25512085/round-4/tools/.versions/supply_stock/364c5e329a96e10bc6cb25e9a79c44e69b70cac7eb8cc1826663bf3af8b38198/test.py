import ast
import hashlib
from pathlib import Path


def test(run,kit):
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
    if "baseline_test" in globals():
        baseline=baseline_test(run,kit)
    else:
        baseline=stock_payment_checks(ns)
    assert gate("생수 2L","food","",options)["warning"] is None
    return {"shared_sha":sha,"pack_cases":len(examples)+4,"quote_cases":5,"payment_flow":baseline,"real_payments":0}


def stock_payment_checks(ns):
    import io
    from types import SimpleNamespace
    sku="G12345678"
    now=ns["time"].time()
    paid=[]
    p={"allow_restock":True,"cash_floor_credits":30}
    journal=io.BytesIO()
    journal.fileno=lambda:0
    inv={"balance":100,"units":[]}
    grade={"grade":"A","kind":"food","expires_at":now+172800}
    quote={"units":[grade],"pay":{"to":"fixture","wei":"5000000000000000"}}
    class Context:
        def __enter__(self): return journal
        def __exit__(self,*args): pass
    class Response:
        is_success=True
        def json(self): return inv
        def raise_for_status(self): pass
    def acquire(path,*args,**kwargs):
        if path=="policy.json":
            return io.StringIO(ns["json"].dumps(p))
        return Context()
    overrides={"open":acquire,"msvcrt":SimpleNamespace(LK_NBLCK=0,LK_UNLCK=1,locking=lambda *a:None),
        "_owner_approval":lambda *a:None,"_complete_supply":lambda *a:paid.append(1) or {"ok":True}}
    before=ns.copy()
    ns.update(overrides)
    try:
        client=SimpleNamespace(get=lambda *a,**k:Response())
        exercise=lambda name,cost=5:ns["_supply_guarded"](client,{},quote,None,sku,1,0,2,p,cost,
                                                    {sku:("food:계란",name)},"food",24)
        assert exercise("계란 40구")["blocked"]=="pack_limit"
        assert exercise("계란 20구")["ok"]
        assert exercise("계란 20구",71)["blocked"]=="post_quote_cash_floor"
        grade["grade"]="C"
        assert exercise("계란 20구")["reason"]=="C_grade"
        grade["grade"]="A"
        ns["_owner_approval"]=lambda *a:("owner_pinned",None)
        assert "예외" in exercise("계란 40구")["pack_warning"]
        assert "파싱 불가" in exercise("달걀")["pack_warning"]
        assert len(paid)==3
    finally:
        ns.clear()
        ns.update(before)
    return {"mock_confirmed":3,"cash_floor":True,"quality":True,"owner_warning":True}
