def test(run, kit):
    import time
    s = 'G35745411'
    f = dict(restock={'open': True}, reserved={}, inventory={}, regulars={}, asks={}, hist=[],
             trend={'counts': {s: [time.time()]}})
    assert run(dict(dry=True, fixture=f), kit)['plan'][0]['sku'] == s
    rice = 'G08f8a849'
    f['hist'] = [{'sku': rice, 'grade': 'B', 'cost': 12000}]
    f['policy'] = {'restock_cap': {rice: 6}, 'food_c_cap': {rice: 3}}
    f['trend']['prices'] = {rice: {'B': {'n': 25, 'p25': 13135.5, 'median': 13202}}}
    f['trend']['counts'][rice] = [time.time()] * 40
    for n, expected in ((6, 2), (8, 0)):
        f['inventory']['units'] = [{'sku': rice, 'grade': 'B'}] * (n - 3) + [{'sku': rice, 'grade': 'C'}] * 3
        rows = [p for p in run(dict(dry=True, fixture=f), kit)['plan'] if p['sku'] == rice]
        assert rows == [] if not expected else rows[0]['cap'] == 8 and rows[0]['qty'] == expected, rows
    import json
    f['thresholds'] = dict(json.load(open('data/policy.json'))['thresholds'], miss_trial_limit=2)
    now = time.time()
    items = ['GNEW1', 'GNEW2', 'GNEW3', 'GNOTSET']
    f['catalog'] = [{'sku': sku, 'kind': 'food' if i == 0 else 'goods'} for i, sku in enumerate(items)]
    f['asks'] = {'ts': now, 'asks': {items[0]: 4},
                 'miss': {sku: {'6h': 1, '24h': 4 - i} for i, sku in enumerate(items)}}
    f['policy'] = {'order': [rice], 'restock_cap': {}}
    f['inventory']['units'] = []
    rows = run(dict(dry=True, fixture=f), kit)['plan']
    assert rows[0]['sku'] == rice
    assert [(p['sku'], p['qty'], p['cap'], p['trial']) for p in rows if p['sku'] in items] == [
        (items[0], 1, 1, 1), (items[1], 1, 1, 1)], rows
    f['inventory']['units'] = [{'sku': items[0], 'grade': 'C'}]
    f['sold'] = [(now - 200000, items[1])]
    rows = run(dict(dry=True, fixture=f), kit)['plan']
    assert [(p['sku'], p['qty'], p['cap']) for p in rows if p['sku'] in items] == [
        (items[2], 1, 1), (items[3], 1, 1)], rows

    f['inventory']['units'] = []
    f['sold'] = []
    now = time.time()
    extra_food = ['GNEW4', 'GNEW5']
    f['catalog'] += [{'sku': sku, 'kind': 'food'} for sku in extra_food]
    f['asks']['miss'].update({sku: {'6h': 3, '24h': 3} for sku in extra_food})
    f['trend']['prices'][items[2]] = {'B': {'p25': 10000}}
    f['trend']['counts'][items[2]] = [now] * 10

    def picked():
        return [p['sku'] for p in run(dict(dry=True, fixture=f), kit)['plan']
                if p['sku'] in f['asks']['miss']]

    assert picked() == [items[0], *extra_food[:1]], picked()
    f['thresholds']['miss_trial_limit'] = 4
    assert picked() == [items[0], *extra_food, items[2]], picked()
    f['thresholds']['miss_trial_limit'] = 6
    assert picked() == [items[0], *extra_food, items[2]], picked()
    f['trend']['counts'][items[2]] = [now]
    assert picked() == [items[0], *extra_food], picked()

    f['restock']['closes_at'] = now + 60
    f['previous'] = {'miss_trial_window': {'end': now + 60, 'skus': extra_food},
                     'quote_retry': {items[0]: [now - 60, 'shelf<24h', 2]}}
    f['trend']['counts'][items[2]] = [now] * 10
    f['thresholds']['miss_trial_limit'] = 3
    assert picked() == [items[2]], picked()
    f['thresholds']['miss_trial_limit'] = 2
    assert picked() == [], picked()

    f['previous'] = {}
    f['catalog'][0]['shelf_hours'] = 24
    f['trend']['prices'][items[0]] = {'B': {'p25': 10000}}
    f['thresholds']['miss_trial_limit'] = 4
    selected = picked()
    assert items[0] not in selected and selected[:2] == extra_food, selected


_original_test = test
def test(run, kit):
    return _original_test(run.native, kit)

_baseline_test = test
def test(run, kit):
    import time

    _baseline_test(run, kit)
    closed = {"open": True, "opens_at": time.time() - 185, "closes_at": time.time() - 5}
    rejected = run.native({"dry": True, "selected": {"X": 1}, "fixture": {"restock": closed}}, kit)
    assert rejected["open"] is False and not rejected["plan"]


_quantity_base = test
def test(run, kit):
    import io
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    _quantity_base(run, kit)
    rice = "G08f8a849"
    now = 1796749000
    policy = json.load(open("data/policy.json"))
    policy["food_c_cap"] = {rice: 3}
    fixture = dict(restock={"open": True, "opens_at": now - 3, "closes_at": now + 177},
                   inventory={"units": [{"sku": rice, "grade": "A"}] * 4, "balance": 1000000},
                   trend={"prices": {rice: {g: {"median": 20000, "p25": 19500, "n": 20}
                                            for g in ("A", "B", "C")}}, "counts": {rice: [now] * 25}},
                   catalog=[{"sku": rice, "kind": "food"}],
                   regulars={}, asks={}, hist=[], sold=[], reserved={})
    ns = run.native.__globals__

    def simulate(balance, grade, cash_limit, expected, stop=None, existing=0):
        fixture["inventory"] = {"balance": balance, "units": (
            [{"sku": rice, "grade": "A"}] * 4 + [{"sku": rice, "grade": "C"}] * existing)}
        quote_requests = []
        def supply(_url, *, json, **_kwargs):
            if "tx_hash" in json:
                return SimpleNamespace(status_code=200)
            if len(quote_requests) > expected:
                return SimpleNamespace(status_code=429, json=lambda: {"wait": 180})
            quote_requests.append(json)
            response = {"units": [{"grade": grade, "cost": 9000, "kind": "food",
                                   "expires_at": now + 72 * 3600}], "total": 9834,
                        "pay": {"to": "fixture", "wei": 0}, "quote": f"fixture-{len(quote_requests)}"}
            return SimpleNamespace(status_code=402, json=lambda: response)
        fake = SimpleNamespace(market="", token=lambda _: "fixture",
                               pay=Mock(return_value="no-real-transaction"))
        with patch.dict(ns, {"time": SimpleNamespace(time=lambda: now),
                             "httpx": SimpleNamespace(post=supply), "read_policy": lambda: policy,
                             "open": lambda *_: io.StringIO("{}")}):
            output = run.native({"selected": {rice: 10}, "fixture": fixture}, fake)
        assert output["plan"][0]["qty"] == 10
        assert len(quote_requests) >= expected + bool(stop), quote_requests
        assert all(x["sku"] == rice and 1 <= x["qty"] <= 10 for x in quote_requests), quote_requests
        assert output["quoted_units"][rice] == len(quote_requests)
        assert fake.pay.call_count == expected
        assert sum(r["paid"] for r in output["log"] if r.get("paid")) <= cash_limit
        if stop:
            assert any(item.get("skip","").startswith(stop) for item in output["log"]), output["log"]

    simulate(1000000, "B", 250000, 10)
    simulate(40000, "B", 10000, 1, "25%")
    simulate(1000000, "C", 250000, 0, "C 거절: 보유 C 2개", existing=2)
    policy["food_c_cap"][rice] = 6
    simulate(1000000, "C", 250000, 0, "C 거절: 보유 C 3개", existing=3)
    simulate(1000000, "C", 250000, 0, "C 거절: 보유 C 5개", existing=5)
    policy["food_c_cap"][rice] = 7
    simulate(1000000, "C", 250000, 0, "C 거절: 보유 C 5개", existing=5)
    return "explicit rice quantity, one-unit quotes, 25% budget and owner rice C cap of 6"


_preview_base = test
def test(run, kit):
    import io
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    _preview_base(run, kit)
    sku, now = "G08f8a849", 1796749000
    snapshot = json.load(open("data/policy.json"))
    fixture = dict(restock={"open": True, "opens_at": now - 2, "closes_at": now + 160},
                   inventory={"balance": 100000, "units": [
                       dict(sku=sku, grade="B", supplied_at=now - 50000)] * 5},
                   trend={"prices": {sku: {"B": {"median": 20000, "p25": 19000, "n": 20}}}},
                   catalog=[{"sku": sku, "kind": "food"}], regulars={}, asks={}, hist=[],
                   sold=[(now - 1, sku)], reserved={})
    unit = {"sku": sku, "cost": 9000, "grade": "B", "kind": "food", "expires_at": now + 20 * 3600}
    quote = {"units": [unit], "total": 9600, "pay": {"to": "offline", "wei": 0}, "quote": "preview"}
    transport = Mock(return_value=SimpleNamespace(status_code=402, json=lambda: quote))
    pay = Mock(side_effect=AssertionError("preview must never pay"))
    fake = SimpleNamespace(market="", token=lambda _: "fixture", pay=pay)
    ns = run.native.__globals__
    with patch.dict(ns, {"time": SimpleNamespace(time=lambda: now), "httpx": SimpleNamespace(post=transport),
                         "read_policy": lambda: snapshot, "open": lambda *_: io.StringIO("{}")}):
        result = run.native({"selected": {sku: 10}, "preview": True, "fixture": fixture}, fake)
    assert result["plan"][0]["qty"] == 10
    assert result["requested_stock"][sku] == dict(held=5, grade=None, sales=1, sales_window_hours=12,
                                                   held_hours=60, after_hours=180)
    fixture["sold_grades_24h"] = [(sku, "B")] * 14
    fixture["inventory"]["units"] += [dict(sku=sku, grade="B", supplied_at=now)] * 30
    with patch.dict(ns, {"time": SimpleNamespace(time=lambda: now),
                         "read_policy": lambda: snapshot, "open": lambda *_: io.StringIO("{}")}):
        values = run.native({"selected": {sku: 4}, "requested_grades": {sku: "B"}, "dry": True,
                             "fixture": fixture}, fake)["requested_stock"][sku]
    assert values["held"] == 35 and values["held_hours"] == 60 and values["after_hours"] == 66.9
    row = result["quote_observations"][0]
    assert row["pass_checks"] and row["reasons"] == [] and row["balance_pct"] == 9.6, row
    assert row["units"] == [{"grade": "B", "held_12h": 5, "hours_left": 20.0}]
    assert row["comparison"][0]["basis"] == "B:rice_target*1"
    assert row["comparison"][0]["floor_margin"] > 0
    assert transport.call_count == 1 and not pay.called

_market_quote_baseline = test
def test(run, kit):
    _market_quote_baseline(run, kit)
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock, patch
    import json
    import time

    code = run.native.__globals__
    now = time.time()
    sku = "G0746760c"
    policy = json.loads(Path("data/policy.json").read_text())
    snapshot = {"as_of": now - 20, "prices": {sku: {"B": {"median": 9700, "p25": 9200, "n": 25, "hours": 24}}}}
    fixture = dict(restock={"open": True, "opens_at": int(now)-3, "closes_at": int(now)+177},
                   inventory={"balance": 1000000, "units": []},
                   trend={"counts": {}, "prices": {}}, market_comparisons=snapshot,
                   catalog=[{"sku": sku, "kind": "food"}], policy=policy, regulars={}, asks={},
                   reserved={}, hist=[], sold=[], previous={})
    quote = dict(units=[dict(sku=sku, cost=9000, grade="B", kind="food")], total=9000,
                 pay={"to":"fixture","wei":0}, quote="fixture")
    pay = Mock()
    fake = SimpleNamespace(market="", token=lambda _: "fixture", pay=pay)
    with patch.object(code["httpx"], "post", return_value=SimpleNamespace(status_code=402,json=lambda:quote)):
        result = run.native({"selected":{sku:1},"preview":True,"fixture":fixture},fake)
    row = result["quote_observations"][0]
    assert row["pass_checks"] and row["comparison"][0]["n"] == 25
    assert row["comparison"][0]["market"] == 9700 and row["comparison"][0]["floor"] == 9570
    assert row["comparison"][0]["market_margin"] == 393 and "B:median*1·24h" == row["comparison"][0]["basis"]
    fallback = code["market_grade_prices"](snapshot["prices"][sku],policy["thresholds"])
    assert fallback["A"]["source"] == "B" and fallback["A"]["factor"] == .85
    with patch.object(code["httpx"], "post") as transport:
        late = dict(fixture, restock={"open": True, "opens_at": int(now)-168, "closes_at": int(now)+12})
        decision = run.native({"selected":{sku:1},"fixture":late},fake)
        assert not decision["open"] and 0 < decision["remaining_s"] < 15
        transport.assert_not_called()
    pay.assert_not_called()
    return "public median, grade fallback, exact food floor without payment"


_before_missing_coverage = test
def test(run, kit):
    _before_missing_coverage(run, kit)
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock, patch
    import json
    import time

    now = time.time()
    sku = "G0746760c"
    policy = json.loads(Path("data/policy.json").read_text())
    snapshot = {"as_of": now-10,"prices":{},"coverage_72h":False}
    fixture = dict(restock={"open":True,"opens_at":int(now)-3,"closes_at":int(now)+177},
                   inventory={"balance":1000000,"units":[]}, trend={"counts":{},"prices":{}},
                   regulars={},asks={},reserved={},hist=[],sold=[],previous={},
                   catalog=[{"sku":sku,"kind":"food"}],policy=policy,market_comparisons=snapshot)
    fake = SimpleNamespace(market="",token=lambda _:"fixture",pay=Mock())
    with patch.object(run.native.__globals__["httpx"], "post") as transport:
        pending = run.native({"selected":{sku:1},"preview":True,"fixture":fixture},fake)
        assert pending["selection_limits"][sku] == "공개 비교가 72시간 자료 수집 중"
        snapshot["coverage_72h"] = True
        missing = run.native({"selected":{sku:1},"preview":True,"fixture":fixture},fake)
        assert missing["selection_limits"][sku].startswith("비교가 없음")
        transport.assert_not_called()
    sku="G08f8a849"
    fixture["catalog"]=[{"sku":sku,"kind":"food"}]
    fixture["policy"]["food_c_cap"]={sku:6}
    fixture["inventory"]["units"]=[{"sku":sku,"grade":"C"} for _ in range(6)]
    snapshot["prices"]={sku:{"C":{"median":12500,"p25":12500,"n":20,"hours":24}}}
    chosen=[dict(sku=sku,grade="C",cost=9500,kind="food")]
    rejected_quote=dict(units=chosen,total=9500,pay={"to":"fixture","wei":0},quote="fixture")
    with patch.object(run.native.__globals__["httpx"], "post", return_value=SimpleNamespace(status_code=402,json=lambda:rejected_quote)):
        rejected = run.native({"selected":{sku:5},"requested_grades":{sku:"A"},"preview":True,"fixture":fixture},fake)
    record=rejected["quote_observations"][0]
    assert record["comparison"][0]["grade"]=="C" and not record["pass_checks"]
    assert any("한도 6개" in reason for reason in record["reasons"])
    fake.pay.assert_not_called()
    return "market completeness and drawn grade C cap, independent of grade hint"


_drawn_fixture_base = test
def test(run, kit):
    _drawn_fixture_base(run, kit)
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock, patch
    import json
    import time

    now=time.time()
    sku="G045659e8"
    policy=json.loads(Path("data/policy.json").read_text())
    ref={g:dict(median=14000,p25=14000,n=30,hours=24) for g in "ABC"}
    fixture=dict(restock=dict(open=True,opens_at=int(now)-110,closes_at=int(now)+70),
                 inventory=dict(balance=1000000,units=[]),trend=dict(prices={},counts={}),
                 market_comparisons=dict(as_of=now-10,coverage_72h=True,prices={sku:ref}),
                 catalog=[dict(sku=sku,kind="food")],policy=policy,regulars={},asks={},reserved={},
                 hist=[],sold=[],previous={})
    unit=lambda grade:dict(sku=sku,grade=grade,cost=10000,kind="food")
    offer=dict(units=[unit("A"),unit("B")],total=20000,pay={"to":"fixture","wei":0},quote="fixture")
    pay=Mock()
    fake=SimpleNamespace(market="",token=lambda _:"fixture",pay=pay)
    httpx=run.native.__globals__["httpx"]
    args={"selected":{sku:6},"requested_grades":{sku:"A"},"preview":True,"fixture":fixture}
    with patch.object(httpx,"post",return_value=SimpleNamespace(status_code=402,json=lambda:offer)) as submit:
        outcome=run.native(args,fake)
        assert submit.call_args.kwargs["json"] == {"sku":sku,"qty":2}
    assert outcome["quote_observations"][0]["pass_checks"]
    offer["units"][1]=unit("C")
    with patch.object(httpx,"post",return_value=SimpleNamespace(status_code=402,json=lambda:offer)):
        outcome=run.native(args,fake)
    assert not outcome["quote_observations"][0]["pass_checks"]
    assert "쌀 외 식품은 A/B만 허용" in outcome["quote_observations"][0]["reasons"][0]
    pay.assert_not_called()
    return "open beyond 90 seconds, drawn A/B lots and non-rice C rejection"


_money_base = test
def test(run, kit):
    _money_base(run, kit)
    import json
    import time
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    now = time.time()
    sku = "Ge7c7a1f6"
    policy = json.loads(Path("data/policy.json").read_text())
    policy["thresholds"].update(purchase_margin=8000, food_floor_multiple=1.2, food_floor_add=900)
    fixture = dict(restock=dict(open=True, opens_at=int(now)-155, closes_at=int(now)+25),
                   inventory=dict(balance=2_000_000, units=[dict(sku=sku, grade="B")] * 30),
                   hist=[], sold=[], reserved={}, catalog=[dict(sku=sku, kind="goods")],
                   policy=policy, trend={}, market_comparisons=dict(as_of=now-901, coverage_72h=True,
                       prices={sku:{"B":{"median":22500, "p25":18000, "hours":24, "n":16},
                                    "C":{"median":21500, "hours":72, "n":1, "last_public_sale_at":now-915}}}))
    response = dict(units=[dict(sku=sku, grade="B", cost=20000, kind="goods")], total=22000,
                    pay={"to":"fixture","wei":0}, quote="fixture")
    fake = SimpleNamespace(market="",token=lambda _:"fixture",pay=Mock())
    module = run.native.__globals__
    with patch.object(module["httpx"], "post", return_value=SimpleNamespace(status_code=402,json=lambda:response)) as post:
        reply = run.native({"selected":{sku:20}, "preview":True, "fixture":fixture, "requested_grades":{sku:"A"}}, fake)
        assert post.call_args.kwargs["json"]["qty"] == 20
        checked = reply["quote_observations"][0]
        assert checked["pass_checks"] and checked["comparison"][0]["market_margin_after_payment"]==2065
        response["units"][0]["grade"]="C"
        denied=run.native({"selected":{sku:1}, "preview":True, "fixture":fixture}, fake)
        assert not denied["quote_observations"][0]["pass_checks"]
        assert "C 공산품 원가 20,000 ≥ 20,000" in denied["quote_observations"][0]["reasons"]
    with patch.object(module["httpx"], "get") as get:
        assert run.native({},fake)["error"].startswith("buy에")
        get.assert_not_called()
    fake.pay.assert_not_called()
    return "Only explicit SKU quantities, 25% wallet and per-unit positive market margin and owner floors"


_grade_c_base = test
def test(run,kit):
    _grade_c_base(run,kit)
    import time
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    now = time.time()
    sku = "G08f8a849"
    market = {"as_of": now-10, "coverage_72h": True,
              "prices": {sku: {"C": {"median":12500,"n":1,"hours":72,
                                    "last_public_sale_at":now-71*3600}}}}
    fixture = dict(restock=dict(open=True,opens_at=int(now)-3,closes_at=int(now)+177),
                   inventory=dict(balance=1_000_000,units=[]), hist=[], sold=[], reserved={},
                   catalog=[dict(sku=sku,kind="food")], trend={}, market_comparisons=market)
    one_c = dict(units=[dict(sku=sku,grade="C",cost=8000,kind="food")],total=8000,
                 pay={"to":"fixture","wei":0},quote="fixture")
    fake = SimpleNamespace(market="",token=lambda _:"fixture",pay=Mock())
    transport=SimpleNamespace(status_code=402,json=lambda:one_c)
    with patch.object(run.native.__globals__["httpx"], "post", return_value=transport) as post:
        args = {"selected":{sku:5},"preview":True,"fixture":fixture}
        clear=run.native(args,fake)
        assert post.call_args.kwargs["json"]["qty"] == 5
        assert clear["quote_observations"][0]["pass_checks"]
        fixture["inventory"]["units"] = [dict(sku=sku,grade="C")]
        held=run.native(args,fake)
        assert post.call_args.kwargs["json"]["qty"] == 2
        assert "C 거절: 보유 C 1개" in held["quote_observations"][0]["reasons"]
        fixture["inventory"]["units"] = []
        market["prices"][sku]["C"]["last_public_sale_at"] = now-73*3600
        old=run.native(args,fake)
        assert post.call_args.kwargs["json"]["qty"] == 2
        assert "C 거절: 시장 72h C 판매 0건" in old["quote_observations"][0]["reasons"]
    fake.pay.assert_not_called()
    return "C requires 72h exact-grade public sale and zero current C; short lots otherwise"


_refill_base = test
def test(run,kit):
    _refill_base(run,kit)
    import io
    import time
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    stamp=time.time()
    now=stamp-0.1
    fish="G045659e8"
    egg="Gab7c8b3d"
    market={"as_of":stamp-10,"coverage_72h":True,"prices":{
        sku:{"B":{"median":12500,"n":20,"hours":24}} for sku in (fish,egg)
    }}
    fixture=dict(restock=dict(open=True,opens_at=int(stamp)-3,closes_at=int(stamp)+100),
                 inventory=dict(balance=500_000,units=[]),hist=[],sold=[],reserved={},trend={},
                 catalog=[dict(sku=sku,kind="food") for sku in (fish,egg)],market_comparisons=market)
    offered={fish:[["C","B"],["C"],["B","A"]],egg:[["B","B"],["A"]]}
    quote_trace=[]
    send=Mock(return_value="no live transaction")
    fake=SimpleNamespace(market="",token=lambda _:"fixture",pay=send)
    namespace=run.native.__globals__
    policy=namespace["read_policy"]()
    def wire(_url,*,json,**_kwargs):
        nonlocal now
        if json.get("tx_hash"):
            return SimpleNamespace(status_code=200)
        now+=10
        sku, qty=json["sku"],json["qty"]
        if not offered[sku]:
            return SimpleNamespace(status_code=429,json=lambda:{"wait":100})
        grades=offered[sku].pop(0)
        assert len(grades)<=qty<=2
        quote_trace.append((sku,qty,grades))
        quote=dict(units=[dict(sku=sku,grade=grade,cost=7000,kind="food") for grade in grades],
                   total=len(grades)*7000,quote=f"fixture-{len(quote_trace)}",
                   pay=dict(to="fixture",wei=0))
        return SimpleNamespace(status_code=402,json=lambda:quote)
    with patch.dict(namespace,{"time":SimpleNamespace(time=lambda:now),
                               "open":lambda *args,**kw:io.StringIO("{}"),
                               "read_policy":lambda:policy,
                               "httpx":SimpleNamespace(post=wire)}):
        result=run.native({"selected":{fish:2,egg:3},"fixture":fixture},fake)
    assert [sku for sku,*_ in quote_trace]==[fish,egg,fish,egg,fish],quote_trace
    assert sum(row.get("bought",0) for row in result["log"] if row.get("code")==200)==5
    assert send.call_count==3
    return "round-robin two-SKU list retries drawn C lots without restarting the buy"


_refill_rotating_base = test
def test(run,kit):
    _refill_rotating_base(run,kit)
    import io
    import time
    from types import SimpleNamespace
    from unittest.mock import Mock, patch
    stamp=float(int(time.time()))
    now=stamp
    sku="G045659e8"
    market={"as_of":stamp,"coverage_72h":True,"prices":{
        sku:{"B":{"median":12500,"n":20,"hours":24}}}}
    fixture=dict(restock=dict(open=True,opens_at=int(stamp),closes_at=int(stamp)+180),
                 inventory=dict(balance=300000,units=[]),hist=[],sold=[],reserved={},trend={},
                 catalog=[dict(sku=sku,kind="food")],market_comparisons=market)
    pay=Mock(return_value="mock receipt")
    fake=SimpleNamespace(market="",token=lambda _:"fixture",pay=pay)
    ns=run.native.__globals__
    policy=ns["read_policy"]()
    ticks=[]
    def wire(_url,*,json,**_kwargs):
        if json.get("tx_hash"):
            return SimpleNamespace(status_code=200)
        ticks.append((now,json["qty"]))
        grade,identifier=("C","held-lot") if now<stamp+40 else ("B","fresh-lot")
        reply=dict(units=[dict(sku=sku,grade=grade,cost=6500,kind="food")],
                   total=6500,quote=identifier,expires_at=stamp+40 if grade=="C" else stamp+160,
                   pay=dict(to="fixture",wei=0))
        return SimpleNamespace(status_code=402,json=lambda:reply)
    def advance(delay):
        nonlocal now
        now+=delay
    with patch.dict(ns,{"time":SimpleNamespace(time=lambda:now,sleep=advance),
                        "open":lambda *args,**kw:io.StringIO("{}"),"read_policy":lambda:policy,
                        "httpx":SimpleNamespace(post=wire)}):
        result=run.native({"selected":{sku:1},"fixture":fixture},fake)
    assert ticks==[(stamp,1),(stamp,1),(stamp+40,1)],ticks
    assert result["quoted_units"][sku]==2 and pay.call_count==1
    return "Wait out exact quote IDs, count distinct lots and use fresh quote before close"


_storage_economics_base = test
def test(run,kit):
    _storage_economics_base(run,kit)
    import time
    from types import SimpleNamespace
    from unittest.mock import Mock,patch

    now=int(time.time())
    sku="G045659e8"
    market=dict(as_of=now,coverage_72h=True,prices={sku:{
        "A":dict(median=9380,n=50,hours=24),"B":dict(median=8637,n=73,hours=24)}})
    fixture=dict(restock=dict(open=True,opens_at=now-2,closes_at=now+178),
                 inventory=dict(balance=400000,units=[],storage_due=21344),
                 market_comparisons=market,trend={},hist=[],sold=[],reserved={},
                 catalog=[dict(sku=sku,kind="food")])
    quote=dict(units=[dict(sku=sku,grade=grade,cost=cost,kind="food") for grade,cost in [("A",8400),("B",6529)]],
               total=36273,storage=21344,pay={"to":"fixture","wei":0},quote="fixture")
    fake=SimpleNamespace(market="",token=lambda _:"fixture",pay=Mock())
    wire=SimpleNamespace(status_code=402,json=lambda:quote)
    with patch.object(run.native.__globals__["httpx"],"post",return_value=wire):
        args=dict(selected={sku:2},preview=True,fixture=fixture)
        result=run.native(args,fake)["quote_observations"][0]
        assert result["above_unit_cost"]==21344 and result["storage_fields"]["storage"]==21344
        assert result["pass_checks"] and result["comparison"][0]["market_margin_after_payment"]==676.2
        fixture["inventory"]["balance"]=100000
        budget=run.native(args,fake)["quote_observations"][0]
        assert not budget["pass_checks"] and budget["reasons"]==["25%"]
        fixture["inventory"]["balance"]=400000
        quote["units"][0]["cost"]=9200
        loss=run.native(args,fake)["quote_observations"][0]
        assert not loss["pass_checks"] and any("원가 9,200" in x for x in loss["reasons"])
    fake.pay.assert_not_called()
    return "Drawn cost determines unit margin; entire storage-inclusive payment determines cash cap"
