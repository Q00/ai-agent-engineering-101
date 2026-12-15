def test(run, kit):
    from unittest.mock import patch

    call = run.__globals__["_call"]
    name = run.__globals__["TOOL_NAME"]
    if name == "note":
        result = run({"text": ""}, kit)
        assert result.startswith("FAIL:")
    elif name == "buy":
        assert run({"items": [{"sku": "X", "qty": True}]}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"open": False}}):
            result = run({"items": [{"sku": "X", "qty": 1}]}, kit)
        assert result.startswith("FAIL: 공급 창 닫힘")
    elif name == "price":
        assert run({"sku": "X", "grade": "A", "credits": -1}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"units": 2, "min": 1400, "max": 1500}}):
            result = run({"sku": "X", "grade": "A", "credits": 1000}, kit)
        assert result.startswith("OK") and "1,400~1,500크레딧" in result
    elif name == "customers":
        with patch.dict(run.__globals__, {"_call": lambda *args: {"asks": {"X": 2}, "miss": {"X": {"6h": 2}}}}):
            result = run({"mode": "demand"}, kit)
        assert result.startswith("OK") and "X 2건" in result
    else:
        with patch.dict(run.__globals__, {"_call": lambda *args: {"status": 503}}):
            result = run({"mode": "post"}, kit)
        assert result.startswith("FAIL: HTTP 503")
    assert run.__globals__["_call"] is call and len(result) <= 800
    return "input and result contract"


_trend_base = test
def test(run, kit):
    from unittest.mock import patch

    _trend_base(run, kit)
    with patch.dict(run.__globals__, {"_call": lambda *_: {"sku_count": 4},
                                      "market_differences": lambda: ["시장가보다 낮음 G1 A -120크레딧",
                                                                      "시장가보다 높음 G2 B +450크레딧"]}):
        text = run({"mode": "trend"}, kit)
    assert text.startswith("OK") and "가격 변경 0건" in text
    assert "G1 A -120크레딧" in text and "G2 B +450크레딧" in text
    assert len(text) <= 800


_before_price_choices = test
def test(run, kit):
    from unittest.mock import patch, Mock
    base=_before_price_choices(run,kit)
    action='price {"sku":"G08f8a849","grade":"B","credits":14700}'
    pending=Mock(return_value=[action])
    apply=Mock(return_value={"units": 0})
    with patch.dict(run.__globals__,{"choices_for":pending,"_call":apply,
                                     "synchronized_stock":lambda _: []}):
        result=run({"sku":"G08f8a849","grade":"B"},kit)
    assert action in result and len(result)<=600
    apply.assert_called_once_with("inventory_sync", {}, kit)
    return base


_price_noop_base=test
def test(run,kit):
    _price_noop_base(run,kit)
    import json
    from pathlib import Path
    from unittest.mock import patch
    sku="G4e4eabdb"
    args={"sku":sku,"grade":"C","credits":24630}
    stock={"units":[dict(unit="stock-1",sku=sku,grade="C")]}
    quoted={"stock-1":{"price":24630,"rule":"clearG2"}}
    read=Path.read_text
    calls=[]
    def controlled(path,*a,**kw):
        if path==Path("data/stock.json"):
            return json.dumps(stock)
        if path==Path("data/prices.json"):
            return json.dumps(quoted)
        return read(path,*a,**kw)
    def invoke(name,*_):
        calls.append(name)
        return {"units":len(stock["units"])} if name=="inventory_sync" else {"units":len(stock["units"]),"min":24630,"max":24630}
    bindings={"_call":invoke,"choices_for":lambda *args: []}
    with patch.dict(run.__globals__,bindings), patch.object(Path,"read_text",controlled):
        result=run(args,kit)
        assert "이미 24,630크레딧 · 가격 변경 없음" in result and calls==["inventory_sync"],(result,calls)
        calls.clear()
        quoted["stock-1"]["rule"]="temporary_floor"
        result=run(args,kit)
        assert "가격 변경 없음" not in result and calls==["inventory_sync","price_rule"],(result,calls)
        calls.clear()
        quoted["stock-1"]["rule"]="clearG2"
        stock["units"].append(dict(unit="stock-2",sku=sku,grade="C"))
        result=run(args,kit)
        assert "기존 1개 가격 변경 없음" in result and "신규·임시 1개" in result
        assert calls==["inventory_sync","price_rule"],(result,calls)
    return "An unchanged listing produces no price write; temporary and new units still get priced"


_price_rank_base=test
def test(run,kit):
    from pathlib import Path
    from unittest.mock import mock_open,patch
    import json
    editable=run.__globals__
    with patch.dict(editable,{"ranking_feedback":lambda *args,**kwargs: []}):
        _price_rank_base(run,kit)
    saved=mock_open()
    first=dict(rank=1,price=13190,available=True,tags=["현재"],n=5,hours=2.1,
               revenue_per_hour=29781,profit_per_hour=2100)
    next_option=dict(first,rank=2,price=14700,tags=["중앙값"])
    with patch.object(Path,"open",saved):
        lines=editable["ranking_feedback"](
            "G08f8a849","B",14700,{"priced":39,"n":39},[first,next_option],
            lambda sku,grade,option,**kw: f"추천 {option['price']}",status="applied",applied=[14700,14700])
    evidence=json.loads(saved().write.call_args.args[0])
    assert evidence["rank"]==2 and evidence["options"][0]["price"]==13190
    assert lines==["추천 13190","선택 2위"],lines
    return "Record the price choice against the displayed ranked candidates and echo the top option"


_price_rank_fresh_base=test
def test(run,kit):
    _price_rank_fresh_base(run,kit)
    from pathlib import Path
    from unittest.mock import mock_open,patch
    import json
    saved=mock_open()
    with patch.object(Path,"open",saved), patch.object(Path,"read_text",return_value='{}'):
        lines=run.__globals__["ranking_feedback"]("G159be1f8","A",3110,{},[],None,
                                                  status="applied",applied=[3110,3110])
    assert "현재 3,110" in lines[0] and "시간당 결과 미집계" in lines[0],lines
    persisted=json.loads(saved().write.call_args.args[0])
    assert persisted["rank"] is None and persisted["applied"]==[3110,3110]
    return "Record a newly priced grade before the market snapshot catches up"


_stock_recovery_base = test
def test(run, kit):
    _stock_recovery_base(run, kit)
    from unittest.mock import Mock, patch
    sku = "G0746760c"
    held = [dict(sku=sku, grade="B", unit="live")]
    actions = Mock(return_value={"units": 1})
    repair = 'price {"sku":"G0746760c","grade":"B","credits":2640}'
    with patch.dict(run.__globals__, {
            "_call": actions, "synchronized_stock": lambda _: held, "available_units": lambda units: units,
            "choices_for": lambda *args: [repair]}):
        result = run({"sku": sku, "grade": "A", "credits": 2976}, kit)
    assert result.startswith("FAIL") and "A 0개" in result and "B 1개" in result and repair in result, result
    actions.assert_called_once_with("inventory_sync", {}, kit)
    return "stock recovery returns a current grade and its price action"


_unchanged_existing_base = test
def test(run, kit):
    _unchanged_existing_base(run, kit)
    before = {"old": {"price": 13190}, "new": {}, "temp": {"price": 13190, "rule": "temporary_floor"}}
    after = {key: {"price": 13190} for key in before}
    assert run.__globals__["existing_price_counts"](before, after) == (1, 0, 2)
    after["old"]["price"] = 13700
    assert run.__globals__["existing_price_counts"](before, after) == (1, 1, 2)
    return "same listing price preserves unchanged status when new units are registered"


_before_closing_test=test
def test(run, kit):
    result=_before_closing_test(run,kit)
    ns=run.__globals__
    if ns['Path']("toolsrc/look/logic.py").is_file():
        view=ns["runpy"].run_path("toolsrc/look/logic.py")
        noon,end=view["CLEARANCE_AT"],view["ROUND_END"]
        units=[dict(unit=u,sku="F",grade="B",kind="food",cost=10001,expires_at=noon if u=="old" else end+10) for u in ["a","old","held"]]
        data={"data/reserved.json":{"held":{"until":end}},"data/prices.json":{"a":{"price":11000}}}
        view["read"]=data.get
        check=ns["closing_prices"]
        assert not check(view,units,noon-1) and not check(view,units,end)
        lines=check(view,units,noon)
        assert "재고 3개" in lines[0] and "식품 1개" in lines[0] and "F B 1개" in lines[1] and "4,010" in lines[1]
        data["data/prices.json"]["a"]["price"]=4010
        assert "후보 0종" in check(view,units,noon)[0]
    return result


_before_stage_test=test
def test(run,kit):
    from unittest.mock import patch, Mock
    import datetime,json
    result=_before_stage_test(run,kit)
    ns=run.__globals__
    units=[dict(unit="u-"+str(i),sku="G02f9f99c",grade="C",kind="food",expires_at=90000) for i in range(3)]
    prices={u["unit"]:{"price":9350} for u in units}
    public={"as_of":12000,"prices":{"G02f9f99c":{"C":{"median":8152,"n":2,"hours":24}}}}
    logs=[]
    view=dict(CLEARANCE_AT=10000,ROUND_END=60000,read=lambda p,d:public if "market_comparisons" in p else d,rows=lambda *a:logs,
              price_clearance_floor=lambda:lambda *a:2670,valid_price=lambda p:bool(p),KST=datetime.timezone.utc)
    stage=ns["staged_food"]
    assert not stage(view,units,prices,9999)
    msg=stage(view,units,prices,12001)
    assert "8152" in msg[1] and "생수 B 0개" in msg[2] and "취나물 C 0개" in msg[3]
    chosen=json.loads(msg[1].split(" → price ")[1])
    assert chosen["credits"]==8150 and chosen["unit"]=="u-0"
    logs.append(dict(sku="G02f9f99c",grade="C",ts=12001,status="applied"))
    assert "재평가" in stage(view,units,prices,12002)[1]
    public["as_of"]=19201
    assert " → price " in stage(view,units,prices,19201)[1]
    call=Mock(side_effect=[{"units":3},{"units":1,"min":8150,"max":8150}])
    with patch.dict(ns,{"_call":call,"synchronized_stock":lambda x:units,"available_units":lambda x:units,
            "ranking_feedback":lambda *a,**k:[], "_reply":lambda *a,**kw:kw.get("error") or a[0]}),patch.object(ns["time"],"time",return_value=12001),patch.object(ns["runpy"],"run_path",return_value=dict(view,resolve_sku=lambda s:(s,None))):
        assert "1개" in ns["_request"](chosen,kit)
        assert call.call_args.args[1]["requested"]==chosen
        call.side_effect=[{"units":3}]
        assert "선택 가능" in ns["_request"](dict(chosen,unit="none"),kit)
    return result

_before_sale=test
def test(run,kit):
    result=_before_sale(run,kit)
    ns=run.__globals__
    target=ns["sale_target"]
    assert target(1000)==1330 and target(1001)==1340 and target(246220)==253910
    for cost in (1664,3102,9859,18114,246220):
        p=target(cost)
        assert (p-10)*100<103*cost+30000<=p*100 and p-p//100-210>cost
    plan=ns['sale_targets']
    units=[dict(unit="cheap",cost=246220),dict(unit="lower",cost=8939)]
    assert [x[-1] for x in plan(units,{"cheap":{"price":212},"lower":{"price":12350}})]==[212,9510]
    return result
