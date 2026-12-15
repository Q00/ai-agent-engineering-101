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
        assert result.startswith("OK") and "공급 창 닫힘" in result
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


_quantity_base = test
def test(run, kit):
    from unittest.mock import patch

    _quantity_base(run, kit)
    sku = "G08f8a849"
    mock = {"quoted_units": {sku: 3}, "log": [{"sku": sku, "bought": 2, "paid": 19668, "code": 200},
                                            {"sku": sku, "skip": "25%"}]}
    with patch.dict(run.__globals__, {"_call": lambda name, *_: {"units": 2, "remaining": 0} if name == "price_rule" else mock}):
        text = run({"items": [{"sku": sku, "qty": 10}]}, kit)
    assert text.startswith("OK") and "미확정 8개" in text
    assert "매입 확정 2개 · 보류 0개 · 거절 8개" in text.splitlines()[0],text
    assert "요청 10개 · 견적 3개 · 매입 확정 2개" in text and "잔고 25% 예산" in text
    assert len(text) <= 800


_partial_base = test
def test(run, kit):
    from unittest.mock import patch

    _partial_base(run, kit)
    calls = []
    def call(name, args, kit):
        calls.append((name, args))
        if name == "price_rule":
            return {"units": 1, "remaining": 0}
        return {"quoted_units": {"G08f8a849": 1},
                "log": [{"sku": "G08f8a849", "bought": 1, "paid": 14500, "code": 200}]}
    with patch.dict(run.__globals__, {"_call": call}):
        result = run({"items": [{"sku": "G08f8a849", "qty": 1},
                                {"sku": "G380d677e", "qty": 5, "grade": "1+"}]}, kit)
    assert result.startswith("OK") and "매입 확정 1개" in result
    assert "G380d677e 등급 1+" in result and "허용 A/B/C 또는 생략" in result
    assert calls[0][1]["selected"] == {"G08f8a849": 1}
    assert calls[0][1]["requested_grades"] == {}
    assert calls[-1] == ("inventory_sync", {})
    assert "가격 확인 필요" in result

_assortment_base = test
def test(run, kit):
    _assortment_base(run, kit)
    from unittest.mock import Mock, patch
    rice, herb = "G08f8a849", "G159be1f8"
    evidence = {"candidates": lambda *_: [{"sku": herb, "label": "취나물"}],
                "native_prices_coverage": lambda *_: ["쌀 5kg B 26개 · 최근 24h 판매 16개 · 약 39시간분"]}
    call = Mock(return_value={"quoted_units": {}, "log": []})
    with patch.dict(run.__globals__, {"_call": call, "assortment_signals": lambda: evidence}):
        result = run({"items": [{"sku": rice, "qty": 2}]}, kit)
        invalid = run({"items": [{"sku": rice, "qty": 2, "grade": "식품 등급·바닥가"}]}, kit)
    request = call.call_args_list[0].args[1]
    assert list(request["selected"].items()) == [(rice, 2)]
    assert "assortment" not in request
    assert "취나물" not in result and "B 26개" in result
    assert "식품 등급·바닥가" not in invalid and "허용 A/B/C" in invalid

_grade_baseline = test
def test(run, kit):
    _grade_baseline(run, kit)
    from unittest.mock import Mock, patch
    rice = "G08f8a849"
    response = {
        "quoted_units": {rice: 2},
        "log": [{"sku": rice, "bought": 1, "paid": 9800, "code": 200},
                {"sku": rice, "bought": 1, "paid": 10000, "code": 200}],
        "quote_grades": [{"sku": rice, "log_index": 0, "grades": ["A"]},
                         {"sku": rice, "log_index": 1, "grades": ["B"]}],
    }
    def tool(name, *_):
        return {"units": 2, "remaining": 0} if name == "price_rule" else response
    call = Mock(side_effect=tool)
    with patch.dict(run.__globals__, {"_call": call}):
        result = run({"items": [{"sku": rice, "grade": "C", "qty": 2}]}, kit)
    assert call.call_args_list[0].args[1]["requested_grades"] == {rice: "C"}
    assert result.startswith("OK") and "A 1개 B 1개" in result

_projection_test = test
def test(run, kit):
    _projection_test(run, kit)
    projection = run.__globals__["stock_projection"]
    sku = "G08f8a849"
    row = {"held": 35, "grade": "B", "held_hours": 60, "after_hours": 66.9}
    assert projection({"requested_stock": {sku: row}}, {sku: 4}) == [
        "G08f8a849 B등급 보유 35개 = 약 60시간분 · 요청 4개 매입 시 39개 = 약 66.9시간분"]


_before_unbounded_selection = test
def test(run, kit):
    before = _before_unbounded_selection(run, kit)
    from unittest.mock import patch
    calls = []
    sku = "G08f8a849"
    items = [{"sku": sku, "qty": 25, "grade": "B"}]
    items += [{"sku": f"F{index}", "qty": 1} for index in range(13)]
    def supply(name, args, kit):
        calls.append((name, args))
        return {"open": False}
    helpers = {"purchase_projection": lambda *args: {
        sku: dict(held=35, grade="B", held_hours=60, after_hours=102.9)}}
    with patch.dict(run.__globals__, {"_call": supply, "assortment_signals": lambda: helpers}):
        result = run({"items": items, "mode": "preview"}, kit)
    assert calls[0][1]["selected"] == {item["sku"]: item["qty"] for item in items}
    assert "요청 38개" in result and "보유 35개" in result and "102.9시간분" in result
    return before


_before_explained_quote = test
def test(run, kit):
    _before_explained_quote(run, kit)
    render = run.__globals__["quote_prices"]
    quote = {"sku":"G08f8a849","balance_pct":28,
             "comparison":[{"grade":"B","cost":13900,"market":14700,"floor":14617,
                            "quote_payment_per_unit":14620,"market_margin_after_payment":-277}],
             "reasons":["25%"]}
    result = render(quote)
    assert all(token in result for token in ("14,620","14,700","14,617","-277","28% > 25%"))
    validate=run.__globals__["buy_items"]
    valid,errors=validate([{"sku":"G159be1f","qty":1}],{"G159be1f8"})
    assert valid[0]["sku"] == "G159be1f8" and not errors
    return "exact quote cost, floor, fee margin and budget, complete catalog SKU"


_quote_lot_base = test
def test(run, kit):
    _quote_lot_base(run, kit)
    render = run.__globals__["quote_prices"]
    tick = {"grade": "B", "cost": 10_944, "quote_payment_per_unit": 11_403,
            "market": 14_700, "floor": 11_573, "market_margin_after_payment": 2_940}
    lot = {"sku": "G08f8a849", "comparison": [tick, tick], "pass_checks": True}
    text = render(lot)
    assert "2개 · 검사 통과" in text and "B 원가 10,944·결제 11,403" in text
    assert "비교 14,700·하한 11,573·마진 2,940 ×2" in text
    text = render(dict(lot, pass_checks=False, reasons=["C등급 포함"]))
    allocated = render(dict(lot,comparison=[dict(tick,cost=4764,market=5852,allocated_lot_payment=10392)]))
    assert "상품마진 +819" in allocated and "회수차 -4,809" in allocated,allocated
    assert "거절 C등급 포함" in text and "\n" not in text


_before_reservation_dispatch = test
def test(run,kit):
    _before_reservation_dispatch(run,kit)
    from pathlib import Path
    from unittest.mock import Mock, patch

    dispatch=Mock(return_value="요청 3개 · 매입 확정 2개")
    request=Mock(return_value="OK")
    branches={"_standing_module":lambda:{"execute":dispatch},"_request":request}
    with patch.dict(run.__globals__,branches),patch.object(Path,"is_file",return_value=True):
        with patch.dict(run.__globals__,{"_supply_context":str}):
            receipt=run({"items":[{"sku":"G08f8a849","qty":3}]},kit)
            assert receipt.splitlines()[1].startswith("예약 집행") and not request.called
            assert dispatch.call_count==1
            assert run({"mode":"preview","items":[{"sku":"G08f8a849","qty":1}]},kit)=="OK"
            assert run({"mode":"cancel"},kit)=="OK"
            assert dispatch.call_count==1 and request.call_count==2
    return "eligible buy executes existing reservation once, no extra buy or preview payment"


_before_preview_next=test
def test(run,kit):
    _before_preview_next(run,kit)
    render=run.__globals__["preview_next"]
    now=[{"sku":"G045659e8","qty":5},{"sku":"Gab7c8b3d","qty":4}]
    text=render("OK\n미리보기 · 결제 0건\n다음 도구 후보(창 열림) · stats",now)
    assert text.splitlines()[-1]=='현재 견적 통과 · buy {"items":[{"sku":"G045659e8","qty":5},{"sku":"Gab7c8b3d","qty":4}]}'
    assert "stats" not in text and len(text)<=600
    assert render("확인된 견적 없음",[])=="확인된 견적 없음\n공급·재고 변동 확인 → look {}"
    return "Open-window preview ends in the exact verified immediate buy call"


_sellthrough_buy_base=test
def test(run,kit):
    _sellthrough_buy_base(run,kit)
    logic=run.__globals__
    sku="G08f8a849"
    snapshot={"held":{sku:{"held":44,"days":8.8}}}
    assert "44개/8.8일" in logic["buy_stock_days"]([{"sku":sku,"qty":4}],snapshot)[0]
    quote={"sku":sku,"comparison":[{"grade":"B","cost":11400,"floor":12042,"market":14700}],"pass_checks":True}
    refs={sku:{"B":{"low":11663,"p25":13546}}}
    row=logic["quote_market"](quote,refs)[0]
    assert row["cheaper_possible"] is False and row["profit_low"]<0<row["profit_p25"]
    result=logic["quote_prices"](quote,refs)
    assert "11,663" in result and "13,546" in result and "최저가 미만 불가" in result
    return "24h owned pace and exact landed-condition observation without changing eligibility"


_sellthrough_runtime_base = test
def test(run,kit):
    _sellthrough_runtime_base(run,kit)
    from pathlib import Path
    from unittest.mock import mock_open, patch
    import json
    import time

    sku="G08f8a849"
    seen={"held":{sku:{"held":44,"days":8.8}},
          "comparisons":{sku:{"B":{"low":11663,"p25":13546}}}}
    quote={"sku":sku,"comparison":[{"grade":"B","cost":11400,"floor":12042,"market":14700}],
           "pass_checks":False,"reasons":["하한"],"total_payment":11400}
    response={"open":True,"quoted_units":{sku:1},"quote_observations":[quote],
              "log":[{"sku":sku,"skip":"food quote"}]}
    payload=json.dumps({"as_of":time.time(),"sellthrough":seen})
    stat_file=Path("data/market_observations.json")
    evidence_file=Path("data/standing_buy/buy_market_quote.jsonl")
    actual_read,actual_open=Path.read_text,Path.open
    saved=mock_open()
    def read(path,*args,**kwargs):
        return payload if path==stat_file else actual_read(path,*args,**kwargs)
    def opened(path,*args,**kwargs):
        return saved(*args,**kwargs) if path==evidence_file else actual_open(path,*args,**kwargs)

    with patch.object(Path,"read_text",read), patch.object(Path,"open",opened), \
            patch.dict(run.__globals__,{"_call":lambda *a:response}):
        result=run({"items":[{"sku":sku,"qty":1}]},kit)
    assert "44개/8.8일" in result and "최저가 미만 불가" in result,result
    evidence=json.loads(saved().write.call_args.args[0])
    assert evidence["units"][0]["low"]==11663 and not evidence["eligible"],evidence
    return "Published fresh market file through live buy entry point and offline quote evidence"


_market_front_base = test
def test(run,kit):
    _market_front_base(run,kit)
    namespace=run.__globals__
    from unittest.mock import patch
    # A long, open-window demand block previously pushed all quote details out.
    with patch.dict(namespace,{"_supply_context":lambda text:text[:600]}):
        body=namespace["merge_buy_observation"](
            "OK\n매입 확정 5개\n이미 보유 쌀 42개/1.6일\n견적 G08f8a849 최저 10,964(-1,000) p25 13,500(+70)\n상세 data/standing_buy/buy_market_quote.jsonl",
            ["품절 문의 "*90])
    assert "최저 10,964" in body and "buy_market_quote" in body and "이미 보유" in body,body
    return "Competitive-price evidence survives the open-window token limit"


_recent_cover_base = test
def test(run, kit):
    _recent_cover_base(run, kit)
    from unittest.mock import patch
    env = run.__globals__
    cover = ["재고 시간 초과 또는 무판매 · G159be1f8 보유 24개 · 최근 3h 판매 2개 · 재고 36시간치",
             "G08f8a849 보유 12개 · 최근 3h 판매 6개 · 재고 6시간치"]
    with patch.dict(env, {"_supply_context": lambda text: text}):
        for receipt in ("미리보기 · 결제 0건", "요청 2개 · 견적 2개 · 매입 확정 2개 · 결제 2크레딧"):
            answer = env["_reply"](receipt, *cover, details="data/standing_buy/buy_market_quote.jsonl")
            assert answer.splitlines()[1:4] == [receipt, *cover], answer
    return "preview and settlement status before cover details"


_sealed_buy_base = test
def test(run, kit):
    _sealed_buy_base(run, kit)
    from collections import Counter
    import math
    from pathlib import Path
    from unittest.mock import patch
    ns = run.__globals__
    cover = lambda held, sold: 3 * held / sold if sold else None
    sales = Counter({"G08f8a849": 1})
    unresolved = Counter({None: 2})
    fake = {"recent_sales_counts": lambda *_, **__: (sales, unresolved), "stock_cover": cover,
            "stock_cover_line": lambda sku, held, sold, unknown: f"{sku} {held} {sold}~{sold+unknown}",
            "observed_supply_gap": lambda *_: 1200, "rows": lambda *_: [],
            "until_supply_stock": lambda held, sold, unknown, gap: math.ceil((sold + unknown)*gap/10800)}
    with patch.object(Path, "is_file", return_value=True), patch.object(ns["runpy"], "run_path", return_value=fake):
        evidence = ns["buy_cover"]([{"sku": "G08f8a849"}, {"sku": "G159be1f8"}],
            {"requested_stock": {"G08f8a849": {"held": 15}, "G159be1f8": {"held": 18}}}, None, 20000)
    assert evidence[0].startswith("재고 시간 초과 또는 무판매 · G159be1f8 보유 18개"), evidence
    assert "공급 간격 약 20분" in evidence[0] and "재고 약 27시간치 이상" in evidence[0], evidence
    assert any(row.startswith("G08f8a849 보유 15개") for row in evidence) and "정산 2건" in evidence[-1], evidence
    return "partial sale data only highlights stock meeting the conservative cutoff"


_finite_observation_base = test
def test(run, kit):
    _finite_observation_base(run, kit)
    from collections import Counter
    from math import inf
    from pathlib import Path
    from unittest.mock import patch
    ns = run.__globals__
    closed = [{"sku":"G08f8a849"}, {"sku":"G6e208aec"}]
    stock = {"requested_stock":{"G08f8a849":{"held":41}, "G6e208aec":{"held":5}}}
    fake = {"recent_sales_counts":lambda *_a, **_k:(Counter({"G08f8a849":5}),Counter()),
            "stock_cover_line":lambda *_:"",
            "stock_cover":lambda held,sold:3*held/sold if sold else inf,
            "observed_supply_gap":lambda *_:1200,"rows":lambda *_:"",
            "until_supply_stock":lambda held,sold,unknown,gap:1 if sold else 0}
    with patch.object(Path,"is_file",return_value=True),patch.object(ns["runpy"],"run_path",return_value=fake):
        evidence = {}
        confirmation=ns["buy_cover"](closed,stock,None,20000,evidence=evidence)
    assert confirmation[0].startswith("재고 시간 초과 또는 무판매 · G08f8a849 보유 41개 · 재고 약 24.6시간치")
    assert "소진 미관측" in confirmation[1]
    assert evidence["G08f8a849"]["cover_lower_s"] == 88560
    assert evidence["G08f8a849"]["supply_gap_s"] == 1200
    assert evidence["G6e208aec"]["cover_lower_s"] is None
    eggs = "Gab7c8b3d"
    request = [{"sku": eggs}]
    units = [{"sku": eggs, "grade": "C", "kind": "food"}] * 12
    with patch.object(Path, "is_file", return_value=True), patch.object(ns["runpy"], "run_path", return_value=fake):
        facts = {}
        ns["buy_cover"](request, {}, units, 20000, evidence=facts)
        assert facts[eggs]["held"] == 0 and facts[eggs]["coverage_grades"] == ("A", "B")
        assert not ns["requires_confirmation"](facts[eggs])
        units.append({"sku": eggs, "grade": "B", "kind": "food"})
        ns["buy_cover"](request, {}, units, 20000, evidence=facts)
        assert facts[eggs]["held"] == 1 and ns["requires_confirmation"](facts[eggs])
    return "a measured stock duration precedes the zero-sales finding"


_confirmation_base = test
def test(run, kit):
    _confirmation_base(run, kit)
    from pathlib import Path
    from unittest.mock import Mock, patch
    ns = run.__globals__
    rice, other = "G08f8a849", "G0746760c"
    items = [{"sku":rice,"qty":2,"grade":"B"}, {"sku":other,"qty":1,"grade":None}]
    state = {}
    events = []
    def save(value):
        snapshot = dict(value)
        state.clear()
        state.update(snapshot)
    def cover(items, *_, evidence=None, **__):
        for row in items:
            held = 16 if row["sku"] == rice else 0
            evidence[row["sku"]] = dict(held=held,sold_3h=2 if held else 0,unresolved_3h=0,
                                       supply_gap_s=1200,cover_lower_s=86400 if held else 0)
        return []
    real = Mock(return_value="OK\n매입 확정 1개 · 보류 0개 · 거절 0개")
    bindings = {"_execute_buy":real,"confirmation_state":lambda:dict(state),"save_confirmation":save,
                "buy_cover":cover,"confirmation_log":lambda event,item,**facts:events.append(event),
                "_supply_context":lambda x:x}
    view={"live_inventory_units":lambda _: [{"sku":rice,"grade":"B","cost":10000}],"read":lambda *_: {}}
    with patch.dict(ns,bindings), patch.object(Path,"is_file",return_value=True), patch.object(ns["runpy"],"run_path",return_value=view):
        first=ns["execute_buy"](items,kit,reason="미리 적은 이유")
        assert [r["sku"] for r in real.call_args.args[0]] == [other],first
        assert "매입 보류" in first and "−20,000" in first and '"reason":""' in first
        assert "매입 확정 1개 · 보류 2개 · 거절 0개" in first.splitlines()[0],first
        challenge=state[rice]["id"]
        real.reset_mock()
        blank=ns["execute_buy"](items[:1],kit,reason=" ",confirmation=challenge)
        assert blank.startswith("FAIL") and not real.called,blank
        retry=ns["execute_buy"](items[:1],kit,reason="품목 요청 대응",confirmation=challenge)
        assert real.call_args.args[0][0]["confirmed_reason"]=="품목 요청 대응" and not state,retry
        assert "재호출 이유" in retry and events==["held","reason"],events
        real.reset_mock()
        ns["execute_buy"](items[:1],kit,reason="재사용",confirmation=challenge)
        assert not real.called
    assert ns["requires_confirmation"]({"held":1,"sold_3h":0,"unresolved_3h":0})
    assert not ns["requires_confirmation"]({"held":1,"sold_3h":0,"unresolved_3h":1})
    return "mixed hold, blank and replay rejection, matching reason, zero-sale evidence"


_closing_buy_base = test
def test(run, kit):
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    _closing_buy_base(run, kit)
    ns = run.__globals__
    cutoff = ns["PURCHASE_CUTOFF"]
    items = [{"sku": "G30d55f76", "qty": 1}]
    purchase = Mock(return_value="receipt")
    guarded = ns["PurchaseWindow"](SimpleNamespace(pay=purchase))
    payment = getattr(guarded, "pay")
    with patch.object(ns["time"], "time", return_value=cutoff - 1):
        assert payment("existing") == "receipt"
    purchase.assert_called_once_with("existing")
    for at in (cutoff, cutoff + 1):
        with patch.object(ns["time"], "time", return_value=at), patch.dict(
                ns, {"_supply_context": lambda text: text, "_call": Mock(side_effect=AssertionError)}):
            for mode in (None, "reserve", "preview"):
                result = run({"mode": mode, "items": items}, kit)
                assert result.startswith("FAIL:") and "12-14 00:00 KST" in result
            assert ns["execute_buy"](items, kit, window_open=at).startswith("FAIL:")
            try:
                payment("delayed quote")
            except ns["PurchaseClosed"]:
                pass
            else:
                raise AssertionError("payment crossed the cutoff")
            ns["_call"].assert_not_called()
    assert purchase.call_count == 1
    return "direct, reserve, preview, scheduled trial, and payment-boundary cutoff"

_preview_base=test
def test(run,kit):
    _preview_base(run,kit)
    render=run.__globals__["preview_next"]
    body=render("OK\n다음 도구 후보(후속 3h 평균) · buy\n미리보기 · 결제 0건\n견적 쌀 1개 거절 보유 C 2개",[])
    assert "후보" not in body and body.splitlines()[2].endswith("보유 C 2개") and body.endswith("look {}")
    assert len(body)<=800
    return "rejected preview has reason, no repeated order"

_schedule_buy_base=test
def test(run,kit):
    _schedule_buy_base(run,kit)
    ns=run.__globals__
    cutoff=ns["PURCHASE_CUTOFF"]
    for now in (cutoff-1,cutoff,cutoff+43200):
        body=ns["sale_schedule"]("OK\n견적 보존",now)
        assert body.startswith("OK\n견적 보존") and "12-14 00:00" in body and "12-14 12:00 식품 원가 40% 하한" in body
        assert ("40% 하한 적용 중" in body)==(now>=cutoff+43200)
        assert ("turnover" in body)==(now>=cutoff)
    return "schedule in buy; no change to payment path"

_stale_preview_base_ac20=test
def test(run,kit):
    _stale_preview_base_ac20(run,kit)
    from collections import Counter
    from pathlib import Path
    from unittest.mock import patch
    ns=run.__globals__
    sku="G08f8a849"
    fake={"recent_sales_counts":lambda *_a,**_k:(Counter(),Counter()),
          "observed_supply_gap":lambda *_:1200,"rows":lambda *_:[]}
    with patch.object(Path,"is_file",return_value=True),patch.object(ns["runpy"],"run_path",return_value=fake):
        for scope in (None,"B"):
            inv=[dict(sku=sku,grade="B")]*2
            q=dict(for_observation=True,requested_stock={sku:dict(held=1,grade=scope)})
            lines=ns["buy_cover"]([dict(sku=sku)],q,inv,20000)
            assert len(lines)==1 and "견적 시 보유 1개" in lines[0] and "보유 2개" not in lines[0]
            assert ("전체 등급" in lines[0])==(scope is None)
    return "preview quantity from current quote when saved counts differ"

_prior_unmet_test=test
def test(run,kit):
    result=_prior_unmet_test(run,kit)
    ns=run.__globals__
    method=ns["_buy_result"]
    try:
        ns["_buy_result"]=lambda a,k:"OK\n검사 결과"
        assert run({"dry_run":True},kit).startswith("OK\n검사 결과")
        assert run({"mode":"cancel"},kit).startswith("OK\n검사 결과")
    finally:
        ns["_buy_result"]=method
    return result


_before_reopen_test=test
def test(run,kit):
    from unittest.mock import patch,Mock
    ns=run.__globals__
    with patch("time.time",return_value=ns["PURCHASE_CUTOFF"]-1200):
        result=_before_reopen_test(run,kit)
    now=ns["REOPEN_START"]+60
    sku="G08f8a849"
    fake=dict(live_inventory_units=lambda k:[],reopen_limits=lambda t,u:{sku:(1,4,2.2,1)})
    item=dict(sku=sku,qty=1)
    check=ns["reopen_error"]
    assert not check([item],kit,now,view=fake)
    assert check([item,item],kit,now,view=fake)
    assert check([dict(item,sku="G010b96aa")],kit,now,view=fake)
    assert check([dict(item,qty=2)],kit,now,view=fake)
    assert check([item],kit,ns["REOPEN_END"],view=fake)
    assert ns["purchase_deadline"](now)==ns["REOPEN_END"]
    assert ns["purchase_deadline"](ns["REOPEN_END"])<=ns["REOPEN_END"]
    return result


_original_calendar_suite=test
def test(run,kit):
    from unittest.mock import patch
    ns=run.__globals__
    if ns["_calendar"]:
        return _original_calendar_suite(run,kit)
    # A single-tool offline harness has no sibling files.
    base=1797174000
    a,b=base+33720,base+64800
    with patch.dict(ns,{"PURCHASE_CUTOFF":base,"REOPEN_START":a,"REOPEN_END":b,
                        "REOPEN_SKUS":{"G08f8a849","G0746760c","Gab7c8b3d"},
                        "_calendar":{"purchase_until":lambda t:b if a<=t<b else base,"reopening_text":lambda:"모의 재개"}}):
        return _original_calendar_suite(run,kit)


_before_quote_first=test
def test(run,kit):
    result=_before_quote_first(run,kit)
    render=run.__globals__["quote_first"]
    alt='같은 미납 5개 → buy {"mode":"preview"}'
    receipt="견적 G0746760c 1개 보류 마진"
    price="미가격·임시 1개 → price {}"
    assert render(["OK",alt,receipt,price],["상한"]).splitlines()==["OK",receipt,price,"상한",alt]
    hold="매입 보류 G08f8a849 2개 · 보유 13개"
    assert render(["OK",alt,hold],["상한"]).splitlines()==["OK",hold,"상한",alt]
    assert render(["FAIL: 마진"],["상한"]).startswith("FAIL: 마진")
    return result

_before_recorded_requests=test
def test(run,kit):
    from unittest.mock import patch
    result=_before_recorded_requests(run,kit)
    ns=run.__globals__
    t=1797248000
    sku="G0f33d390"
    a,b="G0622f5a0","G2bae9783"
    view=dict(live_inventory_units=lambda _:[],REQUEST_LABEL={a:"양파",b:"양파"},
              reopen_limits=lambda now,stock:{sku:(0,0,2,2,2),a:(0,0,1,1,1),b:(0,0,1,1,1)})
    def check(*pairs,at=t):
        return ns["reopen_error"]([dict(sku=k,qty=q) for k,q in pairs],kit,at,view=view)
    with patch.dict(ns,PURCHASE_CUTOFF=1797174000,REOPEN_START=1797207720,REOPEN_END=1797249600):
        assert not check((sku,1)) and not check((sku,2))
        assert check((sku,3)) and check((sku,2),(sku,1))
        assert check(("G99887766",1)) and check((sku,True))
        assert not check((a,1)) and check((a,1),(b,1))
        assert check((sku,1),at=1797249600)
    return result
