def test(run, kit):
    window = {"open": True, "opens_at": 980, "closes_at": 1160}
    fixture = {"consolidated": True, "now": 1000, "window": window, "failures": ["price: HTTP 503"]}
    result = run({"dry": True, "fixture": fixture}, kit)
    assert result.startswith("FAIL: price: HTTP 503\n")
    assert "공급 지금 열림 · 닫힘까지 160초" in result
    assert "가능:" not in result
    fixture.update(now=1170, failures=[])
    result = run({"dry": True, "fixture": fixture}, kit)
    assert result.startswith("OK\n") and "닫힘" in result and "가능: buy" not in result
    assert len(result) <= 800
    return "supply timing and failures"

_base_test = test
def test(run, kit):
    _base_test(run, kit)
    text = run({"dry": True, "fixture": {"now":1000,"experience": {"observations": ["창 열림·재고 30 미만 buy 3건 · 아직 모름"]}}}, kit)
    assert "전이 관측" in text and "아직 모름" in text
    assert len(text) <= 800
    window = {"open": False, "opens_at": 2200, "closes_at": 2380}
    closed = run({"dry": True, "fixture": {"now": 1000, "window": window}}, kit)
    assert "sleep " not in closed
    close = run({"dry": True, "fixture": {"now": 2100, "window": window}}, kit)
    assert "공급 닫힘 · 열림까지 100초" in close and "첫 90초" not in close
    assert "sleep " not in close

_forum_base = test
def test(run, kit):
    _forum_base(run, kit)
    f = {"now": 2000, "forum": {"last": 1870, "last_stock_post": 1500},
         "policy": {"thresholds": {"forum_cooldown_s": 300, "forum_stock_cooldown_s": 1500}}}
    early = run({"dry": True, "fixture": f}, kit)
    assert "포럼 마지막 게시" in early and "1500" in early and len(early) <= 800
    f["now"] = 3000
    ready = run({"dry": True, "fixture": f}, kit)
    assert "포럼 마지막 게시 1500" in ready and len(ready) <= 800

_near_window_base = test
def test(run, kit):
    from unittest.mock import Mock, patch

    _near_window_base(run, kit)
    body = run.__globals__
    waiting = {"open": False, "opens_at": 1050}
    opened = {"open": True, "opens_at": 1050, "closes_at": 1230}
    clock = Mock()
    clock.time.return_value = 1000
    get = Mock(return_value=opened)
    with patch.dict(body, {"time": clock, "get": get}):
        assert body["imminent_window"](waiting, kit) == opened
        clock.sleep.assert_called_once_with(50.5)
        assert get.call_args.args[1] == "/api/restock"
        assert body["imminent_window"]({"open": False, "opens_at": 1200}, kit)["open"] is False
        clock.sleep.assert_called_once()

_batch_test = test
def test(run, kit):
    _batch_test(run, kit)
    u = {"unit": "u", "sku": "G12", "grade": "C", "name": "두유 190ml 24개 정식 상품명", "kind": "food",
         "expires_at": 19000, "cost": 1000}
    f = {"now": 1000, "window": {"open": False, "opens_at": 2000, "closes_at": 2180},
         "stock": {"units": {"u": u}}, "prices": {"u": {"price": 1800}}, "leader": "선두",
         "leader_gap": (1500, 2500, 1, 0), "repeat_asks": [3, 1],
         "experience": {"look_follow_through": {"decisions": 1, "n": 5, "customers_sleep": 2}}}
    report = run({"dry": True, "fixture": f}, kit)
    for required in ("두유 190ml 24개 정식 상품명(G12) C 1개 5h", "현재 1,800", "일반 하한 1,330",
                     "바닥 미만 허용", "잔고 차 +1,500", "차 +2,500"):
        assert required in report, required
    assert len(report) <= 800
    assert "손님 조회만 2회" in report

_state_test = test
def test(run, kit):
    _state_test(run, kit)
    context = "창 닫힘·재고 30 미만"
    transitions = [{"state": context, "transition": f"{a} → {b}", "line": f"{a} → {b} 1건 · 아직 모름"}
                   for a, b in (("memo", "sleep"), ("look", "plan"), ("look", "price"), ("look", "forum"))]
    result = run({"dry": True, "fixture": {"now":1000,"window": {"open": False}, "experience": {"transitions": transitions}}}, kit)
    assert "전이 관측 look → price" in result and "전이 관측 look → forum" in result
    assert "look → plan" not in result and "memo → sleep" not in result


_timing_test = test
def test(run, kit):
    _timing_test(run, kit)
    ns = run.__globals__
    assert ns["failure_label"]("customers", "FAIL: 상세 수요는 sku 한 품목을 고릅니다.") is None
    assert ns["failure_label"]("customers", "FAIL: HTTP 503") == "customers: HTTP 503"
    assert ns["failure_label"]("buy", "FAIL: 적격 매입 견적 없음") == "buy: 적격 매입 견적 없음"
    now = 5000
    history = [{"opens_at": t} for t in (100, 1280, 2510, 3690)]
    observed = run({"dry": True, "fixture": {
        "now": now, "window": {"open": False, "opens_at": now + 113},
        "experience": {"look_follow_through": {"decisions": 1, "n": 18, "customers_sleep": 12},
                       "lessons": ["최근 6h look 직후 매입·가격·포럼 1/18회",
                                   "같은 구간 look 뒤 손님 조회 후 휴면 12/18회"]},
    }}, kit)
    assert "열림까지 113초" in observed and "sleep " not in observed
    assert observed.count("1/18회") == 1 and "관찰 기록" not in observed
    late = run({"dry": True, "fixture": {"now": 3820, "window_history": history,
        "window": {"open": True, "opens_at": 3690, "closes_at": 3870}}}, kit)
    assert "공급 지금 열림 · 닫힘까지" in late and "sleep " not in late
    assert len(late) <= 800


_fresh_base = test
def test(run, kit):
    from unittest.mock import patch

    _fresh_base(run, kit)
    ns = run.__globals__
    window = {"open": False, "opens_at": 1600, "closes_at": 1780}
    with patch.dict(ns, {"read": lambda *_: {"window": window}, "rows": lambda *_: []}):
        then = ns["supply_footer"](1000)
        later = ns["supply_footer"](1130)
        live = ns["supply_footer"](1633)
    assert then.startswith("공급 닫힘 · 열림까지 600초") and "첫 90초" not in then
    assert later.startswith("공급 닫힘 · 열림까지 470초") and "첫 90초" not in later
    assert live == "공급 지금 열림 · 닫힘까지 147초"
    report = run({"dry": True, "fixture": {"now": 1000, "window": window, "missed_windows": [2, 7]}}, kit)
    assert "매입 미호출 2/7창" in report and len(report) <= 800


_sleep_bound_base = test
def supply_clock_cases(run, kit):
    _sleep_bound_base(run, kit)
    off = {"open": False, "opens_at": 1018, "closes_at": 1198}
    text = run({"dry": True, "fixture": {"now": 1000, "window": off}}, kit)
    assert "열림까지 18초" in text and "sleep " not in text
    off.update(opens_at=1035, closes_at=1215)
    text = run({"dry": True, "fixture": {"now": 1000, "window": off}}, kit)
    assert "열림까지 35초" in text and "sleep " not in text

def test(run, kit):
    supply_clock_cases(run, kit)
    from unittest.mock import patch

    observe = run.__globals__["leader_observation"]
    cached = {"leader": "leader", "leader_gap": None, "leader_checked": 950}
    live = (25_000, None, 5, 0)
    with patch.dict(run.__globals__, {"leader_gap": lambda *args: live}):
        assert observe(cached, "leader", "shop", 1000) == (live, 1000)
        cached["leader_gap"] = live
        assert observe(cached, "leader", "shop", 1000) == (live, 950)
        assert observe(cached, "leader", "shop", 1900) == (live, 1900)
        assert observe(cached, "new", "shop", 1000) == (live, 1000)
    fixture = {"consolidated": True, "now": 1000, "leader": "leader",
               "leader_gap": live, "window": {"open": False, "opens_at": 1200, "closes_at": 1380}}
    result = run({"dry": True, "fixture": fixture}, kit)
    assert "공개 잔고 차 +25,000" in result and "24h 확인매출 차 미확인" in result
    assert "금액 미공개 1위 5건" in result

_price_coverage_test = test
def test(run, kit):
    _price_coverage_test(run, kit)
    result = run({"dry": True, "fixture": {"now": 1000, "unpriced_stock": 3}}, kit)
    assert result.startswith("FAIL: 미가격 재고 3개 · 결제서 발급 불가")

_assortment_base = test
def test(run, kit):
    _assortment_base(run, kit)
    result = run({"dry": True, "fixture": {"now": 1000, "assortment": [
        {"sku": "G11111111", "label": "취나물", "n": 4},
        {"sku": None, "label": "라면", "n": 1, "candidates": [
            {"name": "라면 5봉", "sku": "Gdeadbeef", "name_score": 3, "comparison_missing": True}]},
    ], "stock_coverage": ["쌀 5kg B 26개 · 최근 24h 판매 16개 · 약 39시간분"]}}, kit)
    assert "품절 문의 취나물 4건 · G11111111" in result and "일치 3·비교 없음" in result
    assert "B 26개 · 최근 24h 판매 16개" in result

_transition_base = test
def test(run, kit):
    _transition_base(run, kit)
    experience = {"transitions": [
        {"state": "창 닫힘·재고 30 미만", "transition": "look → price", "n": 9,
         "outcomes": {"1h 판매": "3건 (n=7)"}},
        {"state": "창 닫힘·재고 30 미만", "transition": "look → sleep", "n": 2,
         "outcomes": {"1h 현금 변화": "아직 모름 (n=2)"}},
        {"state": "창 열림·재고 30 미만", "transition": "look → buy", "n": 11,
         "outcomes": {"1h 현금 변화": "5 (n=11)"}},
    ]}
    fixture = {"now": 1000, "experience": experience,
               "window": {"open": False, "opens_at": 1300, "closes_at": 1480}}
    result = run({"dry": True, "fixture": fixture}, kit)
    assert "전이 관측 look → price n=9 · 1h 판매 3건 (n=7)" in result
    assert "전이 관측 look → sleep n=2 · 아직 모름" in result
    assert "look → buy" not in result

_environment_base = test
def test(run, kit):
    _environment_base(run, kit)
    fx = {"now": 1000, "window": {"open": False, "opens_at": 1500},
          "mentions": {"reply_attempts": {"152363": {"failures": 3, "reason": "정산 후보 여러 건",
                                                        "last_failure": 996, "until": 1500}}},
          "environment_followups": [{"status": "published", "line": "G08f8a849 B등급 5개 요청 2회"}]}
    report = run({"dry": True, "fixture": fx}, kit)
    assert "포럼 152363번 보류" in report and "정산 후보 여러 건" in report
    assert "반복 관찰 G08f8a849 B등급 5개 요청 2회" in report
    fx["now"] = 1501
    assert "152363번 보류" not in run({"dry": True, "fixture": fx}, kit)


_market_previous = test
def test(run, kit):
    _market_previous(run, kit)
    fixture = {"now": 1000, "unpriced_stock": 2, "stock": {"units": {
        "u-00001": {"unit": "u-00001", "sku": "G08f8a849", "grade": "B", "cost": 12000},
        "u-00002": {"unit": "u-00002", "sku": "G380d677e", "grade": "C", "cost": 2000},
    }}, "market": {
        "as_of": 990, "coverage": True, "goal": {
            "own": {"rank": 11, "bought": 69, "breadth": 10, "sales": 39, "unpriced_sales": 0},
            "peers": [{"rank": 1, "wallet_gap": 809000, "revenue_gap": None, "visible_revenue_gap": -1000,
                       "unpriced_sales": 300, "bought": 440, "sales": 300, "breadth": 31},
                      {"rank": 8, "wallet_gap": 44000, "cash_gain_gap": 34000, "revenue_gap": 56000,
                       "bought": 207, "sales": 254, "breadth": 11}]},
        "windows": [{"opens_at": 980, "spend": 100, "model_quote_requests": 2, "sleep_s": 20,
                     "balance_pct": .01, "budget_pct": .04}],
        "demand": [{"sku": "G08f8a849", "market_bought": 37, "market_sales": 43, "own_unfilled": 4,
                    "held": 30, "median": 14000, "price_n": 10, "floor_margin": 4}],
        "turnover": [{"sku": "G08f8a849", "n": 4, "sold": 2, "held": 2, "sold_hours": 1.2,
                      "held_hours": 2.5, "sold_hours_n": 2, "realized_margin": 1000, "realized_margin_n": 2}],
    }}
    priced = dict(fixture, unpriced_stock=0, prices={"u-00001": {"price": 14000}, "u-00002": {"price": 2700}})
    fresh = run({"dry": True, "fixture": priced}, kit)
    assert fresh.startswith("OK\n") and "순위 11위" in fresh and "8위 대비 차" in fresh
    result = run({"dry": True, "fixture": fixture}, kit)
    assert result.splitlines()[0].startswith("FAIL: 미가격 재고 2개")
    assert "순위 11위" in result and "8위 대비 차 · 24h 현금증가 34,000 · 매출 56,000" in result
    assert "24h 매입개수/정산건/SKU · 우리 69/39/10" in result
    assert "품절문의 4" in result and "견적 요청 2품목" in result and "실현 마진 1,000" in result
    assert len(result) <= 800
    row = {"sku":"G08f8a849","grade":"B","held":26,"market_price":14700,"own_price":15210,
           "cost":10944,"market_margin":3399,"market_units":214,"own_units":9,"cover_full_market_h":2.916,
           "price_n":214,"hours":24,"cost_n":610,"floor":11580,"volume_margin":727386}
    helper = run.__globals__["market_share_observation"]
    assert "29.2h" in helper(row, 10) and "14,700/15,210" in helper(row)
    assert "n=214/24h" in helper(row, 10, detailed=True)
    return "market throughput and first-line pricing warning"


_before_supply_candidates = test
def test(run, kit):
    _before_supply_candidates(run, kit)
    ns = run.__globals__
    stockouts = ns["stockout_buy_rows"]
    def row(sku, grade, units, margin=1500):
        return dict(sku=sku, grade=grade, market_units=units, hours=72, cost=6000,
                    market_margin=margin, estimated_net_margin=margin)
    eggs, fish, kimchi = "Gab7c8b3d", "G045659e8", "G02f9f99c"
    table = {"market_shares": [row(eggs, "B", 136), row(fish, "A", 1008),
                              row(kimchi, "B", 100), row(eggs, "A", 25, -5),
                              row(fish, "C", 700)]}
    held = [{"sku": eggs, "grade": "C"}, {"sku": kimchi, "grade": "B"}]
    result = stockouts(table, held, 1200, 10000)
    assert [(r["sku"], r["grade"], r["expected_units_before_supply"]) for r in result] == [
        (fish, "A", 14), (eggs, "B", 1.89)]
    assert stockouts(table, None, 1200, 10000) == []
    assert stockouts(table, held, None, 10000) == []
    assert "20분 예상 14개" in ns["stockout_buy_line"](result[0])
    assert "수량별 비교 별도 · 다음 판매 예상 미확인" in ns["stockout_buy_line"](result[0])
    table.update(coverage=True, demand=[{"sku": eggs, "market_sales": 2000}],
                 ledger_sale_sku_missing=400, goal={"own": {"sales": 120}})
    table["market_shares"][0]["own_units"] = 4
    fish_offer, eggs_offer = stockouts(table, held, 1200, 10000)
    assert fish_offer["cash_recovery_hours"] == 0.5 and fish_offer["rate_basis"] == "가게 점유율 가정"
    assert eggs_offer["market_units_per_hour"] == 5.67
    assert eggs_offer["expected_units_before_supply"] == 0.06 and eggs_offer["recoverable_before_end"]
    assert eggs_offer["cash_recovery_hours"] == 6 and "약 6h" in ns["stockout_buy_line"](eggs_offer)
    book = [{"sku": kimchi, "grade": "B", "unit": "b"}, {"sku": kimchi, "grade": "C", "unit": "c"}]
    prices = {"b": {"price": 10760}, "c": {"price": 8970}}
    market = {"prices": {kimchi: {"B": {"median": 9105, "n": 65}, "C": {"median": 8990, "n": 3}}}}
    high = ns["above_median_prices"](book, prices, market, {kimchi: "총각김치"})
    assert len(high) == 1 and "총각김치 G02f9f99c B" in high[0] and "10,760 / 중앙 9,105" in high[0]
    return "same-grade stockout demand, no suggested quantity cap, and above-median pricing"


_reservation_base = test
def test(run,kit):
    _reservation_base(run,kit)
    from unittest.mock import patch
    helpers=run.__globals__
    text="OK\n"+"거래 요약 "*18+"\n예약 집행 요청 5개 · 매입 확정 3개"
    with patch.dict(helpers,{"supply_footer":lambda:"공급 지금 열림",
                             "candidate_line":lambda _tool, **kwargs:""}):
        result=helpers["append_supply"](text,"stats",limit=72)
    assert result.splitlines()[:2] == ["OK","예약 집행 요청 5개 · 매입 확정 3개"],result
    return "fresh standing receipt on the first substantive line"


_storage_observation_base=test
def test(run,kit):
    _storage_observation_base(run,kit)
    namespace=run.__globals__
    goods={"unit":"fixture","sku":"G4e4eabdb","cost":246220,"kind":"goods","supplied_at":1000}
    food={"unit":"food","sku":"G08f8a849","cost":20000,"kind":"food","supplied_at":1000}
    report=namespace["storage_lines"]([goods,food],{"fixture":{"price":24630}},12200)
    assert "12,200" in report[0] and "1,231" in report[0] and len(report)==2
    assert "246,220" in report[1] and "24,630" in report[1]
    assert namespace["storage_amount"]({"storage_due_with_next_lot":22578,"storage_per_day":.12})==22578
    estimator=namespace["storage_estimate"]
    ledger=[{"kind":"supply","ts":1000,"data":{}}]
    estimate,rate=estimator([goods,food],[],ledger,4600,lambda _row:True)
    assert abs(estimate-1231.10)<.01 and estimate==rate
    return "Live storage debt when given, documented 0.5% fallback and ranked holdings"


_post_visibility_base = test
def test(run, kit):
    _post_visibility_base(run, kit)
    env = run.__globals__
    costs = ["보관비 미납 544크레딧", "재고 설명 " * 30]
    demand = "24h 놓친 문의 35건"
    remaining = ["수요 상세 " * 35] * 6
    draft = '게시 후보 forum {"mode":"post","text":"현재 진열가"}'
    closed = ["OK", *costs, demand, *remaining]
    limit = len("\n".join(closed)) + len("\n상세 data/look.json")
    assert draft not in env["compact"](closed + [draft], limit=limit)
    assert draft in env["compact"](env["foreground_actions"](closed, [draft], False, False), limit=1500)
    buy = '공급 후보 buy {"items":[{"sku":"G045659e8","qty":2}]}'
    opened = ["OK", buy, *costs, demand, *remaining]
    observed = env["foreground_actions"](opened, [draft], True, False)
    assert observed[:3] == ["OK", buy, draft]
    assert env["foreground_actions"](closed, [draft], False, False).count(draft) == 1
    return "Verified post draft remains visible under the normal observation limit"


_sellthrough_base=test
def test(run,kit):
    _sellthrough_base(run,kit)
    display=run.__globals__["sellthrough_lines"]
    grade={"grade":"B","n":44,"own":13190,"median":14700,"low":11663,"floor":12410,
           "room":-747,"proposal":14700,"purpose":"중앙값","cheaper":False,"marked":False}
    held={"sku":"G08f8a849","held":52,"bought":34,"sold":6,"days":8.67,"grades":[grade]}
    output="\n".join(display({"sellthrough":{"covered":True,"held":{held["sku"]:held},"bought":98,"sold":25,
                                                   "regular":{}, "old_goods":[]}}))
    assert "보유 52개·8.67일" in output and "매입 34/판매 6" in output
    assert "하한 때문에 최저가 미만 불가" in output and '"credits":14700' in output
    return "Current sales rate, cheapest public competition and executable price candidate"

_current_sale_base = test
def test(run,kit):
    _current_sale_base(run,kit)
    display=run.__globals__["sellthrough_lines"]
    grade={"grade":"B","n":42,"own":13190,"median":14700,"low":10964,"floor":13190,
           "room":-2226,"proposal":14700,"purpose":"중앙값","cheaper":False,"marked":False,"days":1.62}
    row={"sku":"G08f8a849","held":49,"bought":61,"sold":55,"days":.89,"grades":[grade]}
    text="\n".join(display({"sellthrough":{"covered":True,"held":{row["sku"]:row},"bought":155,
                                                 "sold":77,"regular":{},"old_goods":[]}}))
    assert '중앙값 가격 후보 price {"sku":"G08f8a849","grade":"B","credits":14700}' in text
    assert '"credits":13190' not in text
    return "The current sale-rate price candidate uses the same-grade median"


_price_exposure_base=test
def test(run,kit):
    _price_exposure_base(run,kit)
    display=run.__globals__["sellthrough_lines"]
    rice={"sku":"G08f8a849","held":45,"sold":27,"bought":62,"days":1.67,"grades":[
        {"grade":"B","n":39,"own":13190,"median":14700,"low":10964,"floor":13190,"room":-2226,
         "proposal":14700,"purpose":"중앙값","cheaper":False,"marked":False,"days":1.49}]}
    goods={"age":13.0,"own":24630,"cost":246220,"storage":1231.1,"rate":.12,"fraction":.10,"credits":24630,
           "sku":"G4e4eabdb","grade":"C"}
    prices=[{"price":14700,"units_per_hour":1.1,"revenue_per_hour":16170,"units":10,"hours":9.1},
            {"price":13190,"units_per_hour":2.2,"revenue_per_hour":29018,"units":11,"hours":5.0}]
    result="\n".join(display({"sellthrough":{"covered":True,"held":{rice["sku"]:rice},
        "bought":90,"sold":30,"old_goods":[goods],"rice_price_experience":prices}}))
    assert "G4e4eabdb" in result and "이미 적용" in result and '"credits":24630' not in result
    assert "14,700 1.10개/h·16,170" in result and "13,190 2.20개/h·29,018" in result,result
    return "Rice price exposure and no clearance recommendation when the price already matches"


_rank_options_base = test
def test(run,kit):
    _rank_options_base(run,kit)
    render=run.__globals__["price_rank_line"]
    measured=dict(rank=1,price=13190,tags=["현재"],hours=2.2,n=5,units_per_hour=2.33,
                  revenue_per_hour=29781,profit_per_hour=2250,available=True)
    unchanged=render("G08f8a849","B",measured,already=True)
    assert "29,781/h" in unchanged and "2,250/h" in unchanged and "이미 적용" in unchanged
    assert "price {" not in unchanged
    pending=dict(measured,tags=[],n=2)
    result=render("G08f8a849","B",pending)
    assert "표본 적음" in result and '"credits":13190' in result
    return "Ranked measured offer includes counts, gross and net rates without an unchanged repeat"


_constraint_miss_base=test
def test(run,kit):
    _constraint_miss_base(run,kit)
    live={"n":5,"revenue":0,"buyers":5,"unpriced_estimates":0,"rows":[],"unresolved":[],
          "regulars":{"total":0,"revisited":0,"lapsed":0,"items":[]},
          "constraint_misses":{"requests":[{"ts":i,"labels":[label]} for i,label in enumerate(
             ["필립스 LED 12W","전기주전자 1.8L","쌈채소 약 600g","계란 약 10구","볶음용 멸치"])]}}
    lines=run.__globals__["missed_lines"]({"missed_demand":live})
    assert len(lines)>1 and all(label in lines[1] for label in ("LED","주전자","쌈채소","10구","멸치")),lines
    return "No-stock customer wording survives unresolved-catalog summaries"

_visibility_base = test
def test(run,kit):
    _visibility_base(run,kit)
    ns=run.__globals__
    missed="조건 불충족 최근 문의 LED 12W / 전기주전자 / 쌈채소 / 계란 10구 / 볶음용 멸치"
    buy='공급 후보 buy {"items":[{"sku":"G045659e8","qty":2}]}'
    price='가자미 미가격 → price {"sku":"G045659e8","grade":"B","credits":8980}'
    overloaded=["보관비·회전·가격 상세 "*36]*5
    closed=ns["foreground_actions"](["OK",*overloaded,missed],[],False,False)
    assert ns["compact"](closed,limit=1500).splitlines()[:2]==["OK",missed]
    opened=ns["foreground_actions"](["FAIL: 미가격 재고",buy,*overloaded,price,missed],[],True,True)
    compact=ns["compact"](opened,limit=1500)
    assert compact.splitlines()[:4]==["FAIL: 미가격 재고",price,buy,missed]
    assert len(compact)<=1500 and compact.count(missed)==1
    return "Recent missed inquiries survive compact open and closed observations"


_forum_live_candidate_base = test
def test(run, kit):
    _forum_live_candidate_base(run, kit)
    logic = run.__globals__
    unit = {"unit": "u", "sku": "G0746760c", "name": "둥굴레차", "grade": "B", "expires_at": None}
    prices = {"u": {"price": 2640}}
    offer = logic["forum_offer"]([unit], prices, {}, {}, {}, 5000)
    assert offer and "인증 B등급 · 2,640크레딧" in offer["text"], offer
    assert not logic["forum_offer"]([unit], prices, {"u": {"until": 5010}}, {}, {}, 5000)
    assert not logic["forum_offer"]([unit], prices, {}, {}, {"last_stock_post": 4990}, 5000)
    assert logic["stock_cover_line"]("G0746760c", 25, 2).endswith("37.5시간치")
    assert "최근 3h 판매 0개" in logic["stock_cover_line"]("G0746760c", 25, 0)
    no_sales = dict(n=0, available=True, rank=1, price=2000)
    observed = dict(n=2, available=True, rank=2, price=2100, revenue_per_hour=1000)
    ranked = logic["ranked_price_options"](dict(price_options=[no_sales, observed], median=2170))
    assert [row["rank"] for row in ranked] == [1, None], ranked
    display = logic["price_rank_line"]("G0746760c", "B", ranked[-1])
    assert "표본 없음" in display and "2,170" in display and "순위" not in display and "price {" not in display
    return "live forum claims, stock reservations, inventory cover and evidence-based ranking"


_sealed_stock_base = test
def test(run, kit):
    _sealed_stock_base(run, kit)
    from pathlib import Path
    from unittest.mock import patch
    ns = run.__globals__
    now = 20000
    ledger = [{"ts": now - offset, "kind": "settle", "seq": i, "data": data}
              for i, (offset, data) in enumerate(((10, {}), (20, {"sku": "G08f8a849", "grade": "B"}),
                                                  (30, {"sku": "G08f8a849"})))]
    def fake_runpy(path):
        if str(path).endswith("assortment.py"):
            return {"recent_rows": lambda *_: iter(ledger)}
        return {"is_ours": lambda _: True, "hydrate": lambda row, _: row}
    with patch.object(Path, "is_file", return_value=True), patch.object(ns["runpy"], "run_path", fake_runpy):
        counts, unknown = ns["recent_sales_counts"](now)
    assert counts["G08f8a849"] == 2 and counts["G08f8a849", "B"] == 1
    assert unknown[None] == 1 and unknown["G08f8a849"] == 1
    line = ns["stock_cover_line"]("G08f8a849 B", 24, 1, 2)
    assert "판매 1~3개" in line and "24~72시간치" in line, line
    line = ns["stock_cover_line"]("G08f8a849 C", 24, 0, 3)
    assert "판매 0~3개" in line and "24시간치 이상" in line, line
    return "sealed settlements retain known sales and bound stock cover"


_supply_cover_base = test
def test(run, kit):
    _supply_cover_base(run, kit)
    ns = run.__globals__
    dates = [{"opens_at": 10000 + i * 1200} for i in range(7)]
    gap = ns["observed_supply_gap"](dates, 18000)
    assert gap == 1200 and ns["until_supply_stock"](38, 5, 1, gap) == 1
    assert ns["until_supply_stock"](38, 0, 0, gap) == 0
    return "forecast uses a real supply interval and recent observed demand"


_forum_front_base = test
def test(run, kit):
    _forum_front_base(run, kit)
    unit = {"unit":"live", "sku":"G0746760c", "grade":"B", "name":"둥굴레차",
            "kind":"food", "cost":1000, "expires_at":19000}
    now = 5000
    fixture = {"now":now, "window":{"open":True,"opens_at":now-20,"closes_at":now+160},
               "stock":{"units":{"live":unit}},"prices":{"live":{"price":2640}}}
    result = run({"dry":True,"fixture":fixture}, kit)
    assert result.splitlines()[1].startswith("게시 후보 forum "), result
    assert "공급 지금 열림" in result
    return "validated forum action leads the observations even during a supply window"


_sealed_live_base = test
def test(run, kit):
    _sealed_live_base(run, kit)
    from pathlib import Path
    from unittest.mock import Mock, patch
    ns = run.__globals__
    now = 20000
    ledger = [{"ts": now-10, "kind": "settle", "seq": 17, "data": {"sealed": "hash"}}]
    proof = Mock(return_value=[{"sku": "G08f8a849", "grade": "B"}])
    verify = Mock(return_value={"data": {"sku": "G08f8a849", "grade": "B"}})
    def fake_path(path):
        if str(path).endswith("assortment.py"):
            return {"recent_rows": lambda *_: iter(ledger)}
        return {"is_ours": lambda _: True, "hydrate": lambda row, *_: row, "verify": verify}
    with patch.object(Path, "is_file", return_value=True), patch.object(ns["runpy"], "run_path", fake_path):
        with patch.dict(ns, {"sealed_receipt": proof}):
            counts, unknown = ns["recent_sales_counts"](now, kit=kit)
    assert counts["G08f8a849", "B"] == 1 and not unknown and verify.call_count == 1
    assert proof.call_args.args[:2] == (kit, 17)
    products = {"G546941ad": "필립스 LED전구 12W 주광색", "other": "필립스 LED전구 15W 주광색"}
    assert ns["verified_trial_product"]("G546941ad", "필립스 LED전구 12W 있나요?", products)
    assert not ns["verified_trial_product"]("G546941ad", "필립스 LED전구 15W 있나요?", products)
    products["different"] = "필립스 LED벌브 12W 주백색"
    assert not ns["verified_trial_product"]("G546941ad", "필립스 LED전구 12W 있나요?", products)
    check = {}
    recon = Mock(return_value={"units": 1})
    stock = {"units": [{"unit":"live"}]}
    with patch.dict(ns, {"book_update_needed":lambda _: True, "call_existing":recon,
                        "read":lambda *_: stock, "live_inventory_units":Mock(side_effect=AssertionError)}):
        assert ns["current_shop_inventory"](kit, check, now) == stock["units"]
    recon.assert_called_once_with("book_check", kit)
    assert check["book_check"]["units"] == 1
    return "verified sealed receipt, unique catalogue match and reused book inventory"


_outcome_base = test
def test(run, kit):
    _outcome_base(run, kit)
    from collections import Counter
    from unittest.mock import patch

    def row(tool, n, sales=8, cash=5000, turnover=.1):
        return dict(tool=tool, n=n, sales=sales, cash=cash, turnover=turnover, calls=10, success=9)
    cache = dict(as_of=100, outcome_choices={
        "look": [row("buy", 7), row("forum", 6), row("price", 4)],
        "price": [row("price", 6), row("look", 5)],
    })
    env = run.__globals__
    with patch.dict(env, read=lambda *args: cache):
        choose = env["candidate_line"]
        assert " · buy n=7 판매 8.0 현금 +5,000 회전 10.0%" in choose("look", now=100, overstock=False)
        guarded = choose("look", now=100, overstock=True)
        assert guarded.startswith("다음 도구 후보(후속 3h 평균) · forum")
        assert "price 표본 부족 n=4" in guarded
        unchanged = choose("price", now=100, same_price=True, overstock=False)
        assert unchanged.startswith("다음 도구 후보(후속 3h 평균) · look")
        assert "같은 가격 이미 적용" in unchanged and "price n=" not in unchanged
    windows = [{"opens_at": x} for x in (6000, 7200, 8400, 9600)]
    inventory = [{"sku": "slow"}] * 5 + [{"sku": "fast"}]
    assert env["excess_stock"](inventory, (Counter(slow=8, fast=12), {}),
                               windows, 9600)[0][2] == "slow"
    assert env["excess_stock"](inventory, (Counter(), {}), [], 9600)[0][2] == "slow"
    assert not env["excess_stock"](inventory, (Counter(), {None:100}), windows, 9600)


_stockout_snapshot_test = test
def test(run, kit):
    _stockout_snapshot_test(run, kit)
    count = run.__globals__["stockout_counts"]
    groups = [
        {"sku": None, "n": 3, "trial_choices": {"Ge4f2abc0": 100, "G13e9e4ca": 100}},
        {"sku": "G82f7c287", "n": 2, "trial_choices": {}},
    ]
    assert count(groups, {"Ge4f2abc0"}) == {"Ge4f2abc0": 3, "G82f7c287": 2}


_rank_observation_base = test
def test(run, kit):
    _rank_observation_base(run, kit)
    rank = {"ts": 20000, "line": "현재 11위(모델 9위). 24h 현금 −251,000",
            "action": "매입 지출 조정 검토 · 24h 매입 1.42M, 판매 1.21M"}
    fixture = {"now": 20100, "rank_observation": rank}
    result = run({"dry": True, "fixture": fixture}, kit)
    assert result.splitlines()[:2] == [rank["line"], rank["action"]], result
    failure = run({"dry": True, "fixture": {**fixture, "unpriced_stock": 3}}, kit)
    assert failure.startswith("FAIL: 미가격 재고 3개") and failure.splitlines()[1] == rank["line"]
    stale = run({"dry": True, "fixture": {**fixture, "now": 28000}}, kit)
    assert stale.splitlines()[0] == "순위 모델 갱신 대기", stale
    return "rank header and neutral cash evidence with an independent stale-data fallback"


_closing_observation_base = test
def test(run, kit):
    from unittest.mock import patch

    _closing_observation_base(run, kit)
    ns = run.__globals__
    cutoff = ns["PURCHASE_CUTOFF"]
    noon = ns["CLEARANCE_AT"]
    rank = {"ts": int(cutoff - 1), "line": "현재 11위 · 순위 검증"}
    unit = {"sku": "G045659e8", "unit": "fish", "grade": "B", "kind": "food", "cost": 10000}
    book = {"units": {"fish": unit}}
    prices = {"fish": {"price": 10600}}
    fixture = {"now": cutoff - 1, "rank_observation": rank, "stock": book, "prices": prices}
    estimate = {"market_shares": [{
        "sku": "G045659e8", "grade": "A", "market_units": 136, "own_units": 4,
        "market_margin": 2000, "estimated_net_margin": 1500, "cost": 6000,
    }]}
    with patch.dict(ns, {"price_rules": lambda: {"closing_sale_floor": lambda *_: 4000}}):
        result = run({"dry": True, "fixture": fixture}, kit)
        assert "마감 시각과 재고" in result and len(result)<=800
        assert rank["line"] in result
        assert "재고 1개 원가 10,000" in result and "현재 11위 · 순위 검증" in result
        assert "12-14 12시 처분 바닥 4,000 · 조정 여유 6,600" in result
        result = run({"dry": True, "fixture": dict(fixture, now=noon)}, kit)
        assert "처분 바닥 적용 중" in result and "예약·시험 포함 매입 중단" in result
        choices = ns["price_choices"]([unit], prices, {}, {}, {}, sku=unit["sku"],
                                      include_priced=True, now=noon)
        assert "하한 4,000" in choices[0]
    before = ns["stockout_buy_rows"](estimate, [], 1200, cutoff - 1)[0]
    assert before["expected_units_before_supply"] == 0.06 and before["cash_recovery_hours"] == 6
    assert before["recoverable_before_end"]
    estimate["market_shares"][0]["own_units"] = 1
    late = ns["stockout_buy_rows"](estimate, [], 1200, cutoff - 1)[0]
    assert not late["recoverable_before_end"] and "마감 이후 회수 예상" in ns["stockout_buy_line"](late)
    rice = dict(estimate["market_shares"][0], sku="G08f8a849", grade="B", market_units=310,
                own_units=53, estimated_net_margin=3361)
    at = ns["GUIDANCE_AT"] + 11 * 3600 + 11 * 60
    line = ns["stockout_buy_line"](ns["stockout_buy_rows"]({"market_shares":[rice]}, [], 1200, at)[0])
    assert "20분 예상 0.74개" in line and "수량별 비교 별도 · 다음 판매 예상 12-12 11:38 KST" in line
    assert "예상 순마진 +3,361/개" in line and "대기 0원 · 수량별 견적" in line
    assert "권장" not in line
    assert ns["stockout_buy_rows"](estimate, [], 1200, cutoff) == []
    return "closing summary, independent demand and recovery estimates, and unit disposal floor"


_refrigerator_listing_base = test
def test(run, kit):
    from pathlib import Path
    from unittest.mock import Mock, patch

    _refrigerator_listing_base(run, kit)
    ns = run.__globals__
    unit = {"unit": "the-approved-refrigerator", "sku": "G4e4eabdb", "grade": "C"}
    original = {"price": 24630, "rule": "clearG2"}
    rules = {"refrigerator_clearance": lambda row: 212 if row == unit else None,
             "REFRIGERATOR_RULE": "owner_refrigerator_clearance"}
    writer = Mock(return_value={"units": 1, "min": 212, "max": 212})
    with patch.object(Path, "is_file", return_value=True), patch.object(
            ns["runpy"], "run_path", return_value=rules), patch.dict(ns, {"call_existing": writer}):
        display = ns["apply_refrigerator_clearance"]
        assert display([unit], {unit["unit"]: original}, ns["ROUND_END"] - 1, kit).endswith("212크레딧")
        writer.assert_called_once_with("price_rule", kit, {"requested": {
            "sku": unit["sku"], "grade": "C", "unit": unit["unit"], "credits": 212,
        }})
        assert display([], {}, ns["ROUND_END"] - 1, kit) is None
        assert display([unit], {}, ns["ROUND_END"], kit) is None
        assert display([unit], {unit["unit"]: {"price": 212, "rule": rules["REFRIGERATOR_RULE"]}},
                       ns["ROUND_END"] - 1, kit).endswith("212크레딧")
        writer.assert_called_once()


_refrigerator_promotion_base = test
def test(run, kit):
    from unittest.mock import Mock, patch

    _refrigerator_promotion_base(run, kit)
    ns = run.__globals__
    now = ns["ROUND_END"] - 1
    unit = {"sku": "G4e4eabdb", "unit": "fridge", "grade": "C"}
    prices = {"fridge": {"price": 212, "rule": "owner_refrigerator_clearance"}}
    post = Mock(return_value={"text": "삼성 냉장고 (G4e4eabdb) · 인증 C등급 · 212크레딧\n구매 문의"})
    with patch.dict(ns, {"forum_offer": post}):
        show = ns["refrigerator_promotion"]
        lines = show([unit], prices, {}, {}, {}, now)
        assert lines[0].startswith("처분 후보 첫째 · 냉장고 1대 212크레딧 떨이")
        assert "포럼·답장" in lines[0] and "검증된 상품 줄 삼성 냉장고" in lines[1]
        assert "단골 답장에 냉장고 안내 가능" in lines[2] and "단골별 1회" in lines[2]
        assert "원래 문의부터" in lines[3] and "원하는 손님에게만" in lines[3]
        assert post.call_args.kwargs == {"sku": "G4e4eabdb", "grade": "C"}
        assert show([], prices, {}, {}, {}, now) == []
        assert show([unit], prices, {}, {}, {}, ns["ROUND_END"]) == []
        post.return_value = None
        assert len(show([unit], prices, {}, {}, {}, now)) == 3


_closing_stock_forecast_base = test
def test(run, kit):
    from unittest.mock import patch

    _closing_stock_forecast_base(run, kit)
    ns = run.__globals__
    now = ns["ROUND_END"] - 207360
    kimchi = {"sku": "G02f9f99c", "grade": "B", "name": "총각김치"}
    fresh = {"sku": "Gab7c8b3d", "grade": "A", "name": "계란"}
    expired = dict(kimchi, expires_at=now)
    units = [dict(kimchi, unit=str(i)) for i in range(6)] + [fresh, expired]
    table = {"as_of": now, "coverage": True, "market_shares": [
        {"sku": kimchi["sku"], "grade": "B", "own_units": 1},
        {"sku": fresh["sku"], "grade": "A", "own_units": 4},
    ]}
    forecast = ns["closing_stock_forecast"]
    rows = forecast(units, table, now)
    line = ns["closing_forecast_line"](rows[0])
    assert line == "총각김치 B 보유 6 · 마감까지 예상 판매 2.4(24h 우리 확인 1건, 표본 1) → 남을 예상 3.6"
    assert rows[1]["expected_remaining"] == 0
    assert forecast(units, dict(table, as_of=now - 1801), now) == []
    with patch.object(ns["time"], "time", return_value=now), patch.dict(ns, {
        "latest_inventory_units": lambda: units, "market_snapshot": lambda: table,
        "candidate_line": lambda *args, **kwargs: "", "supply_footer": lambda: "공급 닫힘",
    }):
        report = ns["append_supply"]("OK\n가격 조회 1종", source="price")
    assert report.splitlines()[:2] == ["OK", "가격 조회 1종"] and "외삽(근거 약함) 2.4" in report.splitlines()[2]
    status = {"ledger_at": now, "pending_sealed": 3, "summary": {"our_buyers": 42}}
    assert "구매자 42명 · 봉인 확인 대기 3건" in ns["regulars_update_line"](status)
    return "elapsed-hour 24h sales forecast visible in price and ranked by projected leftovers"

_short_base=test
def test(run,kit):
    _short_base(run,kit)
    import json
    ns=run.__globals__
    now=ns['PURCHASE_CUTOFF']-1000
    rows=[{"sku":"G08f8a849","grade":"B","recoverable_before_end":True,"expected_units_before_supply":.74,
           "supply_gap_s":1200,"cash_recovery_at":now+1800,"cash_recovery_hours":.5,"estimated_net_margin":3361}]
    args=dict(now=now,status="OK",closing=["마감까지 24h"],rank="9위",cash=10000,supply="열림",
              pending=0,choices=['미가격 → price {"sku":"X","grade":"A","credits":13000}'],
              stockouts=rows,forecast=[],units=[],prices={},values={},offer={"mode":"post","text":"재고 문의"},
              mentions=[],receipt=None,overstock=[],opened=True,regular="",waiting=None,failures=[],disposal=[])
    def calls(**kw):
        text=ns["decision_screen"](**(args|kw))
        assert len(text)<=800
        result=[]
        for line in text.splitlines():
            if " → " in line:
                name,data=line.split(" → ")[-1].split(" ",1)
                assert isinstance(json.loads(data),dict)
                result.append(name)
        return result
    assert calls()==["price","buy","forum"]
    for opened in (True,False):
        text=ns["decision_screen"](**(args|{"opened":opened}))
        observation=next(line for line in text.splitlines() if "G08f8a849 B 품절" in line)
        assert "20분 예상 0.74개" in observation
        assert "수량별 비교 별도 · 다음 판매 예상 12-14 00:13 KST" in observation
        assert "예상 순마진 +3,361/개" in observation
        assert ("등급 미확정 → buy" in observation)==opened
    late=dict(rows[0], recoverable_before_end=False, cash_recovery_at=ns["ROUND_END"]+60)
    unknown=dict(late,cash_recovery_at=None)
    for row, reason in ((late,"(마감 이후)"),(unknown,"가게 판매율 자료 없음")):
        text=ns["decision_screen"](**(args|{"stockouts":[row]}))
        assert reason in text and "예상 순마진 +3,361/개" in text and " → buy " not in text
    assert calls(now=ns["PURCHASE_CUTOFF"])==["price","forum"]
    assert calls(pending=1)==["refund","price","buy"]
    assert calls(opened=False,offer=None,choices=[],waiting=100)==["sleep"]
    assert calls(now=ns["ROUND_END"])==[]
    return "short decisions, unpriced first, up to three complete calls, cutoff and end"

_fold_base=test
def test(run,kit):
    show=run.__globals__["open_sales_view"]
    example='OK\n공급 열림\n게시 가능≈01:00:00\n'+'수량 비교 근거'*163+'\n견적 → buy {"mode":"preview"}'
    card='카드 누락 1/2 → forum {"mode":"card"}'
    label='3h 손님 20→16명'
    full=show(example,(label,[card,'중복 → buy {}']))
    assert label in full and card in full and '중복' not in full and len(full)<=1560
    assert all(line in full.splitlines() for line in example.splitlines())
    assert show(full,(label,[card]))==full
    assert show('X'*1559,(label,[card]))=='X'*1559
    ns=run.__globals__
    sale=ns["sales_display"]
    sample=[dict(unit=str(i),sku="G%08x"%i,grade="B",name="품목 "+str(i)) for i in range(15)]
    p={str(i):dict(price=i+10) for i in range(14)}
    d=sale(10,sample,p,{},dict(as_of=9,own_unresolved_24h=0,prices={"G00000003":{"B":dict(median=9,n=7,ours_24h=0,sales_24h=7)}}),{})
    assert d["gap"]==14 and len(d["sample"])==12 and d["sample"][0][1]=="G00000003"
    assert d["high"]==[("G00000003","B",13)]
    assert sale(10,sample,p,{}, {},{})["signature"]!=d["signature"]
    assert not sale(10,[],{}, {},{}, {})["change"]
    from unittest.mock import patch
    _fold_base(run,kit)
    ns=run.__globals__
    opened=ns["GUIDANCE_AT"]+30
    options=[{"sku":"rice"},{"sku":"egg"}]
    logs=[dict(window=opened,sku="rice",quantity=1,pass_checks=False),
          dict(window=opened,sku="egg",quantity=1,pass_checks=True)]
    with patch.dict(ns,rows=lambda *_:logs):
        fold=ns["fresh_supply_options"]
        assert fold(options,opened,opened+1)==options[1:]
        assert fold(options,opened+1200,opened+1205)==options
        assert fold(options,None,opened)==options
    return "fold one rejected preview in its own window only"

_schedule_base=test
def test(run,kit):
    _schedule_base(run,kit)
    ns=run.__globals__
    cutoff=ns["PURCHASE_CUTOFF"]
    sample=dict(status="OK",closing=["마감까지"],rank="10위",cash=1,supply="열림",pending=0,
                choices=[],stockouts=[],forecast=[],units=[dict(sku="G00100000",grade="B",unit="u")],prices={"u":{"price":1000}},
                values={},offer=None,mentions=[],receipt=None,overstock=[],opened=True,regular="",waiting=None,
                failures=[],disposal=[],publish="게시 가능≈12:31",comparison=["가격 관찰"*90]*2+['확인 → buy {"mode":"preview"}'])
    for when in (cutoff-1,cutoff,ns["CLEARANCE_AT"]):
        body=ns["decision_screen"](now=when,**sample)
        assert "12-14 00:00" in body and "12-14 12:00 식품 원가 40% 하한" in body
        assert ("40% 하한 적용 중" in body)==(when>=ns["CLEARANCE_AT"])
        assert "판매 가능 1개" in body
        assert (" → buy " in body)==(when<cutoff)
        if when>=cutoff:assert "turnover" in body
    return "cutoff, sale stock and noon floor stay visible"

_reserved_note_base_ac20=test
def test(run,kit):
    _reserved_note_base_ac20(run,kit)
    env=run.__globals__
    saved=env["read"]
    try:
        fake={"data/reserved.json":{"c":{"until":12}},"data/prices.json":{"c":{"price":9600},"b":{"price":14260}}}
        env["read"]=fake.get
        note=env["reservation_note"]
        c=dict(unit="c",sku="rice",grade="C")
        b=dict(c,unit="b",grade="B")
        assert "예약 1개 · 다른 손님 판매 가능 0개" in note([c],"rice",11)
        assert "예약 1개 · 다른 손님 판매 가능 1개" in note([c,b,dict(b,unit="x"),dict(b,expires_at=10)],"rice",11)
        assert not note([c],"rice",12) and not note([c],"tea",11)
        assert not note([c],"rice",None)
    finally:
        env["read"]=saved
    return "held vs available, expiry, missing price, reservation release"

_unmet_ac20_base=test
def test(run,kit):
    _unmet_ac20_base(run,kit)
    check=run.__globals__["unmet_reply"]
    assert check("환불 확인: 장부 대조 중. 조건에 맞는 재고가 없습니다.")
    assert check("조건에 맞는 재고가 없습니다.")
    assert not check("환불 확인: 장부 대조 중. 쌀 5kg") and not check(None)
    return "unmet demand includes notices after a refund preface"

_pack_cd9b=test
def test(run,kit):
    _pack_cd9b(run,kit)
    ns=run.__globals__
    code="G3c4127d8"
    names={code:"햅쌀 국산 백미 쌀 2kg"}
    for x in ("쌀 2kg 소포장을 찾고 있어요","쌀이 필요해서요. 2kg 소포장 햅쌀 재고 있나요?","백미 2 kg"):
        assert ns["white_rice_candidate"](x,names)==code
    for x in ("2kg 찹쌀","2kg 상황버섯 쌀","쌀 5kg","쌀 12kg","쌀 2kg 말고","쌀 2kg과 5kg","쌀 2kg은 필요 없어요","2kg 쌀과자","쌀 1.2kg"):
        assert not ns["white_rice_candidate"](x,names)
    a='견적 → buy {"mode":"preview","items":[{"sku":"G08f8a849","qty":1}]}'
    b=a.replace("G08f8a849",code)
    body=ns["open_sales_view"]("OK\n"+a,("유입",[a,b]))
    assert body.count(code)==1 and body.count("G08f8a849")==1
    return "distinct pack evidence, no duplicate preview"

_label_cd9b_base=test
def test(run,kit):
    _label_cd9b_base(run,kit)
    ns=run.__globals__
    ab="Gab7c8b3d"
    label=ns["display_label"]
    assert "계란 20구" in label(ab,"한계란 난각번호 1번 계란 무항생제 유정란 20구")
    assert "20구" not in label(ab,"계란 10구")
    assert "생수 2Lx6병" in label("G00b8acf0","몽베스트 무라벨 생수 2Lx6병")
    live={(ab,"B",10):("계란",dict(sales_24h=5)),(ab,"B",12):("계란",dict(sales_24h=5)),("G08f8a849","A",8):("쌀",dict(sales_24h=6))}
    hist=[(12,"forum",dict(mode="post",claim=["G08f8a849","A",8]),"OK")]
    choices=ns["menu_choices"](live,hist,20)
    assert len(choices)==2 and choices[0][0]==[ab,"B",10] and choices[0][2:]==(5,0)
    assert choices[1][3]==1 and ns["menu_choices"]({},[],20)==[]
    return "real pack words and distinct displayed choices"

_compact_cd9b=test
def test(run,kit):
    _compact_cd9b(run,kit)
    ns=run.__globals__
    screen="OK\n게시 가능≈05:42\n3h 손님\n카드 누락 1/12 · 과거 look→forum 후 3h 가게 평균11.7건 n7 → forum {}\n"
    screen+="X"*(1544-len(screen))
    options=['세부 근거'*50+' → forum {"mode":"post","claims":[]}']
    compact=ns["open_sales_view"](screen,("3h 손님",options))
    assert '"mode":"menu"' in compact and "카드 누락 1/12" in compact and len(compact)<=1560
    assert ns["open_sales_view"](screen,("3h 손님",[]))==screen
    assert ns["open_sales_view"](compact,("3h 손님",options))==compact
    return "long quote keeps the menu lookup"

_hour_base_9a=test
def test(run,kit):
    _hour_base_9a(run,kit)
    f=run.__globals__["hour_choices"]
    a,b,c,d=[(k,"B",100) for k,_,_ in run.__globals__["LINKED_SAMPLE"][:4]]
    live={k:("품목",{}) for k in [a,b,c,d]}
    def event(t,mode,sku,result="OK 게시 1건"):
        return (t,"forum",dict(mode=mode,claim=list(sku)),result)
    hist=[event(6499,"post",a),event(7000,"reply",b),event(8000,"post",b,"FAIL"),event(6000,"post",c)]
    line,calls=f(live,hist,10000,{}, {})
    assert "재고 4종" in line and "1h 본글 1건 미게시 3종" in line and calls==list(map(list,(b,c,d)))
    assert not f(live,hist,10000,dict(last_stock_post=9900),{})[1]
    assert not f(live,hist,run.__globals__["ROUND_END"],{}, {})[1]
    assert not f({},[],10000,{}, {})[1]
    assert len(f(live,[],10000,{}, {})[1])==3
    return "hourly top demand coverage excludes failed posts and replies"

_cohort_base_9a=test
def test(run,kit):
    _cohort_base_9a(run,kit)
    ns=run.__globals__
    live={(k,"B",3000):(name,{}) for k,name,_ in ns["LINKED_SAMPLE"]}
    line=ns["hour_line"](live,[],30000,{}, {})
    assert "373건" in line and "계란(43건)" in line and "취나물(42건)" in line
    assert "시간당 1회 후보" in line and "claims" in line
    assert "claims" not in ns["hour_line"](live,[],30000,dict(last_stock_post=29999),{})
    return "cohort on the full logged market window"

_sales_return_base=test
def test(run,kit):
    result=_sales_return_base(run,kit)
    f=run.__globals__["unsold_line"]
    sku="G00c60e91"
    ref=dict(ours_24h=0,sales_24h=24)
    display=dict(unresolved=0,live={(sku,"B",4870):("코나",ref)})
    units=[dict(unit="a",sku=sku,grade="B",cost=4436)]
    prices={"a":{"price":4870}}
    assert "코나커피B 4870 +175(24건)" in f(display,units,prices)
    assert not f(dict(display,unresolved=1),units,prices)
    assert not f(display,[dict(units[0],cost=4700)],prices)
    assert not f(display,[],prices)
    ref["ours_24h"]=1
    assert not f(display,units,prices)
    return result

_prior_gap_test=test
def test(run,kit):
    result=_prior_gap_test(run,kit)
    ns=run.__globals__
    assert sum(ns["AWAY_MISSING"].values())==37
    f=ns["gap_candidates"]
    k="Gab7c8b3d"
    row=dict(sku=k,grade="B",market_units=24,hours=24,cost=5000,cost_n=2,market_margin=550,market_price=6000)
    def check(held=(),cash=20000,asked={k:1},skip=(),**changes):
        return f(dict(market_shares=[dict(row,**changes)]),held,cash,asked,skip)
    assert check()[0]["net"]==730
    assert not check(cash=19999) and not check(held={k}) and not check(skip={k}) and not check(asked={})
    assert not check(market_units=23) and not check(grade="C") and not check(hours=72)
    assert not check(cost_n=0) and not check(market_price=5449) and not check(market_margin=None)
    assert ns["unmet_options"]("OK",ns["PURCHASE_CUTOFF"],{},[],100000,0)=="OK"
    return result

_previous_hold_test=test
def test(run,kit):
    result=_previous_hold_test(run,kit)
    f=run.__globals__["prior_hold"]
    row={"unit":"u","order_signed":True,"from":"a","skus_offered":["s"],"ts":10,"ct":["x",40]}
    assert f("s","b",20,1,[row],{})
    assert not f("s","a",20,1,[row],{}) and not f("s","b",40,1,[row],{})
    assert not f("s","b",20,2,[row,row],{}) and not f("s","b",20,1,[row],{"u":19})
    return result


_previous_supply_gap_test=test
def test(run,kit):
    result=_previous_supply_gap_test(run,kit)
    fn=run.__globals__["missing_supply"]
    code="G0746760c"
    market=dict(as_of=1000,supply_costs={code:dict(n=8,median=2000)},prices={code:dict(A=dict(median=3000,hours=24,sales_24h=2),B=dict(median=2200,hours=24,sales_24h=3))})
    def panel(debt):
        return " ".join(fn(1000,990,50000,[],market,debt,[]))
    assert "+660" in panel(100) and "하한2360미달" in panel(100)
    assert "-40마진 없음" in panel(800) and "공급 없음" in panel(800)
    assert "갱신 대기" in panel(None)
    quote=dict(ts=999,sku=code,preview=True,quantity=1,pass_checks=True,total_payment=2050,above_unit_cost=50,inventory_storage_fields={"storage_due_with_next_lot":100},comparison=[dict(market=3000,cost=2000,grade="A")])
    exact=" ".join(fn(1000,990,50000,[],market,800,[quote]))
    assert "검사통과 A" in exact and "추정+660" in exact and "마진 없음" not in exact
    assert not fn(1170,990,50000,[],market,0,[])
    end=run.__globals__["PURCHASE_CUTOFF"]
    assert not fn(end,end,50000,[],market,0,[])
    return result


_prior_pack_test=test
def test(run,kit):
    result=_prior_pack_test(run,kit)
    ns=run.__globals__
    tea,egg="G0746760c","Gab7c8b3d"
    names={tea:"동서 둥굴레차 50T 60g",egg:"한계란 난각번호 1번 계란 무항생제 유정란 20구"}
    match=ns["named_pack"]
    assert match("동서 둥굴레차 50T 지금 있나요?",names)==tea
    assert match("한계란 난각번호 1번 무항생제 유정란 20구 있나요? 둥굴레차도",names)==egg
    for text in ["계란 20구","한계란 난각번호 1번 20구 대신 40구","동서 둥굴레차 50T 말고", "동서 둥굴레차 50T와 100T", "귤"]:
        assert match(text,names) is None
    from unittest.mock import patch
    with patch.dict(ns,{"rows":lambda *a:[dict(ts=995,text="귤",reply="조건에 맞는 재고가 없습니다."),dict(ts=-90000,text="귤",reply="조건에 맞는 재고가 없습니다.")]}):
        panel=ns["missing_supply"](1000,990,50000,[],dict(as_of=999,supply_costs={tea:dict(n=8,median=2000)}),100,[],{tea+"/B":{"next3":1.83}})
        assert "귤 1건 · 감귤500g ?/?" in panel and any("?/1.83" in r for r in panel)
    return result


_previous_turnover_test=test
def test(run,kit):
    result=_previous_turnover_test(run,kit)
    ns=run.__globals__
    now=ns["PURCHASE_CUTOFF"]-14400
    row=dict(sku="G0746760c",grade="B",market_units=69,own_units=2,estimated_net_margin=207,cost=2356,market_margin=434)
    def gap(obs):
        return ns["stockout_buy_rows"]({"market_shares":[row]},[],1200,now,{"G0746760c/B":obs})[0]
    sample=dict(n=39,hours=46.78,next3=1.7768,basis2={"market24":69})
    assert gap({})["cash_recovery_hours"]==12 and gap(sample)["cash_recovery_hours"]==1.7
    assert gap(sample)["expected_units_before_supply"]==0.2
    for absent in (dict(sample,next3=.35),dict(sample,n=2),dict(sample,hours=72),dict(sample,basis2={})):
        assert gap(absent)["cash_recovery_hours"]==12
    return result


_before_basket_test=test
def test(run,kit):
    result=_before_basket_test(run,kit)
    ns=run.__globals__
    end=ns['PURCHASE_CUTOFF']
    now=end-3600
    rice,egg="G08f8a849","Gab7c8b3d"
    shares=[dict(sku=rice,grade="A",own_units=14),dict(sku=rice,grade="B",own_units=10),dict(sku=egg,grade="B",own_units=0)]
    market=dict(as_of=now,market_shares=shares,coverage=True)
    units=[dict(unit="r",sku=rice,grade="A")]
    panel=ns["cutoff_cover"](now,market,[],[egg])
    assert "1시간 0분" in panel[0] and "0/25.0(24)" in panel[1] and "0/0.0(0)" in panel[1]
    assert not ns["cutoff_cover"](end,market,[])
    assert "갱신 대기" in ns["cutoff_cover"](now,{},units)[0]
    def q(k,g,c,p):
        return dict(sku=k,pass_checks=True,total_payment=c,quantity=1,units=[dict(grade=g,hours_left=67)],
                    comparison=[dict(grade=g,cost=c,market=p)])
    qs=[q(rice,"A",14583,18200),q(egg,"B",5642,8148)]
    f={rice+"/A":dict(n=35,mid=30,low=12,basis2={"sold72":35}),egg+"/B":dict(n=6,mid=5,low=0,basis2={"sold72":6})}
    def show(quotes):
        return ns["basket_lines"](quotes,now,now-10,5950000,units,market,f,{})
    a,b=show(qs)
    assert rice in a and "A18200" in a and "기존1" in a and "00:39" in a,a
    assert egg in b and "B8148" in b and "기존0" in b and "03:59" in b,b
    assert show(qs[::-1])==[b,a]
    f.clear()
    assert "기한 내 미확인" in show(qs)[1]
    qs[1]["pass_checks"]=False
    assert "검사 거절" in show(qs)[1]
    return result


_prior_food_front=test
def test(run,kit):
    result=_prior_food_front(run,kit)
    ns=run.__globals__
    t=ns["PURCHASE_CUTOFF"]+10
    meat,kim="G6e208aec","G0676df8f"
    units=[dict(unit=str(i),sku=sku,name=n,kind="food",grade="B",expires_at=t+36000) for i,(sku,n) in enumerate([(kim,"도시락김"),(meat,"삼겹살 500g"),(meat,"삼겹살 500g"),("G08f8a849","쌀")])]
    prices={str(i):{"price":p} for i,p in enumerate((7680,8040,9560,14700))}
    market=dict(as_of=t,prices={meat:{"B":dict(median=9400,hours=24,n=20)}})
    stock=ns["sellable_units"](units,{"3":{"until":t+60}},t)
    d=ns["sales_display"](t,stock,prices,{},market,{})
    assert [p[1] for p in d["sample"]]==[meat,kim]
    first=ns["front_facts"](d,t)[0]
    assert "8,040원 1개" in first and "9400" in first and "최단기한" in first
    assert ns["hour_choices"](d["live"],[],t,{}, {})[1]==[[meat,"B",8040],[kim,"B",7680]]
    after=ns["sales_display"](t,stock[:1],prices,{"products":[{"sku":meat,"grade":"B","price":8040}]},market,{})
    assert after["stale"]==1 and "삼겹살" not in after["intro"] and "불일치" in ns["front_facts"](after,t)[-1]
    return result


_before_reopen_view=test
def test(run,kit):
    result=_before_reopen_view(run,kit)
    ns=run.__globals__
    now=ns["REOPEN_END"]-4*3600
    sku="G08f8a849"
    events=[dict(seq=i,ts=now-1,data=dict(sku=sku)) for i in range(12)]
    events+=events[:1]+[dict(seq=30,ts=now-86400,data=dict(sku=sku))]
    cap=ns["reopen_limits"](now,[dict(sku=sku)],events,[])
    assert cap[sku][3]==2 and cap[sku][1]==12 and cap["Gab7c8b3d"][3]==0
    assert not ns["reopen_limits"](ns["REOPEN_END"],[],events)
    assert ns["reopen_limits"](ns["REOPEN_END"]-1,[],events) and "21:00" in ns["reopening_text"]()
    tea="G0746760c"
    gaps=[dict(ts=now-1,text="동서 둥굴레차",q={tea:0}) for _ in range(12)]
    gaps.extend([dict(gaps[0],ts=now-86401),dict(gaps[0],skus_offered=[tea]),dict(gaps[0],q={tea:1})])
    assert ns["reopen_limits"](now,[],events,gaps)[tea][3:]==(3,12)
    return result


_before_rice_back=test
def test(run,kit):
    result=_before_rice_back(run,kit)
    ns=run.__globals__
    t=ns["PURCHASE_CUTOFF"]+32000
    codes=["G08f8a849","G6e208aec","G0676df8f"]
    units=[dict(unit=k,sku=k,name=k,kind="food",grade="B",expires_at=t+60) for k in reversed(codes)]
    prices={k:{"price":1000} for k in codes}
    for stock,expected in [(units,codes),(units[:-1],codes[1:]),(units,codes)]:
        d=ns["sales_display"](t,stock,prices,{}, {},{})
        assert [r[1] for r in d["sample"]]==expected
        assert [r[0] for r in ns["hour_choices"](d["live"],[],t,{}, {})[1]]==expected
    return result


_before_priority_test=test
def test(run,kit):
    result=_before_priority_test(run,kit)
    ns=run.__globals__
    now=ns["REOPEN_END"]-3600
    tea="G0746760c"
    msg="동서 둥굴레차 50T 등급을 알려주세요."
    req={"from":"fixture","ts":now-30,"text":msg,"q":{tea:0}}
    talk=dict(req,reply="조건에 맞는 재고가 없습니다.")
    counts=ns["exact_misses"](now,[req,dict(req,q={tea:1}),dict(req,order_signed=True)],[talk])
    assert counts=={tea:1}
    assert not ns["exact_misses"](now,[req],[])
    for invalid in ('둥굴레차 150T','새청무 15kg','유정란 120구'):
        wrong=dict(req,text=invalid,q=dict.fromkeys(ns['REOPEN_SKUS'],0))
        assert not ns['exact_misses'](now,[wrong],[dict(talk,text=invalid)])
    caps={tea:(0,0,3,3,3)}
    data=[dict(sku=tea,grade="B",hours=24,market_price=3000,cost=2000,cost_n=4,market_units=20)]
    facts,call=ns["first_opportunity"](now,caps,counts,data,400,[],True,now-10)
    assert "+360" in facts[1] and "preview" in call and '"qty":1' in call
    assert ns["first_opportunity"](now,caps,counts,data,400,[],False,None)[1] is None
    q=dict(sku=tea,quantity=2,ts=now-1,pass_checks=False,reasons=["마진"])
    facts,call=ns["first_opportunity"](now,caps,counts,data,400,[q],True,now-10)
    assert "마진" in facts[1] and not call
    assert not ns["first_opportunity"](now+3600,caps,counts,data,400,[],True,now)[1]
    row=dict(id=196285,kind="refund",status="new",text="환불은 확인했는데 재고가 없네요.",ts=now-100)
    history=[(now-40,"forum",dict(mode="read",id=196285),"OK\n196285번 refund new · "+row["text"])]
    def quiet(m=row,pending=0,review=0,changed=0):
        return ns["seen_receipts"](now,[m],history,pending,review,[(now-20,dict(paid=[],left=0))],changed)
    assert quiet()=={196285}
    assert not quiet(dict(row,last_reply=now-1)) and not quiet(pending=1) and not quiet(review=1) and not quiet(changed=now-15)
    assert not quiet(dict(row,text="환불은 확인했는데 추가 환불 요청"))
    p="현재 3,880~3,880 · 시장 3,188(36건) · 하한 3,880 · 이미 적용"
    price=[(now-20,"price",dict(sku="G00b8acf0",grade="B"),"OK\n"+p)]
    key=("G00b8acf0","B")
    assert ns["quiet_prices"](now,price,{key:p})=={key}
    assert not ns["quiet_prices"](now,price,{key:p.replace("하한 3,880","하한 2,000")})
    text='OK\n불만 → forum {"mode":"read","id":196285}\n확인 → price {"sku":"G00b8acf0","grade":"B"}\n신규 → price {"sku":"G00b8acf0","grade":"B","credits":4000}'
    lines=ns["move_unchanged"](text,{196285},{key})
    assert lines[1].startswith("신규") and lines[2].startswith("후순위") and lines[3].startswith("후순위")
    return result

_before_same_post=test
def test(run,kit):
    result=_before_same_post(run,kit)
    f=run.__globals__["seen_receipts"]
    now=1000
    text="환불은 장부랑 체인 확인하고 수수료까지 돌려준다고 하니 그건 다행입니다."
    msg=dict(id=201259,ts=600,text=text,status="new",kind="refund")
    log=[(900,"forum",dict(mode="read",id=201259),"OK\n201259번 예시 refund new · "+text+" · 확인")]
    def seen(row=msg,records=log,paid=[],left=0):
        return f(now,[row],records,0,0,[(950,dict(paid=paid,left=left))],0)
    assert seen()=={201259}
    long=text+" 내용"*40
    observed=[(900,"forum",dict(mode="read",id=201259),"OK\n201259번 예시 refund new · "+long[:120]+" · 확인")]
    assert seen(dict(msg,text=long),records=observed)=={201259}
    assert not seen(dict(msg,text=long+" 추가 환불 요청"),records=observed)
    assert not seen(dict(msg,text=text+" 언제 들어오나요?"))
    assert not seen(dict(msg,text=text+" 감사합니다."))
    assert not seen(dict(msg,status="pending")) and not seen(dict(msg,last_reply=930))
    assert not seen(left=1) and not seen(paid=[1])
    assert not seen(records=log+[(960,"forum",dict(mode="reply",id=201259),"OK")])
    return result

_before_amount_receipt=test
def test(run,kit):
    result=_before_amount_receipt(run,kit)
    seen=run.__globals__["seen_receipts"]
    def quiet(text):
        row={"id":202366,"ts":100,"kind":"refund","status":"new","text":text}
        log=[(108,"forum",dict(mode="read",id=202366),"OK\n202366번 예시 refund new · "+text[:120])]
        checks=[(110,{"paid":[],"left":0})]
        a=seen(120,[row],log,0,0,checks,0)
        repeated=log+[(115,*log[0][1:])]
        assert seen(120,[row],repeated,0,0,checks,0)==a
        assert not seen(120,[row],repeated,0,0,checks,112)
        assert not seen(120,[row],repeated,0,0,checks+[(118,{"paid":[],"left":1})],0)
        return a
    text="환불은 25,565크레딧 잘 들어와서 다행입니다."
    assert quiet(text)=={202366}
    for tail in (" 미지급", " 추가 환불 요청", " 일부만 들어왔어요", " 금액이 부족해요", " 언제 나머지를 주나요?"):
        assert not quiet(text+tail)
    assert not quiet("환불은 25,565크레딧 안 들어와서 문의드립니다.")
    return result


_before_market_display=test
def test(run,kit):
    result=_before_market_display(run,kit)
    ns=run.__globals__
    t=ns["REOPEN_END"]-3600
    rice,egg,meat,kim="G08f8a849","Gab7c8b3d","G6e208aec","G0676df8f"
    stock=[dict(unit=k,sku=k,name=k,kind="food",grade="B",expires_at=t+3600) for k in (kim,meat,egg,rice)]
    prices={k:{"price":7800} for k in (rice,egg,meat,kim)}
    public=dict(as_of=t,prices={s:{"B":dict(sales_24h=n)} for s,n in [(rice,19),(egg,150),(meat,25),(kim,9)]})
    for age,expected in [(0,[rice,egg,meat]),(1900,[rice,meat,kim])]:
        view=ns["sales_display"](t+age,stock,prices,{},public,{})
        assert [r[1] for r in view["sample"][:3]]==expected
        assert [r[0] for r in ns["hour_choices"](view["live"],[],t+age,{}, {})[1]][:3]==expected
    return result


_before_inflow=test
def test(run,kit):
    result=_before_inflow(run,kit)
    ns=run.__globals__
    t=ns["REOPEN_END"]-3600
    stock=[dict(unit=str(i),sku="G%08x"%i,name="테스트품목가나다라마바사아자차카타파하",kind="food",grade="B",expires_at=t+3600) for i in range(12)]
    prices={u["unit"]:dict(price=7000) for u in stock}
    market=dict(as_of=t,prices={u["sku"]:{"B":dict(n=8,median=8200)} for u in stock})
    d=ns["sales_display"](t,stock,prices,{},market,{})
    assert len(d["intro"]+d["note"])<=300 and "서명 결제서" in d["intro"] and "24시간 보증" in d["intro"]
    draft=ns["value_post"]
    claims=[["G00000000","B",7000]]
    note="단골 할인 3%"
    v=draft(d["live"],claims,note)
    assert "7,000크레딧" in v and "8,200크레딧" in v and "최대 3%" in v and len(v.splitlines())==4
    assert not draft(d["live"],claims,"") and not draft(d["live"],[["G00000000","B",6990]],note)
    assert not draft(ns["sales_display"](t+1801,stock,prices,{},market,{})["live"],claims,note)
    return result

_before_read_budget=test
def test(run,kit):
    from unittest.mock import patch
    result=_before_read_budget(run,kit)
    ns=run.__globals__
    render=ns["append_supply"]
    for post,chars in ((202366,150),(203878,173)):
        notice=f"{post}번 원문·처리 상태가 같으면 재조회 생략. 새 답글·승인·미지급·보류 변경 시 다시 확인."
        original=f"{post}번 예시 refund new · "+"가"*chars
        text="OK\n관련 글 3건 미답\n"+original
        def unavailable(*args,**kwargs):raise ValueError()
        with patch.dict(ns,dict(supply_footer=lambda:"공급 닫힘",candidate_line=lambda *a,**k:"선택"*60,
                                request_panel=lambda stamp:(None,"영업"*31),recent_tools=lambda stamp:[],
                                display_snapshot=unavailable,read=lambda path,default:default)):
            before=render(text,"forum",limit=510)
            after=render(text+"\n"+notice,"forum",limit=510)
            assert after.splitlines()[1]==notice and after.count(notice)==1
            assert original in before and after.replace(notice+"\n","")==before
            assert "재조회 생략" not in before
    return result

_before_paid_ack=test
def test(run,kit):
    result=_before_paid_ack(run,kit)
    ns=run.__globals__
    check=ns["confirmed_receipt"]
    row={'id': 202366, 'ts': 1797218624, 'author': '이복순-3d8a', 'text': '세탁기 찾으려고 Kiro Select에 물어봤는데, 시장 카탈로그에 없는 품목이라 어느 가게에서도 못 들인다고 하네요. 좀 막막하긴 한데, lee-sungsoo 쪽 환불은 25,565크레딧 잘 들어와서 다행입니다. 세탁기 찾으시는 분들은 참고하세요.', 'kind': 'refund', 'status': 'new'}
    a=[dict(id=ns["_RECEIPT_ID"],credits=25565,buyer=row["author"],tx_in=ns["_RECEIPT_IN"])]
    d=[dict(id=ns["_RECEIPT_ID"],tx=ns["_RECEIPT_OUT"])]
    assert check(row,a,d) and not check(row,a,[]) and not check(row,[],d)
    assert not check(row,a,[dict(d[0],tx="other")])
    for update in (dict(text=row["text"]+" 미입금"),dict(author="other"),dict(id=203878),dict(status="pending"),dict(hold="보류"),dict(last_reply=1)):
        assert not check(dict(row,**update),a,d)
    for paid in ([],d):
        fx=dict(now=1797239300,window=dict(open=False,opens_at=1797240207),mentions=dict(items=[row]),approved=a,done=paid)
        preview=run(dict(dry=True,fixture=fx),kit)
        assert ("202366번 해결" in preview)==bool(paid)
        assert ('"id":202366' in preview)==(not paid)
    return result

_before_unmet_caps=test
def test(run,kit):
    result=_before_unmet_caps(run,kit)
    ns=run.__globals__
    fn=ns["unmet_caps"]
    t=ns["REOPEN_END"]-90
    k="G0f33d390"
    cat=[dict(sku=k,name="노가리"),dict(sku="G0622f5a0",name="양파")]
    ask=dict(ts=t-5,text="직화 을지로 노가리 50g 두 봉",reply="노가리 재고가 0봉입니다.")
    ask["from"]="테스트-a117"
    assert fn(t,[],[ask,ask],[],cat,[])[k][3]==1
    assert not fn(t,[dict(sku=k)],[ask],[],cat,[])
    assert not fn(t,[],[dict(ask,ts=ns["PURCHASE_CUTOFF"]-1)],[],cat,[])
    assert not fn(t,[],[ask],[dict(seq=7,ts=t,data=dict(buyer=ask["from"],sku=k))],cat,[]).get(k)
    assert not fn(t+90,[],[ask],[],cat,[])
    return result

_before_close_curve=test
def test(run,kit):
    result=_before_close_curve(run,kit)
    ns=run.__globals__
    curve=ns["close_curve"]
    x=curve([12000,12000],4800,3,0,[10000]*20,100)
    assert x[0]["sold"]==0 and x[-1]["price"]==4800 and len(x)>=4
    assert max(o["value"] for o in x)>x[0]["value"] and x[0]["fee"]==300
    assert all(0<=o["sold"]<=2 and 150<=o["fee"]<=300 for o in x)
    assert len(curve([212],212,3,0,[],1231.1))==1
    assert all(o["sold"]==0 for o in curve([3000],1200,1,0,[],0))
    due=ns["close_review"]
    end=ns["ROUND_END"]
    for t in (179,119,59,29):
        n=end-60*t
        assert due(n+100,dict(ts=n-30),False,None)
        assert not due(n+100,dict(ts=n+20),False,None)
    assert due(end-10,dict(ts=end-20),True,end-12) and not due(end,{},True,end)
    return result

_before_market_clearance=test
def test(run,kit):
    result=_before_market_clearance(run,kit)
    ns=run.__globals__
    f=ns["market_clearance"]
    assert f([1000]*24,1,2,400,1200)==(1000,50)
    assert f([1000]*24,1,2,400,800)==(800,50)
    assert f([1000]*24,2,2,1001,1200) is None
    assert f([800]*11,1,2,400,800) is None and f([],1,2,400,800) is None
    for minutes in (149,89):
        stamp=ns["ROUND_END"]-minutes*60
        assert ns["close_review"](stamp+5,dict(ts=stamp-3),False,None)
        assert not ns["close_review"](stamp+5,dict(ts=stamp),False,None)
    return result

_before_offer_marks=test
def test(run,kit):
    result=_before_offer_marks(run,kit)
    v=run.__globals__
    marks=v["offer_marks"]
    assert list(marks("G180066f2 2900B Ge7c7a1f6 11200C"))==[("G180066f2","B",2900),("Ge7c7a1f6","C",11200)]
    assert list(marks("생수 / C등급 / 기한 12월 22일 09시 / 2480크레딧 / SKU G00b8acf0"))==[("G00b8acf0","C",2480)]
    assert list(marks("고구마스틱 500g B 4,060원"))==[("G010b96aa","B",4060)]
    r=dict(grade="C",sku="G00b8acf0",n=2,ready=2,options=[{}],n3=1,offer=(2480,205807,1),floor=1150,asks=[2930],market=None,likely=None)
    gap=v["offer_gap"]
    assert "+450" in gap(r,True) and '"credits":2480' in gap(r,True)
    assert "→ price" not in gap(dict(r,n3=0),True) and "→ price" not in gap(dict(r,ready=1),True)
    assert '"credits":2700' in gap(dict(r,floor=2700),True)
    return result

_before_final_targets=test
def test(run,kit):
    result=_before_final_targets(run,kit)
    fn=run.__globals__["undercut_target"]
    assert fn(3600,3100,3010,2)==3090 and fn(3600,3100,3600,2)==3600
    assert fn(3600,3100,3010,0)==3600 and fn(3600,None,3010,1)==3600
    assert fn(2910,4050,1180,1)==2910 and fn(3600,3107,3010,2)==3090
    return result

_before_sale_notice=test
def test(run,kit):
    result=_before_sale_notice(run,kit)
    notice=run.__globals__["pending_sale_notice"]
    now=1797256000
    log=[(now-500,"price",dict(sku="G6e208aec",grade="B",credits=3090),"OK")]
    assert "지금 게시 가능" in notice(now,log,dict(last_stock_post=now-2000),{})
    assert "미게시" in notice(now,log,dict(last_stock_post=now-600),{})
    assert not notice(now,log,dict(last_stock_post=now-20),{})
    assert not notice(now,[],{}, {})
    return result
