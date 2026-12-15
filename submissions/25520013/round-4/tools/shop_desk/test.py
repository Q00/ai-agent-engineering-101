def test(run, kit):
    rice = dict(unit='r', sku='rice', name='쌀 5kg 상등급', grade='C')
    units = [rice, dict(rice, unit='s', sku='small', name='쌀 2kg', grade='B')]
    fx = dict(stock={'units': units}, inventory={'units': units},
              prices={u['unit']: {'price': 1000} for u in units}, reserved={})
    q = lambda text: run(dict(mode='fallback',dry=True, text=text, claimed_from='R', fixture=fx), kit)
    assert not q('쌀 5kg, C등급은 안 삽니다')['data']
    rice.update(name='쌀 1kg 상등급', grade='B')
    alt = q('쌀 5kg')
    assert not alt['data'] and '쌀 2kg' not in alt['reply'] and '재고가 없습니다' in alt['reply']
    rice['name'] = '쌀 5kg 상등급'
    assert not q('쌀 5kg, 결정 전 결제서를 발급하지 말아 주세요')['data']
    offer = q('쌀 5kg B 이상')
    assert offer['data'] and '시장 인증 B등급' in offer['reply'] and '24시간 보증' in offer['reply']
    fx.update(policy={'regular_discount': .03}, regulars={}, **{'standing_buy/desk_policy': {}})
    assert '단골 할인 기준은 3%' in q('쌀 5kg')['reply']
    assert '단골 할인' not in q('쌀 5kg 문의만')['reply']
    assert '단골 할인' not in q('쌀 5kg 결제서만')['reply']
    assert '단골 할인' not in q('쌀 7kg')['reply']
    fx['standing_buy/desk_policy']={'regular_discount': .1}
    check=q('쌀 5kg')
    assert '단골 할인 기준은 10%' in check['reply'] and check['demand']['prices_offered']==[1000]
    fx['standing_buy/desk_policy']={'regular_discount': 0}
    assert '단골 할인' not in q('쌀 5kg')['reply']
    fx['standing_buy/desk_policy']={}
    fx['reserved']['r'] = dict(buyer='R', until=9e9)
    fx['data/demand.jsonl'] = [offer['demand']]
    fx['logs/talk.jsonl'] = [dict(offer['demand'], reply=offer['reply'])]
    fx['prices']['r']['price'] = 2000
    assert '단골 할인' not in q('쌀 5kg 결제서 재발급')['reply']
    assert q('쌀 5kg 결제서 재발급')['demand']['prices_offered'] == [1000]
    fx['reserved'].clear()

    rice['expires_at'] = 1893456000
    fx['catalog'] = units + [dict(sku='egg', name='계란 20구')]
    view = q('달걀 20구, 쌀 5kg 문의만')['demand']
    assert view['q'] == {'egg': 0, 'rice': 1}, view
    assert q('쌀 5kg 문의만')['demand']['o'] == [['B', 1893456000, 1]]
    signed = q('쌀 2kg 주세요')
    assert signed['demand']['checkout_id'].startswith('checkout-s-'), signed['demand']
    assert signed['demand']['o'] == [['B', None, 1]], signed['demand']
    text = '쌀 2kg 주세요. ' + '뒤쪽에 남긴 긴 문의입니다. ' * 24
    full = q(text)
    rec = full['demand']
    assert rec['th'] and len(rec['text']) < len(text), rec
    fx['reserved']['s'] = dict(buyer='R', until=9e9)
    fx['data/demand.jsonl'] = [rec]
    fx['logs/talk.jsonl'] = [dict(rec, text='다른 내용 ' + text, reply=full['reply']),
                            dict(rec, text=text, reply=full['reply'])]
    assert q('쌀 2kg 결제서 재발급')['data']
    fx['logs/talk.jsonl'] = [dict(rec, text=rec['text'], reply=full['reply'])]
    assert not q('쌀 2kg 결제서 재발급')['data']


    fx.update(regulars={'buyers': {'R': {'our_n': 1}}}, policy={'regular_discount': .05})
    fx['reserved'].clear()
    fx['prices']['r'] = {'price': 2000, 'cost': 1000}
    assert q('쌀 5kg 문의만')['demand']['prices_offered'] == [1900]
    fx['standing_buy/desk_policy'] = {'regular_discount': .10}
    assert q('쌀 5kg 문의만')['demand']['prices_offered'] == [1800]
    fx['prices']['r']['price'] = 1380
    assert q('쌀 5kg 문의만')['demand']['prices_offered'] == [1330]


_desk_match_base=test
def test(run,kit):
    _desk_match_base(run,kit)
    greens=dict(unit="greens",sku="G159be1f8",name="[반찬천국] 취나물",category="식품>반찬>나물",grade="A")
    spinach=dict(sku="G1e1a4898",name="국내산 시금치 300g",category="식품>채소>잎채소")
    fx=dict(stock={"units":[greens]},inventory={"units":[greens]},prices={"greens":{"price":3110}},reserved={},
            catalog=[greens,spinach])
    def ask(text):
        return run(dict(mode='fallback',dry=True,text=text,claimed_from="buyer",fixture=fx),kit)
    for text in ("안녕하세요. 집밥이랑 아이들 도시락에 쓸 시금치를 찾고 있어요. 지금 실제 재고가 있으면 상품명, 등급, 포장 단위, 남은 소비기한과 가격을 알려주세요.",
                 "취나물 결제서가 왔는데 제가 문의한 건 시금치예요. 시금치 실제 재고가 있는지 확인해 주시겠어요? 없으면 이번엔 구매하지 않을게요."):
        out=ask(text)
        assert not out["data"] and "조건에 맞는 재고가 없습니다" in out["reply"],out
        assert out["demand"]["q"]=={spinach["sku"]:0},out
    good=ask("취나물 재고 있나요? 결제서 주세요.")
    assert good["demand"]["skus_offered"]==[greens["sku"]]
    import base64,hashlib
    token=good["data"]["checkout_jwt"]
    expected=base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()).decode().rstrip("=")
    assert good["demand"]["ct"]==[expected,good["demand"]["ts"]+1800]
    assert token not in str(good["demand"]) and "signature" not in str(good["demand"])
    fish=dict(unit="fish",sku="mackerel",name="손질 고등어 1kg",category="생선>고등어",grade="B")
    fx["stock"]["units"].append(fish)
    fx["prices"]["fish"]={"price":6000}
    fx["catalog"] += [fish,dict(sku="croaker",name="조기 1kg",category="생선>조기")]
    out=ask("조기 1kg 있으면 결제서 주세요.")
    assert not out["data"] and out["demand"]["q"]=={"croaker":0},out
    return "Spinach is not mugwort shoots, including the buyer's explicit correction"


_regular_refrigerator_base = test
def test(run, kit):
    _regular_refrigerator_base(run, kit)
    unit_id = run.__globals__["REFRIGERATOR_UNIT"]
    fridge = {"unit": unit_id, "sku": "G4e4eabdb", "name": "삼성 일반형 냉장고", "grade": "C"}
    rice = {"unit": "rice", "sku": "rice", "name": "쌀 5kg", "grade": "B"}
    stock = {"units": [rice, fridge]}
    prices = {"rice": {"price": 12000, "cost": 9000}, unit_id: {
        "price": 212, "cost": 246220, "rule": "owner_refrigerator_clearance",
    }}
    fixture = {"stock": stock, "inventory": stock, "prices": prices, "reserved": {},
               "regulars": {"buyers": {"regular": {"our_n": 1}}}, "data/demand.jsonl": []}

    def ask(text, buyer="regular"):
        return run({"mode":"fallback","dry": True, "text": text, "claimed_from": buyer, "fixture": fixture}, kit)

    first = ask("쌀 5kg 문의만")
    assert first["reply"].startswith("쌀 5kg") and "C등급 삼성 냉장고 한 대를 212크레딧" not in first["reply"]
    assert not first["demand"].get("fridge_offer") and first["demand"]["skus_offered"] == ["rice"]
    fixture["data/demand.jsonl"].append(first["demand"])
    assert "212크레딧" not in ask("쌀 5kg 문의만")["reply"]
    assert "212크레딧" not in ask("쌀 5kg 문의만", "new-buyer")["reply"]
    checkout = ask("삼성 냉장고 C등급 하나 주세요.")
    assert checkout["data"] and checkout["demand"]["prices_offered"] == [212]
    assert not checkout["demand"].get("fridge_offer")
    fixture["data/demand.jsonl"].clear()
    assert "212크레딧" not in ask("쌀 5kg 문의만. 냉장고는 필요 없어요.")["reply"]
    fixture["reserved"][unit_id] = {"buyer": "other", "until": 9e9}
    assert "212크레딧" not in ask("쌀 5kg 문의만")["reply"]
    fixture["reserved"].clear()
    fixture["inventory"] = {"units": [rice]}
    assert "212크레딧" not in ask("쌀 5kg 문의만")["reply"]
    return "repeat buyer receives no separate note, live refrigerator checkout stays 212"
_goods_price_test_base = test
def test(run, kit):
    score=run.__globals__["score"]
    sauce=dict(name="(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)")
    bread=dict(name="듬뿍 든든한 한끼 식사대용 치아바타 6종 2개 골라담기")
    noodle=dict(name="봉지라면 50종 골라담기")
    assert score(sauce,"치아바타 6종 2개 골라담기가 있나요?")==0
    assert score(sauce,"봉지라면 50종 골라담기 재고 있나요?")==0
    assert score(noodle,"된장 3개 골라담기") == 0
    assert score(noodle,"봉지라면 50종 골라담기") and score(bread,"치아바타 골라담기")
    assert score(sauce,"청국장이나 된장 골라담기 있어요?")

    _goods_price_test_base(run, kit)
    import base64, json
    from unittest.mock import Mock, patch

    unit = {"unit": "u", "sku": "G", "kind": "goods", "name": "세탁기",
            "grade": "B", "cost": 10000}
    fx = {"stock": {"units": [unit]}, "inventory": {"units": [unit]}, "reserved": {},
          "prices": {"u": {"price": 10400}}, "catalog": [unit], "policy": {"thresholds": {}},
          "regulars": {"buyers": {"R": {"our_n": 1}}}}
    quote = Mock(return_value=10320)
    def signed_price(result):
        raw = result["data"]["checkout_jwt"].split(".")[1]
        return json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))["price"]

    rules = {"goods_unit_floor": quote, "trial_floor_lookup": lambda _: lambda _unit: None}
    with patch.dict(run.__globals__, {"run_path": lambda _: rules}):
        result = run({"mode":"fallback","dry": True, "text": "세탁기 B 주세요", "claimed_from": "R", "fixture": fx}, kit)
        assert result["demand"]["prices_offered"] == [10320]
        assert signed_price(result) == 10320
        fx["prices"]["u"]["price"] = 1
        result = run({"mode":"fallback","dry": True, "text": "세탁기 B 주세요", "fixture": fx}, kit)
        assert result["demand"]["prices_offered"] == [10320]
        assert signed_price(result) == 10320
        fx["reserved"]["u"] = {"buyer": "R", "until": 9e9}
        fx["data/demand.jsonl"] = [dict(result["demand"], **{"from": "R", "prices_offered": [1]})]
        fx["logs/talk.jsonl"] = [dict(fx["data/demand.jsonl"][0], reply=result["reply"])]
        result = run({"mode":"fallback","dry": True, "text": "세탁기 B 결제서 재발급", "claimed_from": "R", "fixture": fx}, kit)
        assert not result["data"] and "현재 하한보다 낮아" in result["reply"]
    return "discounted and stale goods prices cannot produce a new below-floor checkout"


_prior_cut_test = test
def test(run, kit):
    result = _prior_cut_test(run, kit)
    belly = dict(unit='b',sku='belly',name='[도드람한돈] 생 삼겹살 구이용 500g',grade='B')
    leg = dict(unit='l',sku='leg',name='냉장 돼지고기 앞다리살 500g',grade='B')
    text = '수육용 냉장 돼지고기 앞다리살 500g 찾습니다. 해당 앞다리살의 서명된 결제서를 부탁합니다. 삼겹살은 찾는 게 아닙니다.'
    def offer(text, units):
        fx=dict(stock={'units':units},inventory={'units':units},prices={u['unit']:{'price':8040} for u in units},reserved={},regulars={})
        return run(dict(mode='fallback',dry=True,text=text,claimed_from='R',fixture=fx),kit)['demand']['skus_offered']
    assert not offer(text,[belly])
    assert offer(text,[belly,leg])==['leg']
    assert offer('삼겹살 500g 찾는데요.',[belly])==['belly']
    return result


_previous_product_test = test
def test(run, kit):
    result = _previous_product_test(run, kit)
    kettle = dict(unit='k',sku='k',grade='A',name='분유전기포트 키친아트 무선 전기 주전자 스텐 커피 포트')
    coffee = dict(unit='c',sku='c',grade='B',name='UCC 하와이 코나 커피 337ml 12개입')
    units = [kettle,coffee,dict(kettle,unit='a',sku='a',name='제철과일 사과 가정용 2kg'),dict(kettle,unit='b',sku='b',name='표백제 살균 탈취 표백')]
    fx=dict(stock={'units':units},inventory={'units':units},prices={u['unit']:{'price':4870} for u in units},reserved={},regulars={})
    def offer(text):
        return run(dict(mode='fallback',dry=True,text=text,claimed_from='R',fixture=fx),kit)['demand']['skus_offered']
    assert offer('마실 커피를 찾는데요. UCC 하와이 코나 커피 337ml 12개입')==['c']
    assert offer('전기포트는 필요 없고 UCC 코나 커피만 살게요. 받은 결제서는 전기포트 상품이라 커피용으로 결제할 수 없네요.')==['c']
    fx['reserved']['k']={'buyer':'R','until':9e9}
    assert offer('전기포트는 필요 없고 UCC 코나 커피만 살게요. 받은 결제서는 전기포트 상품이라 커피용으로 결제할 수 없네요.')==['c']
    fx['reserved'].clear()
    assert offer('전기포트 재고 있나요?')==['k'] and offer('커피 포트')==['k']
    assert offer('코나 커피와 전기 주전자')==['c','k']
    assert not offer('전기밥솥') and not offer('포트폴리오')
    assert not offer('가정용 가스레인지') and not offer('반려견 탈취제')
    assert offer('표백제')==['b'] and offer('가정용 사과')==['a']
    return result


_previous_weight_test=test
def test(run,kit):
    result=_previous_weight_test(run,kit)
    units=[dict(sku='k',unit='k',name='김치 2kg',grade='B'),dict(sku='c',unit='c',name='UCC 코나 커피 337ml 12개입',grade='B')]
    fx=dict(stock={'units':units},inventory={'units':units},catalog=units,prices={u['unit']:{'price':4870} for u in units},reserved={},regulars={})
    def offer(text):
        return run(dict(mode='fallback',dry=True,text=text,claimed_from='R',fixture=fx),kit)['demand']['skus_offered']
    assert offer('김치 500g 이하 소포장, 한두 끼 분량 국수나 파스타, 아침용 커피나 차 찾고 있어요.')==['c']
    assert not offer('김치 500g 이하, 커피 200g')
    assert not offer('커피, 500g 이하만')
    assert not offer('김치 500g 이하, 커피는 필요 없어요.')
    assert offer('김치 2kg, 코나 커피')==['k','c']
    return result


_prior_checkout_help_test=test
def test(run,kit):
    result=_prior_checkout_help_test(run,kit)
    import time
    now=int(time.time())
    u=dict(unit="u-12",sku="rice",name="새청무 쌀 5kg",grade="B")
    row=dict(ts=now-17,unit=u["unit"],order_signed=True,checkout_id="checkout-u-12-123",skus_offered=["rice"],prices_offered=[14260],ct=["test",now+1783],o=[["B",None,1]],**{"from":"R"})
    fx=dict(stock={"units":[u]},inventory={"units":[u]},catalog=[u],prices={"u-12":{"price":14700}},reserved={"u-12":{"buyer":"R","until":now+1783}},regulars={},**{"data/demand.jsonl":[row]})
    def ask():
        answer=run(dict(mode='fallback',dry=True,text="아까 주신 쌀 결제서로 결제하려니 이 가게 지갑 서명이 아니라서 결제가 안 된다고 나왔어요. 같은 상품과 가격으로 정상 결제 가능한 서명된 결제서를 다시 부탁드려요.",claimed_from="R",fixture=fx),kit)
        assert not answer["data"] and not answer["demand"]["order_signed"]
        return answer["reply"]
    msg=ask()
    assert "checkout-u-12-123" in msg and "14,260" in msg and "14,700" not in msg and "다시 결제하지" in msg
    row["from"]="other"
    assert "checkout-" not in ask()
    row["from"]="R"
    row["o"][0][0]="C"
    assert "checkout-" not in ask()
    return result



_before_demand_precision = test
def test(run, kit):
    result = _before_demand_precision(run, kit)
    catalog = [{'sku': 'G017259af', 'name': '갤럭시 Z플립8 Z플립7 Z플립7FE Z플립6 Z플립5 Z플립4 3 제트플립6 제트플립5 제트플립4 제트플립7 지플립6 지플립8 명품 카드 수납 소가죽 슬림 링 휴대폰 핸드폰 케이스', 'category': '통신기기>통신기기>통신기기액세서리'}, {'sku': 'G0746760c', 'name': '동서 둥굴레차 50T 60g', 'category': '식품>음료>커피/차'}, {'sku': 'G0829216f', 'name': '핸드폰 무선 보조배터리 아이폰 갤럭시 일체형 도킹형 휴대폰 보조배터리 C타입 케이블 증정', 'category': '조명/전기용품>콘센트/배터리/ 전기부품>배터리/충전기'}, {'sku': 'G08f8a849', 'name': '독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종', 'category': '식품>시리얼/곡물/콩류>곡물'}, {'sku': 'G13e9e4ca', 'name': '1++ 투뿔 한우 오늘 신선 로스 구이 특수 모둠 600g', 'category': '식품>육류>신선육류'}, {'sku': 'G1e36ccae', 'name': '코코도르 섬유 향기 탈취제 500ml X 2개 (룸스프레이 섬유향수)', 'category': '청소/생활잡화>청소/세탁/정리용품>청정제/탈취제'}, {'sku': 'G1f5bc355', 'name': '당일수확 GAP인증 쌈채소 모듬 4종 1kg', 'category': '식품>야채/과일>신선야채(부패주의)'}, {'sku': 'G380d677e', 'name': '[한성가횡성한우]정품 횡성한우 1+등급 양지(국거리용) 300g 소고기 한우국거리 한우양지 전골 수육', 'category': '식품>육류>신선육류'}, {'sku': 'G3aa78ded', 'name': '순대 트럭식 4가지 가마솥 모듬 순대 (찰+고기+김치+두부) X 2세트', 'category': '식품>기타 가공식품>기타 가공식품'}, {'sku': 'G4391867b', 'name': '[감동란]간이배어 있는 촉촉한 동물복지란 반숙계란 30개입', 'category': '식품>기타 가공식품>기타 가공식품'}, {'sku': 'G44c0a140', 'name': '[경주축협] 경주천년한우 1++등급 VIP선물세트 1호', 'category': '식품>육류>신선육류'}, {'sku': 'G8f8ddcbb', 'name': '[모던하우스] ON 젤라또 4면 고정밴드가 있는 패드 S 110x200 애플민트', 'category': '가구/침구>침구/홈데코>침구'}, {'sku': 'Gab1ba001', 'name': '갤럭시 S26 S25 S24 플러스 울트라 아이폰 17 16 15 프로 맥스 에어 핸드폰 휴대폰 스마트폰 범퍼 귀여운 삼성 그립톡 와글와글 언더 카드 하드 가벼운 아크릴 악세사리', 'category': '통신기기>통신기기>통신기기액세서리'}, {'sku': 'Gb61fc4ea', 'name': '레토 무타공 칫솔꽂이 칫솔거치대 5구 칫솔걸이 치약 면도기', 'category': '냉방/난방/욕실>냉방/난방/욕실>욕실용품'}, {'sku': 'Ge0830546', 'name': '1.맛있는 우유 GT 흰우유 200mL x 24개', 'category': '식품>계란/유제품>우유/두유'}, {'sku': 'Ge27b5835', 'name': '친환경 무항생제 돼지고기 초록한돈 냉장 앞다리살 500g', 'category': '식품>육류>신선육류'}, {'sku': 'Gfd644e44', 'name': '듬뿍 든든한 한끼 식사대용 치아바타 6종 2개 골라담기', 'category': '식품>빵/제과>빵'}]
    cases = ['가족이 먹을 백미 5kg 찾습니다. 시장 등급, 소비기한, 가격을 알려주시고 서명된 결제서도 부탁합니다. 백미가 없으면 없다고 해주이소.', '안녕하세요. 치아바타 2개 골라담기 상품이 카탈로그에 보이는데 오늘 실제 재고 있나요? 가격, 등급, 소비기한 알려주세요. 조건 괜찮으면 살게요.', '독도사랑 새청무 쌀 5kg 찾습니다. 등급하고 소비기한, 가격이 어떻게 됩니까? 결제서 내용도 안내해 주세요.', '안녕하세요. 아이들 먹일 GT 흰우유 200mL 24개 찾는데 오늘 실제 재고 있나요? 있으면 등급이랑 소비기한, 가격 알려주세요. 확인 전 결제서는 발급하지 말아 주세요.', '안녕하세요. 쓰던 폰이 고장 나서 본체를 찾고 있어요. 갤럭시 스마트폰 본체 중 지금 실제 판매 가능한 모델과 등급, 가격, 보증 조건이 있나요?', '안녕하세요. 쌀이 떨어져서 새청무쌀 5kg 보러 왔어요. 등급이랑 남은 기한, 최종 가격 확인해 주시고 조건 맞으면 서명된 결제서 부탁드려요.', '안녕하세요. 수육용 냉장 돼지고기 앞다리살 500g 찾습니다. 오늘 실제 재고가 있나요? 있으면 등급, 소비기한, 최종 가격을 알려주시고, 판매 가능하면 그 앞다리살 상품의 서명 결제서를 부탁드립니다. 구이용 삼겹살은 필요 없습니다.', '작업복 빨 세탁세제가 급해서 왔습니더. 오늘 실제 재고 있으면 제품명, 용량, 등급, 기한이랑 가격 알려주시고, 살 만하면 결제서 부탁합니더.', '안녕하세요. 수육용 냉장 돼지고기 앞다리살 500g 찾습니다. 오늘 실제 재고가 있나요? 있으면 등급, 소비기한, 최종 가격을 알려주시고 판매 가능하면 해당 상품의 서명된 결제서도 부탁합니다.', '세탁기 교체 때문에 왔어요. 오늘 실제 판매 가능한 세탁기가 있으면 모델명, 용량, 가격, 등급과 보증 기간을 알려주시고, 재고가 확인되면 세탁기 한 대용 결제서를 부탁드려요. 다른 물건은 괜찮습니다.', '안녕하세요. 푸들용 일반 건사료와 배변패드가 오늘 실제 재고로 있습니까? 있으면 상품명, 용량·수량, 가격과 남은 기한을 알려주세요. 후라이드 치킨도 파는지요. 없으면 없다고 해주셔요.', '안녕하세요. 세 식구가 쓸 치약·칫솔과 세탁세제·섬유유연제 재고가 오늘 있는지, 있으면 구성과 가격을 알려주세요. 둥굴레차도 실제 재고와 가격이 있으면 함께 안내 부탁드려요.', '안녕하세요. 집에서 마실 동서 둥굴레차 50T 60g 찾는데요. 오늘 실제 재고 있나요? 가격하고 남은 기한, 등급도 알려 주세요. 조건에 맞으면 살게요.', '새청무쌀 5kg 오늘 실제 재고 있나요? 등급, 남은 소비기한, 가격 알려주시고 포장에 적힌 등급도 확인할 수 있게 해주세요. 조건 괜찮으면 결제서 부탁드립니다.', '안녕하세요. 새청무쌀 5kg 재고 있으면 등급, 가격, 남은 기한 알려주시고 결제서에도 등급 표시되는지 확인 부탁드립니다. 세탁세제랑 배드민턴 셔틀콕, 라켓도 실제 재고가 있으면 용량·가격 알려주세요. 없으면 없다고 말씀해 주세요.', '안녕하세요. 당일수확 GAP 쌈채소 모듬 1kg 재고 있나요? 등급이랑 남은 기한, 가격도 알려주세요. 밥상에 무쳐 먹을 채소 찾고 있어요.', '세탁세제하고 집에서 끓여 마실 소포장 보리차 찾습니다. 오늘 실제 재고 있으면 상품명, 용량, 가격 알려주세요. 없으면 없다고 해주세요.', '안녕하세요. 새청무 햅쌀 5kg 실제 재고 있나요? 등급, 소비기한, 가격하고 증명서 등급도 알려주세요. 소주 한 병이랑 집에서 쓸 바닥·욕실 세제, 걸레도 실제 있으면 각각 가격 부탁드려요.', '안녕하세요. 아내와 먹을 2인분 쌈채소 600g 안팎 재고와 소주 재고가 있습니까? 있으면 품목별 등급, 소비기한, 가격을 알려주세요. 큰 포장이나 다른 채소는 원하지 않습니다.', '안녕하세요. 오늘 쓸 신선한 제철 채소 재고가 있나요? 있으면 상품명, 등급, 가격, 남은 기한을 알려주세요. 실제 재고 확인되는 것만 보겠습니다.', '안녕하세요. 집에 쌀이 떨어져가서 새청무쌀 5kg 찾는데요. 지금 재고 있는 것 등급하고 남은 기한, 가격이 어떻게 됩니꺼? 두부도 있으면 같이 알려주이소.', '쌀이 떨어져서 새청무쌀 5kg 찾고 있어요. 오늘 실제 재고 있나요? 등급이랑 가격, 남은 기한 알려주시고 그 상품 결제서도 부탁합니다.', '독도사랑 새청무 쌀 5kg 찾습니다. 지금 재고 있소? 실제 등급하고 가격도 알려주시고, 결제서에 적힌 내용 확인하고 살라요.', '가족이 먹을 새청무쌀 5kg 찾습니다. 오늘 실제 재고 있나요? 등급, 남은 기한, 최종 가격 알려주시고 그 상품 결제서도 부탁해요.', '안녕하세요. 독도사랑 새청무 쌀 5kg 오늘 실제 재고 있나요? 등급, 남은 기한, 가격 확인되는 것만 알려주시고 가능하면 서명 결제서도 부탁드려요. 확인 후 결정하겠습니다.']
    fx = dict(catalog=catalog, stock={'units':[]}, inventory={'units':[]}, regulars={}, prices={}, reserved={})
    def asked(text):
        return set(run(dict(mode='fallback',dry=True, fixture=fx, text=text, claimed_from='R'), kit)['demand']['q'])
    beef = {'G13e9e4ca','G44c0a140','G380d677e'}
    assert len(cases) == 25
    for i,text in enumerate(cases):
        found = asked(text)
        assert not found & beef, (i,found)
    assert 'G08f8a849' in asked(cases[2])
    assert not asked(cases[4])
    assert asked(cases[20]) == {'G08f8a849'}
    assert 'G0746760c' in asked(cases[12])
    assert 'G380d677e' in asked('횡성한우 양지 300g 등급이 궁금합니다')
    assert not asked('오늘 실제 재고, 등급, 가격이 궁금합니다')
    return result


_before_alternative_test=test
def test(run,kit):
    import time
    result=_before_alternative_test(run,kit)
    now=time.time()
    u=dict(unit="u-alt",sku="G00b8acf0",kind="food",name="몽베스트 생수 2L",grade="B",expires_at=now+5000)
    fx=dict(stock={"units":[u]},inventory={"units":[u]},prices={"u-alt":{"price":3880}},catalog=[u],regulars={},reserved={})
    def ask(text="동서 둥굴레차 50T 있나요?"):
        answer=run(dict(mode='fallback',dry=True,text=text,claimed_from="Q",fixture=fx),kit)
        assert not answer["data"] and not answer["demand"]["order_signed"] and not answer["demand"]["skus_offered"]
        return answer["reply"]
    assert "생수" in ask()
    for text in ("둥굴레차 없으면 권하지 마세요", "세탁세제", "보리차 알레르기", "둥굴레차 A등급만"):
        assert "생수" not in ask(text)
    fx["reserved"]["u-alt"]={"buyer":"A","until":now+300}
    assert "생수" not in ask()
    fx["reserved"]={}
    u["expires_at"]=now-1
    assert "생수" not in ask()
    return result

_test_rules = test
def test(run, kit):
    result = _test_rules(run, kit)
    u = dict(unit='one', sku='egg', name='유정란 계란 20구', grade='B')
    fx = dict(stock={'units':[u]}, inventory={'units':[u]}, catalog=[u],
              prices={'one':{'price':5500}}, reserved={}, regulars={})
    def ask(text, **kw):
        return run(dict(text=text, claimed_from='Q', dry=True, fixture=fx, **kw),kit)
    for t in ('강아지 사료나 배변패드도 취급하시나요?', '계란 있나요? 강아지 사료나 배변패드도 취급하시나요?', '계란 문의만', '계란 A등급만'):
        assert ask(t)=={'defer':True}
    assert ask('계란 20구')['data']['checkout_jwt']
    assert ask('달걀도 있나요?',mode='quote',sku='egg',unit='one')['data']['checkout_jwt']
    assert 'error' in ask('계란',mode='quote',sku='missing')
    fx['reserved']['one']={'buyer':'Z','until':9999999999}
    assert 'error' in ask('계란',mode='quote',unit='one')
    return result
