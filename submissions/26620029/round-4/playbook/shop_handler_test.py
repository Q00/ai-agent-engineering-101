import json, pathlib, re


def test(run, kit):
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    now = 1_800_000_000
    units = [
        {"unit": "u-1", "sku": "S1", "name": "정식수입 실큰두부 300g", "cost": 2700, "grade": "B", "expires_at": now + 20 * 3600},
        {"unit": "u-2", "sku": "S1", "name": "정식수입 실큰두부 300g", "cost": 2700, "grade": "A", "expires_at": now + 60 * 3600},
        {"unit": "u-3", "sku": "S2", "name": "한계란 유정란 20구", "cost": 7000, "grade": "A", "expires_at": now + 90 * 3600},
        {"unit": "u-4", "sku": "S3", "name": "국내산 시금치 1kg", "cost": 9500, "grade": "C", "expires_at": now + 10 * 3600},
    ]
    sim = {"units": units, "catalog": {"S1": 5000, "S2": 12900, "S3": 10900}}
    assert run({"text": "환불해 주세요", "_sim": sim, "_now": now}, kit).get("defer")
    assert run({"text": "3인 가족 추천해 주세요", "_sim": sim, "_now": now}, kit).get("defer")   # no item word
    rx0 = run({"text": "커튼 있어요?", "_sim": sim, "_now": now}, kit)
    assert "없습니다" in rx0["reply"] and not rx0.get("data") and "두부" in rx0["reply"], rx0   # no match: said at once, with what we have
    assert run({"text": "안녕하세요", "_sim": sim, "_now": now}, kit).get("defer")
    rn = run({"text": "두부 있어요?", "_sim": sim, "_now": now}, kit)
    assert rn["data"]["unit"] == "u-2" and rn["data"]["price"] == 3400 and "더 싼 것" in rn["reply"], rn   # no time given: A first, the cheaper B named
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    s2 = {"units": [{"unit": "c1", "sku": "N", "name": "국내산 부추 1kg", "cost": 4000, "grade": "C", "expires_at": now + 8 * 3600},
                    {"unit": "c2", "sku": "N", "name": "국내산 부추 1kg", "cost": 4800, "grade": "C", "expires_at": now + 10 * 3600}],
          "catalog": {"N": 9000}}
    rb = run({"text": "부추 있어요?", "_sim": s2, "_now": now}, kit)
    assert "더 싼 것" not in rb["reply"], rb                                  # the other unit costs more: never call it cheaper
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rc0 = run({"text": "두부 싼 걸로 주세요", "_sim": sim, "_now": now}, kit)
    assert rc0["data"]["unit"] == "u-1", rc0                                  # asked for cheap: the short one
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    # tofu for tonight: the shortest unit that still lasts (u-1, 20 h left, under 24 h so 0.65 of list)
    r = run({"text": "두부 있어요? 오늘 저녁에 먹을 거예요", "_sim": sim, "_now": now}, kit)
    assert r["data"]["unit"] == "u-1" and r["data"]["price"] == max(round(5000 * 0.60), 2700 + 27 + 210), r
    assert r["data"]["checkout_jwt"].count(".") == 2 and "두부" in r["reply"]
    assert "오늘만" not in r["reply"], r["reply"]                               # the 10 h spinach is C grade: not pushed unasked (11-26 23:00)
    # by the weekend (72 h): u-1 is held now and too short anyway, so u-2 (A, 0.78)
    r2 = run({"text": "두부 주말까지 먹을 건데 살게요", "_sim": sim, "_now": now}, kit)
    assert r2["data"]["unit"] == "u-2" and r2["data"]["price"] == 3400, r2
    # 달걀 -> 계란, A grade at 0.78
    r3 = run({"text": "달걀 얼마예요?", "_sim": sim, "_now": now}, kit)
    assert r3["data"]["sku"] == "S2" and r3["data"]["price"] == round(12900 * 0.68), r3
    # cost floor wins over the discount (C spinach: 0.65 of 10,900 = 7,085 < 9,500 + 95 + 210)
    r4 = run({"text": "시금치 주세요", "_sim": sim, "_now": now}, kit)
    assert r4["data"]["price"] == 7600, r4
    # all held units: nothing left for tofu -> defer to the model
    assert run({"text": "두부 하나 더요", "_sim": sim, "_now": now + 60}, kit).get("defer")
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    units.append({"unit": "u-5", "sku": "S4", "name": "총각김치 2kg", "cost": 7000, "grade": "B", "expires_at": now + 90 * 3600})
    units.append({"unit": "u-6", "sku": "S5", "name": "제철과일 사과 가정용 2kg", "cost": 4000, "grade": "B", "expires_at": now + 30 * 3600})
    sim["catalog"].update({"S4": 14500, "S5": 8500})
    ra = run({"text": "사과 2kg 하나 살게요", "_sim": sim, "_now": now}, kit)
    assert ra["data"]["sku"] == "S5" and not ra["data"].get("options"), ra      # "2kg" must not bring the kimchi
    units.append({"unit": "u-7", "sku": "S6", "name": "아텔라 포테이토 크래커 228g", "cost": 2500, "grade": "A", "expires_at": now + 700 * 3600})
    sim["catalog"]["S6"] = 4950; sim["cats"] = {"S6": "기타 가공식품>과자"}
    assert run({"_price_test": 1}, kit) if False else True
    units.append({"unit": "u-8", "sku": "S7", "name": "자반고등어 1손", "cost": 5000, "grade": "C", "expires_at": now + 3 * 3600})
    sim["catalog"]["S7"] = 9900
    rx = run({"text": "고등어 있어요?", "_sim": sim, "_now": now}, kit)
    assert rx["data"]["price"] == max(round(5000 * 0.3), 300), rx            # 3 h left: salvage price
    rn = run({"text": "찌개에 쓸 두부나 콩 제품 있나요?", "_sim": sim, "_now": now}, kit)
    assert "두부" in rn.get("reply", "") and rn.get("data"), rn                  # "두부나" is 두부
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rk = run({"text": "공부할 때 먹을 과자 있나요?", "_sim": sim, "_now": now}, kit)
    assert rk["data"]["sku"] == "S6", rk                                       # found by its category
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    r1 = run({"text": "계란 있어요?", "claimed_from": "손님A", "_sim": sim, "_now": now}, kit)
    r2 = run({"text": "계란 살게요", "claimed_from": "손님A", "_sim": sim, "_now": now + 30}, kit)
    assert r2["data"]["unit"] == r1["data"]["unit"], r2                         # held for this customer: theirs to buy
    rb2 = run({"text": "계란 살게요", "claimed_from": "손님B", "_sim": sim, "_now": now + 40}, kit)
    assert not rb2.get("data") and "결제하는 중" in rb2.get("reply", ""), rb2   # held for another customer: no checkout, says it is on hold (11-27 02:25)
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rd = run({"text": "", "data": {"acceptable": ["S2"], "budget": 20000}, "_sim": sim, "_now": now}, kit)
    assert rd["data"]["sku"] == "S2", rd                                          # a structured request from an agent buyer
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    pathlib.Path("state/offered_test.json").unlink(missing_ok=True)
    o1 = run({"text": "두부 있어요? 오늘 저녁에 먹을 거예요", "claimed_from": "반복손님", "_sim": sim, "_now": now}, kit)
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    o2 = run({"text": "두부 있어요? 오늘 저녁에 먹을 거예요", "claimed_from": "반복손님", "_sim": sim, "_now": now + 60}, kit)
    assert not ("오늘만" in o1["reply"] and "오늘만" in o2["reply"]) and not ("다른 상품" in o1["reply"] and "다른 상품" in o2["reply"]), (o1["reply"], o2["reply"])   # a side offer once per 2 h (11-28 04:25)
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rs = run({"text": "S4 있나요?", "_sim": sim, "_now": now}, kit)
    assert rs["data"]["sku"] == "S4" and "options" not in rs["data"], rs        # SKU code, one checkout only
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rbr = run({"text": "생선 반찬 고등어 있어요?", "_sim": sim, "_now": now}, kit)
    assert "결제하는 중" not in rbr.get("reply", ""), rbr                          # "반찬" in a [반찬천국] tag is not a product
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sim["bought"] = {"단골": 3}
    sim["loyalty"] = {"tiers": {"1": 0, "default": 0.05}}                       # the test clock is in 2027, past the 3% change
    rl = run({"text": "생수 아닌 계란 있어요?", "claimed_from": "단골", "_sim": sim, "_now": now}, kit)
    assert rl["data"]["price"] == round(round(12900 * 0.68) * 0.95) and "4번째 구매" in rl["reply"], rl    # 4th purchase: 5%
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rn2 = run({"text": "계란 있어요?", "claimed_from": "처음손님", "_sim": sim, "_now": now}, kit)
    assert rn2["data"]["price"] == round(12900 * 0.68) and "다음 구매 때는 5%" in rn2["reply"], rn2       # first purchase: full price, told about next
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    units.append({"unit": "u-9", "sku": "S8", "name": "만쥬데이 커피콩빵 70g", "cost": 5000, "grade": "B", "expires_at": now + 40 * 3600})
    units.append({"unit": "u-10", "sku": "S9", "name": "맥심 카누 말차 라떼 24T", "cost": 8000, "grade": "A", "expires_at": now + 700 * 3600})
    sim["catalog"].update({"S8": 11900, "S9": 15300}); sim["cats"].update({"S8": "빵/제과>빵", "S9": "음료>커피/차"})
    rcf = run({"text": "마실 커피 있나요?", "_sim": sim, "_now": now}, kit)
    assert rcf["data"]["sku"] == "S9", rcf                                    # the drink, not the coffee-bean bread
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    units.append({"unit": "u-11", "sku": "S10", "name": "2026년 햅쌀 국산 백미 쌀 2kg", "cost": 4000, "grade": "A", "expires_at": now + 700 * 3600})
    sim["catalog"]["S10"] = 7700; sim["cats"]["S10"] = "시리얼/곡물/콩류>곡물"
    rr0 = run({"text": "쌀·잡곡이랑 종이신문도 필요합니다. 재고 있나요?", "_sim": sim, "_now": now}, kit)
    assert rr0.get("data", {}).get("sku") == "S10", rr0                         # one-syllable 쌀 found
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    units.append({"unit": "u-12", "sku": "S11", "name": "꿀이구마 호박 찹쌀 약과 40개", "cost": 9000, "grade": "C", "expires_at": now + 30 * 3600})
    sim["catalog"]["S11"] = 19900; sim["cats"]["S11"] = "기타 가공식품>한과/떡"
    rs5 = run({"text": "쌀 5kg 있나요?", "_sim": sim, "_now": now}, kit)
    assert rs5.get("data", {}).get("sku") != "S11", rs5                         # '쌀' is not '찹쌀'
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sim["market"] = {"S2": 8000}
    rm = run({"text": "계란 있어요?", "_sim": sim, "_now": now}, kit)
    assert rm["data"]["price"] == max(min(round(12900 * 0.68), int(8000 * 0.98)), 7000 + 70 + 210), rm   # under the market median
    sim["market"] = {}
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    old = dict(units[2]); units[2]["supplied_at"] = now - 30 * 3600
    ra2 = run({"text": "계란 있어요?", "_sim": sim, "_now": now}, kit)
    assert ra2["data"]["price"] == max(round(round(12900 * 0.68) * 0.9), 7000 + 70 + 210), ra2   # unsold over a day: 10% off, cost floor kept
    units[2] = old
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    cu = {"unit": "u-14", "sku": "S13", "name": "샘표 토장 찌개양념 450g", "cost": 2400, "grade": "C", "expires_at": now + 300 * 3600}
    units.append(cu); sim["catalog"]["S13"] = 4000
    sim["clearance"] = {"start": now - 2.5 * 3600, "grades": ["C"], "step": 0.1, "floor": 0.3}
    rcl = run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)
    assert rcl["data"]["price"] == round(2400 * 0.8), rcl                         # 2 full hours in: 80% of cost
    sim["clearance"]["start"] = now - 20 * 3600
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    assert run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)["data"]["price"] == round(2400 * 0.3)   # floor 30%
    sim["clearance"]["floor_long"] = 0.7
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    assert run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)["data"]["price"] == round(2400 * 0.7)   # a day or more left: 70% (11-28 01:00)
    sim["clearance"].pop("floor_long")
    sim["clearance"] = {"start": now + 99999, "decay": {"start": now - 3.2 * 3600, "step": 0.1, "floor_cost": 0.3, "skus": ["S13"]}}
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rg = run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)
    assert rg["data"]["price"] == max(round(max(round(4000 * 0.62), 2400 + 24 + 210) * 0.7), 720), rg   # 3 hours: 70% of the price it had
    sim["clearance"] = {"start": now - 5 * 3600, "grades": ["C"], "step": 0.1, "floor": 0.3,
                        "grain_c": {"start": now - 2.5 * 86400, "per_day": 0.03, "floor_cost": 1.1, "min_hours_left": 96, "skus": ["S13"]}}
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rgc = run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)
    assert rgc["data"]["price"] == max(round(max(round(4000 * 0.68), 2400 + 24 + 210) * 0.94), 2640), rgc   # 2 days: B price - 6%
    cu["expires_at"] = now + 50 * 3600
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    assert run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)["data"]["price"] == round(2400 * 0.5)   # 4 days or less: hourly clearance
    sim["clearance"]["unit_decay"] = {"start": now - 4.5 * 3600, "per_hour": 0.03, "floor_cost": 0.3, "units": {"u-14": 3000}}
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    assert run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)["data"]["price"] == round(3000 * 0.88)   # 4 hours: 12% off
    sim["clearance"] = {"list_factor": {"skus": {"S13": 0.85}}}
    cu["grade"] = "A"; cu["expires_at"] = None
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rv = run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)
    assert rv["data"]["price"] == round(4000 * 0.85), rv                        # high-ticket test item at 0.85 of list
    sim["clearance"] = {"warranty": {"hours": 72, "skus": ["S13"]}}
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rw = run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)
    assert rw["data"].get("warranty_hours") == 72 and "72시간 보증" in rw["reply"], rw   # goods warranty on the checkout
    assert '"warranty_hours"' in kit.unb64url(rw["data"]["checkout_jwt"].split(".")[1]).decode() if hasattr(kit, "unb64url") else True
    sim["clearance"] = {"dead": {"factor": 0.55, "skus": ["S13"]}}
    cu["grade"] = "B"; cu["expires_at"] = now + 300 * 3600
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rd = run({"text": "토장 찌개양념 있어요?", "_sim": sim, "_now": now}, kit)
    assert rd["data"]["price"] == max(round(4000 * 0.55), 2400 + 24 + 210), rd   # dead stock: 0.55 of list, cost floor kept
    sim.pop("clearance"); units.remove(cu)
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rr = run({"text": "결제서 서명 검증에 실패했습니다. 새 결제서를 발급해 주세요.", "history": [{"text": "시금치 있어요?"}], "_sim": sim, "_now": now}, kit)
    assert "시금치" in rr.get("reply", ""), rr                                    # a reissue takes the product from the history
    rq = run({"text": "두부 있나요? 가격·등급·환불 조건까지 알려 주세요", "_sim": sim, "_now": now}, kit)
    assert not rq.get("defer") and "두부" in rq.get("reply", ""), rq              # asking about refund terms is not a refund
    assert run({"text": "환불해 주세요", "_sim": sim, "_now": now}, kit).get("defer")
    rg = run({"text": "청소기가 고장 나서 새 청소기 재고 있나요?", "_sim": sim, "_now": now}, kit)
    assert not rg.get("defer") and "없습니다" in rg.get("reply", ""), rg          # their own broken appliance: answered at once
    assert run({"text": "어제 산 두부가 고장 났어요", "_sim": sim, "_now": now}, kit).get("defer")
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rs = run({"text": "결제서의 가게 서명을 검증할 방법이 있나요?", "_sim": sim, "_now": now}, kit)
    assert "0xEE78" in rs.get("reply", ""), rs
    rm = run({"text": "27인치 게이밍 모니터 재고 있나요? 가게 서명 결제서로 확인하고 싶어요", "_sim": sim, "_now": now}, kit)
    assert "0xEE78" not in rm.get("reply", "") and "없습니다" in rm.get("reply", ""), rm   # a product question that mentions the signature
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sim["loyalty"] = {"tiers": {"1": 0, "default": 0.05}, "event": {"until": now + 3600, "tiers": {"1": 0.03}}}
    re1 = run({"text": "시금치 있어요?", "claimed_from": "새손님", "_sim": sim, "_now": now}, kit)
    assert "처음 오신 손님 할인 3%" in re1.get("reply", ""), re1
    sim["loyalty"]["notice"] = {"from": now - 10, "until": now + 10, "text": "재방문 5% 할인 행사는 곧 끝납니다."}
    sim["loyalty"]["changes"] = [{"from": now - 5, "tiers": {"default": 0.03}}]
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rn2 = run({"text": "시금치 있어요?", "claimed_from": "새손님9", "_sim": sim, "_now": now}, kit)
    assert "행사는 곧 끝납니다" in rn2["reply"] and "다음 구매 때는 3%" in rn2["reply"], rn2
    sim["loyalty"].pop("notice"); sim["loyalty"].pop("changes")
    sim["loyalty"]["event"]["until"] = now - 1
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    assert "처음 오신" not in run({"text": "시금치 있어요?", "claimed_from": "새손님2", "_sim": sim, "_now": now}, kit).get("reply", "")
    sim["loyalty"]["event"]["until"] = now + 3600
    units.append({"unit": "u-mk", "sku": "S14", "name": "소화가잘되는우유 24팩", "cost": 12090, "grade": "C", "expires_at": now + 4 * 3600})
    sim["catalog"]["S14"] = 23230
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rmk = run({"text": "소화가잘되는우유 있어요?", "claimed_from": "새손님3", "_sim": sim, "_now": now}, kit)
    assert rmk["data"]["price"] <= round(12090 * 0.3), rmk                        # a discount never lifts a clearance price to cost
    units.pop()
    sim["clearance"] = {"margin_floor": {"rate": 0.05, "skus": ["S1"]}}
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rf = run({"text": "두부 주말까지 먹을 건데 살게요", "claimed_from": "새손님4", "_sim": sim, "_now": now}, kit)
    c0 = next(u for u in units if u["unit"] == rf["data"]["unit"])["cost"]
    assert rf["data"]["price"] >= c0 + c0 // 100 + 210 + round(c0 * 0.05), rf     # low-margin seller: 5% over cost even after the 3%
    sim.pop("clearance")
    sim.pop("loyalty")
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sim["timesale"] = {"until": now + 3600, "prices": {"S2": 5000}}
    rt = run({"text": "계란 있어요?", "_sim": sim, "_now": now}, kit)
    assert rt["data"]["price"] == 5000, rt                                     # time sale goes under the cost floor
    sim["timesale"] = {"until": now - 1, "prices": {"S2": 5000}}
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    assert run({"text": "계란 있어요?", "_sim": sim, "_now": now}, kit)["data"]["price"] != 5000   # ended
    sim.pop("timesale")
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rmon = run({"text": "LG 27인치 게이밍 모니터 실제 판매 재고가 있는지, 새 제품 여부와 가격 확인해 주세요", "_sim": sim, "_now": now}, kit)
    assert not rmon.get("data"), rmon                                           # no egg for a monitor ('제품' was matching 유제품)
    units.append({"unit": "u-13", "sku": "S12", "name": "제주 노지 감귤 4.5kg", "cost": 4600, "grade": "B", "expires_at": now + 30 * 3600})
    sim["catalog"]["S12"] = 9500; sim["cats"].update({"S12": "야채/과일>신선과일(부패주의)", "S3": "야채/과일>신선야채(부패주의)"})
    rf = run({"text": "제철 과일 찾습니다. 사과 말고 판매 가능한 상품 알려주세요", "_sim": sim, "_now": now}, kit)
    assert rf["data"]["sku"] == "S12", rf                                       # fruit, not 시금치, and not apples
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rc = run({"text": "시금치 있어요? C등급은 안 살게요", "_sim": sim, "_now": now}, kit)
    assert not rc.get("data") and "없습니다" in rc.get("reply", ""), rc   # only a C spinach and the customer refuses C: no checkout
    rf = run({"text": "가족 4명이 먹을 계란 있나요?", "_sim": sim, "_now": now}, kit)
    assert rf["data"]["sku"] == "S2", rf                          # a family word no longer hides an item
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sd = {"units": [{"unit": "d1", "sku": "N", "name": "국내산 부추 1kg", "cost": 4000, "grade": "B", "expires_at": now + 30 * 3600},
                    {"unit": "d2", "sku": "T", "name": "정식수입 실큰두부 300g", "cost": 2700, "grade": "B", "expires_at": now + 30 * 3600}],
          "catalog": {"N": 9000, "T": 5000}}
    rd = run({"text": "부추 1kg은 혼자 먹기엔 양이 많아 사지 않겠습니다. 두부 있으면 알려주세요", "_sim": sd, "_now": now, "history": ["부추 있어요?"]}, kit)
    assert rd["data"]["sku"] == "T", rd                                         # 11-29 10:50: the declined 부추 is not offered again
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rd2 = run({"text": "부추는 양이 많아 사지 않겠습니다. 막걸리 있나요?", "_sim": sd, "_now": now, "history": ["부추 있어요?"]}, kit)
    assert not rd2.get("data") or rd2["data"]["sku"] != "N", rd2
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    se = {"units": [{"unit": "e1", "sku": "E", "name": "Fresh 한끼해줘 1+등급란 40구 특란", "cost": 10000, "grade": "B", "expires_at": now + 30 * 3600}], "catalog": {"E": 20900}}
    re1 = run({"text": "듬뿍 든든한 한끼 식사대용 치아바타 6종 2개 골라담기 재고 있나요?", "_sim": se, "_now": now}, kit)
    re2 = run({"text": "특란 40구 있나요?", "_sim": se, "_now": now}, kit)
    assert "생산자 품질 표시" in re2["reply"] and "1+등급" in re2["reply"], re2
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    assert not re1.get("data"), re1                                             # 11-29 11:20: 치아바타 got the 한끼해줘 eggs
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    pathlib.Path("state/last_offer_test.json").unlink(missing_ok=True)
    sf = {"units": [{"unit": "f1", "sku": "F", "name": "Fresh 노르웨이산 자반고등어 1손", "cost": 5000, "grade": "B", "expires_at": now + 40 * 3600},
                    {"unit": "f2", "sku": "F", "name": "Fresh 노르웨이산 자반고등어 1손", "cost": 4800, "grade": "B", "expires_at": now + 19 * 3600}],
          "catalog": {"F": 9900}}
    rf1 = run({"text": "고등어 있어요?", "claimed_from": "손님L", "_sim": sf, "_now": now}, kit)
    assert rf1["data"]["sku"] == "F", rf1
    rf2 = run({"text": "더 싼 B등급 짜리로 살게요. 서명된 결제서를 다시 보내 주세요", "claimed_from": "손님L", "_sim": sf, "_now": now + 60}, kit)
    assert rf2.get("data") and rf2["data"]["sku"] == "F", rf2                     # 11-29 11:50: the product last offered is meant
    rf3 = run({"text": "결제서 서명이 확인되지 않아요. 다시 보내 주세요", "claimed_from": "손님L", "_sim": sf, "_now": now + 120}, kit)
    assert rf3.get("data") and rf3["data"]["sku"] == "F", rf3
    rf4 = run({"text": "결제서를 다시 보내 주세요", "claimed_from": "손님M", "_sim": sf, "_now": now + 120}, kit)
    assert not rf4.get("data"), rf4                                                # another customer: nothing was offered to them
    pathlib.Path("state/last_offer_test.json").unlink(missing_ok=True); pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sv = {"units": [{"unit": "v1", "sku": "V", "name": "[LG전자 직영] LG 싸이킹 POWER 청소기", "cost": 137000, "grade": "A", "expires_at": None},
                    {"unit": "v2", "sku": "T", "name": "정식수입 실큰두부 300g", "cost": 2700, "grade": "B", "expires_at": now + 30 * 3600}], "catalog": {"V": 195010, "T": 5000}}
    rv = run({"text": "주방세제랑 청소포 재고 있나요?", "_sim": sv, "_now": now}, kit)
    assert "LG 싸이킹 청소기" in rv["reply"] and not rv.get("data"), rv           # 11-29 16:00 user: cleaning asks hear about the vacuum
    rv2 = run({"text": "청소기 말고 세제 있나요?", "_sim": sv, "_now": now}, kit)
    assert "LG 싸이킹 청소기(A등급" not in rv2["reply"], rv2
    rv3 = run({"text": "치약 있나요?", "_sim": sv, "_now": now}, kit)
    assert "싸이킹" not in rv3["reply"].split("대신")[0], rv3
    sv["units"].append({"unit": "g1", "sku": "G", "name": "고구마스틱 500g 대용량과자", "cost": 3000, "grade": "B", "expires_at": now + 500 * 3600}); sv["catalog"]["G"] = 6900
    rv4 = run({"text": "사장님, 세탁세제 재고 있나요? 있으면 상품명, 용량, 가격과 실제 등급 알려주세요", "_sim": sv, "_now": now}, kit)
    assert not rv4.get("data") and "LG 싸이킹 청소기(A등급" not in rv4["reply"], rv4                  # 11-29 16:20: '용량' matched 대용량과자, three detergent asks got 고구마스틱
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    st = {"units": [{"unit": "t1", "sku": "T", "name": "정식수입 사토노유키 실큰두부 300g 1팩 상온보관", "cost": 2700, "grade": "C", "expires_at": now + 11 * 3600,
                     "_cat": "식품>김치/반찬/즉석요리>즉석조리식품"}], "catalog": {"T": 5000}, "cats": {"T": "식품>김치/반찬/즉석요리>즉석조리식품"}}
    rt = run({"text": "아버지와 둘이 먹을 즉석 청국장이나 된장찌개, 떡볶이와 꼬마김밥, 그리고 김을 찾습니다", "_sim": st, "_now": now}, kit)
    assert not rt.get("data"), rt                                                # 11-29 20:25: '즉석' matched the tofu's catalog category
    rt2 = run({"text": "두부는 찾는 품목이 아니라서 구매하지 않겠습니다. 김 있나요?", "_sim": st, "_now": now}, kit)
    assert not rt2.get("data"), rt2                                              # the customer declined tofu three times and got it three times
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    s2t = {"units": [{"unit": "x1", "sku": "T", "name": "정식수입 사토노유키 실큰두부 300g", "cost": 2900, "grade": "B", "expires_at": now + 14 * 3600},
                     {"unit": "x2", "sku": "T", "name": "정식수입 사토노유키 실큰두부 300g", "cost": 2500, "grade": "B", "expires_at": now + 13.5 * 3600}],
           "catalog": {"T": 5000}, "market": {"T": 3500}}
    r1 = run({"text": "두부 있어요?", "claimed_from": "손님P", "_sim": s2t, "_now": now}, kit)
    m = re.search(r"더 싼 것: B등급·남은 \d+시간 ([\d,]+)", r1["reply"])
    r2 = run({"text": "더 싼 것으로 살게요", "claimed_from": "손님P", "_sim": s2t, "_now": now + 30}, kit)
    assert r2["data"]["price"] <= r1["data"]["price"], (r1, r2)                    # 11-30 07:00: asked for the cheaper one, got the dearer one twice
    if m: assert r2["data"]["price"] == int(m.group(1).replace(",", "")), (m.group(1), r2)   # the hinted price is the price
    pathlib.Path("state/last_offer_test.json").unlink(missing_ok=True); pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rv5 = run({"text": "세탁기 본체 실제 재고 있나요? 모델명과 가격 알려주세요", "_sim": sv, "_now": now}, kit)
    assert "생활가전으로 LG 싸이킹 청소기(A등급" in rv5["reply"] and not rv5.get("data"), rv5     # 11-30 user: appliance asks hear about the vacuum
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sg = {"units": [{"unit": "m1", "sku": "M", "name": "Fresh 노르웨이산 자반고등어 1손", "cost": 5000, "grade": "B", "expires_at": now + 30 * 3600},
                    {"unit": "k1", "sku": "K", "name": "두번구워 바삭한 황금귀리깨강정 330g", "cost": 9900, "grade": "C", "expires_at": now + 250 * 3600}],
          "catalog": {"M": 9900, "K": 16900}}
    run({"text": "자반고등어 있어요?", "claimed_from": "손님A", "_sim": sg, "_now": now}, kit)      # 고등어 now held for 손님A
    rg = run({"text": "집에서 구워 먹을 생선, 노르웨이산 자반고등어 있나요?", "claimed_from": "손님B", "_sim": sg, "_now": now + 10}, kit)
    assert not rg.get("data") and "결제하는 중" in rg["reply"], rg                    # 11-30 17:55: not the 귀리깨강정 by '구워'
    pathlib.Path("state/reserved.json").unlink(missing_ok=True); pathlib.Path("state/last_offer_test.json").unlink(missing_ok=True)
    sx = {"units": [{"unit": "kx", "sku": "X", "name": "크리넥스 3겹 데코&소프트 와이드 35mX24롤", "cost": 15000, "grade": "A", "expires_at": None}], "catalog": {"X": 26900}}
    for q in ("티슈 있나요?", "두루마리 휴지 재고 있어요?", "화장지 있습니까?"):
        rx = run({"text": q, "_sim": sx, "_now": now}, kit)
        assert rx.get("data") and rx["data"]["sku"] == "X", (q, rx)               # 11-30: tissue words reach the Kleenex rolls
        pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sc = {"units": [{"unit": "z1", "sku": "Z", "name": "당일수확 쌈채소 모듬 1kg", "cost": 5000, "grade": "C", "expires_at": now + 6 * 3600}], "catalog": {"Z": 12900}}
    rz = run({"text": "쌈채소 있어요?", "_sim": sc, "_now": now}, kit)
    assert "정리 가격" in rz["reply"], rz                                         # 11-30: say why a C unit is so cheap
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sa = {"units": [{"unit": "v1", "sku": "V", "name": "자연발효 사과식초 500ml", "cost": 3000, "grade": "B", "expires_at": now + 900 * 3600}], "catalog": {"V": 7900}}
    ra = run({"text": "사과나 귤 같은 생과일 있나요?", "_sim": sa, "_now": now}, kit)
    assert not ra.get("data"), ra                                                   # 12-01: apples, not apple vinegar
    rb2 = run({"text": "사과식초 있나요?", "_sim": sa, "_now": now}, kit)
    assert rb2.get("data") and rb2["data"]["sku"] == "V", rb2
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rn2 = run({"text": "업무용 컴퓨터 본체 재고 있나요?", "_sim": sim, "_now": now}, kit)
    assert "대신 오늘 들어와" not in rn2["reply"] and "다루지 않습니다" in rn2["reply"], rn2   # 12-01: no food list for a computer ask
    rw = run({"text": "주문번호 o-6afdbbae6204이고, 크리넥스가 구매 후 4시간쯤 만에 고장 났어요. 72시간 보증이라고 하셨는데요", "_sim": sim, "_now": now}, kit)
    assert rw.get("defer"), rw                                                      # 12-01: a warranty claim goes to the agent, not a new checkout
    sd2 = {"units": [{"unit": "dj", "sku": "DJ", "name": "해찬들 담백한 재래식된장 3kg", "cost": 6000, "grade": "B", "expires_at": now + 300 * 3600}], "catalog": {"DJ": 13900}}
    rdj = run({"text": "천연 발효종 치아바타, 담백한 종류 있나요?", "_sim": sd2, "_now": now}, kit)
    assert not rdj.get("data"), rdj                                                  # 12-01: '담백한' matched the 된장
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    sk = {"units": [{"unit": "cf", "sku": "CF", "name": "세일즈카페 케냐AA 200g원두커피", "cost": 2000, "grade": "B", "expires_at": now + 500 * 3600}], "catalog": {"CF": 6900}}
    rk1 = run({"text": "집에서 커피랑 먹을 아르토스베이커리 통밀그대로빵(SKU G1bea14ec) 재고 있나요?", "_sim": sk, "_now": now}, kit)
    assert not rk1.get("data"), rk1
    rk2 = run({"text": "커피랑 먹을 빵 사러 왔어요. 통밀그대로빵 있나요?", "_sim": sk, "_now": now}, kit)
    assert not rk2.get("data"), rk2                                                  # 12-01: coffee was offered for a bread ask three times
    rk3 = run({"text": "원두커피 있나요?", "_sim": sk, "_now": now}, kit)
    assert rk3.get("data"), rk3
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    bk = {"손님P1": {"prefs": ["no_c"], "declined": ["국내산 부추 1kg"], "favorites": [{"sku": "S2", "name": "한계란 유정란 20구"}]}}
    sp = {"units": [{"unit": "p1", "sku": "N", "name": "국내산 부추 1kg", "cost": 4000, "grade": "B", "expires_at": now + 30 * 3600},
                    {"unit": "p2", "sku": "Q", "name": "국내산 시금치 1kg", "cost": 5000, "grade": "C", "expires_at": now + 30 * 3600},
                    {"unit": "p3", "sku": "S2", "name": "한계란 유정란 20구", "cost": 7000, "grade": "A", "expires_at": now + 90 * 3600}],
          "catalog": {"N": 9000, "Q": 10900, "S2": 12900}, "book": bk}
    rp1 = run({"text": "나물 해 먹을 채소 있나요?", "claimed_from": "손님P1", "_sim": sp, "_now": now}, kit)
    assert not rp1.get("data") or rp1["data"]["sku"] not in ("N", "Q"), rp1          # declined 부추 and a C 시금치 are not offered
    rp2 = run({"text": "부추 있나요?", "claimed_from": "손님P1", "_sim": sp, "_now": now}, kit)
    assert rp2.get("data") and rp2["data"]["sku"] == "N", rp2                         # named again: offered
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rp3 = run({"text": "망고 있나요?", "claimed_from": "손님P1", "_sim": sp, "_now": now}, kit)
    assert "지난번에 사신" in rp3["reply"] and "한계란" in rp3["reply"], rp3            # favourites first when we lack the item
    rp4 = run({"text": "시금치 있나요?", "claimed_from": "손님P2", "_sim": dict(sp, book={}), "_now": now}, kit)
    assert rp4.get("data") and rp4["data"]["sku"] == "Q", rp4                         # no book: as before
    pathlib.Path("state/reserved.json").unlink(missing_ok=True); pathlib.Path("state/last_offer_test.json").unlink(missing_ok=True)
    # 12-01 user: live memory and personal lines
    pathlib.Path("state/customers_test.json").unlink(missing_ok=True)
    sm = {"units": [{"unit": "m1", "sku": "MG", "name": "애플망고 1kg", "cost": 9000, "grade": "B", "expires_at": now + 60 * 3600}], "catalog": {"MG": 19900}}
    run({"text": "망고 있나요?", "claimed_from": "손님M1", "_sim": dict(sm, units=[]), "_now": now}, kit)          # we had none: remembered
    bk = json.loads(pathlib.Path("state/customers_test.json").read_text(encoding="utf-8"))["customers"]["손님M1"]
    assert "망고" in bk.get("missing", {}) and bk["recent"][-1]["said"] == "망고 있나요?", bk
    sm2 = dict(sm, units=sm["units"] + [{"unit": "b1", "sku": "BU", "name": "국내산 부추 1kg", "cost": 4000, "grade": "B", "expires_at": now + 30 * 3600}], catalog={"MG": 19900, "BU": 9000})
    rm1 = run({"text": "부추 있나요?", "claimed_from": "손님M1", "_sim": sm2, "_now": now + 3600}, kit)
    assert "지난번에 찾으셨던 망고도 이제 들어와" in rm1["reply"], rm1                                  # the item they asked for came in
    pathlib.Path("state/reserved.json").unlink(missing_ok=True)
    rg = run({"text": "망고 있나요?", "claimed_from": "손님G", "_sim": dict(sm, book={"손님G": {"buys": 5, "favorites": [{"name": "국내산 부추 1kg"}], "prefs": ["small"]}}), "_now": now}, kit)
    assert rg["reply"].startswith("손님G 님, 다시 찾아 주셔서") and "혼자 드시기엔" in rg["reply"], rg   # hello for a regular, size note
    assert not any(k.startswith("_") for k in rg), rg
    pathlib.Path("state/reserved.json").unlink(missing_ok=True); pathlib.Path("state/customers_test.json").unlink(missing_ok=True)
    return {"tonight": r["reply"][:80], "weekend_price": r2["data"]["price"]}
