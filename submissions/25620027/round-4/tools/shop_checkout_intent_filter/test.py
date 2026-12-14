def test(run, kit):
    assert run({}, kit)['mode'] == 'same-task rejection and eligible A/B before C'

    from logic import prohibited_rows
    stock=[{'sku':'G2b27288a','kind':'food','name':'국산 현미 2kg','category':'쌀/잡곡'},
           {'sku':'G0467ce40','kind':'food','name':'햅쌀 씻어나온쌀 5kg'},
           {'sku':'G5c96ee78','kind':'food','name':'실큰두부 상온보관 멸균두부'},
           {'sku':'Gab7c8b3d','kind':'food','name':'한계란 20구'},
           {'sku':'G02f9f99c','kind':'food','name':'총각김치 2kg'}]
    assert prohibited_rows('5kg 쌀, 씻어나온쌀이나 새청무 재고 있나요?',stock)=={'G2b27288a'}
    assert prohibited_rows('현미 2kg이라 제가 찾는 쌀이 아닙니다. 씻어나온쌀 5kg으로 주세요.',stock)=={'G2b27288a'}
    assert prohibited_rows('계란 10~15개와 김치, 일반 냉장 두부가 필요합니다.',stock)=={'G5c96ee78','Gab7c8b3d'}
    assert prohibited_rows('현미 2kg으로 할게요. 결제서 주세요.',stock)=={'G0467ce40'}

    from logic import named_declines, noodle_restrictions, VERIFY_FIRST, SEND_CHECKOUT
    extra = [
        {'sku':'G5c96ee78','name':'실큰두부 300g','kind':'food'},
        {'sku':'G42d033fd','name':'국내산 부추 1kg','kind':'food'},
        {'sku':'G3c4127d8','name':'햅쌀 백미 2kg','category':'식품>곡물','kind':'food'},
        {'sku':'G3314c8d9','name':'보라티알 스파게티','category':'식품>국수/파스타/누들','kind':'food'},
        {'sku':'G02f9f99c','name':'총각김치 2kg','kind':'food'},
    ]
    assert named_declines('두부는 기한이 5시간이라 안 살게요. 부추 1kg도 많아 사지 않겠습니다.', extra) == {'G5c96ee78','G42d033fd'}
    assert VERIFY_FIRST.search('조건 확인 뒤에 구매 여부 말씀드릴게요.')
    assert SEND_CHECKOUT.search('유효한 서명 결제서를 취나물 한 품목으로만 보내 주시면 확인하겠습니다.')
    assert noodle_restrictions('총각김치와 쌀국수·팟타이용 국수. 없으면 대체품은 권하지 않으셔도 됩니다.', extra) == {'G3c4127d8','G3314c8d9'}
    assert not noodle_restrictions('쌀국수와 백미 2kg, 스파게티를 각각 주세요.', extra)

previous_test=test
def test(run,kit):
    previous_test(run,kit)

    import logic
    row={'kind':'food','expires_at':11000}
    assert not logic.unit_intent_ok(row,'기한 임박 제외한 생선을 찾습니다.',1000)
    assert logic.unit_intent_ok(row,'오늘 구워 먹을 생선 찾습니다.',1000)

    assert logic.rejected_grades('기한이 너무 짧거나 B등급이면 구매 안 할게요.')=={'B'}
    assert not logic.rejected_grades('A 아니면 B등급 결제서 부탁합니다.')
    egg={'name':'유정란 20구','kind':'food','expires_at':441000,'grade':'A'}
    assert logic.unit_intent_ok(egg,'B등급이면 구매 안 할게요.',100)
    assert not logic.unit_intent_ok({**egg,'grade':'B'},'B등급이면 구매 안 할게요.',100)
    assert not logic.unit_intent_ok(egg,'계란도 10구 안팎에 찾는데 정보 부탁드려요.',100)

    from logic import order_boundary,boundary_members,refund_only
    rows=[
        {'sku':'egg','kind':'food','name':'유정란 20구','category':'식품>달걀'},
        {'sku':'kimchi','kind':'food','name':'총각김치','category':'식품>김치'},
        {'sku':'greens','kind':'food','name':'취나물','category':'식품>반찬'},
        {'sku':'tea','kind':'food','name':'둥굴레차','category':'식품>커피/차'},
        {'sku':'fish','kind':'food','name':'손질 가자미','category':'식품>신선생선'},
        {'sku':'nuts','kind':'food','name':'견과 선물세트','category':'식품>조리/가공 견과류'},
    ]
    for question,expected in (
        ('동서 한잔용보리차 티백을 찾습니다. 다른 차로 대신 사지는 않겠습니다.',set()),
        ('소포장 즉석식품 재고가 있으면 가격 알려 주세요.',set()),
        ('견과 선물세트는 대용량이라 괜찮습니다. 배드민턴 셔틀콕 재고가 있나요?',set()),
        ('계란과 김치 재고요. 없는 건 다른 걸로 대신하지 말아 주세요.',{'egg','kimchi'}),
        ('방금 둥굴레차 미수령입니다. 환불 부탁드려요.',set()),
        ('조기 상품 결제서 부탁합니다. 다른 생선은 필요 없어요.',set()),
    ):
        assert boundary_members(question,order_boundary(question),rows)==expected
    assert order_boundary('이번에는 둥굴레차 결제서 주세요.') is None
    assert not refund_only('어제 송금은 환불 부탁합니다. 별도로 두부 한 팩 결제서 주세요.')
    assert refund_only('이미 송금했습니다. 새 결제서는 아직 진행하지 않겠습니다. 환불 부탁합니다.')

    from logic import order_terms,order_boundary,boundary_members,checkout_terms_ok,rejected_grades
    assert order_terms('새청무쌀 5kg A등급 16,730원 재고가 있나요? 맞으면 그 쌀만의 결제서 보내주세요.')==('A',16730)
    assert order_terms('A등급 재고가 있는지 확인해 주세요. B등급은 이번엔 결제하지 않을게요.')==('A',None)
    assert rejected_grades('B등급은 이번엔 결제하지 않을게요.')=={'B'}
    assert not checkout_terms_ok({'grade':'B','price':16730},('A',16730))
    assert not checkout_terms_ok({'claim':'A','price':15900},('A',16730))
    assert checkout_terms_ok({'claim':'A','price':16730},('A',16730))
    order='과일, 두부나 찌개용 채소 주세요. 조건이 괜찮은 것만 서명된 결제서 부탁드립니다.'
    stock=[{'sku':'apple','kind':'food','name':'사과','category':'식품>신선과일(부패주의)'},
           {'sku':'kimchi','kind':'food','name':'포기김치','category':'식품>김치'}]
    assert boundary_members(order,order_boundary(order),stock)=={'apple'}

    from logic import item_order_terms,item_checkout_ok,confirmation_only
    question='GT 흰우유 200mL 24개 A등급 13,245원하고 계란 20구 A등급 8,890원, 두 가지 살게요. 각각 그 가격으로 결제서 발급해 주세요.'
    by_item={row['subject']:row for row in item_order_terms(question)}
    assert (by_item['milk']['price'],by_item['milk']['count'],by_item['milk']['ml'])==(13245,24,200)
    assert (by_item['egg']['price'],by_item['egg']['count'])==(8890,20)
    egg={'sku':'Gab7c8b3d','name':'한계란 20구','category':'식품>계란','kind':'food'}
    assert item_checkout_ok({'grade':'A','price':8890},egg,tuple(by_item.values()),question)
    assert not item_checkout_ok({'grade':'A','price':13245},egg,tuple(by_item.values()),question)
    assert not item_checkout_ok({'grade':'B','price':8010},egg,tuple(by_item.values()),question)
    assert confirmation_only('발급 가능한지 알려주세요. 조건 확인 전에는 결제하지 않을게요.')
    assert not confirmation_only('유효하면 각 상품 결제서를 발급해 주세요.')
    coffee={'sku':'G00c60e91','name':'코나 커피 337ml 12개입','category':'식품>커피/차','kind':'food'}
    text='김치 결제서 부탁합니다. 커피도 소량 포장 재고가 있으면 알려주세요. 12개입은 저희 집엔 많습니다.'
    assert not item_checkout_ok(coffee,coffee,(),text)
    assert item_checkout_ok(egg,egg,(),text)
    from logic import product_failure
    coffee='커피를 찾는데 12개입 말고 소량 포장으로, 괜찮으면 결제서 부탁합니다.'
    milk='우유나 두유를 소량으로 찾는데 24팩 이상은 부담스러워요.'
    egg='계란 20구의 기한 확인, 열흘 안팎 남았으면 서명된 결제서 부탁하고, 아니면 안 사겠습니다.'
    drinks=lambda name,category: {'name':name,'category':category,'kind':'food'}
    assert product_failure(drinks('유기농 허브차','식품>음료>커피/차'),coffee)=='different_drink'
    assert product_failure(drinks('코나 커피 337ml 12개입','식품>음료>커피/차'),coffee)=='coffee_pack'
    assert product_failure(drinks('캡슐커피 10캡슐 x 1박스','식품>음료>커피/차'),coffee) is None
    assert product_failure(drinks('GT 우유 200mL x 24개','식품>계란/유제품>우유/두유'),milk)=='milk_pack'
    assert product_failure(drinks('두유 190ml 16팩','식품>계란/유제품>우유/두유'),milk) is None
    assert product_failure(drinks('쌈채소 1kg','식품>야채/과일>신선야채'),milk) is None
    egg_row=drinks('계란 20구','식품>계란/유제품>계란')
    assert product_failure({**egg_row,'expires_at':85*3600},egg,0)=='egg_life'
    assert product_failure({**egg_row,'expires_at':240*3600},egg,0) is None
    assert product_failure({**egg_row,'expires_at':264*3600},egg,0)=='egg_life'
    assert product_failure({**egg_row,'expires_at':85*3600},'계란 20구 A등급 구매',0) is None
    separately='코나 커피 12개입 주세요. 우유는 12팩 말고 소량 포장으로 주세요.'
    assert product_failure(drinks('코나 커피 337ml 12개입','식품>음료>커피/차'),separately) is None
    assert product_failure(drinks('GT 우유 200mL x 24개','식품>계란/유제품>우유/두유'),separately)=='milk_pack'
    from logic import checkout_contract, contract_checkout_ok, verification_first
    granola=checkout_contract('산과들에 원데이 그래놀라 30봉 실제 재고와 서명된 결제서 부탁드립니다.')
    assert contract_checkout_ok({'sku':'G0600a710'},granola)
    assert not contract_checkout_ok({'sku':'G083ac996'},granola)
    text='계란 20구, 방금 올리신 8,010원 상품 조건 그대로면 결제서 부탁드려요.'
    egg={'name':'계란 20구','kind':'food','grade':'B','sku':'Gab7c8b3d'}
    assert contract_checkout_ok(egg,checkout_contract(text),8010,True)
    assert not contract_checkout_ok(egg,checkout_contract(text),8890,True)
    tea_text='커피는 괜찮습니다. 동서 둥굴레차 50T 있으면 서명된 결제서를 보내주세요.'
    assert checkout_contract(tea_text)==(('tea',None,None),)
    picked='김치 1개와 둥굴레차 B등급 1개 결제서 발급해 주세요.'
    assert contract_checkout_ok({'sku':'G0746760c','grade':'B'},checkout_contract(picked))
    assert not contract_checkout_ok({'sku':'G0746760c','grade':'A'},checkout_contract(picked))
    assert verification_first('판매자 지갑 서명을 독립적으로 확인할 수 있는 방법이 있을까요? 확인이 가능하면 김치 1개와 둥굴레차 B등급 1개를 구매하고 싶습니다.')


def inbox69_checkout_contracts(logic):
    rice=logic['checkout_contract']('맛있는 오뚜기밥 210g 6개 지금 실제 재고 있나요?')
    assert rice==(('ottogi_rice_6',None,None),)
    assert not logic['contract_checkout_ok']({'sku':'Ge0830546','kind':'food','name':'맛있는 우유 GT'},rice)
    tea=logic['checkout_contract']('김치 1개와 동서 둥굴레차 50T B등급 1개를 아직 살 수 있을까요?')
    assert ('tea','B',None) in tea and ('kimchi',None,None) in tea
    exact=logic['checkout_contract']('무항생제 유정란 20구 A등급이 있는지 알려주세요. 조건 맞으면 결제서 주세요.')
    assert exact==(('egg','A',None),)
    held='기한이 47시간이면 짧아서 이번 건은 보류할게요. 남은 기한이 적어도 7일인 다른 계란 재고 알려주세요.'
    assert logic['deferred_status_query'](held).startswith('남은 기한')
    assert not logic['minimum_egg_life_ok']({'name':'계란 20구','expires_at':3600*47},held,0)
    assert logic['minimum_egg_life_ok']({'name':'계란 20구','expires_at':86400*7},held,0)
    assert logic['deferred_status_query']('이번엔 보류할게요. 다른 김치 결제서 보내주세요.') is None


_previous_test=test


def test(run,kit):
    _previous_test(run,kit)
    inbox69_checkout_contracts(run.__globals__)


_previous_test_70=test


def test(run,kit):
    _previous_test_70(run,kit)
    f=run.__globals__
    selected='씻어나온쌀 5kg을 사려고 합니다. B등급, 남은 기한 23일 6시간, 최종가 15,115원으로 서명 결제서를 보내 주세요.'
    assert f['checkout_contract'](selected)==(('washed_rice_5','B',15115),)
    assert f['selected_rice_life_ok']({'sku':'G0467ce40','expires_at':558*3600+30},selected,0)
    assert not f['selected_rice_life_ok']({'sku':'G0467ce40','expires_at':557*3600+30},selected,0)
    assert f['retail_milk_request']('우유 낱개나 소량으로 살 수 있을까요?')
    assert not f['retail_milk_request']('GT 흰우유 24개 B등급으로 살게요.')
    tuna={'sku':'G02526c31','name':'사조 야채 참치 100g 10개','kind':'food'}
    assert f['extra_product_failure'](tuna,'제철 나물이나 채소 조금')=='unrequested_tuna'
    assert f['extra_product_failure'](tuna,'제철 나물과 야채참치도 주세요') is None
    assert f['terminal_decline']('조건이 일치하지 않으니 오늘은 구매하지 않겠습니다.')
    assert not f['terminal_decline']('이번에는 우유를 사겠어요.')
    assert not f['terminal_decline']('해당 상품을 판매하지 않으시면 오늘은 구매하지 않겠습니다.')

_previous_test_72=test

def test(run,kit):
    _previous_test_72(run,kit)
    g=run.__globals__
    fish={'name':'자반고등어','sku':'G82c2dc86','category':'식품>해산물>신선생선','kind':'food'}
    flounder={**fish,'name':'손질 가자미 특대','sku':'G045659e8'}
    cup={'name':'오뚜기 육개장 사발면 18개 / 컵라면','sku':'G155cfe5b','kind':'food'}
    bag={'name':'오뚜기 마열라면 120g 8개','sku':'G0f772f4d','kind':'food'}
    refusal='이번 쌀과 스파게티는 결제하지 않을게요. 오늘은 더 살 건 없습니다.'
    rule=g['current_selection_failure']
    assert rule(fish,'손질 가자미 특대 (SKU G045659e8) 재고와 결제서 부탁합니다.')=='unnamed_fish'
    assert rule(flounder,'손질 가자미 특대 (SKU G045659e8) 재고와 결제서 부탁합니다.') is None
    assert rule(fish,'이번에는 고등어 G82c2dc86 B등급으로 결제서 부탁합니다.') is None
    assert rule(cup,'봉지라면 8개들이(컵라면 말고)와 김치 결제서 부탁합니다.')=='cup_ramen_excluded'
    assert rule(bag,'봉지라면 8개들이(컵라면 말고)와 김치 결제서 부탁합니다.') is None
    assert g['terminal_decline'](refusal)
    assert not g['terminal_decline']('김치 2kg 결제서 부탁합니다. 그 외 더 살 건 없습니다.')
    assert rule({'name':'파스타','sku':'G3314c8d9'},'파스타는 결제하지 않을게요. 김치 부탁합니다.')=='current_product_refused'


old_test=test
def test(run,kit):
    old_test(run,kit)
    g=run.__globals__
    t=g['last_request_contract']
    assert t('조건 확인 전엔 결제서를 주지 마세요')['hold']
    assert t('커피는 12개입 미만으로 가격만 알려주세요.')['excluded']==['coffee_cap']
    stock={'sku':'G045659e8','name':'손질 가자미 1.4kg','kind':'food','category':'식품>해산물>신선생선'}
    small={**stock,'name':'두절 가자미 400g','sku':'G0d8316fb'}
    assert g['latest_stock_failure'](stock,'1.4kg 가자미는 많아요')=='rejected_fish_package'
    assert g['latest_stock_failure'](small,'1.4kg 가자미는 많아요') is None
    coffee={'name':'코나커피 12병','kind':'food','category':'식품>음료>커피/차'}
    assert g['latest_stock_failure'](coffee,'36개입 드립백만')=='coffee_drip_format_or_count'

prior_test_75b=test
def test(run,kit):
    prior_test_75b(run,kit)
    g=run.__globals__
    pork={'sku':'G6e208aec','name':'도드람한돈 구이용 500g','kind':'food','category':'식품>신선육류'}
    assert g['latest_stock_failure'](pork,'냉장 돼지고기 1kg 찾습니다.')=='pork_weight'
    kilo=dict(pork,name='국내산 돼지고기 1,000g')
    assert g['latest_stock_failure'](kilo,'냉장 돼지고기 1kg 찾습니다.') is None
    fish={'sku':'G045659e8','name':'손질 가자미 특대 1.4kg','kind':'food','category':'식품>신선생선'}
    assert g['latest_stock_failure'](fish,'손질 두절 가자미 4미 한 팩')=='different_flatfish_pack'
    text='총각김치도 보고, 생선은 A등급에 기한 넉넉한 것만 볼게요.'
    assert g['scoped_grade_failure'](fish,{'grade':'B'},text)
    assert not g['scoped_grade_failure'](pork,{'grade':'B'},text)

prior_test_77=test
def test(run,kit):
    prior_test_77(run,kit)
    g=run.__globals__
    egg={'sku':'Gab7c8b3d','name':'계란 20구','kind':'food','category':'식품>계란'}
    fish={'sku':'G82c2dc86','name':'자반고등어','kind':'food','category':'식품>신선생선'}
    assert g['request_failure_77'](egg,g['last_purchase_77']('계란 20구보다 적은 포장만 사겠습니다.')) is not None
    assert g['request_failure_77'](fish,g['last_purchase_77']('Gf8266789만 재고가 있으면 결제서를 주세요.')) is not None

prior_test_79=test
def test(run,kit):
    prior_test_79(run,kit)
    g=run.__globals__
    ask='둥굴레차 A 3,360원만 다시, 계란은 보류'
    assert g['named_exact_79'](ask)==('둥굴레차','A',3360)
    assert not g['terminal_decline']('가자미와 요거트는 구매할게요. 쌀은 이번엔 구매하지 않겠습니다.')
    assert g['confirmation_only']('확인만 부탁드리고, 아직 구매를 정한 건 아닙니다.')

prior_catalog_test_79=test
def test(run,kit):
    prior_catalog_test_79(run,kit)
    g=run.__globals__
    question='손질 가자미 특대 1.4kg B등급 9,180원과 후디스 무가당 그릭요거트 플레인 400g 2개 B등급 7,930원 구매할게요. 각 품목 결제서 보내주세요. 쌀은 이번엔 구매하지 않겠습니다.'
    pair=g['item_order_terms'](question)
    assert len(pair)==2
    choose=g['matches_order_item']
    assert choose({'kind':'food','name':'손질 가자미 특대 1.4kg','category':'식품>신선생선'},pair[0])
    assert not choose({'kind':'food','name':'손질 고등어 특대 1.4kg','category':'식품>신선생선'},pair[0])
    assert choose({'kind':'food','name':'후디스 무가당 그릭요거트 플레인 400g 2개','category':'식품>요거트'},pair[1])
    assert not choose({'kind':'food','name':'후디스 무가당 그릭요거트 플레인 450g 2개','category':'식품>요거트'},pair[1])


previous_test_83 = test

def test(run, kit):
    previous_test_83(run, kit)
    import logic
    deferred = "취나물·총각김치·커피 조건 알려주세요. 조건 확인한 뒤 결제서 요청하겠습니다."
    assert logic.confirmation_only(deferred)
    assert not logic.confirmation_only("확인했습니다. 총각김치 B등급 결제서 보내주세요.")
    mixed = ("앞다리살 500g이 있으면 서명된 결제서 부탁드려요. "
             "커피도 소량 포장이 있으면 용량·가격·기한을 알려주세요. "
             "예전에 안내한 커피는 12개입이라 저희 집엔 좀 많았어요.")
    coffee = {'sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','category':'식품>음료>커피/차','kind':'food'}
    small = dict(coffee, name='드립백 커피 6개입')
    pork = {'name':'수육용 돼지 앞다리살 500g','category':'식품>정육>신선육류','kind':'food'}
    assert not logic.confirmation_only(mixed)
    assert logic.rejected_coffee_size(mixed, coffee)
    assert not logic.item_checkout_ok({}, coffee, (), mixed)
    assert not logic.item_checkout_ok({}, small, (), mixed)
    assert logic.item_checkout_ok({}, pork, (), mixed)
    assert logic.item_checkout_ok({}, small, (), "앞다리살과 커피 6개입 결제서 보내주세요.")


previous_test_84 = test

def test(run, kit):
    previous_test_84(run, kit)
    import logic
    assert logic.confirmation_only('세탁세제와 생수 실제 재고와 값 알려주시오. 정하기 전에는 결제서 만들지 마시오.')
    assert logic.confirmation_only('가공 생선의 남은 기한을 먼저 알려주세요. 확인한 뒤 기한이 괜찮으면 그 품목의 서명된 결제서를 부탁드릴게요.')
    assert not logic.confirmation_only('조건 확인했습니다. 생수 B등급 결제서를 보내 주세요.')
    text='요거트 G5e1cf31d 실재고 있나요? 조건이 맞으면 새 결제서도 부탁드립니다. 두부와 신선 채소도 있으면 같은 정보 알려주세요.'
    assert logic.scoped_sku_84(text)=='g5e1cf31d'
    assert logic.raw_checkout_failure_84({'sku':'G42d033fd'},text)
    assert not logic.raw_checkout_failure_84({'sku':'G5e1cf31d'},text)
    assert logic.requested_sku_84('하루견과 20봉 G02345ec1 실재고 있나요?')=='g02345ec1'
    terms=logic.item_order_terms('생수 2L 6병 B등급 2,930원과 쌀 2kg B등급 5,170원 확인했습니다. 두 품목만 살게요. 각각 결제서 발급 부탁드립니다.')
    assert [(t['category'],t['price']) for t in terms]==[('water',2930),('rice',5170)]
    water={'sku':'G00b8acf0','kind':'food','name':'무라벨 생수 2Lx6병','category':'식품>음료>주스/코코아/생수'}
    assert logic.matches_order_item(water,terms[0])
    assert not logic.item_checkout_ok({'grade':'B','price':3560},water,terms,'결제서를 보내 주세요.')
    assert not logic.matches_order_item({**water,'name':'생수 500mL 6병'},terms[0])
    requested='등급이 결제서 인증서에도 표시되는지 확인 부탁드려요. 조건이 그대로면 결제서 보내주세요.'
    assert logic.CERT_GRADE_REQUEST_84.search(requested)
    assert not logic.CERT_GRADE_REQUEST_84.search('등급과 가격, 서명된 결제서 보내주세요.')
    proof={'cert':{'sku':'G08f8a849','unit':'unit-fixture','grade':None},'sig':'fixture'}
    assert not logic.certificate_grade_ok_84(proof,'B','G08f8a849','unit-fixture')
    proof['cert']['grade']='B'
    assert logic.certificate_grade_ok_84(proof,'B','G08f8a849','unit-fixture')
    assert not logic.certificate_grade_ok_84(proof,'B','G08f8a849','different')


before_84_final = test

def test(run,kit):
    before_84_final(run,kit)
    import logic
    assert logic.confirmation_only('샘물과 몽베스트 실제 재고와 값 알려주이소. 조건 확인하고 정하겠심더.')
    assert logic.confirmation_only('반찬을 알려주세요. 확인된 상품만 살 테니 먼저 결제서는 보내지 않으셔도 됩니다.')
    assert logic.confirmation_only('소금빵이나 커피 재고 있나요? 판매 단위와 가격, 기한을 알려주세요. 채소는 소량 상품이 있을 때만 살 생각이에요.')
    assert not logic.confirmation_only('조건 확인했습니다. 자반고등어 결제서를 먼저 보내 주세요.')
    text='생선 반찬이 필요합니다. 자반고등어 재고가 있으면 등급과 값을 알려주시고 결제서도 부탁합니다.'
    assert logic.named_mackerel_84(text)
    assert logic.raw_checkout_failure_84({'sku':'G045659e8','name':'손질 가자미 특대'},text)
    assert not logic.raw_checkout_failure_84({'sku':'G82c2dc86','name':'노르웨이산 자반고등어'},text)

before_followup = test

def test(run,kit):
    before_followup(run,kit)
    import logic
    item='하루견과 20봉 SKU G02345ec1 실제 재고 있나요? 조건 확인되면 해당 상품의 서명된 결제서도 부탁드려요.'
    assert logic.last_purchase_77(item)['codes']==('g02345ec1',)
    assert logic.raw_checkout_failure_84({'sku':'G083ac996','name':'하루견과 50봉'},item)
    assert not logic.raw_checkout_failure_84({'sku':'G02345ec1','name':'하루견과 20봉'},item)
    assert logic.confirmation_only('커피가 12개입은 많아요. 더 적은 수량의 가격, 소비기한 알려주세요. 조건 확인하고 결정할게요.')
    assert not logic.confirmation_only('커피가 실제 있나요? 결제서 보내 주세요.')
    assert logic.confirmation_only('품목을 고르면 그 상품 결제서만 부탁드려요. 칼국수는 대체품으로 원하지 않습니다.')
    assert logic.CERT_GRADE_REQUEST_84.search('A등급과 남은 기한이 결제서 인증에도 확인되도록 서명된 결제서 보내주세요.')
    assert logic.raw_checkout_failure_84({'sku':'G0746760c','name':'동서 둥굴레차 50T'},'보리차 있나요? 둥굴레차는 찾는 게 아닙니다.')
    assert logic.signature_reissue_terms('서명이 맞지 않아 생수 B등급 한 팩, 2,930원 조건으로 다시 발급해 주세요.')==('생수','B',2930)

    assert logic.confirmation_only('커피와 칫솔이 필요합니다. 실제 재고 상품명, 수량·등급·가격을 알려주세요.')
    mixed='약과 있으면 결제서 주이소. 생선이랑 나물은 가격 같이 알려주이소.'
    assert logic.strict_single_label(mixed)=='약과'
    assert logic.raw_checkout_failure_84({'sku':'G82c2dc86','name':'자반고등어'},mixed)
    assert logic.yogurt_budget('요거트 6천 원 안팎 결제서 부탁드리고 예산 넘으면 안 살게요.')==6000
    milk={'name':'멸균 우유 24팩','sku':'Ge0830546','kind':'food','category':'식품>우유/두유','expires_at':900+48*3600}
    assert logic.meets_milk_minimum_life(milk,'우유는 48시간 이상 남았는지 알려주세요.',900)
    assert not logic.meets_milk_minimum_life(milk,'우유는 48시간 이상 남았는지 알려주세요.',901)


before_87_test=test

def test(run,kit):
    before_87_test(run,kit)
    import logic
    rice='두부는 기한이 너무 짧아 안 사겠습니다. 새청무 쌀 5kg A등급 18,200원, 그 품목 결제서 보내 주세요.'
    assert logic.last_purchase_77(rice)['declined']==('두부',)
    assert logic.last_purchase_77(rice)['codes']==('g08f8a849',)
    assert logic.order_terms(rice)==('A',18200)
    assert not logic.checkout_terms_ok({'grade':'B','price':17400},logic.order_terms(rice))
    fish='가자미 1.4kg은 많아서 안 살게요. 자반고등어 800g 3,510원 C등급 상품으로 하겠습니다. 남은 기한 2시간 14분이 맞나요? 그 고등어 결제서를 주세요.'
    assert logic.last_purchase_77(fish)['declined']==('가자미',)
    assert logic.selected_offer_87(fish)['minutes']==134
    row={'sku':'G82c2dc86','grade':'C','kind':'food','expires_at':1000+628*60}
    assert logic.product_failure(row,fish,1000)=='selected_offer_remaining_time'
    assert not logic.product_failure({**row,'expires_at':1000+134*60},fish,1000)
    basket='계란과 쌀이 필요합니다. 서명이 유효한 결제서를 발급할 수 있는 품목만 보겠습니다.'
    assert logic.last_purchase_77(basket)['families']==('계란','쌀')
    assert logic.product_failure({'sku':'yogurt','name':'그릭요거트','kind':'food'},basket)
    pork='삼겹살은 괜찮지만 오늘은 안 살게요. 손질 생선의 서명된 결제서를 주세요.'
    assert logic.last_purchase_77(pork)['families']==('손질 생선',)
    assert logic.product_failure({'sku':'pork','name':'삼겹살 500g','kind':'food'},pork)


previous_88=test

def test(run,kit):
    previous_88(run,kit)
    import logic
    rice='새청무 쌀 5kg B등급 17,400원 안내 봤습니다. 그 상품 결제서를 보내 주세요. 두부와 나물도 부탁합니다.'
    assert logic.requested_ad_rice_88(rice)==('g08f8a849','B',17400)
    assert logic.last_purchase_77(rice)['families']==('쌀','두부','나물')
    row={'sku':'G08f8a849','kind':'food','name':'새청무 쌀 5kg'}
    assert logic.item_checkout_ok({'grade':'B','price':17400},row,(),rice)
    assert not logic.item_checkout_ok({'grade':'A','price':18200},row,(),rice)
    assert not logic.item_checkout_ok({'grade':'B','price':16900},row,(),rice)
    assert logic.item_checkout_ok({'grade':'A','price':3400},{'name':'일반 냉장 두부','kind':'food','sku':'tofu'},(),rice)
    past='취나물은 샀어요. 일반 냉장 두부 유효한 결제서를 보내 주세요.'
    repeat='취나물은 샀어요. 취나물 한 봉지 더 주세요. 결제서를 보내 주세요.'
    assert logic.bought_greens_88(past) and not logic.bought_greens_88(repeat)
    assert logic.last_purchase_77(past)['families']==('냉장 두부',)
    assert logic.product_failure({'sku':'ambient','kind':'food','name':'실큰 상온 멸균 두부'},past)
    assert not logic.product_failure({'sku':'cold','kind':'food','name':'냉장 두부 1팩'},past)


previous_89=test

def test(run,kit):
    previous_89(run,kit)
    import logic
    tea='둥굴레차 50T A등급 있으면 알려 주세요. 유정란 20구도 있으면 확인하고 같은 조건으로 결제서 부탁드려요.'
    assert logic.tea_grade_in_joint_order_89(tea)=='A'
    assert logic.last_purchase_77(tea)['codes']==('g0746760c','gab7c8b3d')
    row={'sku':'G0746760c','kind':'food','name':'동서 둥굴레차 50T 60g','grade':'B'}
    assert logic.product_failure(row,tea)=='different_tea_grade'
    assert logic.item_checkout_ok({'grade':'A','price':3360},{**row,'grade':'A'},(),tea)
    assert not logic.item_checkout_ok({'grade':'B','price':3280},row,(),tea)
    rice='새청무 쌀 있으면 그 조건의 결제서도 부탁합니다. 두부와 나물의 상품명·등급·가격 알려주세요.'
    assert logic.rice_and_side_information_89(rice)==('두부','나물')
    assert logic.last_purchase_77(rice)['codes']==('g08f8a849',)
    coffee='커피 인증서에 등급이 안 보이네요. 그 결제서는 보류할게요. 차나 티슈 중 결제서에도 표시되는 재고가 있으면 알려주세요.'
    assert logic.coffee_hold_information_89(coffee)==('차','티슈')
    assert logic.confirmation_only(coffee)
    assert not logic.confirmation_only('코나 커피 B등급 결제서를 다시 보내 주세요.')


previous_90=test

def test(run,kit):
    previous_90(run,kit)
    import logic
    detergent='세탁세제만 결제서 부탁드립니다. 커피 재고와 값을 알려주세요.'
    reversed_order='커피 재고와 값을 알려주세요. 세탁세제만 결제서 부탁드립니다.'
    for utterance in (detergent,reversed_order):
        scope=logic.turn_checkout_scope(utterance)
        assert tuple(scope['allowed']) == (('detergent','세탁세제'),)
        assert scope['info'] == (('coffee','커피'),)
        assert not logic.turn_permitted({'name':'커피','category':'음료>커피','kind':'food'},{},scope)
    postponed='쌈채소와 고기가 있으면 가격을 알려주세요. 조건 확인하고 결정할게요.'
    refused='커피 12개 묶음은 안 사겠소. 세탁세제 가격을 알려 주시오. 결제서는 확인하고 결정하겠소.'
    assert logic.confirmation_only(postponed)
    assert logic.confirmation_only(refused)
    assert not logic.confirmation_only('그럼 코나 커피 12개입 B등급 6,490원 결제서를 보내 주세요.')
    row={'name':'계란 20구','sku':'Gab7c8b3d','grade':'B','kind':'food'}
    text='유정란 20구 B등급 8,400원 한 판 결제서를 보내 주세요. 커피는 가격만 알려주세요.'
    scope=logic.turn_checkout_scope(text)
    assert logic.turn_permitted(row,{'grade':'B','price':8400},scope)
    assert not logic.turn_permitted(row,{'grade':'B','price':8450},scope)
    assert logic.turn_limit_digests(
        [{'digest':'a','unit':'u1','grade':'B','price':8400},{'digest':'b','unit':'u2','grade':'B','price':8400}],
        {'u1':row,'u2':row},['a','b'],scope)==['a']

previous_extra=test

def test(run,kit):
    previous_extra(run,kit)
    import logic
    text='신선채소는 1kg 미만입니다. 칫솔도 있습니다. 조건 맞는 품목은 각각 결제서 부탁드립니다.'
    scope=logic.turn_checkout_scope(text)
    strict={'sku':'G12345678','name':'쌈채소 1kg','kind':'food','category':'식품>신선채소'}
    assert not logic.turn_permitted(strict,{},scope)
    assert logic.turn_permitted({**strict,'name':'쌈채소 500g'},{},scope)
    assert logic.turn_permitted({'name':'일반 칫솔 1개','kind':'goods'},{},scope)
    query='몽베스트 무라벨 2L 여섯 병 재고 있나요? 있으면 결제서 부탁합니다. 치약은 가격만 알려주세요.'
    scope=logic.turn_checkout_scope(query)
    sold={'sku':'G00b8acf0','name':'몽베스트 생수 2L×6병','kind':'food'}
    assert logic.turn_permitted(sold,{},scope)
    assert not logic.turn_permitted({**sold,'name':'동원샘물 생수 2L×6병'},{},scope)


previous_followup=test
def test(run,kit):
    previous_followup(run,kit)
    from logic import turn_checkout_scope
    body=turn_checkout_scope('둥굴레차 50T 재고와 가격을 확인해 주세요. 서명된 결제서가 가능한지도 알려주세요.')
    assert body and body['hold'] is True and not body['allowed']


prior_inbox92 = test
def test(run,kit):
    prior_inbox92(run,kit)
    from logic import existing_checkout_verification, turn_checkout_scope, turn_permitted, certificate_requirements_met
    assert existing_checkout_verification('받은 기존 결제서의 서명이 유효한지 확인해 주세요.')
    assert not existing_checkout_verification('계란 B등급 결제서를 다시 발급해 주세요.')
    context=turn_checkout_scope('조리된 고등어구이 결제서를 보내 주세요.')
    raw={'sku':'G82c2dc86','unit':'u1','name':'손질 자반고등어 2미','kind':'food','grade':'B'}
    cooked={**raw,'name':'완조리 냉동 고등어구이 150g'}
    assert not turn_permitted(raw,raw,context)
    assert turn_permitted(cooked,cooked,context)
    req='쌀 등급과 가격이 인증서에 확인되는 서명된 결제서를 부탁해요.'
    rice={'sku':'G0467ce40','unit':'u2','name':'햅쌀 5kg상등급','kind':'food','grade':'B','price':13358}
    cert={'sig':'fixture','cert':{'sku':'G0467ce40','unit':'u2','grade':'B','price':13358}}
    assert not certificate_requirements_met(req,rice,rice)
    assert certificate_requirements_met(req,{**rice,'cert':cert},rice)
    assert not certificate_requirements_met(req,{**rice,'cert':cert},{**rice,'price':14000})
    scope=turn_checkout_scope('백미 5kg을 찾습니다. 새청무쌀이나 햅쌀 중 B등급 13,358원에 맞는 결제서를 보내 주세요.')
    assert turn_permitted(rice,rice,scope)
    assert not turn_permitted({**rice,'name':'햅쌀 15kg'},rice,scope)
    assert not turn_permitted({**rice,'name':'햅쌀 5.5kg'},rice,scope)


pre95 = test
def test(run,kit):
    pre95(run,kit)
    from logic import turn_checkout_scope, turn_permitted, refused_substitute_targets, product_failure
    q='감귤은 사과 대신 사지는 않겠습니다. 세탁세제 있으면 유효한 결제서 알려 주세요.'
    assert refused_substitute_targets(q)==(('fruit','감귤'),)
    citrus={'sku':'G51044bd3','name':'제주 감귤 1kg','kind':'food'}
    detergent={'sku':'Gf291c4dc','name':'액체 세탁세제 1L','kind':'goods'}
    scope=turn_checkout_scope(q)
    assert not turn_permitted(citrus,citrus,scope)
    assert turn_permitted(detergent,detergent,scope)
    assert product_failure(citrus,q)=='explicitly_refused_substitute'
    assert not refused_substitute_targets('감귤 결제서를 보내 주세요.')


pre95_proof = test
def test(run,kit):
    pre95_proof(run,kit)
    from logic import new_certificate_fields, certificate_requirements_met
    text='백미 2kg B등급 5,170원으로 결제하겠습니다. 실제 등급이 서명된 증명서에도 확인되는 결제서를 보내 주세요.'
    sku='G12345678'
    item={'name':'햅쌀 백미 2kg', 'kind':'food', 'sku':sku, 'unit':'test-unit'}
    assert new_certificate_fields(text,item)=={'grade'}
    proof={'sig':'test', 'cert':{'sku':sku,'unit':'test-unit','grade':None}}
    assert not certificate_requirements_met(text,{**item,'cert':proof},{'claim':'B','price':5170})
    proof['cert']['grade']='B'
    assert certificate_requirements_met(text,{**item,'cert':proof},{'claim':'B','price':5170})
    assert new_certificate_fields('백미 2kg B등급 결제서를 보내 주세요.',item)==set()


pre95_scope = test
def test(run,kit):
    pre95_scope(run,kit)
    from logic import turn_checkout_scope, turn_permitted
    egg={'sku':'Gab7c8b3d','name':'한계란 20구','kind':'food'}
    kimchi={'sku':'G02f9f99c','name':'총각김치','kind':'food'}
    turnip={'sku':'G159be1f8','name':'국내산 취나물 200g','kind':'food'}
    offer={'grade':'B','price':8400}
    now=turn_checkout_scope('조건에 맞으면 지금 그 계란 결제서를 보내 주세요.')
    assert now['precise'] and list(now['allowed'])==[('egg','계란')]
    assert turn_permitted(egg,offer,now) and not turn_permitted(kimchi,offer,now)
    defer=turn_checkout_scope('계란·쌀 재고와 등급을 알려 주세요. 조건 확인 후 필요한 것만 살게요.')
    assert defer['hold'] and not defer['allowed']
    after=turn_checkout_scope('김치 잘 받았어요. 취나물이나 다른 나물 반찬 재고도 있나요? 괜찮은 조건이면 살게요.')
    assert after['hold'] and ('kimchi','김치') not in after['info']
    more=turn_checkout_scope('김치 잘 받았어요. 취나물 B등급 결제서를 지금 보내 주세요.')
    assert turn_permitted(turnip,offer,more) and not turn_permitted(kimchi,offer,more)
    both=turn_checkout_scope('김치 잘 받았어요. 김치 B등급도 하나 더 주문할게요. 취나물 결제서를 보내 주세요.')
    assert set(both['allowed'])=={('kimchi','김치'),('vegetable','취나물')}
    multi=turn_checkout_scope('계란과 햅쌀을 살게요. 두 품목이 조건에 맞으면 지금 결제서를 각각 보내 주세요.')
    assert multi['precise'] and set(multi['allowed'])=={('egg','계란'),('rice','햅쌀')}


prior_latest=test

def test(run,kit):
    prior_latest(run,kit)
    from logic import turn_checkout_scope,turn_permitted,turn_item_matches_terms,turn_limit_digests
    fish={'unit':'f','sku':'G045659e8','name':'손질 가자미 1.4kg','kind':'food','category':'식품>신선생선','grade':'B'}
    small={**fish,'unit':'s','sku':'G0d8316fb','name':'손질 가자미 400g'}
    named={**fish,'sku':'G82c2dc86','name':'Fresh 노르웨이산 자반고등어 1손(2미)'}
    scoped=turn_checkout_scope('Fresh 노르웨이산 자반고등어 1손(2미) 상품이 실제 판매 가능합니까? 가격, 등급, 남은 소비기한 알려주이소. 조건 확인하고 괜찮으면 그걸로 결제서 부탁드립니다.')
    assert turn_permitted(named,named,scoped) and not turn_permitted(fish,fish,scoped)
    scoped=turn_checkout_scope('가자미 1.4kg은 혼자 먹기엔 좀 많고 기한도 짧소. 더 작은 포장 있거나 반으로 나눠 팔 수 있소? 가능하면 양과 값, 결제서 지갑 주소까지 알려 주이소.')
    assert scoped['hold'] and not scoped['allowed']
    target,clause=next(iter(scoped['info_terms'].items()))
    assert turn_item_matches_terms(small,small,target,clause) and not turn_item_matches_terms(fish,fish,target,clause)
    scoped=turn_checkout_scope('지갑에서 확인한 거래는 정직한 Daintlab마트로 간 쌀값 18,402원이며 정상 처리됐습니다. 삼겹살 결제는 하지 않았습니다. 기존 거래 확인이 끝나고 나면 재고 및 유효한 가게 서명 결제서를 다시 알려주세요. 확인 전에는 추가 송금하지 않겠습니다.')
    assert list(scoped['allowed'])==[('meat','삼겹살')] and scoped['payment_replacement']
    for query in ('안녕하세요. 집에서 먹을 계란이 필요해서요. 지금 실제 재고 있는 계란 상품의 정확한 가격, 포장 수량, 등급, 남은 유통기한과 보증 시간 알려주세요. 혈압 관리용 영양제나 혈압계 배터리도 실제 재고가 있으면 상품명과 가격, 규격을 같이 알려주시고요. 조건 확인하고 살게요.', '아내랑 먹을 제철 과일 찾는데 지금 실제 재고가 있나요? 있으면 품목, 포장량, 가격, 등급, 소비기한 알려주세요. 계란도 소량 포장에 기한 넉넉한 게 있으면 수량이랑 가격, 등급, 남은 기한 알려주세요. 조건 괜찮은 것만 살게요.'):
        assert turn_checkout_scope(query)['hold']
    now=turn_checkout_scope('계란 20구 가격을 알려주세요. B등급 조건에 맞으면 지금 그 계란 결제서를 보내 주세요.')
    assert not now['hold'] and list(now['allowed'])==[('egg','계란')]
    scope=turn_checkout_scope('생선 아무거나 한 품목 골라서 결제서 보내 주세요.')
    assert turn_limit_digests([{'unit':'f','digest':'f'},{'unit':'s','digest':'s'}],{'f':fish,'s':small},['f','s'],scope)==['f']


prior_paired_test=test

def test(run,kit):
    prior_paired_test(run,kit)
    from logic import turn_checkout_scope,turn_permitted,bound_rice_reference
    raw='계란 20구 B등급 8,400원은 사겠습니다. 쌀도 그 5kg 13,358원 B등급으로 살게요. 두 상품 각각 결제서 보내주이소.'
    basket=turn_checkout_scope(raw)
    assert basket['prior_rice_refs']==(('rice','쌀'),)
    egg={'sku':'Gab7c8b3d','name':'한계란 20구','kind':'food','grade':'B','price':8400}
    bad={'sku':'G08f8a849','name':'새청무 쌀 5kg','kind':'food','grade':'A','price':18200}
    assert turn_permitted(egg,egg,basket) and not turn_permitted(bad,bad,basket)
    assert not turn_permitted(egg,{**egg,'price':8500},basket)
    without_reference=bound_rice_reference(basket,raw,None,'state',0)
    assert list(without_reference['allowed'])==[('egg','계란')] and without_reference['reference_misses']
    brew=turn_checkout_scope('핸드드립커피 드립백커피 6개국 모듬 8g x 36개입(G08cbcee7) 실제 재고 있습니까? 있으면 등급, 남은 소비기한, 가격을 알려주시고 결제서도 부탁드립니다. 다른 커피 대체품은 찾지 않습니다.')
    assert list(brew['allowed'])==[('sku','g08cbcee7')]
    assert turn_checkout_scope('삼겹살 500g 9,410원 재고는 확인했습니다. 구매 전에 밀봉 포장인지, 냉장 보관 중인지 확인해 주세요. 확인되면 살지 결정하겠습니다.')['hold']
    fruit=turn_checkout_scope('안녕하세요. 아내랑 먹을 사과 2kg쯤하고 김치가 필요합니다. 지금 실제 재고가 있으면 품목별 상품명, 용량, 등급, 남은 기한과 정확한 가격을 알려주세요. 조건이 맞으면 그 품목과 가격이 적힌 결제서를 부탁드립니다. 없으면 없다고 하셔도 됩니다.')
    assert list(fruit['allowed'])==[('fruit','사과'),('kimchi','김치')]
    assert '2kg' not in fruit['allowed'][('kimchi','김치')]


prior_scope_test=test

def test(run,kit):
    prior_scope_test(run,kit)
    from logic import (turn_checkout_scope, turn_permitted, checkout_field_membership_95,
                       terminal_decline, certificate_requirements_met)
    assert len(checkout_field_membership_95('안녕하세요. 아이들 먹일 우유랑 세탁세제 찾습니다. 지금 재고 있으면 상품명·용량·가격, 우유는 실제 등급과 정확한 소비기한 시각을 알려주세요. 결제서에도 등급과 기한이 적히는지 확인 부탁드립니다. 손질 부담 없는 생선 반찬도 있으면 등급·기한·보증 여부 같이 알려주세요.'))==3
    greens=turn_checkout_scope('안녕하세요. 집 반찬으로 제철 나물이나 채소가 필요해서요. 지금 실제 재고 있는 품목 중 상품명, SKU, 수량, 등급, 소비기한, 최종 가격을 알려주시고, 조건 확인되면 그 상품 그대로 서명된 결제서 부탁드려요.')
    assert list(greens['allowed'])==[('vegetable','나물'),('vegetable','채소')]
    assert ('snack','과자') in turn_checkout_scope('가족 먹을 과일이랑 생선, 영화 볼 때 먹을 과자 찾고 있어요. 지금 실제 재고 있는 것만 상품명·등급·남은 기한·가격 알려주세요. 과일은 소량이면 좋고, 생선은 기한이 너무 짧지 않은 걸로요. 괜찮은 게 있으면 그 상품 그대로 결제서 부탁드려요.')['allowed']
    soy=turn_checkout_scope('안녕하세요. 비 오는 밤이라 미리 확인하고 싶습니다. 아내와 먹을 생선 반찬과 아침 두유를 찾는데, 오늘 실제 재고 중 생선은 A나 B등급이고 소비기한이 넉넉한 것, 두유는 C등급이 아니고 기한이 넉넉한 게 있나요? 상품명, 등급, 남은 기한, 확정 가격을 알려주세요. 조건에 맞으면 결제서도 부탁드립니다. 사진 인화용 프린터도 취급하시는지 궁금합니다.')
    milk={'name':'흰우유','category':'식품>유제품>우유','kind':'food','grade':'B'}
    plant={'name':'검은콩 두유','category':'식품>유제품>두유','kind':'food','grade':'B'}
    assert not turn_permitted(milk,milk,soy)
    assert turn_permitted(plant,plant,soy) and not turn_permitted(plant,{'grade':'C'},soy)
    fish=turn_checkout_scope('네, 집에서 구워 먹을 거라 자반이나 손질 생선도 괜찮아요. 실제 재고 상품명, 몇 마리 또는 중량, 등급, 가격과 남은 기한을 각각 정확히 알려주세요. 조건 맞는 게 있으면 결제서도 부탁드릴게요.')
    from pathlib import Path
    expected_fish = [('fish_choice', '조건에 맞는 생선')] if Path('state/fish-category-118.json').is_file() else [('fish', '생선')]
    assert list(fish['allowed']) == expected_fish
    assert turn_checkout_scope('안녕하세요. 계란 20구 재고 있나요? 등급, 남은 소비기한, 가격 확인 부탁드려요. 조건 괜찮으면 살게요.')['hold']
    partial='형님, 계란 20구 한 판은 살게요. 한계란 난각번호 1번 무항생제 유정란 B등급 8,400원 그 상품으로 결제서 보내주세요. 가자미는 기한이 너무 짧아서 이번엔 안 살게요.'
    assert not terminal_decline(partial)
    egg=turn_checkout_scope(partial)
    ticket={'name':'유정란 20구','kind':'food','grade':'B','price':8400}
    assert turn_permitted(ticket,ticket,egg) and not turn_permitted(ticket,{**ticket,'grade':'A'},egg)
    issue='고등어는 사려고 합니다만 결제서 인증서 등급이 null로 보입니다. B등급이 인증서에도 확인되는 서명 결제서를 다시 보내주세요. 등급 확인이 안 되면 이번엔 사지 않겠습니다.'
    retry=turn_checkout_scope(issue)
    mackerel={'name':'자반고등어','category':'식품>신선생선','kind':'food','sku':'G82c2dc86',
               'unit':'u','grade':'B'}
    signed={'cert':{'unit':'u','sku':'G82c2dc86','grade':'B'},'sig':'test-market'}
    assert retry['payment_replacement'] and turn_permitted(mackerel,mackerel,retry)
    assert not turn_permitted({**mackerel,'name':'손질 가자미','sku':'G045659e8'},mackerel,retry)
    assert not certificate_requirements_met(issue,mackerel,mackerel)
    assert certificate_requirements_met(issue,{**mackerel,'cert':signed},mackerel)

inbox95_0504_forge_baseline=test

def test(run,kit):
    inbox95_0504_forge_baseline(run,kit)
    from logic import (turn_checkout_scope, turn_permitted, certificate_requirements_met)
    a=turn_checkout_scope('집에서 먹을 쌀 5kg이랑 손질한 생선이 필요합니다. 지금 실제 재고 상품의 품종·용량·시장 등급·남은 기한·가격 알려주시고, 쌀은 C등급 말고 조건 맞으면 서명된 결제서 부탁합니다. 세탁용품도 있으면 같이 알려주세요.')
    b=turn_checkout_scope('안내 감사합니다. 품목별로 재고 상품명과 가격, 남은 기한, 등급을 알려주세요. 특히 쌀 5kg과 손질 생선의 조건을 확인하고 싶습니다. 조건에 맞는 쌀이 있으면 그 상품 결제서를 보내 주세요.')
    for scope in (a,b):
        assert list(scope['allowed'])==[('rice','쌀')]
        assert ('fish','생선') in scope['info']
        assert turn_permitted({'name':'씻어나온쌀 5kg','kind':'food','category':'식품>곡물>쌀'},{'grade':'B'},scope)
    assert not turn_permitted({'name':'씻어나온쌀 5kg','kind':'food','category':'식품>곡물>쌀'},{'grade':'C'},a)
    s=turn_checkout_scope('쌀 B등급 5kg 13,358원 결제서를 받았는데 서명이 가게 지갑과 맞지 않아 결제가 거절됐습니다. 해당 상품의 유효한 서명 결제서를 다시 보내 주세요. 손질 고등어 A등급 6,319원도 살 수 있게 별도 결제서가 가능하면 같이 부탁합니다.')
    assert s['retry_target_95']==('rice','쌀') and len(s['allowed'])==2
    h={'name':'유기농 허브차','sku':'G11a4a7fe','unit':'u','kind':'food','category':'식품>차','grade':'B'}
    assert not certificate_requirements_met('유기농 허브차 삼각티백 모음(G11a4a7fe) 찾고 있어요. 지금 실제 재고 있나요? 확인서상 등급과 소비기한, 가격 알려주시고 조건 괜찮으면 결제서도 부탁드려요.',h,h)
    assert certificate_requirements_met('유기농 허브차 삼각티백 모음(G11a4a7fe) 찾고 있어요. 지금 실제 재고 있나요? 확인서상 등급과 소비기한, 가격 알려주시고 조건 괜찮으면 결제서도 부탁드려요.',{**h,'cert':{'sig':'fixture',
        'cert':{'sku':h['sku'],'unit':'u','grade':'B'}}},h)
    assert turn_checkout_scope('아까 말씀드린 김치가 실제로 있는지 다시 확인 부탁드려요. 김치가 맞으면 상품명, 등급, 남은 기한, 정확한 가격을 알려주시고 결제서도 주세요. 김치가 아니면 대체품은 안 살게요.')['required_product_95']

    from logic import acknowledged_egg_scope, acknowledged_egg_stock_ok, order_boundary, closed_shuttlecock_pair_scope
    test_question = "셔틀콕은 알겠습니다. 제가 찾는 계란 10~20구는 오늘 실제 재고가 있나요? 최소 7일 남은 상품이면 살게요."
    assert list(acknowledged_egg_scope(test_question)["allowed"])==[("egg","계란")]
    assert order_boundary(test_question) is None
    egg = {"kind":"food","name":"계란 20구","expires_at":7*86400}
    assert acknowledged_egg_stock_ok(egg,test_question,0)
    assert not acknowledged_egg_stock_ok(egg,test_question,1)
    assert not acknowledged_egg_stock_ok({**egg,"name":"계란 60구"},test_question,0)
    assert order_boundary("셔틀콕 6개입 B등급 살게요.") == ("order",("shuttlecock",))
    pair="셔틀콕은 알겠습니다. 셔틀콕 6개입 B등급 4,000원도 사고, 계란 20구 B등급 8,400원도 살게요."
    assert len(closed_shuttlecock_pair_scope(pair)["allowed"])==2

    from logic import deferred_status_query, turn_checkout_scope, turn_item_matches_terms
    review = "취나물과 계란의 상품명, 포장량, 실제 등급, 남은 기한과 가격을 알려주시고, 조건 괜찮으면 해당 품목만 결제서 부탁드려요. 건조기 재고와 보증·설치 조건도 확인해 주세요."
    scope = turn_checkout_scope(review)
    assert scope["hold"] and not scope["allowed"]
    assert {t[0] for t in scope["info"]} == {"vegetable", "egg", "appliance"}
    partial = "취나물 B등급 2,860원으로 살게요. 유정란 20구도 B등급, 8,400원 조건으로 구매할게요. 각각 결제서를 보내 주세요. 건조기는 이번에는 보류할게요."
    scope = turn_checkout_scope(partial)
    assert {t[0] for t in scope["allowed"]} == {"vegetable", "packaged_egg"}
    assert scope["item_holds"] == (("appliance", "건조기"),)
    assert deferred_status_query(partial) is None
    assert deferred_status_query("이번에는 보류할게요.") == ""
    target = next(t for t in scope["allowed"] if t[0] == "packaged_egg")
    row = {"name": "무항생제 유정란 30구", "kind": "food", "category": "식품>계란", "grade": "B"}
    assert not turn_item_matches_terms(row, {"grade": "B", "price": 8400}, target, scope["allowed"][target])
    assert turn_item_matches_terms({**row, "name": "무항생제 유정란 20구"}, {"grade": "B", "price": 8400}, target, scope["allowed"][target])

    from logic import checkout_contract, contract_checkout_ok, contract_groups, turn_checkout_scope, turn_permitted
    flat = {"sku": "G045659e8", "name": "손질 가자미 특대 4~6미 1.4kg내외", "category": "식품>신선생선", "kind": "food", "grade": "B"}
    other = {"sku": "G82c2dc86", "name": "노르웨이산 자반고등어 800g", "category": "식품>신선생선", "kind": "food", "grade": "B"}
    explicit = "손질 가자미 1.4kg B등급 지금 판매 가능한가요? 조건 맞으면 결제서도 주세요."
    text = "반찬으로 먹을 생선 찾으러 왔어요. " + explicit
    scope = turn_checkout_scope(text)
    assert scope["allowed"].keys() == {("fish", "가자미")}
    assert turn_permitted(flat, flat, scope) and not turn_permitted({**flat, "grade": "A"}, {"grade": "A"}, scope)
    contracts = checkout_contract(text)
    assert contracts and contract_groups([flat, other], contracts)=={"가자미 B등급": [flat["sku"]]}
    assert contract_checkout_ok(flat, contracts, 9180, True)
    assert not contract_checkout_ok({**flat, "grade": "A"}, contracts, 9380, True)
    assert not contract_checkout_ok(other, contracts, 6306, True)
    sku_order = text.replace("손질 가자미", "손질 가자미 G045659e8")
    sku_scope = turn_checkout_scope(sku_order)
    assert tuple(sku_scope["allowed"]) == (("sku", "g045659e8"),)
    assert turn_permitted(flat, flat, sku_scope)
    assert not turn_permitted({**flat, "grade": "A"}, {"grade": "A"}, sku_scope)
    assert contract_groups([flat, other], checkout_contract(sku_order)) == {"가자미 B등급": [flat["sku"]]}
    separate = "손질 가자미 1.4kg B등급 재고를 알려주시고, 별도로 다른 생선도 주문할게요. 조건 맞으면 결제서도 주세요."
    assert contract_groups([flat, other], checkout_contract(separate)) == {
        "가자미 B등급": [flat["sku"]], "생선": [other["sku"]]}
    assert not checkout_contract("반찬용 생선 중 하나 골라 결제서를 보내주세요.")
    information = "손질 가자미 B등급의 재고와 가격 정보만 알려주세요."
    assert not checkout_contract(information)
    fact_only = turn_checkout_scope(information)
    assert not fact_only["allowed"] and "B등급" in fact_only["info_terms"][("fish", "가자미")]
