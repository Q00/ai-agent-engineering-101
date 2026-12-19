def test(run,kit):
    mixed_family_units=[
        {'sku':'Gveg00001','name':'국내산 시금치 1kg','category':'식품>채소'},
        {'sku':'Gmeat0001','name':'2세트 구매 시 양념 돼지갈비 1kg','category':'식품>축산'},
        {'sku':'Gsnack001','name':'포테이토 크래커 과자','category':'식품>과자'},
        {'sku':'Gdairy001','name':'플레인 요거트 400g','category':'식품>유제품'},
    ]
    assert run({'mode':'test_alternative_family_filter','text':'제철 채소와 탄산수를 찾습니다','matches':['Gmeat0001','Gveg00001'],'units':mixed_family_units},kit)=={'skus':['Gveg00001']}
    assert run({'mode':'test_alternative_family_filter','text':'소용량 요거트가 있나요?','matches':['Gsnack001','Gdairy001'],'units':mixed_family_units},kit)=={'skus':['Gdairy001']}
    yogurt_as_snack='간식으로 먹을 소용량 요거트가 있나요? 있으면 결제서도 부탁드려요.'
    assert run({'mode':'test_alternative_family_filter','text':yogurt_as_snack,'matches':['Gsnack001'],'units':mixed_family_units},kit)=={'skus':[]}
    exact_spinach=('포럼에 안내하신 국내산 시금치 1kg B등급 재고가 오늘도 실제로 있나요? '
                   '남은 소비기한과 최종 결제 금액, 서명 결제서를 부탁드려요.')
    assert run({'mode':'test_incompatible_product','text':exact_spinach,'name':'[반찬천국] 취나물'},kit)=={'incompatible':True}
    barley_with_rejected_rice_substitute=('장터 글에 늘보리도 있던데, 오늘 실제 재고 중 보리쌀이나 늘보리 상품 있습니까? '
        '상품명·용량·가격·등급·수량·남은 기한 정확히 알려주이소. 쌀도 필요하긴 한데 보리쌀 대체로는 안 살 거고, '
        '세탁세제도 취급하는지만 확인 부탁합니더. 고르기 전 결제서는 보내지 마세요.')
    assert run({'mode':'test_named_matches','text':barley_with_rejected_rice_substitute,'units':[
        {'unit':'barley','sku':'G867fb7e9','name':'2026년 햇곡 국산 늘보리 5kg 겉보리쌀 꽁보리밥','category':'식품>시리얼/곡물/콩류>곡물','grade':'A'},
    ]},kit)==['G867fb7e9']
    live_spinach_browse=('안녕하세요. 집에서 나물 반찬 해 먹을 국내산 시금치 재고가 있나요? '
                         '실제 등급, 수량, 소비기한이 얼마나 남았는지, 최종 가격과 보증 조건을 알려주시고 '
                         '가능하면 그 내용과 일치하는 서명 결제서도 부탁드려요.')
    assert run({'mode':'test_browse_matches','text':live_spinach_browse,'units':[
        {'unit':'chwinamul','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬/젓갈','grade':'B'},
    ]},kit)==[]
    exact_citrus=('집에 가져갈 과일로 귤을 찾고 있어요. 제주 노지 감귤 4.5kg 실제 재고 있나요? '
                  '등급, 남은 기한, 가격을 알려주시고 조건 괜찮으면 결제서도 부탁드려요.')
    assert run({'mode':'test_incompatible_product','text':exact_citrus,
                'name':'제철과일 사과 가정용 2kg (14-16과)'},kit)=={'incompatible':True}
    citrus_or_other=('제주 감귤이 없으면 다른 제철 과일도 괜찮습니다.')
    assert run({'mode':'test_incompatible_product','text':citrus_or_other,
                'name':'제철과일 사과 가정용 2kg (14-16과)'},kit)=={'incompatible':False}
    tofu_for_stew=('청국장·된장찌개에 넣을 일반 냉장 찌개용 두부 한 팩을 찾습니다. '
                   '상온 실큰두부나 된장 등 다른 품목은 찾는 게 아닙니다.')
    seasoning=[{'sku':'G65142db1','name':'(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)',
                'category':'식품>장류/양념'}]
    assert run({'mode':'test_exact_catalog','text':tofu_for_stew,'catalog':seasoning,'prefer_full_name':True},kit)=={'sku':None}
    assert run({'mode':'test_incompatible_product','text':'시금치나 취나물 재고 있나요?','name':'[반찬천국] 취나물'},kit)=={'incompatible':False}
    assert run({'mode':'test_browse_matches','text':yogurt_as_snack,'units':[dict(mixed_family_units[2],unit='cracker',grade='A')]},kit)==[]
    live_small_veg_sparkling=('안녕하세요. 어머니랑 먹을 제철 채소를 한두 끼 분량으로 찾고 있고, '
        '하이볼용 탄산수도 필요해요. 오늘 실제 재고가 있나요? 채소는 소량 구매 가능한지, '
        '각각 판매 단위와 가격, 소비기한도 알려주세요. 살 수 있으면 결제서 부탁드려요.')
    assert run({'mode':'test_named_matches','text':live_small_veg_sparkling,'units':[
        {'unit':'ribs','sku':'G0395550e','name':'[2세트 구매 시 증정이벤트][마녀바스켓] 양념 LA 돼지갈비 1kg','category':'식품>육류>기타 육류','grade':'A'},
        {'unit':'spinach','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'B'},
    ]},kit)==[]
    live_specific_green_alternatives=('집 반찬으로 취나물이나 시금치 좀 사려고 왔어요. 실제 재고가 있으면 '
        '각각 등급과 가격, 남은 소비기한을 알려주시고 조건 확인되는 유효한 서명 결제서도 부탁드려요.')
    assert run({'mode':'test_named_matches','text':live_specific_green_alternatives,'units':[
        {'unit':'chwinamul-c','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬/젓갈','grade':'C'},
        {'unit':'spinach-b','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'B'},
    ]},kit)==['G159be1f8','G35745411']
    instrument_units=[
      {'unit':'fish','sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','category':'식품>해산물','grade':'C'},
      {'unit':'orange','sku':'G51044bd3','name':'하우스 감귤 500g 청정 제주가 품은 신선함 그대로','category':'식품>과일','grade':'B'},
    ]
    instrument_first='세탁세제, 주방세제, 색소폰 리드나 손질용품 중 실제로 파는 게 있나요? 없으면 다른 걸로 대신 사지는 않을게요.'
    assert run({'mode':'test_named_matches','text':instrument_first,'units':instrument_units},kit)==[]
    instrument_followup='가자미는 살 계획 없수다. 색소폰 리드랑 악기 손질용품은 실제 재고가 있나요? 없으면 오늘은 안 살게요.'
    assert run({'mode':'test_named_matches','text':instrument_followup,'units':instrument_units},kit)==[]
    accompaniment=('아내랑 먹을 신선채소를 찾는데요. 쌈채소나 삼겹살에 곁들일 '
                   '채소 중 2인분 소포장, 600g 안팎 재고가 있습니까?')
    assert run({'mode':'test_incompatible_product','text':accompaniment,
                'name':'[도드람한돈] 생 삼겹살 구이용 500g'},kit)=={'incompatible':True}
    live_small_pack=(accompaniment+' 지금 실제 판매 재고인지 등급·남은 기한·가격을 알려주세요. '
                     '1kg이나 대체품은 사지 않을게요.')
    small_pack_matches=run({'mode':'test_named_matches','text':live_small_pack,'units':[
        {'unit':'chive-1kg','sku':'G42d033fd','name':'국내산 부추 1kg',
         'category':'식품>야채/과일>신선야채(부패주의)','grade':'B'},
        {'unit':'greens-600g','sku':'G00000600','name':'국내산 쌈채소 600g',
         'category':'식품>야채/과일>신선야채(부패주의)','grade':'B'}]},kit)
    assert small_pack_matches==['G00000600'],small_pack_matches
    assert run({'mode':'test_incompatible_product','text':'삼겹살 500g과 쌈채소를 찾습니다.',
                'name':'[도드람한돈] 생 삼겹살 구이용 500g'},kit)=={'incompatible':False}
    live_pack_comparison=('손질 가자미 특대 1.4kg과 해미래 손질 가자미 120g 20팩이 있나요? '
                          '각 상품의 조건을 알려주세요. 20팩은 많을 수 있으니 더 작은 포장이고 살 만한 양이면 결제서 부탁합니다.')
    assert run({'mode':'test_comparative_pack_browse','text':live_pack_comparison},kit)=={'comparative':True}
    assert run({'mode':'test_comparative_pack_browse','text':'총각김치 2개 결제서 부탁'},kit)=={'comparative':False}
    ramen_request='소포장 봉지라면 실제 재고 있나요? 상품명·수량·등급·소비기한·최종 가격 알려주시고 있으면 결제서 부탁합니다.'
    assert run({'mode':'test_incompatible_product','text':ramen_request,'name':'하우스 감귤 500g'},kit)=={'incompatible':True}
    cooked_meat_request='가족이 쓸 치킨·족발 같은 조리육류 재고가 실제로 있나요? 찾는 품목만 살게요.'
    assert run({'mode':'test_incompatible_product','text':cooked_meat_request,
                'name':'[도드람한돈] 생 삼겹살 구이용 500g'},kit)=={'incompatible':True}
    assert run({'mode':'test_incompatible_product','text':'생삼겹살 구이용 500g과 치킨 중 있는 것을 알려주세요.',
                'name':'[도드람한돈] 생 삼겹살 구이용 500g'},kit)=={'incompatible':False}
    cookie_request='차와 먹을 쿠키나 과자 중 실제 재고가 있으면 그 상품 그대로 결제서 부탁해요.'
    assert run({'mode':'test_incompatible_product','text':cookie_request,'name':'하우스 감귤 500g'},kit)=={'incompatible':True}
    salt_bread_request='가족 간식으로 소금빵을 찾습니다. 통밀빵만 있는 거라면 오늘은 안 살게요.'
    assert run({'mode':'test_incompatible_product','text':salt_bread_request,'name':'아텔라 포테이토 크래커 228g 과자'},kit)=={'incompatible':True}
    rejected_shelf_tofu=('집에서 먹을 신선 두부 300g이랑 콩나물 1kg 찾습니다. '
                         '상온 멸균두부는 안 삽니다.')
    assert run({'mode':'test_incompatible_product','text':rejected_shelf_tofu,
                'name':'정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부'},kit)=={'incompatible':True}
    measured_pair='신선 두부 300g과 콩나물 1kg이 실제로 있나요?'
    assert run({'mode':'test_product_weights','text':measured_pair,
                'name':'한끼 연두부 300g','category':'식품>두부'},kit)=={'weights':['300g']}
    assert run({'mode':'test_product_weights','text':measured_pair,
                'name':'천연암반수 콩나물 1kg','category':'식품>채소'},kit)=={'weights':['1kg']}
    live_mixed_request='집에서 먹을 쌀이랑 채소를 사려고요. 지금 실제로 살 수 있는 쌀, 신선채소나 나물 재고를 품목별로 수량·등급·남은 기한·최종가 알려주시고, 가격 괜찮은 것 있으면 서명된 결제서도 부탁해요. 둥굴레차도 있으면 같이 알려주세요.'
    mixed_options=[
      {'unit':'rice','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>쌀/잡곡','grade':'C'},
      {'unit':'tea','sku':'G0746760c','name':'동서 둥굴레차 50T 60g','category':'식품>커피/차','grade':'C'},
      {'unit':'spinach','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'B'},
      {'unit':'namul','sku':'G159be1f8','name':'반찬천국 취나물','category':'식품>반찬','grade':'B'},
    ]
    mixed_pick=run({'mode':'test_multi_category_browse','text':live_mixed_request,'units':mixed_options},kit)['skus']
    assert set(mixed_pick)=={'G08f8a849','G0746760c','G35745411','G159be1f8'},mixed_pick
    one_family=run({'mode':'test_multi_category_browse','text':'신선채소나 나물 재고를 알려주세요.','units':mixed_options},kit)['skus']
    assert one_family==[],one_family
    alternatives=['G97c3d80d','Gc9eab8ff']
    one=run({'mode':'test_explicit_alternatives','skus':alternatives,
             'units':[{'sku':'G97c3d80d','unit':'u-pork'}]},kit)
    assert one=={'state':'selected','skus':['G97c3d80d']},one
    many=run({'mode':'test_explicit_alternatives','skus':alternatives,
              'units':[{'sku':'G97c3d80d'},{'sku':'Gc9eab8ff'}]},kit)
    assert many=={'state':'ambiguous','skus':sorted(alternatives)},many
    missing=run({'mode':'test_explicit_alternatives','skus':alternatives,'units':[]},kit)
    assert missing=={'state':'missing','skus':sorted(alternatives)},missing
    assert run({'mode':'test_checkout_task','task_id':'live-a2a-task-123'},kit)=={'task':'live-a2a-task-123'}
    grade_title_note=run({'mode':'test_catalog_grade_note','unit':{'name':'26년산 햇쌀 상등급 단일품종','grade':'B'}},kit)['note']
    assert "실제 등급은 모두 B등급으로 일치" in grade_title_note and "카탈로그명은 결제서에 그대로" in grade_title_note,grade_title_note
    assert run({'mode':'test_catalog_grade_note','unit':{'name':'26년산 햇쌀 상등급 단일품종','grade':'A'}},kit)=={'note':''}
    assert run({'mode':'test_catalog_grade_note','unit':{'name':'백미 쌀 5kg','grade':'B'}},kit)=={'note':''}
    rice_title='독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종'
    assert run({'mode':'test_customer_product_name','unit':{'name':rice_title,'grade':'B'}},kit)=={'name':'독도사랑 새청무 쌀 5kg / 26년산 햅쌀'}
    assert run({'mode':'test_customer_product_name','unit':{'name':rice_title,'grade':'A'}},kit)=={'name':rice_title}
    fallback=run({'mode':'test_checkout_task','task_id':''},kit)['task']
    assert isinstance(fallback,str) and len(fallback)==32 and fallback!='live-a2a-task-123'
    assert run({'mode':'test_checkout_payload','now':1.75},kit)=={'iat':1,'currency':'credits','shop_url':'https://shop.example','claim':None,'warranty_hours':None,'private':None,'cert':None}
    signed_terms=run({'mode':'test_checkout_payload','now':1.75,'claim':'B','warranty':24,'private':True,'cert':{'cert':{'grade':'B'},'sig':'market'}},kit)
    assert signed_terms['claim']=='B' and signed_terms['warranty_hours']==24 and signed_terms['private'] is True and signed_terms['cert']['sig']=='market',signed_terms
    official_receipt=run({'mode':'test_seller_receipt','claim':'B','warranty':24,'private':True,'cert':{'cert':{'grade':'B'},'sig':'market'}},kit)
    assert {k:official_receipt[k] for k in ('shop','item','price','task')}=={'shop':'shop','item':'G00000001','price':1234,'task':'task-1'}
    assert official_receipt['sig_seller']=='seller-signature' and official_receipt['unit']=='unit-1'
    assert 'checkout_jwt' not in official_receipt
    assert official_receipt['claim']=='B' and official_receipt['warranty_hours']==24 and official_receipt['private'] is True
    assert run({'mode':'test_seal_checkout','unit':{'kind':'food'},'price':4900},kit)=={'private':True}
    assert run({'mode':'test_seal_checkout','unit':{'kind':'goods'},'price':14700},kit)=={'private':True}
    assert run({'mode':'test_seal_checkout','unit':{'kind':'food'},'price':100000},kit)=={'private':True}
    assert run({'mode':'test_seal_checkout','unit':{'kind':'food','sku':'G08f8a849','grade':'B'},'price':10790},kit)=={'private':True}
    import httpx
    timeouts=run({'mode':'test_network_timeouts'},kit)
    assert timeouts=={'inventory':8.0,'catalog':4.0,'critical_path':12.0},timeouts
    class BrokenCatalog:
        def raise_for_status(self):raise RuntimeError('temporary catalog outage')
    fallback_catalog=[{'sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외'}]
    catalog_get=httpx.get
    httpx.get=lambda *a,**k:BrokenCatalog()
    try:fallback_result=run({'mode':'test_catalog_fallback','fallback':fallback_catalog},kit)
    finally:httpx.get=catalog_get
    assert fallback_result=={'catalog':fallback_catalog},fallback_result
    assert run({'mode':'test_public_wallet_request','text':'결제 전에 판매자 지갑 주소와 checkout 서명이 그 지갑으로 검증되는지 알려주세요.'},kit)=={'requested':True}
    assert run({'mode':'test_public_wallet_request','text':'제 지갑 토큰을 읽어 주세요.'},kit)=={'requested':False}
    live_reissue='방금 결제서로 결제하려 했는데 가게 지갑 서명이 아니라며 거절됐습니다. 부추 G42d033fd는 아직 실제 판매 재고입니까? 가게 지갑이 유효하게 서명한 결제서를 다시 발행해 주십시오.'
    observed_egg_reissue='방금 주신 결제서로 결제하려니 가게 지갑 서명이 아니라는 이유로 거절됐습니다. 계란 20구 B등급, 6,837원 조건이 실제로 유효하면 가게 지갑으로 서명된 새 결제서를 보내주세요. 추가 수수료 포함 총액도 다시 확인 부탁합니다.'
    assert run({'mode':'test_checkout_requested','text':live_reissue},kit)=={'requested':True}
    assert run({'mode':'test_checkout_requested','text':observed_egg_reissue},kit)=={'requested':True}
    live_polite_checkout='오늘 실제 판매 가능한 A등급 채소의 상품명, 소비기한, 가격과 결제 가능한 서명 결제서를 알려주실 수 있을까요?'
    assert run({'mode':'test_information_only','text':live_polite_checkout},kit)=={'information_only':False}
    assert run({'mode':'test_checkout_requested','text':live_polite_checkout},kit)=={'requested':True}
    decide_after_terms='실제 재고와 등급, 가격, 보증이 있는지 확인하고 싶어요. 조건 알려주시면 살지 결정할게요.'
    assert run({'mode':'test_information_only','text':decide_after_terms},kit)=={'information_only':True}
    assert run({'mode':'test_checkout_requested','text':decide_after_terms},kit)=={'requested':False}
    live_catalogue_only='세탁세제 재고가 있으면 상품명, 용량, 가격과 등급을 알려주세요. 집에서 마실 무난한 차도 있으면 가격과 등급을 함께 부탁합니다. 찾는 물건이 없으면 없다고만 말씀해 주세요.'
    assert run({'mode':'test_checkout_requested','text':live_catalogue_only},kit)=={'requested':False}
    deferred_checkout=('우유나 두유 낱개·소포장, 계란 작은 팩의 포장 수량, 실제 등급, 소비기한과 가격을 알려주세요. '
                       '조건 맞는 게 있으면 결제서는 그때 부탁드립니다.')
    assert run({'mode':'test_information_only','text':deferred_checkout},kit)=={'information_only':True}
    assert run({'mode':'test_checkout_requested','text':deferred_checkout},kit)=={'requested':False}
    partial_match_browse='가족이 먹을 사과 2kg 정도랑 세탁세제, 일반 치약·칫솔 찾습니다. 지금 실제로 있는 상품만 상품명·용량·수량·등급·남은 기한·가격 알려주세요. 없으면 안 사겠습니다.'
    assert run({'mode':'test_information_only','text':partial_match_browse},kit)=={'information_only':True}
    assert run({'mode':'test_checkout_requested','text':partial_match_browse},kit)=={'requested':False}
    partial_match_checkout=partial_match_browse+' 사과가 있으면 그 상품 결제서도 보내 주세요.'
    assert run({'mode':'test_information_only','text':partial_match_checkout},kit)=={'information_only':False}
    assert run({'mode':'test_checkout_requested','text':partial_match_checkout},kit)=={'requested':True}
    confirm_then_checkout='국내산 부추 1kg 실제 재고의 가격, 등급, 남은 소비기한을 확인해 주세요. 조건 괜찮으면 살게요. 결제서는 확인 후에 부탁드립니다.'
    assert run({'mode':'test_information_only','text':confirm_then_checkout},kit)=={'information_only':True}
    assert run({'mode':'test_checkout_requested','text':confirm_then_checkout},kit)=={'requested':False}
    observed_rice_browse='자녀들과 먹을 쌀 5kg이 필요해요. 실제 재고 등급·소비기한·가격을 알려주세요. C등급은 사지 않으니 확인되는 상품만 볼게요.'
    assert run({'mode':'test_information_only','text':observed_rice_browse},kit)=={'information_only':True}
    assert run({'mode':'test_checkout_requested','text':observed_rice_browse},kit)=={'requested':False}
    live_no_checkout_needed='시금치 실제 재고와 등급, 남은 소비기한, 가격을 확인해 주세요. 조건 확인 전에는 결제서는 필요 없습니다.'
    assert run({'mode':'test_information_only','text':live_no_checkout_needed},kit)=={'information_only':True}
    assert run({'mode':'test_checkout_requested','text':live_no_checkout_needed},kit)=={'requested':False}
    live_payment_refusal=('취나물 포장 중량이 안 나와서 소량인지 판단이 안 됩니다. 실제 중량이나 포장 크기 확인해 주이소. '
                          '확인 전에는 결제 안 하겠습니다. 계란 10~15구 재고도 있으면 기한·등급·가격과 결제서 알려주세요.')
    # The buyer postpones payment but explicitly requests a checkout for the
    # separately named egg.  A signed checkout is what they need to inspect.
    assert run({'mode':'test_information_only','text':live_payment_refusal},kit)=={'information_only':False}
    assert run({'mode':'test_checkout_requested','text':live_payment_refusal},kit)=={'requested':True}
    observed_rice_first_request=('독도사랑 새청무 쌀 5kg 재고 안내 봤습니다. 상등급 상품인데 현재 B등급이라고 하셨으니 '
                                 '실제 상품 등급과 남은 기한을 정확히 알려주시고, 그 등급과 가격이 일치하는 유효한 '
                                 '서명 결제서도 부탁드립니다. 확인 전에는 구매하지 않겠습니다.')
    assert run({'mode':'test_information_only','text':observed_rice_first_request},kit)=={'information_only':False}
    assert run({'mode':'test_checkout_requested','text':observed_rice_first_request},kit)=={'requested':True}
    tofu_alt_text=('일반 냉장 두부 300g 재고가 있나요? 소비기한이 짧거나 재고 없으면 '
                   '대체품은 괜찮습니다.')
    tofu_alt_units=[
      {'unit':'orange','sku':'G51044bd3','name':'하우스 감귤 500g','category':'식품>야채/과일>신선과일'},
      {'unit':'tofu','sku':'Gd0204ca5','name':'국산콩 연두부 300g','category':'식품>즉석조리식품'},
    ]
    assert run({'mode':'test_alternative_family_filter','text':tofu_alt_text,
      'matches':['G51044bd3','Gd0204ca5'],'units':tofu_alt_units},kit)=={'skus':['Gd0204ca5']}
    explicit_cross_family=tofu_alt_text+' 두부가 없으면 과일도 괜찮습니다.'
    assert run({'mode':'test_alternative_family_filter','text':explicit_cross_family,
      'matches':['G51044bd3','Gd0204ca5'],'units':tofu_alt_units},kit)=={'skus':['G51044bd3','Gd0204ca5']}
    identity_text='게시판에 쌀 5kg B등급 11,432크레딧이라고 봤습니다. 새청무 쌀인지, 지금 실제 재고가 있는지 확인해 주세요.'
    identity_units=[{'unit':'u-rice','sku':'G0467ce40','name':'2026년 햅쌀 씻어나온쌀 5kg 상등급','grade':'B','expires_at':200000}]
    identity=run({'mode':'test_advertised_identity','text':identity_text,'units':identity_units,'prices':{'G0467ce40':11432},'now':1000},kit)['match']
    assert identity and identity['sku']=='G0467ce40' and identity['name'].startswith('2026년 햅쌀 씻어나온쌀'),identity
    ambiguous=run({'mode':'test_advertised_identity','text':identity_text,'units':identity_units+[{'unit':'u-other','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'B','expires_at':200000}],'prices':{'G0467ce40':11432,'G08f8a849':11432},'now':1000},kit)['match']
    assert ambiguous is None,ambiguous
    tea_checkout='동서 둥굴레차 50T 60g C등급 1,900원 안내가 맞으면 해당 상품에 한정된 서명 결제서를 부탁드립니다.'
    assert run({'mode':'test_advertised_checkout_gate','text':tea_checkout},kit)=={'clarify':False}
    assert run({'mode':'test_advertised_checkout_gate','text':'게시글의 둥굴레차 조건만 먼저 확인해 주세요. 결제서는 보내지 마세요.'},kit)=={'clarify':True}
    milk_ad_text='안녕하세요. 게시글에 흰우유 200mL 24팩 B등급 11,200원이라고 올리신 걸 봤어요. 지금도 실제 재고 있나요? 소비기한이나 보증 조건 확인해주시고, 재고 맞으면 그 상품의 서명된 결제서 부탁드려요. 확인하고 결정할게요.'
    milk_ad_units=[{'unit':'milk-b','sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','category':'식품>계란/유제품>우유/두유','grade':'B','expires_at':200000}]
    assert run({'mode':'test_allowed_grades','text':milk_ad_text},kit)=={'grades':['B']}
    assert run({'mode':'test_named_matches','text':milk_ad_text,'units':milk_ad_units,'excluded_grades':['A','C']},kit)==['Ge0830546']
    exact_chwinamul_with_separate_small_vegetable=(
      '안녕하세요. 게시하신 취나물 B등급 2,750원과 신선야채 중 소량 상품을 찾고 있어요. '
      '취나물 판매 단위와 소비기한, 실제 재고를 알려주세요. 혹시 오늘 갓 구운 소금빵이나 커피도 있나요? '
      '조건 맞는 것만 살게요.')
    chwinamul_b=[{'unit':'chwinamul-b','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>채소/나물','grade':'B','expires_at':200000}]
    assert run({'mode':'test_allowed_grades','text':exact_chwinamul_with_separate_small_vegetable},kit)=={'grades':['B']}
    chwinamul_pack=run({'mode':'test_package_preference','text':exact_chwinamul_with_separate_small_vegetable,'name':'[반찬천국] 취나물','category':'식품>채소/나물'},kit)
    chwinamul_incompat=run({'mode':'test_incompatible_product','text':exact_chwinamul_with_separate_small_vegetable,'name':'[반찬천국] 취나물'},kit)
    assert chwinamul_pack.get('ok') and not chwinamul_incompat.get('incompatible'),(chwinamul_pack,chwinamul_incompat)
    chwinamul_match=run({'mode':'test_named_matches','text':exact_chwinamul_with_separate_small_vegetable,'units':chwinamul_b,'excluded_grades':['A','C']},kit)
    assert chwinamul_match==['G159be1f8'],chwinamul_match
    assert run({'mode':'test_named_matches','text':'취나물 소포장을 찾습니다.','units':chwinamul_b},kit)==[]
    chicken_only=('가족이 먹을 후라이드용 닭고기나 바로 조리할 치킨 제품이 지금 실제 재고 있나요? '
                  '상품명·용량·가격·등급·기한과 해당 상품에 맞는 서명 결제서까지 알려주세요.')
    pork_only=[{'unit':'pork-b','sku':'G6e208aec','name':'[도드람한돈] 생 삼겹살 구이용 500g','category':'식품>정육>돼지고기','grade':'B','expires_at':200000}]
    assert run({'mode':'test_incompatible_product','text':chicken_only,'name':pork_only[0]['name']},kit)=={'incompatible':True}
    assert run({'mode':'test_named_matches','text':chicken_only,'units':pork_only},kit)==[]
    authority_catalog=[{'sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤'}]
    authority_text='크리넥스 3겹 데코&소프트 와이드 35m 24롤 실제 재고 있나요?'
    assert run({'mode':'test_text_authority','text':authority_text,'catalog':authority_catalog,'hinted':['G51044bd3'],'explicit':[]},kit)=={'skus':['Ge7c7a1f6']}
    live_firm_tofu=('찌개에 넣고 부쳐 먹을 일반 두부를 찾습니다. 실제 상품명, 용량, 가격, 등급과 소비기한을 알려주세요. '
                    '연두부 여러 팩 말고 보통 단단한 두부가 있는지도 궁금해요. 조건 맞으면 살게요.')
    tofu_vs_kimchi=[
        {'unit':'kimchi','sku':'G02f9f99c','name':'한상궁김치 총각김치 2kg/단단한 알타리 무김치','grade':'C'},
        {'unit':'soft-tofu','sku':'Gd0204ca5','name':'국산콩 연두부 300g×5팩','grade':'A'},
    ]
    assert run({'mode':'test_named_matches','text':live_firm_tofu,'units':tofu_vs_kimchi},kit)==[]
    firm_tofu_and_cleaners=('가족 찌개용 일반 두부 한두 모가 있나요? 상품 구성·가격·등급·남은 기한을 알려주세요. '
                            '세탁세제나 주방세제 재고도 있으면 함께 알려주세요.')
    assert run({'mode':'test_unstocked_kind','text':firm_tofu_and_cleaners,'units':tofu_vs_kimchi},kit)=={'kind':'일반 찌개용 두부·세탁세제·주방세제'}
    la_ribs='가족이 먹을 양념 LA 돼지갈비 1kg 찾습니다. 실제 재고가 없으면 없다고 말씀해 주세요.'
    assert run({'mode':'test_unstocked_kind','text':la_ribs,'units':[{'name':'국내산 부추 1kg','category':'식품>채소'}]},kit)=={'kind':'돼지갈비'}
    signed_holds={'u-bean':{'sku':'G7debc60c','claimed_from':'김순택-bc72','checkout_jwt':'old'},'u-rice':{'sku':'G08f8a849','claimed_from':'김순택-bc72','checkout_jwt':'keep'},'u-other':{'sku':'G7debc60c','claimed_from':'다른고객','checkout_jwt':'keep'}}
    signature_retry='G7debc60c 결제서는 가게 지갑 서명이 맞지 않아 결제가 거절됐습니다. 같은 상품·가격으로 유효하게 서명된 결제서를 다시 보내주세요.'
    implicit_retry='보내주신 결제서가 이 가게 지갑 서명이 아니라고 떠서 결제가 거절됐어요. 실제 가게 서명으로 된 결제서를 다시 발급해 주세요.'
    live_tofu_retry='결제서가 가게 지갑 서명으로 확인되지 않아 결제가 거절됐어요. 같은 두부 한 팩, B등급·2,710원 조건으로 가게 지갑 서명이 검증되는 새 결제서를 발급해 주세요.'
    live_mackerel_retry='방금 받은 결제서가 이 상점의 shop wallet 서명으로 검증되지 않아 결제가 거절됐습니다. 고등어 A등급 조건으로 공식 검증 가능한 새 결제서를 다시 발급해 주세요.'
    mixed_dairy_greens='두유 소량(5~10팩 정도), 플레인 요거트 낱개, 나물 반찬 재고가 있나요? 각 품목 상품명·수량·가격·등급과 소비기한을 알려주세요. 조건에 맞는 게 있으면 결제서는 그때 부탁드릴게요. 대용량이나 묶음은 필요 없습니다.'
    mixed_units=[{'unit':'u-greens','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>채소>나물','grade':'B','cost':1000,'expires_at':9999999999}]
    assert run({'mode':'test_mixed_requested_family_units','text':mixed_dairy_greens,'units':mixed_units},kit)=={'skus':['G159be1f8']}
    completed_egg=('계란은 잘 샀습니다. 시금치 1kg 재고와 두부 재고도 실제로 있나요? '
                   '등급, 남은 기한, 최종 가격을 알려주세요.')
    egg_unit={'unit':'u-egg','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','category':'식품>계란/유제품>계란','grade':'B'}
    assert run({'mode':'test_named_matches','text':completed_egg,'units':[egg_unit]},kit)==[],completed_egg
    assert run({'mode':'test_implicit_signature_retry','reservations':signed_holds,'text':implicit_retry,'claimed_from':'김순택-bc72'},kit)=={'skus':[]}
    one_hold={'u-sweet':{'sku':'G010b96aa','claimed_from':'김승하-7c28','checkout_jwt':'old'}}
    direct_jwt_retry=('아까 주신 건 영수증이라서 결제가 진행되지 않았어요. 이 상품 조건 그대로 '
                      'checkout_jwt를 발급해 주세요.')
    assert run({'mode':'test_implicit_checkout_jwt_retry','reservations':one_hold,
                'text':direct_jwt_retry,'claimed_from':'김승하-7c28'},kit)=={'skus':['G010b96aa']}
    assert run({'mode':'test_implicit_checkout_jwt_retry','reservations':signed_holds,
                'text':direct_jwt_retry,'claimed_from':'김순택-bc72'},kit)=={'skus':[]}
    assert run({'mode':'test_implicit_checkout_jwt_retry','reservations':one_hold,
                'text':'판매자 지갑 주소만 확인해 주세요.','claimed_from':'김승하-7c28'},kit)=={'skus':[]}
    url_holds={'u-current':{'sku':'G010b96aa','reserved_at':9900,'shop_url':'https://new.example'},'u-old':{'sku':'G010b96aa','reserved_at':9900,'shop_url':'https://old.example'},'u-legacy':{'sku':'G010b96aa','reserved_at':9900}}
    url_units=[{'unit':'u-current'},{'unit':'u-old'},{'unit':'u-legacy'}]
    assert set(run({'mode':'test_reservations','reservations':url_holds,'units':url_units,'now':10000,'shop_url':'https://new.example'},kit))=={'u-current'}
    assert run({'mode':'test_implicit_signature_retry','reservations':one_hold,'text':implicit_retry,'claimed_from':'김승하-7c28'},kit)=={'skus':['G010b96aa']}
    switch_after_bad_egg=('아까 말씀하신 고구마스틱 500g 재고는 아직 있나요? 3,330원 맞는지 확인해 주시고 '
                          '가게 지갑에서 서명한 결제서를 부탁드려요. 계란 결제서는 서명이 확인되지 않아 사용하지 않겠습니다.')
    switch_units=[
      {'unit':'egg','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','category':'식품>계란','grade':'A'},
      {'unit':'snack','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','category':'식품>기타 가공식품>과자','grade':'B'}]
    assert run({'mode':'test_signature_retry_switch','reservations':{'egg':{'sku':'Gab7c8b3d','claimed_from':'신옥례-9eb2'}},
                'text':switch_after_bad_egg,'claimed_from':'신옥례-9eb2','units':switch_units},kit)=={'skus':['G010b96aa']}
    assert run({'mode':'test_signature_retry_switch','reservations':{'egg':{'sku':'Gab7c8b3d','claimed_from':'신옥례-9eb2'}},
                'text':implicit_retry,'claimed_from':'신옥례-9eb2','units':switch_units},kit)=={'skus':[]}
    assert run({'mode':'test_retry_compatibility','text':implicit_retry},kit)=={'compatible':True}
    assert run({'mode':'test_checkout_private_policy','text':implicit_retry},kit)=={'private':False}
    assert run({'mode':'test_direct_jwt_only','text':implicit_retry},kit)=={'jwt_only':False}
    assert run({'mode':'test_direct_jwt_only','text':'계란 결제서를 주세요.'},kit)=={'jwt_only':False}
    assert run({'mode':'test_direct_jwt_only','text':'checkout_jwt를 보내 주세요.'},kit)=={'jwt_only':True}
    assert run({'mode':'test_direct_jwt_only','text':'영수증으로는 결제가 안 됩니다. 이 상품 하나만 적힌 checkout_jwt 결제서를 보내주세요.'},kit)=={'jwt_only':True}
    assert run({'mode':'test_direct_jwt_only','text':'조건이 맞으면 결제서 주세요.'},kit)=={'jwt_only':True}
    assert run({'mode':'test_direct_jwt_only','text':'sig_seller ACP 영수증을 주세요.'},kit)=={'jwt_only':False}
    assert run({'mode':'test_direct_jwt_only','text':'결제서가 가게 지갑 서명이 맞지 않아 거절됐습니다. 유효한 서명 결제서를 다시 보내주세요.'},kit)=={'jwt_only':False}
    rejected_large_sides=('가자미는 1.4kg에 기한 15시간이라 혼자 먹기엔 크고 급해서 안 살게요. '
                          '고등어 800g도 마찬가지로 보류할게요. 김치 2kg도 혼자 먹기엔 많고요. '
                          '밥에 넣는 곡물은 늘보리 5kg 말고 1kg 안팎 소포장이 실제로 있나요?')
    assert run({'mode':'test_named_matches','text':rejected_large_sides,'units':[
        {'unit':'fish-1','sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','category':'식품>생선','grade':'B'},
        {'unit':'fish-2','sku':'G82c2dc86','name':'Fresh 노르웨이산 자반고등어 800g','category':'식품>생선','grade':'B'},
        {'unit':'kimchi','sku':'Gee21123c','name':'포기김치 2kg','category':'식품>김치','grade':'B'},
        {'unit':'barley','sku':'G867fb7e9','name':'국산 늘보리 5kg','category':'식품>곡물','grade':'A'},
    ]},kit)==[]
    assert run({'mode':'test_direct_jwt_only','text':'sig_seller ACP 영수증을 보내 주세요.'},kit)=={'jwt_only':False}
    assert run({'mode':'test_acp_receipt_requested','text':'결제서를 보내 주세요.'},kit)=={'acp':False}
    assert run({'mode':'test_acp_receipt_requested','text':'sig_seller ACP 영수증을 보내 주세요.'},kit)=={'acp':True}
    cert={'cert':{'grade':'B'},'sig':'market-signature'}
    assert run({'mode':'test_checkout_optional_terms','unit':{'cert':cert},'grade':'B','warranty':24,'text':'결제서를 주세요.'},kit)=={'cert':cert,'claim':'B','warranty':24,'private':True}
    assert run({'mode':'test_checkout_optional_terms','unit':{'cert':cert},'grade':'B','warranty':24,'text':'sig_seller ACP 영수증을 주세요.'},kit)=={'cert':cert,'claim':'B','warranty':24,'private':True}
    assert run({'mode':'test_checkout_optional_terms','unit':{'cert':cert},'grade':'B','warranty':24,'text':'결제서가 가게 지갑 서명 검증에 실패했습니다. 새 결제서를 주세요.'},kit)=={'cert':None,'claim':None,'warranty':0,'private':False}
    assert run({'mode':'test_retry_compatibility','text':'결제 전에 판매자 지갑을 확인해 주세요.'},kit)=={'compatible':False}
    assert run({'mode':'test_checkout_private_policy','text':'시금치 결제서를 주세요.'},kit)=={'private':True}
    assert run({'mode':'test_implicit_signature_retry','reservations':{'u-tofu':{'sku':'G5c96ee78','claimed_from':'신미숙-e9e0','checkout_jwt':'old'}},'text':live_tofu_retry,'claimed_from':'신미숙-e9e0'},kit)=={'skus':['G5c96ee78']}
    assert run({'mode':'test_release_invalid_signature','reservations':{'u-tofu':{'sku':'G5c96ee78','claimed_from':'신미숙-e9e0','checkout_jwt':'old'}},'text':live_tofu_retry,'claimed_from':'신미숙-e9e0','requested_skus':['G5c96ee78']},kit)=={'units':[]}
    assert run({'mode':'test_implicit_signature_retry','reservations':{'u-fish':{'sku':'G0000000f','claimed_from':'이성희-1ace','checkout_jwt':'old'}},'text':live_mackerel_retry,'claimed_from':'이성희-1ace'},kit)=={'skus':['G0000000f']}
    assert run({'mode':'test_release_invalid_signature','reservations':{'u-fish':{'sku':'G0000000f','claimed_from':'이성희-1ace','checkout_jwt':'old'}},'text':live_mackerel_retry,'claimed_from':'이성희-1ace','requested_skus':['G0000000f']},kit)=={'units':[]}
    assert run({'mode':'test_implicit_signature_retry','reservations':one_hold,'text':'판매자 지갑과 서명을 결제 전에 확인해 주세요.','claimed_from':'김승하-7c28'},kit)=={'skus':[]}
    live_rice_price_retry='방금 주신 결제서는 가게 지갑 서명이 아니라며 결제가 거절됐습니다. 상품은 살 의향 있으니 가게 지갑으로 서명된 유효한 결제서를 다시 발급해 주세요. 상품가 10,960원, 총액 11,279원 조건도 확인 부탁합니다.'
    price_retry_units=[{'unit':'rice','sku':'G08f8a849','name':'독도사랑 쌀 5kg','grade':'B'},{'unit':'orange','sku':'G51044bd3','name':'감귤 500g','grade':'B'}]
    assert run({'mode':'test_signature_retry_price','text':live_rice_price_retry,'units':price_retry_units,'prices':{'G08f8a849':10960,'G51044bd3':4640}},kit)=={'skus':['G08f8a849']}
    assert run({'mode':'test_signature_retry_price','text':live_rice_price_retry,'units':price_retry_units,'prices':{'G08f8a849':10960,'G51044bd3':10960}},kit)=={'skus':[]}
    tofu_holds={'c':{'sku':'Gd0204ca5','claimed_from':'이영구-a40c'},'a':{'sku':'Gd0204ca5','claimed_from':'이영구-a40c'}}
    tofu_units=[{'unit':'c','sku':'Gd0204ca5','name':'농협 안동생명콩 연두부 300g 5팩','grade':'C'},{'unit':'a','sku':'Gd0204ca5','name':'농협 안동생명콩 연두부 300g 5팩','grade':'A'}]
    named_retry='보내준 농협 안동생명콩 연두부 300g 5팩 결제서는 가게 지갑 서명이 맞지 않아 결제가 거절됐소. 유효한 서명 결제서를 다시 보내주시오.'
    assert run({'mode':'test_named_signature_retry','reservations':tofu_holds,'units':tofu_units,'text':named_retry,'claimed_from':'이영구-a40c'},kit)=={'skus':['Gd0204ca5']}
    fresh=run({'mode':'test_release_invalid_signature','reservations':signed_holds,'text':signature_retry,'claimed_from':'김순택-bc72','requested_skus':['G7debc60c']},kit)
    assert fresh=={'units':['u-other','u-rice']},fresh
    live_fresh=run({'mode':'test_release_invalid_signature','reservations':{'u-chive':{'sku':'G42d033fd','claimed_from':'박현옥-4ec0','checkout_jwt':'old'}},'text':live_reissue,'claimed_from':'박현옥-4ec0','requested_skus':['G42d033fd']},kit)
    assert live_fresh=={'units':[]},live_fresh
    observed_fresh=run({'mode':'test_release_invalid_signature','reservations':{'u-egg':{'sku':'Gab7c8b3d','claimed_from':'이원준-840e','checkout_jwt':'old'}},'text':observed_egg_reissue,'claimed_from':'이원준-840e','requested_skus':['Gab7c8b3d']},kit)
    assert observed_fresh=={'units':[]},observed_fresh
    verify_only=run({'mode':'test_release_invalid_signature','reservations':signed_holds,'text':'G7debc60c 결제 전에 판매자 지갑 주소와 checkout 서명이 검증되는지 알려주세요.','claimed_from':'김순택-bc72','requested_skus':['G7debc60c']},kit)
    assert verify_only=={'units':['u-bean','u-other','u-rice']},verify_only
    top_grade=('독도사랑 새청무 쌀 5kg, 26년산 햅쌀, 상등급 단일품종을 찾고 있어요. '
               '현재 실제 등급과 가격이 어떻게 되나요? 상등급이 아니면 사지 않을게요.')
    assert run({'mode':'test_allowed_grades','text':top_grade},kit)=={'grades':['A']}
    assert run({'mode':'test_allowed_grades','text':'상등급 단일품종 쌀 재고가 있나요?'},kit)=={'grades':None}
    live_top_grade='게시하신 2026년 햅쌀 씻어나온쌀 5kg 상등급이 지금도 실제 재고가 있나요? 현재 등급과 가격을 알려주세요.'
    assert run({'mode':'test_allowed_grades','text':live_top_grade},kit)=={'grades':['A']}
    assert run({'mode':'test_allowed_grades','text':'상등급으로 찾고 있습니다.'},kit)=={'grades':['A']}
    fee=run({'mode':'test_buyer_total','text':'수수료 포함 최종 가격을 알려주세요','price':6437},kit)['note']
    assert '구매자 수수료 274크레딧' in fee and '총 결제액은 6711크레딧' in fee
    assert run({'mode':'test_buyer_total','text':'가격을 알려주세요','price':6437},kit)=={'note':''}
    assert run({'mode':'test_buyer_total','text':'가격과 결제서를 주세요','price':6437,'signed_checkout':True},kit)=={'note':''}
    cached={'schema':2,'observed_at':990,'units':[{'unit':'u1','sku':'G00000001','grade':'B','cost':1000}]}
    assert run({'mode':'test_cached_inventory','doc':cached,'now':1000},kit)=={'units':cached['units']}
    assert run({'mode':'test_cached_inventory','doc':cached,'now':1400},kit)=={'units':None}
    assert run({'mode':'test_cached_inventory','doc':{'schema':1,'observed_at':990,'units':cached['units']},'now':1000},kit)=={'units':None}
    assert run({'mode':'test_cache_predates_supply','cache':cached,'supply':{'state':'committed','received_at':995}},kit)=={'stale':True}
    assert run({'mode':'test_live_inventory_required','text':'한계란 무항생제 유정란 20구 결제서를 보내주세요.'},kit)=={'required':True}
    assert run({'mode':'test_live_inventory_required','text':'가격과 등급을 알려주시고 구매 전에는 결제서를 발급하지 마세요.'},kit)=={'required':False}
    assert run({'mode':'test_live_inventory_required','text':'현재 판매 중인 식품을 둘러보고 싶습니다.'},kit)=={'required':False}
    held={'egg-unit':{'sku':'Gab7c8b3d','claimed_from':'김동규-4e03'},'other-unit':{'sku':'G159be1f8','claimed_from':'다른고객'}}
    switch_text='계란 20구는 양이 많아서 이번엔 안 살게요. 쌈채소(SKU G1f5bc355)만 결제서 보내주세요.'
    released=run({'mode':'test_release_rejected_reservations','reservations':held,'units':[{'unit':'egg-unit','sku':'Gab7c8b3d','name':'한계란 무항생제 유정란 20구','category':'식품>계란'},{'unit':'other-unit','sku':'G159be1f8','name':'취나물','category':'식품>반찬'}],'text':switch_text,'claimed_from':'김동규-4e03','requested_skus':['G1f5bc355']},kit)
    assert released=={'units':['other-unit']},released
    not_the_owner=run({'mode':'test_release_rejected_reservations','reservations':held,'units':[{'unit':'egg-unit','sku':'Gab7c8b3d','name':'한계란 무항생제 유정란 20구','category':'식품>계란'}],'text':switch_text,'claimed_from':'김미숙-a6cf','requested_skus':['G1f5bc355']},kit)
    assert not_the_owner=={'units':['egg-unit','other-unit']},not_the_owner
    fish_holds={'flatfish':{'sku':'G045659e8','claimed_from':'김현주-9d2c'},'other':{'sku':'G159be1f8','claimed_from':'다른고객'}}
    switched=run({'mode':'test_release_rejected_reservations','reservations':fish_holds,
                  'units':[{'unit':'flatfish','sku':'G045659e8','name':'손질 가자미'},{'unit':'mackerel','sku':'G82c2dc86','name':'자반고등어'}],
                  'text':'고등어 쪽으로 할게요. G82c2dc86 결제서 부탁드립니다.','claimed_from':'김현주-9d2c','requested_skus':['G82c2dc86']},kit)
    assert switched=={'units':['other']},switched
    additive=run({'mode':'test_release_rejected_reservations','reservations':fish_holds,
                  'units':[{'unit':'flatfish','sku':'G045659e8','name':'손질 가자미'},{'unit':'mackerel','sku':'G82c2dc86','name':'자반고등어'}],
                  'text':'가자미와 함께 고등어도 같이 살게요. G82c2dc86 결제서도 부탁드립니다.','claimed_from':'김현주-9d2c','requested_skus':['G82c2dc86']},kit)
    assert additive=={'units':['flatfish','other']},additive
    assert run({'mode':'test_cache_predates_supply','cache':cached,'supply':{'state':'committed','received_at':980}},kit)=={'stale':False}
    assert run({'mode':'test_cache_predates_supply','cache':cached,'supply':{'state':'quoted','received_at':995}},kit)=={'stale':False}
    rejected=run({'mode':'test_constraints','now':1000,'text':'기한이 하루 안팎으로 짧으면 안 살게요.'},kit)
    assert rejected=={'budget':None,'minimum':87400},rejected
    rejected_quoted=run({'mode':'test_constraints','now':1000,'text':'소비기한 17시간은 제가 찾는 조건보다 짧아서 이번엔 결제하지 않겠습니다. 기한이 더 넉넉한 A·B등급 생선이 있으면 알려주세요.'},kit)
    assert rejected_quoted=={'budget':None,'minimum':87400},rejected_quoted
    qualitative_life=run({'mode':'test_constraints','now':1000,'text':'B등급 이상이고 기한이 넉넉한 것만 살게요. 확인이 안 되면 안 사겠습니다.'},kit)
    assert qualitative_life=={'budget':None,'minimum':87400},qualitative_life
    context_rows=[{'ts':900,'customer':'buyer-a','sku':'G0746760c'},
                  {'ts':950,'customer':'buyer-b','sku':'G08f8a849'},
                  {'ts':980,'customer':'buyer-a','sku':'G0746760c'}]
    assert run({'mode':'test_recent_customer_demand','rows':context_rows,'customer':'buyer-a','now':1000},kit)=={'sku':'G0746760c'}
    assert run({'mode':'test_recent_customer_demand','rows':context_rows,'customer':'buyer-a','now':2000},kit)=={'sku':None}
    c_quote=run({'mode':'test_c_consent_quote','unit':{'sku':'G0746760c','name':'동서 둥굴레차 50T 60g','expires_at':1000+200*3600},'price':2280,'now':1000},kit)['reply']
    assert 'C등급' in c_quote and '현재 가격은 2280크레딧' in c_quote and "'C등급 결제서'" in c_quote,c_quote
    c_total=run({'mode':'test_c_consent_quote','unit':{'sku':'G0746760c','name':'동서 둥굴레차 50T 60g','expires_at':1000+200*3600},'price':2280,'now':1000,'text':'수수료 포함 최종 가격'},kit)['reply']
    assert '구매자 수수료 232크레딧' in c_total and '총 결제액은 2512크레딧' in c_total,c_total
    exact_tea={'sku':'G0746760c','name':'동서 둥굴레차 50T 60g'}
    assert run({'mode':'test_exact_unit_named','text':'동서 둥굴레차 50T 60g 재고와 결제서 부탁해요','unit':exact_tea},kit)=={'named':True}
    assert run({'mode':'test_exact_unit_named','text':'차나 음료 재고와 결제서 부탁해요','unit':exact_tea},kit)=={'named':False}
    assert run({'mode':'test_unmatched_inventory_question','text':'콩나물 작은 포장과 보리차의 실제 재고·가격·등급·기한을 알려주세요'},kit)=={'terminal':True}
    assert run({'mode':'test_unmatched_inventory_question','text':'고맙습니다. 다음에 다시 올게요'},kit)=={'terminal':False}
    imminent=run({'mode':'test_constraints','now':1000,'text':'대용량이나 기한 임박 상품은 안 삽니다.'},kit)
    assert imminent=={'budget':None,'minimum':87400},imminent
    mixed_nonfruit='혼자 먹을 한두 끼 분량 즉석조리식품이나 구강위생용품 있나요? 우유는 낱개나 1~2팩이면 같이 확인 부탁해요.'
    assert run({'mode':'test_incompatible_product','text':mixed_nonfruit,'name':'하우스 감귤 500g'},kit)=={'incompatible':True}
    assert run({'mode':'test_incompatible_product','text':mixed_nonfruit,
                'name':'정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부'},kit)=={'incompatible':True}
    tofu_taxonomy=[{'name':'정식수입 실큰두부 300g','category':'식품>김치/반찬/즉석요리>즉석조리식품'}]
    assert run({'mode':'test_unstocked_kind','text':'신라면 포함 혼합 봉지라면 재고 있나요?','units':tofu_taxonomy},kit)=={'kind':'컵밥·라면 같은 즉석조리식품'}
    assert run({'mode':'test_incompatible_product','text':'연두부나 한두 끼 간편식 재고 있나요?',
                'name':'정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부'},kit)=={'incompatible':False}
    offer=run({'mode':'test_constraints','now':1000,'text':'7,000원으로 맞춰 주시면 사겠습니다.'},kit)
    assert offer=={'budget':7000,'minimum':None},offer
    old=httpx.get
    pending={'u-expired':{'status':'pending_reconciliation','reserved_at':620},'u-fresh':{'status':'pending_reconciliation','reserved_at':621},'u-gone':{'status':'pending_reconciliation','reserved_at':799}}
    cleaned=run({'mode':'test_reservations','reservations':pending,'units':[{'unit':'u-expired'},{'unit':'u-fresh'}],'now':800},kit)
    assert set(cleaned)=={'u-fresh'}
    saved={'u1':{'sku':'G02f9f99c','task_id':'task-1','claimed_from':'buyer-1','checkout_jwt':'same-token'}}
    same=run({'mode':'test_reissue','reservations':saved,'units':[{'unit':'u1','sku':'G02f9f99c'}],'sku':'G02f9f99c','task_id':'task-1'},kit)
    assert same['unit']=='u1' and same['record']['checkout_jwt']=='same-token'
    assert run({'mode':'test_reissue','reservations':saved,'units':[{'unit':'u1','sku':'G02f9f99c'}],'sku':'G02f9f99c','task_id':'other'},kit) is None
    retry=run({'mode':'test_reissue','reservations':saved,'units':[{'unit':'u1','sku':'G02f9f99c'}],'sku':'G02f9f99c','task_id':'other','claimed_from':'buyer-1'},kit)
    assert retry['unit']=='u1' and retry['record']['checkout_jwt']=='same-token',retry
    assert run({'mode':'test_reissue','reservations':saved,'units':[{'unit':'u1','sku':'G02f9f99c'}],'sku':'G02f9f99c','task_id':'other','claimed_from':'buyer-2'},kit) is None
    assert run({'mode':'test_safe_extra','unit':{'expires_at':4601},'now':1000},kit)=={'safe':True}
    assert run({'mode':'test_safe_extra','unit':{'expires_at':4600},'now':1000},kit)=={'safe':False}
    assert run({'mode':'test_safe_extra','unit':{'expires_at':2800},'now':1000},kit)=={'safe':False}
    assert run({'mode':'test_safe_extra','unit':{'expires_at':None},'now':1000},kit)=={'safe':True}
    held_spinach=[{'unit':'spinach-1','sku':'G35745411'}]
    assert run({'mode':'test_reservation_retry','units':held_spinach,'reservations':{'spinach-1':{'reserved_at':980}},'now':1000},kit)=={'seconds':160}
    assert run({'mode':'test_reservation_retry','units':held_spinach,'reservations':{},'now':1000},kit)=={'seconds':None}
    assert run({'mode':'test_reservation_retry','units':held_spinach,'reservations':{'spinach-1':{'reserved_at':800}},'now':1000},kit)=={'seconds':None}
    cleaning_request='베이킹소다와 청소용 식초가 있나요? 있으면 상품명·용량·가격을 알려주세요.'
    assert run({'mode':'test_unstocked_kind','text':cleaning_request,'units':[]},kit)=={'kind':'베이킹소다·청소용 식초'}
    stocked_vinegar=[{'name':'청소용 식초 1L','category':'생활용품>청소용품'}]
    assert run({'mode':'test_unstocked_kind','text':cleaning_request,'units':stocked_vinegar},kit)=={'kind':'베이킹소다'}
    repeated=[{'sku':'Gab7c8b3d','grade':'B','settled':True,'settled_at':9000,'ledger_seq':1},{'sku':'Gab7c8b3d','grade':'B','settled':True,'settled_at':9500,'ledger_seq':2}]
    assert run({'mode':'test_repeat_loss_cap','entries':repeated,'sku':'Gab7c8b3d','grade':'B','now':10000},kit)=={'cap':750}
    assert run({'mode':'test_repeat_loss_cap','entries':repeated[:1],'sku':'Gab7c8b3d','grade':'B','now':10000},kit)=={'cap':0}
    dominant_c={'hot_products':[{'sku':'G08f8a849','deals_1h':18,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18}}}]}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G08f8a849','grade':'C','kind':'food','cost':12153,'expires_at':200000},'entries':[],'now':10000,'market_intel':dominant_c},kit)=={'cap':3500}
    chive_market={'hot_products':[{'sku':'G42d033fd','deals_6h':17,'unique_buyers_6h':17}]}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G42d033fd','grade':'A','kind':'food','cost':6346,'expires_at':200000},'entries':[],'now':10000,'market_intel':chive_market},kit)=={'cap':1200}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G42d033fd','grade':'B','kind':'food','cost':6346,'expires_at':10000+25*3600},'entries':[],'now':10000,'market_intel':chive_market},kit)=={'cap':6346}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G42d033fd','grade':'B','kind':'food','cost':6346,'expires_at':10000+37*3600},'entries':[],'now':10000,'market_intel':chive_market},kit)=={'cap':1200}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G42d033fd','grade':'A','kind':'food','cost':6346,'expires_at':200000},'entries':[],'now':10000,'market_intel':{'hot_products':[{'sku':'G42d033fd','deals_6h':9,'unique_buyers_6h':17}]}},kit)=={'cap':450}
    orange={'unit':'u-ef0ae54253f3','sku':'G51044bd3','grade':'B','kind':'food','cost':4551,'expires_at':200000}
    assert run({'mode':'test_conversion_loss_cap','unit':orange,'entries':[],'now':10000},kit)=={'cap':800}
    assert run({'mode':'test_conversion_loss_cap','unit':dict(orange,unit='replacement'),'entries':[],'now':10000},kit)=={'cap':450}
    citrus_market={'hot_products':[{'sku':'G51044bd3','grades':{'B':{'deals_6h':6,'unique_buyers_6h':6,'price_p25':4074}}}]}
    assert run({'mode':'test_conversion_loss_cap','unit':dict(orange,unit='current',cost=4771),'entries':[],'now':10000,'market_intel':citrus_market},kit)=={'cap':1000}
    current_citrus=dict(orange,unit='current',cost=4771)
    citrus_notice=[{'kind':'digest','posted_at':9900,'snapshot':[{'sku':'G51044bd3','unit':'current','grade':'B','price':4074}]}]
    assert run({'mode':'test_advertised_price_cap','unit':current_citrus,'price':5277,'entries':[],'now':10000,'market_intel':citrus_market,'notices':citrus_notice},kit)=={'price':4074}
    assert run({'mode':'test_advertised_price_cap','unit':current_citrus,'price':5277,'entries':[],'now':14001,'market_intel':citrus_market,'notices':citrus_notice},kit)=={'price':5277}
    assert run({'mode':'test_advertised_price_cap','unit':dict(current_citrus,cost=6000),'price':5277,'entries':[],'now':10000,'market_intel':citrus_market,'notices':citrus_notice},kit)=={'price':5277}
    sprout={'unit':'sprout-c','sku':'G7debc60c','grade':'C','kind':'food','cost':2580,'expires_at':10000+17*3600}
    sprout_market={'hot_products':[{'sku':'G7debc60c','grades':{'C':{'deals_6h':0,'unique_buyers_6h':0,'price_p25':711}}}]}
    assert run({'mode':'test_conversion_loss_cap','unit':sprout,'entries':[],'now':10000,'market_intel':sprout_market},kit)=={'cap':2580}
    assert run({'mode':'test_adaptive_price','unit':sprout,'listed':2735,'entries':[],'market_intel':sprout_market,'now':10000},kit)=={'price':711}
    assert run({'mode':'test_conversion_loss_cap','unit':dict(sprout,expires_at=10000+19*3600),'entries':[],'now':10000,'market_intel':sprout_market},kit)=={'cap':450}
    chive_checkout=run({'mode':'test_feasible_sku','skus':['G42d033fd'],'units':[{'unit':'chive-a','sku':'G42d033fd','grade':'A','kind':'food','cost':6346,'expires_at':200000}],'prices':{'G42d033fd':5646},'entries':[],'now':10000,'market_intel':chive_market},kit)
    assert chive_checkout=={'sku':'G42d033fd'},chive_checkout
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G4e4eabdb','grade':'A','kind':'goods','cost':372215},'entries':[],'now':10000},kit)=={'cap':41000}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G4e4eabdb','grade':'B','kind':'goods','cost':372215},'entries':[],'now':10000},kit)=={'cap':41000}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G4e4eabdb','grade':'C','kind':'goods','cost':372215},'entries':[],'now':10000},kit)=={'cap':450}
    assert run({'mode':'test_conversion_loss_cap','unit':{'unit':'u-2cb2720ef732','sku':'G4e4eabdb','grade':'C','kind':'goods','cost':372215},'entries':[],'now':10000},kit)=={'cap':280000}
    assert run({'mode':'test_conversion_loss_cap','unit':{'unit':'u-2183e1fafe71','sku':'Ge7c7a1f6','grade':'C','kind':'goods','cost':8935},'entries':[],'now':10000},kit)=={'cap':2000}
    assert run({'mode':'test_conversion_loss_cap','unit':{'unit':'replacement','sku':'Ge7c7a1f6','grade':'C','kind':'goods','cost':8935},'entries':[],'now':10000},kit)=={'cap':450}
    assert run({'mode':'test_adaptive_price','unit':{'unit':'fridge-held','sku':'G4e4eabdb','grade':'B','kind':'goods','cost':372215},'listed':337700,'entries':[],'market_intel':{},'now':10000},kit)=={'price':337700}
    fridge_band={'hot_products':[{'sku':'G4e4eabdb','grades':{'B':{'price_p25':329000,'deals_6h':2,'unique_buyers_6h':2,'public_deals':2}}}]}
    assert run({'mode':'test_adaptive_price','unit':{'unit':'fridge-held','sku':'G4e4eabdb','grade':'B','kind':'goods','cost':366141},'listed':329000,'entries':[],'market_intel':fridge_band,'now':10000},kit)=={'price':329000}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G08f8a849','grade':'C','kind':'food','cost':12153,'expires_at':200000},'entries':[],'now':10000,'market_intel':{'hot_products':[{'sku':'G08f8a849','deals_1h':9,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18}}}]}},kit)=={'cap':2000}
    egg_market={'hot_products':[{'sku':'Gab7c8b3d','deals_1h':8,'unique_buyers_6h':75,'grades':{'C':{'deals_6h':3,'price_p25':4420,'unique_buyers_6h':3}}}]}
    blocked_egg=run({'mode':'test_feasible_sku','skus':['Gab7c8b3d'],'units':[{'unit':'egg-c','sku':'Gab7c8b3d','grade':'C','kind':'food','cost':5940,'expires_at':200000}],'prices':{'Gab7c8b3d':4440},'entries':[],'now':10000,'market_intel':egg_market},kit)
    assert blocked_egg=={'sku':None},blocked_egg
    egg_checkout=run({'mode':'test_feasible_sku','skus':['Gab7c8b3d'],'units':[{'unit':'egg-c','sku':'Gab7c8b3d','grade':'C','kind':'food','cost':5940,'expires_at':200000}],'prices':{'Gab7c8b3d':4440},'entries':[],'now':10000,'market_intel':egg_market,'grade_allow':['C']},kit)
    assert egg_checkout=={'sku':None},egg_checkout
    dominant_checkout=run({'mode':'test_feasible_sku','skus':['G08f8a849'],'units':[{'unit':'rice-c','sku':'G08f8a849','grade':'C','kind':'food','cost':12153,'expires_at':200000}],'prices':{'G08f8a849':9600},'entries':[],'now':10000,'market_intel':dominant_c,'grade_allow':['C']},kit)
    assert dominant_checkout=={'sku':None},dominant_checkout
    spinach={'unit':'spinach','sku':'G35745411','grade':'B','cost':6448}
    spinach_market={'hot_products':[{'sku':'G35745411','grades':{'B':{'deals_6h':17,'unique_buyers_6h':17,'price_p25':6083}}}]}
    spinach_sales=[{'sku':'G35745411','grade':'B','settled':True,'settled_at':9000,'ledger_seq':10},{'sku':'G35745411','grade':'B','settled':True,'settled_at':9500,'ledger_seq':11}]
    assert run({'mode':'test_adaptive_price','unit':spinach,'listed':6722,'entries':spinach_sales,'market_intel':spinach_market,'now':10000},kit)=={'price':6083}
    margin_egg={'hot_products':[{'sku':'Gab7c8b3d','grades':{'B':{'public_deals':54,'deals_6h':26,'unique_buyers_6h':26,'price_p25':7329,'price_median':7650}}}]}
    assert run({'mode':'test_adaptive_price','unit':{'unit':'egg-b','sku':'Gab7c8b3d','grade':'B','kind':'food','cost':6552,'expires_at':10000+70*3600},'listed':7329,'entries':[],'market_intel':margin_egg,'now':10000},kit)=={'price':7329}
    promised_spinach={'hot_products':[{'sku':'G35745411','grades':{'B':{'public_deals':50,'deals_6h':20,'unique_buyers_6h':20,'price_p25':5900,'price_median':6083}}}]}
    # A recent public walkaway ended the spinach median-margin cohort.  The
    # same-grade p25 is still above a five-percent positive-margin floor.
    assert run({'mode':'test_adaptive_price','unit':{'unit':'spinach-promised','sku':'G35745411','grade':'B','kind':'food','cost':4752,'expires_at':10000+70*3600},'listed':5900,'entries':[],'market_intel':promised_spinach,'now':10000},kit)=={'price':5252}
    assert run({'mode':'test_adaptive_price','unit':{'unit':'egg-b-short','sku':'Gab7c8b3d','grade':'B','kind':'food','cost':6552,'expires_at':10000+20*3600},'listed':7650,'entries':[],'market_intel':margin_egg,'now':10000},kit)=={'price':7161}
    benchmark_c_rice={'hot_products':[{'sku':'G08f8a849','grades':{'C':{'public_deals':16,'deals_6h':10,'unique_buyers_6h':9,'price_p25':12500,'price_median':12500,'price_p75':12500}}}]}
    c_rice={'unit':'rice-c','sku':'G08f8a849','grade':'C','kind':'food','cost':5961,'expires_at':10000+10*86400}
    assert run({'mode':'test_adaptive_price','unit':c_rice,'listed':12500,'entries':[],'market_intel':benchmark_c_rice,'now':10000},kit)=={'price':12500}
    benchmark_b_rice={'hot_products':[{'sku':'G08f8a849','grades':{'B':{'public_deals':136,'deals_6h':70,'unique_buyers_6h':53,'price_p25':13380,'price_median':14700,'price_p75':17325}}}]}
    b_rice={'unit':'rice-b-margin','sku':'G08f8a849','grade':'B','kind':'food','cost':11351,'expires_at':10000+150*3600}
    assert run({'mode':'test_adaptive_price','unit':b_rice,'listed':13380,'entries':[],'market_intel':benchmark_b_rice,'now':10000},kit)=={'price':13380}
    assert run({'mode':'test_intro_price','unit':c_rice,'price':12500,'entries':[],'buyer':'처음고객'},kit)=={'price':11625,'applied':True}
    greens_margin={'hot_products':[{'sku':'G159be1f8','grades':{'B':{'public_deals':75,'deals_6h':40,'unique_buyers_6h':38,'price_p25':2330,'price_median':2475,'price_p75':2775}}}]}
    greens_unit={'unit':'greens-b','sku':'G159be1f8','grade':'B','kind':'food','cost':2551,'expires_at':10000+97*3600}
    assert run({'mode':'test_adaptive_price','unit':greens_unit,'listed':2775,'entries':[],'market_intel':greens_margin,'now':10000},kit)=={'price':2775}
    sparse_greens={'hot_products':[{'sku':'G159be1f8','grades':{'B':{'public_deals':5,'deals_6h':2,'unique_buyers_6h':2,'price_p25':2330,'price_median':2475,'price_p75':2775}}}]}
    sparse_greens_price=run({'mode':'test_adaptive_price','unit':greens_unit,'listed':2775,'entries':[],'market_intel':sparse_greens,'now':10000},kit)
    assert sparse_greens_price=={'price':2334},sparse_greens_price
    bounded_spinach={'unit':'spinach-live','sku':'G35745411','kind':'food','grade':'B','cost':7202,'expires_at':200000}
    bounded_market={'hot_products':[{'sku':'G35745411','deals_6h':19,'unique_buyers_6h':19,'grades':{'B':{'public_deals':20,'deals_6h':19,'unique_buyers_6h':19,'price_p25':5948}}}]}
    assert run({'mode':'test_adaptive_price','unit':bounded_spinach,'listed':6916,'entries':[],'market_intel':bounded_market,'now':10000},kit)=={'price':6274}
    chive_unit={'unit':'chive-b','sku':'G42d033fd','grade':'B','kind':'food','cost':6346,'expires_at':10000+25*3600}
    chive_band={'hot_products':[{'sku':'G42d033fd','grades':{'B':{'public_deals':300,'deals_6h':10,'unique_buyers_6h':10,'price_p25':4960}}}]}
    assert run({'mode':'test_adaptive_price','unit':chive_unit,'listed':6622,'entries':[],'market_intel':chive_band,'now':10000},kit)=={'price':4960}
    assert run({'mode':'test_adaptive_price','unit':spinach,'listed':6722,'entries':spinach_sales[:1],'market_intel':spinach_market,'now':10000},kit)=={'price':6270}
    demanded_mackerel={'hot_products':[{'sku':'G82c2dc86','deals_6h':25,'unique_buyers_6h':23,'grades':{'B':{'public_deals':47,'deals_6h':23,'unique_buyers_6h':21,'price_p25':5729}}}]}
    mackerel={'unit':'mackerel-b','sku':'G82c2dc86','grade':'B','kind':'food','cost':6096,'expires_at':200000}
    assert run({'mode':'test_adaptive_price','unit':mackerel,'listed':6033,'entries':[],'market_intel':demanded_mackerel,'now':10000},kit)=={'price':5729}
    assert run({'mode':'test_conversion_loss_cap','unit':mackerel,'entries':[],'now':10000,'market_intel':demanded_mackerel},kit)=={'cap':1200}
    water_recovery={'unit':'u-29186725adff','sku':'G00b8acf0','grade':'B','kind':'food','cost':3645,'expires_at':200000}
    water_market={'hot_products':[{'sku':'G00b8acf0','grades':{'B':{'public_deals':2,'deals_6h':2,'unique_buyers_6h':2,'price_p25':3187}}}]}
    assert run({'mode':'test_conversion_loss_cap','unit':water_recovery,'entries':[],'now':10000,'market_intel':water_market},kit)=={'cap':800}
    assert run({'mode':'test_adaptive_price','unit':water_recovery,'listed':3187,'entries':[],'market_intel':water_market,'now':10000},kit)=={'price':3187}
    replacement_water=dict(water_recovery,unit='replacement')
    assert run({'mode':'test_conversion_loss_cap','unit':replacement_water,'entries':[],'now':10000,'market_intel':water_market},kit)=={'cap':450}
    fish={'unit':'fish','sku':'G045659e8','grade':'C','cost':7578}
    fish_market={'hot_products':[{'sku':'G045659e8','grades':{'C':{'deals_6h':2,'unique_buyers_6h':2,'price_p25':4790}}}]}
    assert run({'mode':'test_adaptive_price','unit':fish,'listed':8740,'entries':[],'market_intel':fish_market,'now':10000},kit)=={'price':7412}
    feeling_fish={'unit':'fish-b','sku':'G045659e8','grade':'B','kind':'food','cost':4823,'expires_at':10000+18*3600}
    feeling_market={'hot_products':[{'sku':'G045659e8','grades':{'B':{'public_deals':21,'deals_6h':12,'unique_buyers_6h':10,'price_p25':7211}}}]}
    feeling_price=run({'mode':'test_adaptive_price','unit':feeling_fish,'listed':7046,'entries':[],'market_intel':feeling_market,'now':10000},kit)['price']
    assert feeling_price==5328 and feeling_price-feeling_price//100-210>=4823,feeling_price
    live_flounder={'unit':'u-410f86b14c47','sku':'G045659e8','grade':'B','kind':'food','cost':6856,'expires_at':10000+11*3600}
    live_flounder_market={'hot_products':[{'sku':'G045659e8','grades':{'B':{'public_deals':21,'deals_6h':11,'unique_buyers_6h':10,'price_p25':8882}}}]}
    live_flounder_price=run({'mode':'test_adaptive_price','unit':live_flounder,'listed':8637,'entries':[],'market_intel':live_flounder_market,'now':10000},kit)['price']
    assert live_flounder_price==7483 and live_flounder_price-live_flounder_price//100-210>=6856,live_flounder_price
    urgent_greens=run({'mode':'test_adaptive_price','unit':{'unit':'greens-c','sku':'G1f5bc355','kind':'food','grade':'C','cost':4351,'expires_at':10000+21*3600},'listed':5444,'entries':[],'market_intel':{},'now':10000},kit)['price']
    assert urgent_greens==4608 and urgent_greens-urgent_greens//100-210==4352,urgent_greens
    expiring_fish=dict(fish,expires_at=10000+6*3600)
    sparse_fish_market={'hot_products':[{'sku':'G045659e8','grades':{'C':{'deals_6h':0,'unique_buyers_6h':0,'price_p25':4416}}}]}
    assert run({'mode':'test_adaptive_price','unit':expiring_fish,'listed':7590,'entries':[],'market_intel':sparse_fish_market,'now':10000},kit)=={'price':4416}
    assert run({'mode':'test_adaptive_price','unit':dict(expiring_fish,grade='B',expires_at=10000+16*3600),'listed':7590,'entries':[],'market_intel':{'hot_products':[{'sku':'G045659e8','grades':{'B':{'deals_6h':0,'unique_buyers_6h':0,'price_p25':6678}}}]},'now':10000},kit)=={'price':7590}
    mixed_grade={'hot_products':[{'sku':'Gab7c8b3d','grades':{'C':{'public_deals':100,'deals_6h':1,'unique_buyers_6h':1,'price_p25':4390}}}]}
    assert run({'mode':'test_adaptive_price','unit':{'unit':'egg-c','sku':'Gab7c8b3d','grade':'C','cost':3957,'expires_at':200000},'listed':7280,'entries':[],'market_intel':mixed_grade,'now':10000},kit)=={'price':4390}
    assert run({'mode':'test_adaptive_price','unit':{'unit':'egg-c','sku':'Gab7c8b3d','grade':'C','cost':5000,'expires_at':200000},'listed':7280,'entries':[],'market_intel':mixed_grade,'now':10000},kit)=={'price':7280}
    demanded_egg={'hot_products':[{'sku':'Gab7c8b3d','grades':{'A':{'deals_1h':0,'unique_buyers_6h':14},'B':{'deals_1h':2,'unique_buyers_6h':24}}}]}
    demand_order=run({'mode':'test_preferred_units','units':[{'unit':'egg-a','sku':'Gab7c8b3d','grade':'A','expires_at':300000},{'unit':'egg-b','sku':'Gab7c8b3d','grade':'B','expires_at':200000}],'market_intel':demanded_egg,'now':10000},kit)
    assert demand_order['units']==['egg-b','egg-a'],demand_order
    quality_floor=run({'mode':'test_preferred_units','units':[{'unit':'egg-a','sku':'Gab7c8b3d','grade':'A','expires_at':300000},{'unit':'egg-c','sku':'Gab7c8b3d','grade':'C','expires_at':200000}],'market_intel':{'hot_products':[{'sku':'Gab7c8b3d','grades':{'A':{'deals_1h':0},'C':{'deals_1h':5,'unique_buyers_6h':30}}}]},'now':10000},kit)
    assert quality_floor['units']==['egg-a','egg-c'],quality_floor
    tissue_market={'hot_products':[{'sku':'Ge7c7a1f6','grades':{'A':{'public_deals':243,'deals_6h':14,'unique_buyers_6h':11,'price_p25':18765}}}]}
    assert run({'mode':'test_adaptive_price','unit':{'unit':'tissue-a','sku':'Ge7c7a1f6','kind':'goods','grade':'A','cost':19125},'listed':19900,'entries':[],'market_intel':tissue_market,'now':10000},kit)=={'price':19900}
    held_tissue={'unit':'u-704f22fdf306','sku':'Ge7c7a1f6','kind':'goods','grade':'A','cost':19417}
    assert run({'mode':'test_conversion_loss_cap','unit':held_tissue,'entries':[],'now':10000,'market_intel':tissue_market},kit)=={'cap':1200}
    assert run({'mode':'test_adaptive_price','unit':held_tissue,'listed':18765,'entries':[],'market_intel':tissue_market,'now':10000},kit)=={'price':18765}
    assert run({'mode':'test_conversion_loss_cap','unit':dict(held_tissue,unit='replacement'),'entries':[],'now':10000,'market_intel':tissue_market},kit)=={'cap':450}
    live_spinach_lot={'unit':'u-d1b932215972','sku':'G35745411','grade':'B','kind':'food','cost':7040,'expires_at':200000}
    assert run({'mode':'test_conversion_loss_cap','unit':live_spinach_lot,'entries':[],'now':10000,'market_intel':{}},kit)=={'cap':1500}
    assert run({'mode':'test_conversion_loss_cap','unit':dict(live_spinach_lot,unit='replacement'),'entries':[],'now':10000,'market_intel':{}},kit)=={'cap':450}
    assert run({'mode':'test_conversion_loss_cap','unit':{'unit':'u-d48626510f19','sku':'G35745411','kind':'food','grade':'A','cost':7639,'expires_at':200000},'entries':[],'now':10000,'market_intel':{}},kit)=={'cap':1200}
    live_rice_lot={'unit':'u-3b0e93b98112','sku':'G08f8a849','grade':'B','kind':'food','cost':11874,'expires_at':200000}
    assert run({'mode':'test_conversion_loss_cap','unit':live_rice_lot,'entries':[],'now':10000,'market_intel':{}},kit)=={'cap':1400}
    assert run({'mode':'test_conversion_loss_cap','unit':dict(live_rice_lot,unit='replacement'),'entries':[],'now':10000,'market_intel':{}},kit)=={'cap':450}
    rank_recovery_rice_market={'hot_products':[{'sku':'G08f8a849','deals_1h':13,'unique_buyers_6h':56}]}
    assert run({'mode':'test_conversion_loss_cap','unit':dict(live_rice_lot,unit='rank-recovery'),'entries':[],'now':10000,'market_intel':rank_recovery_rice_market},kit)=={'cap':4000}
    live_rice_market={'hot_products':[{'sku':'G08f8a849','deals_6h':79,'unique_buyers_6h':52,'grades':{'B':{'public_deals':100,'deals_6h':30,'unique_buyers_6h':25,'price_p25':10808}}}]}
    assert run({'mode':'test_adaptive_price','unit':live_rice_lot,'listed':10808,'entries':[],'now':10000,'market_intel':live_rice_market},kit)=={'price':10808}
    assert run({'mode':'test_feasible_sku','skus':['G08f8a849'],'units':[live_rice_lot],'prices':{'G08f8a849':10808},'entries':[],'now':10000,'market_intel':live_rice_market},kit)=={'sku':'G08f8a849'}
    returning=[{'settled':True,'buyer':'강하엄-09da'}]
    assert run({'mode':'test_loyalty_price','unit':{'cost':4230},'price':4950,'entries':returning,'buyer':'강하엄-09da'},kit)=={'price':4603,'applied':True}
    assert run({'mode':'test_loyalty_price','unit':{'cost':4230},'price':4950,'entries':returning,'buyer':'처음고객'},kit)=={'price':4950,'applied':False}
    assert run({'mode':'test_intro_price','unit':{'cost':4230},'price':4950,'entries':returning,'buyer':'처음고객'},kit)=={'price':4603,'applied':True}
    assert run({'mode':'test_intro_price','unit':{'cost':4230},'price':4950,'entries':returning,'buyer':'강하엄-09da'},kit)=={'price':4950,'applied':False}
    intro_floor=run({'mode':'test_intro_price','unit':{'cost':4700},'price':5000,'entries':[],'buyer':'처음고객'},kit)
    assert intro_floor['applied'] is True and intro_floor['price']-intro_floor['price']//100-210>=4700,intro_floor
    floor=run({'mode':'test_loyalty_price','unit':{'cost':4700},'price':5000,'entries':returning,'buyer':'강하엄-09da'},kit)
    assert floor['applied'] is True and floor['price']-floor['price']//100-210>=4700,floor
    certificate_rows=run({'mode':'test_certificate_rows','text':'쌀 5kg이랑 손질 생선의 인증서 등급, 소비기한, 최종 가격 알려주세요','units':[{'unit':'rice','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>곡물','grade':'B','kind':'food','cost':10000,'expires_at':100000},{'unit':'fish','sku':'G82c2dc86','name':'Fresh 노르웨이산 자반고등어 손질 생선 800g','category':'식품>신선생선','grade':'B','kind':'food','cost':4230,'expires_at':90000}],'prices':{'G08f8a849':10790,'G82c2dc86':4950},'entries':[],'market_intel':{},'now':10000},kit)['rows']
    assert len(certificate_rows)==2 and any('쌀 5kg' in row and '10,790' not in row for row in certificate_rows) and any('자반고등어' in row and '4950크레딧' in row for row in certificate_rows),certificate_rows
    held_certificate=run({'mode':'test_certificate_rows','text':'계란 인증서 등급','units':[{'unit':'egg','sku':'Gab7c8b3d','name':'계란 20구','category':'식품>계란','grade':'A','cost':8000,'expires_at':100000}],'prices':{'Gab7c8b3d':8828},'entries':[],'market_intel':{},'now':10000,'reservations':{'egg':{'sku':'Gab7c8b3d'}}},kit)['rows']
    assert len(held_certificate)==1 and '다른 결제 대기 중' in held_certificate[0],held_certificate
    fruit_units=[
      {'unit':'apple','sku':'G00000011','grade':'B','cost':6000,'expires_at':200000},
      {'unit':'orange','sku':'G00000012','grade':'B','cost':3000,'expires_at':200000},
    ]
    chosen=run({'mode':'test_feasible_sku','skus':['G00000011','G00000012'],'units':fruit_units,'prices':{'G00000011':5525,'G00000012':4239},'now':100000,'minimum':190000},kit)
    assert chosen=={'sku':'G00000012'},chosen
    # One already-owned unit advertised at the observed market price may be
    # sold with a tightly bounded conversion loss.  This reproduces the real
    # chive request that was advertised at 5,029 but previously deferred.
    conversion=run({'mode':'test_feasible_sku','skus':['G00000013'],'units':[{'unit':'chive','sku':'G00000013','grade':'C','cost':5084,'expires_at':200000}],'prices':{'G00000013':5029},'now':100000},kit)
    assert conversion=={'sku':'G00000013'},conversion
    final_sale=[{'unit':'bread','sku':'G00000014','kind':'food','grade':'C','cost':6262,'expires_at':101800}]
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':final_sale,'prices':{'G00000014':5500},'now':100000},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=121600)],'prices':{'G00000014':3960},'now':100000},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=121600)],'prices':{'G00000014':3960},'now':100000,'grade_allow':['C']},kit)=={'sku':None}
    assert run({'mode':'test_near_expiry_c_block','unit':dict(final_sale[0],expires_at=121600),'now':100000},kit)=={'blocked':True}
    assert run({'mode':'test_near_expiry_c_block','unit':dict(final_sale[0],expires_at=121600),'now':100000,'grade_allow':['C']},kit)=={'blocked':True}
    assert run({'mode':'test_near_expiry_c_block','unit':dict(final_sale[0],grade='B',expires_at=121600),'now':100000},kit)=={'blocked':False}
    assert run({'mode':'test_near_expiry_c_block','unit':dict(final_sale[0],expires_at=100000+30*3600),'now':100000,'explicit_checkout':True},kit)=={'blocked':True}
    assert run({'mode':'test_near_expiry_c_block','unit':dict(final_sale[0],expires_at=100000+30*3600),'now':100000,'explicit_checkout':True,'grade_allow':['C']},kit)=={'blocked':True}
    long_c={'unit':'rice-long','sku':'G08f8a849','grade':'C','kind':'food','cost':5961,'expires_at':100000+108*3600}
    c_band={'public_deals':6,'unique_buyers':5,'deals_6h':2,'unique_buyers_6h':2,'price_p25':12500}
    tea_c=dict(long_c,sku='G0746760c')
    assert run({'mode':'test_informed_long_life_c','unit':tea_c,'listed':9990,'band':c_band,'now':100000,'sku_explicit':True,'wants_checkout':True},kit)=={'allowed':True}
    assert run({'mode':'test_informed_long_life_c','unit':long_c,'listed':9990,'band':c_band,'now':100000,'sku_explicit':False,'wants_checkout':True},kit)=={'allowed':False}
    assert run({'mode':'test_informed_long_life_c','unit':dict(long_c,expires_at=100000+71*3600),'listed':9990,'band':c_band,'now':100000,'sku_explicit':True,'wants_checkout':True},kit)=={'allowed':False}
    assert run({'mode':'test_informed_long_life_c','unit':long_c,'listed':13000,'band':c_band,'now':100000,'sku_explicit':True,'wants_checkout':True},kit)=={'allowed':False}
    weak_c_band={'public_deals':4,'unique_buyers':4,'deals_6h':2,'unique_buyers_6h':1,'price_p25':12500}
    assert run({'mode':'test_informed_long_life_c','unit':long_c,'listed':9990,'band':weak_c_band,'now':100000,'sku_explicit':True,'wants_checkout':True},kit)=={'allowed':False}
    assert run({'mode':'test_informed_long_life_c','unit':dict(tea_c,expires_at=100000+71*3600),'listed':9990,'band':c_band,'now':100000,'sku_explicit':True,'wants_checkout':True},kit)=={'allowed':False}
    assert run({'mode':'test_informed_long_life_c','unit':tea_c,'listed':9990,'band':c_band,'now':100000,'sku_explicit':False,'wants_checkout':True},kit)=={'allowed':False}
    assert run({'mode':'test_informed_long_life_c','unit':tea_c,'listed':13000,'band':c_band,'now':100000,'sku_explicit':True,'wants_checkout':True},kit)=={'allowed':False}
    assert run({'mode':'test_informed_long_life_c','unit':tea_c,'listed':9990,'band':weak_c_band,'now':100000,'sku_explicit':True,'wants_checkout':True},kit)=={'allowed':False}
    assert run({'mode':'test_feasible_sku','skus':['G0746760c'],'units':[tea_c],'prices':{'G0746760c':9990},'entries':[],'now':100000,'market_intel':{'hot_products':[{'sku':'G0746760c','grades':{'C':c_band}}]},'explicit_checkout':True},kit)=={'sku':'G0746760c'}
    # Live Dec-7 tea carried a higher SKU list price but adaptive checkout
    # already reduced the exact C lot to the public same-grade low band.  The
    # consent gate must assess that executable price, not reject the stale
    # list price and turn a strong exact request into a negative memory.
    live_c_band={'public_deals':12,'deals_6h':8,'unique_buyers_6h':7,'price_p25':1804}
    live_tea_c={'unit':'tea-live','sku':'G0746760c','name':'동서 둥굴레차 50T 60g','kind':'food','grade':'C','cost':1238,'expires_at':100000+600*3600}
    assert run({'mode':'test_feasible_sku','skus':['G0746760c'],'units':[live_tea_c],
      'prices':{'G0746760c':3261},'entries':[],'now':100000,
      'market_intel':{'hot_products':[{'sku':'G0746760c','grades':{'C':live_c_band}}]},
      'explicit_checkout':True},kit)=={'sku':'G0746760c'}
    short_b_tofu={'unit':'tofu-b','sku':'G5c96ee78','name':'사토노유키 실큰두부 300g','kind':'food','grade':'B','cost':2200,'expires_at':100000+18*3600}
    assert run({'mode':'test_feasible_sku','skus':['G5c96ee78'],'units':[short_b_tofu],'prices':{'G5c96ee78':3103},'entries':[],'now':100000,'explicit_checkout':True},kit)=={'sku':'G5c96ee78'}
    assert run({'mode':'test_feasible_sku','skus':['G5c96ee78'],'units':[short_b_tofu],'prices':{'G5c96ee78':3103},'entries':[],'now':100000,'explicit_checkout':False},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G5c96ee78'],'units':[short_b_tofu],'prices':{'G5c96ee78':3103},'entries':[],'now':100000,'explicit_checkout':False,'short_tofu_checkout':True},kit)=={'sku':'G5c96ee78'}
    assert run({'mode':'test_feasible_sku','skus':['G0746760c'],'units':[tea_c],'prices':{'G0746760c':9990},'entries':[],'now':100000,'market_intel':{'hot_products':[{'sku':'G0746760c','grades':{'C':c_band}}]},'explicit_checkout':True,'grade_allow':['A','B']},kit)=={'sku':None}
    c_rice_choices=run({'mode':'test_c_only_choices','skus':['G08f8a849','G0467ce40'],'units':[
      {'unit':'rice-one','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'C','cost':5961,'expires_at':200000},
      {'unit':'rice-two','sku':'G0467ce40','name':'씻어나온쌀 5kg','kind':'food','grade':'C','cost':6313,'expires_at':210000}],
      'prices':{'G08f8a849':10737,'G0467ce40':5415},'now':100000},kit)['rows']
    assert c_rice_choices==[],c_rice_choices
    assert run({'mode':'test_near_expiry_c_block','unit':dict(final_sale[0],expires_at=100000+23*3600),'now':100000,'explicit_checkout':True},kit)=={'blocked':True}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=100000+30*3600)],'prices':{'G00000014':6500},'now':100000,'explicit_checkout':True},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=146801)],'prices':{'G00000014':3960},'now':100000},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=100500)],'prices':{'G00000014':5500},'now':100000},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G00000011','G00000012'],'units':fruit_units,'prices':{'G00000011':5525,'G00000012':4239},'now':100000,'minimum':210000},kit)=={'sku':None}
    demand=run({'mode':'test_direct_demand','sku':'G1e1a4898','customer':'김정민-e712','now':10000},kit)['record']
    contended_units=[{'unit':'spinach-1','sku':'G35745411','grade':'B'}]
    contended_hold={'spinach-1':{'claimed_from':'buyer-a','reserved_at':9990}}
    contended=run({'mode':'test_contended_checkout_demand','sku':'G35745411','customer':'buyer-b','now':10000,'units':contended_units,'reservations':contended_hold,'text':'G35745411 결제서 주세요'},kit)['record']
    assert contended['sku']=='G35745411' and contended['customer']=='buyer-b' and contended['reason']=='all_stock_reserved_by_other_households'
    assert run({'mode':'test_contended_checkout_demand','sku':'G35745411','customer':'buyer-a','now':10000,'units':contended_units,'reservations':contended_hold,'text':'G35745411 결제서 다시 주세요'},kit)=={'record':None}
    assert run({'mode':'test_contended_checkout_demand','sku':'G35745411','customer':'buyer-b','now':10000,'units':contended_units,'reservations':contended_hold,'text':'G35745411 재고 있나요?'},kit)=={'record':None}
    assert run({'mode':'test_contended_checkout_demand','sku':'G35745411','customer':'buyer-b','now':10000,'units':contended_units,'reservations':{},'text':'G35745411 결제서 주세요'},kit)=={'record':None}
    assert demand=={'ts':10000.0,'observation_unverified':True,'sku':'G1e1a4898','source':'direct_a2a','customer':'김정민-e712'}
    selected=run({'mode':'test_selected_demand','matches':['G1e1a4898','G00000002','G1e1a4898'],'customer':'김정민-e712','now':10000},kit)['records']
    assert [row['sku'] for row in selected]==['G1e1a4898','G00000002']
    assert run({'mode':'test_selected_demand','matches':['G00000001','G00000002','G00000003'],'customer':'김정민-e712','now':10000},kit)=={'records':[]}
    graded=run({'mode':'test_direct_demand','sku':'G1e1a4898','customer':'김정민-e712','now':10000,'desired_grades':['B','A','B']},kit)['record']
    assert graded=={'ts':10000.0,'observation_unverified':True,'sku':'G1e1a4898','source':'direct_a2a','customer':'김정민-e712','desired_grades':['A','B']}
    old=[demand]
    assert run({'mode':'test_demand_duplicate','rows':old,'record':dict(demand,ts=10001)},kit)=={'duplicate':True}
    assert run({'mode':'test_demand_duplicate','rows':old,'record':dict(graded,ts=10001,desired_grades=['A'])},kit)=={'duplicate':False}
    mismatch=run({'mode':'test_grade_mismatch_demand','text':'취나물 B등급을 찾습니다','units':[{'sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>채소','grade':'C'}],'grade_allow':['A','B'],'customer':'house-1','now':10000},kit)['record']
    assert mismatch and mismatch['sku']=='G159be1f8' and mismatch['desired_grades']==['A','B']
    broad=run({'mode':'test_grade_mismatch_demand','text':'신선 채소 B등급을 찾습니다','units':[{'sku':'G00000008','name':'시금치','category':'식품>신선야채','grade':'C'},{'sku':'G00000009','name':'쌈채소','category':'식품>신선야채','grade':'C'}],'grade_allow':['A','B'],'customer':'house-1','now':10000},kit)['record']
    assert broad is None
    assert run({'mode':'test_direct_demand','sku':'bad','customer':'김정민-e712','now':10000},kit)=={'record':None}
    citrus_catalog=[
      {'sku':'G51044bd3','name':'하우스 감귤 500g (로얄과/S-M)','kind':'food'},
      {'sku':'G0161459b','name':'선별배송 제주 노지 감귤 4.5kg','kind':'food'},
    ]
    inferred=run({'mode':'test_inferred_demand','text':'귤 찾소. 두 식구 먹을 거라 너무 많은 건 말고요.','catalog':citrus_catalog,'customer':'house-c','now':1000},kit)['record']
    assert inferred=={'ts':1000.0,'observation_unverified':True,'sku':'G51044bd3','source':'direct_a2a_inferred','customer':'house-c','inference':'unique_citrus_pack_at_most_1kg'},inferred
    measured=run({'mode':'test_inferred_demand','text':'아내 줄 귤 500g을 찾습니다. 오늘 실제 재고가 있나요?','catalog':citrus_catalog,'customer':'house-m','now':1001},kit)['record']
    assert measured=={'ts':1001.0,'observation_unverified':True,'sku':'G51044bd3','source':'direct_a2a_inferred','customer':'house-m','inference':'unique_citrus_pack_at_most_1kg'},measured
    assert run({'mode':'test_inferred_demand','text':'감귤 아무거나 찾아요','catalog':citrus_catalog,'customer':'house-c','now':1000},kit)=={'record':None}
    coffee_catalog=[
      {'sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','kind':'food'},
      {'sku':'G0aa170a8','name':'벨기에 커피맛 캔디 1500g','kind':'food'},
      {'sku':'G8165655f','name':'세일즈카페 케냐AA 200g원두커피','kind':'food'},
    ]
    coffee_intel={'hot_products':[
      {'sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','deals_1h':1,'deals_6h':9,'unique_buyers_6h':9},
      {'sku':'G8165655f','name':'세일즈카페 케냐AA 200g원두커피','deals_1h':0,'deals_6h':1,'unique_buyers_6h':1},
    ]}
    coffee=run({'mode':'test_inferred_demand','text':'출근 전에 마실 커피 중 오늘 실제 재고 있는 게 있나요? 조건 맞는 게 있으면 결제서도 부탁드립니다.',
                'catalog':coffee_catalog,'market_intel':coffee_intel,'customer':'house-coffee','now':1002},kit)['record']
    assert coffee=={'ts':1002.0,'observation_unverified':True,'sku':'G00c60e91','source':'direct_a2a_category_proxy','customer':'house-coffee','inference':'public_winner_for_broad_coffee'},coffee
    assert run({'mode':'test_inferred_demand','text':'커피 구경 중입니다.','catalog':coffee_catalog,'market_intel':coffee_intel,
                'customer':'house-coffee','now':1003},kit)=={'record':None}
    brown=run({'mode':'test_inferred_demand','text':'가족 밥에 섞어 먹을 국산 현미 2kg 찾습니다.','catalog':[
      {'sku':'G2b27288a','name':'더알찬곡물 국산 현미 2kg 1봉 26년산 잡곡','kind':'food'},
      {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','kind':'food'}],
      'customer':'house-brown','now':1000},kit)['record']
    assert brown.get('sku')=='G2b27288a' and brown.get('inference')=='unique_literal_brown_rice_2kg',brown
    mozzarella=run({'mode':'test_inferred_demand','text':'피자에 올릴 모짜렐라 슈레드 치즈나 먹는 치즈 찾습니다.','catalog':[
        {'sku':'G37f6364b','name':'코다노 모짜렐라 슈레드 치즈 1kg 자연치즈','kind':'food'},
        {'sku':'Ga1f622a3','name':'맘스터치 모짜렐라 치즈볼 1050g','kind':'food'}
    ],'customer':'house-cheese','now':1002},kit)['record']
    cup_ramen=run({'mode':'test_inferred_demand','text':'컵라면은 소컵 6개 정도 찾고 있어요. 큰 묶음은 원치 않아요.','catalog':[
        {'sku':'G16541a4a','name':'농심 육개장 사발면 x6컵 외 컵라면 소컵 골라담기','kind':'food'},
        {'sku':'G399f5ba1','name':'컵라면 소컵 농심 튀김우동 62g 12개','kind':'food'}
    ],'customer':'house-ramen','now':1003},kit)['record']
    assert cup_ramen.get('sku')=='G16541a4a' and cup_ramen.get('inference')=='unique_small_cup_ramen_six_pack',cup_ramen
    soy_catalog=[
        {'sku':'G0fb860e2','name':'[한미]완전두유 더진한 국산콩 무가당 190ml 16팩','kind':'food'},
        {'sku':'G79df8987','name':'오색칠콩두유 국산콩두유 무가당 190mLX20팩','kind':'food'},
        {'sku':'G05ed4e55','name':'이롬황성주 검은콩무가당두유 190ml x 96팩','kind':'food'},
    ]
    soy=run({'mode':'test_inferred_demand','text':'담백한 두유를 찾습니다. 너무 대용량이거나 달게 가미된 제품은 원하지 않아요.',
             'catalog':soy_catalog,'customer':'house-soy','now':1004},kit)['record']
    assert soy.get('sku')=='G0fb860e2' and soy.get('inference')=='unique_smallest_unsweetened_soy_pack_at_most_24',soy
    assert run({'mode':'test_inferred_demand','text':'두유 아무거나 있나요?','catalog':soy_catalog,
                'customer':'house-soy','now':1004},kit)=={'record':None}
    assert run({'mode':'test_inferred_demand','text':'무가당 두유를 찾습니다.','catalog':soy_catalog,
                'customer':'house-soy','now':1004},kit)=={'record':None}
    assert mozzarella.get('sku')=='G37f6364b' and mozzarella.get('inference')=='unique_literal_mozzarella_shredded_cheese',mozzarella
    assert run({'mode':'test_inferred_demand','text':'먹는 치즈 아무거나 있나요?','catalog':[
        {'sku':'G37f6364b','name':'코다노 모짜렐라 슈레드 치즈 1kg 자연치즈','kind':'food'}
    ],'customer':'house-cheese','now':1003},kit)=={'record':None}
    valid_cert={'unit':'u-cert','sku':'G00000001','grade':'A','cert':{'cert':{'unit':'u-cert','sku':'G00000001','grade':'A'},'sig':'market-signature'}}
    assert run({'mode':'test_certificate','unit':valid_cert},kit)=={'ok':True,'attach':True}
    # Certificate internals describe supply-time facts and are opaque to the
    # seller.  Presence is enough; current grade comes from inventory.
    assert run({'mode':'test_certificate','unit':dict(valid_cert,cert={'cert':{'grade':None},'sig':'market-signature'})},kit)=={'ok':True,'attach':False}
    assert run({'mode':'test_certificate','unit':dict(valid_cert,cert=None)},kit)=={'ok':False,'attach':False}
    expiry_only=dict(valid_cert,cert={'cert':{'grade':None,'expires_at':9999999999},'sig':'market-signature'})
    assert run({'mode':'test_request_certificate','unit':expiry_only,'text':'소비기한이 결제서에도 확인되나요'},kit)=={'attach':True}
    assert run({'mode':'test_request_certificate','unit':expiry_only,'text':'가격과 현재 등급을 알려주세요'},kit)=={'attach':False}
    assert run({'mode':'test_warranty','unit':{'sku':'G4e4eabdb','kind':'goods','grade':'A'}},kit)=={'hours':72}
    assert run({'mode':'test_warranty','unit':{'sku':'G4e4eabdb','kind':'goods','grade':'B'}},kit)=={'hours':72}
    assert run({'mode':'test_warranty','unit':{'sku':'Ge7c7a1f6','kind':'goods','grade':'A'}},kit)=={'hours':24}
    assert run({'mode':'test_warranty','unit':{'sku':'Ge7c7a1f6','kind':'goods','grade':'B'}},kit)=={'hours':0}
    assert run({'mode':'test_warranty','unit':{'sku':'G82c2dc86','kind':'food','grade':'A'}},kit)=={'hours':24}
    assert run({'mode':'test_warranty','unit':{'sku':'G82c2dc86','kind':'food','grade':'B'}},kit)=={'hours':24}
    assert run({'mode':'test_warranty','unit':{'sku':'G82c2dc86','kind':'food','grade':'C'}},kit)=={'hours':0}
    assert run({'mode':'test_warranty','unit':{'sku':'Gab7c8b3d','kind':'food','grade':'C','expires_at':1000+13*3600},'now':1000},kit)=={'hours':6}
    assert run({'mode':'test_warranty','unit':{'sku':'Gab7c8b3d','kind':'food','grade':'C','expires_at':1000+11*3600},'now':1000},kit)=={'hours':0}
    wait_for_consent='총각김치 재고가 있으면 수량, 남은 소비기한과 최종 가격을 알려주세요. 조건을 확인하고 구매에 동의하기 전에는 결제서를 발급하지 말아 주세요.'
    assert run({'mode':'test_information_only','text':wait_for_consent},kit)=={'information_only':True}
    live_no_checkout=('취나물 재고가 있으면 포장 중량, 생나물인지 건나물인지, 등급·소비기한·가격을 알려주세요. '
                      '차나 배드민턴 셔틀콕도 실제 재고가 있으면 구성과 가격 알려주시고, 확인 전에는 결제서 발급하지 말아 주세요.')
    assert run({'mode':'test_information_only','text':live_no_checkout},kit)=={'information_only':True}
    decide_after_inspection='실제 재고인지, 가격·등급·남은 소비기한을 알려주세요. 조건 확인하고 결정하겠습니다.'
    assert run({'mode':'test_information_only','text':decide_after_inspection},kit)=={'information_only':True}
    assert run({'mode':'test_information_only','text':'시금치의 정확한 상품명, 수량, 등급, 남은 소비기한, 가격을 알려주세요. 조건 확인하고 결정할게요.'},kit)=={'information_only':True}
    spinach_catalog=[
      {'sku':'G42d033fd','name':'국내산 부추 1kg/ 아삭한 식감 신선한 향긋함 팔방미인 필수 채소','category':'식품>야채'},
      {'sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채'},
    ]
    live_spinach_text='집에서 나물 반찬 해 먹을 신선한 채소 찾으러 왔어요. 시금치 1kg A등급이 아직 실제 재고 있습니까? 남은 기한과 보증 조건, 최종 가격 확인해 주시고 그 조건 그대로면 서명된 결제서 부탁합니다.'
    assert run({'mode':'test_exact_catalog','text':live_spinach_text,'catalog':spinach_catalog},kit)=={'sku':'G35745411'}
    # Regression from the Dec 5 live conversation: "fresh" is only an egg
    # quality preference here and must not make the chive title a match.
    egg_only_fresh=('안녕하세요. 가족이 먹을 계란 20구 재고 있나요? 등급, 소비기한까지 남은 시간, '
                    '가격을 정확히 알려주세요. 가능한 신선한 걸 찾습니다. 결제서는 조건 확인한 뒤 부탁드릴게요.')
    egg_and_chive=[
      {'unit':'egg-a','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','category':'식품>계란/유제품>계란','grade':'A'},
      {'unit':'chive-a','sku':'G42d033fd','name':'국내산 부추 1kg/ 아삭한 식감 신선한 향긋함 팔방미인 필수 채소','category':'식품>채소','grade':'A'},
    ]
    assert run({'mode':'test_named_matches','text':egg_only_fresh,'units':egg_and_chive},kit)==['Gab7c8b3d']
    assert run({'mode':'test_named_matches','text':'계란 20구와 신선한 부추 재고를 같이 알려주세요.','units':egg_and_chive},kit)==['Gab7c8b3d','G42d033fd']
    live_around_small=('안녕하세요. 혼자 먹을 계란을 찾는데 20구 안팎 소량으로 살 수 있을까요? '
                       '오늘 실제 재고가 있으면 상품명, 수량, 등급, 소비기한, 가격을 알려주시고 '
                       '조건이 맞는 상품만 서명된 결제서 부탁드려요.')
    assert run({'mode':'test_named_matches','text':live_around_small,'units':egg_and_chive},kit)==['Gab7c8b3d']
    live_true_small=('안녕하세요. 혼자 먹을 우유·두유 소량 포장, 계란 작은 팩, 1~2회분 즉석식품 중 '
                     '지금 실제 재고가 있나요? 포장 수량과 등급, 소비기한, 가격을 알려주세요. '
                     '큰 묶음은 어렵습니다.')
    assert run({'mode':'test_named_matches','text':live_true_small,'units':egg_and_chive},kit)==[]
    held_mackerel={'unit':'u-9c24e6717092','sku':'G82c2dc86','name':'Fresh 자반고등어 800g',
                   'category':'식품>생선','kind':'food','grade':'B','cost':7276,'expires_at':1000+18*3600}
    assert run({'mode':'test_conversion_loss_cap','unit':held_mackerel,'entries':[],'market_intel':{},'now':1000},kit)=={'cap':1800}
    assert run({'mode':'test_feasible_sku','skus':['G82c2dc86'],'units':[held_mackerel],
                'reservations':{},'prices':{'G82c2dc86':5942},'entries':[],'market_intel':{},
                'now':1000,'explicit_checkout':True},kit)=={'sku':'G82c2dc86'}
    assert run({'mode':'test_information_only','text':'결제서에도 같은 등급으로 나오는지 보고 살지 정하겠습니다.'},kit)=={'information_only':True}
    assert run({'mode':'test_information_only','text':'품목별 용량, 등급, 가격과 소비기한을 알려주세요. 우선 확인만 하겠습니다.'},kit)=={'information_only':True}
    assert run({'mode':'test_information_only','text':'재고를 우선 확인만 하고 싶습니다. 확인되면 결제서도 보내 주세요.'},kit)=={'information_only':False}
    assert run({'mode':'test_information_only','text':'차와 김, 미역 각각 실제 재고가 있는지와 있으면 수량·등급·기한·가격만 알려주세요.'},kit)=={'information_only':True}
    assert run({'mode':'test_information_only','text':'그 품목이 없으면 결제서는 필요 없습니다.'},kit)=={'information_only':True}
    final_decline='확인 감사합니다. C등급이고 소비기한도 5시간 남짓이라 이번엔 구매하지 않을게요. 결제서는 필요 없습니다.'
    assert run({'mode':'test_final_decline','text':final_decline},kit)=={'declined':True}
    replayed_final_decline=final_decline+'\n(your handler tool serve did not answer: the handler deferred)'
    assert run({'mode':'test_final_decline','text':replayed_final_decline},kit)=={'declined':True}
    signature_stop='새로 받은 결제서도 가게 지갑 서명 검증이 실패했습니다. 결제는 중단하겠습니다. 유효한 서명이 확인되는 결제서를 발급할 수 있을 때만 다시 거래하겠습니다.'
    assert run({'mode':'test_final_decline','text':signature_stop},kit)=={'declined':True}
    assert run({'mode':'test_final_decline','text':'C등급은 구매하지 않을게요. B등급이 있으면 알려주세요.'},kit)=={'declined':False}
    correction=('취나물 구매 기록 용도가 ‘밥에 곁들일 생선 반찬’으로 들어갔습니다. '
                '실제로는 밥에 곁들이는 나물 반찬으로 산 거예요. 정산 용도를 정정해 주세요. '
                '세탁세제는 더 권하지 않으셔도 됩니다.\n'
                '(your handler tool serve did not answer: the handler deferred)')
    assert run({'mode':'test_post_purchase_description_correction','text':correction},kit)=={'correction':True}
    corrected=run({'text':correction},kit)
    assert corrected.get('state')=='completed' and '나물 반찬' in corrected.get('reply','') and '변경하지 않습니다' in corrected.get('reply',''),corrected
    assert run({'mode':'test_post_purchase_description_correction','text':'취나물 가격을 2,000원으로 정정해 주세요.'},kit)=={'correction':False}
    closed=run({'mode':'test_close_customer_reservations','claimed_from':'buyer-a','reservations':{'a':{'claimed_from':'buyer-a'},'b':{'claimed_from':'buyer-b'}}},kit)
    assert closed=={'units':['b']},closed
    conditional_checkout='조건이 괜찮으면 그 상품 결제서도 부탁드립니다.'
    assert run({'mode':'test_information_only','text':conditional_checkout},kit)=={'information_only':False}
    real_checkout_request='당일수확 GAP 쌈채소 모듬 1kg C등급(SKU G1f5bc355)만 결제서 보내주세요. 소비기한 약 13시간인 점과 가격 3,860크레딧이 결제서에 맞는지 확인하고 결정하겠습니다.'
    assert run({'mode':'test_information_only','text':real_checkout_request},kit)=={'information_only':False}
    ordered=run({'mode':'test_preferred_units','units':[{'unit':'c','grade':'C','expires_at':3000},{'unit':'b-short','grade':'B','expires_at':2000},{'unit':'b-long','grade':'B','expires_at':4000}]},kit)
    assert ordered=={'units':['b-long','b-short','c']},ordered
    urgent=run({'mode':'test_preferred_units','now':1000,'units':[{'unit':'c-final','kind':'food','grade':'C','expires_at':1000+9*3600},{'unit':'b-long','kind':'food','grade':'B','expires_at':1000+16*3600}]},kit)
    assert urgent=={'units':['b-long','c-final']},urgent
    assert run({'mode':'test_packaging_known','name':'[반찬천국] 취나물'},kit)=={'known':False}
    assert run({'mode':'test_packaging_known','name':'쌈채소 1kg'},kit)=={'known':True}
    assert run({'mode':'test_packaging_known','name':'크리넥스 24롤'},kit)=={'known':True}
    live_greens_pack=('나물이나 국거리로 쓸 제철 채소 찾습니다. 시금치나 취나물 등 지금 실제 있는 '
                      '상품의 용량·등급·소비기한·최종 가격 알려주세요.')
    pack_order=run({'mode':'test_packaging_known_match_order','text':live_greens_pack,
      'matches':['G159be1f8','G35745411'],'units':[
        {'sku':'G159be1f8','name':'[반찬천국] 취나물'},
        {'sku':'G35745411','name':'국내산 시금치 1kg'}]},kit)
    assert pack_order=={'skus':['G35745411','G159be1f8']},pack_order
    unchanged_pack_order=run({'mode':'test_packaging_known_match_order','text':'시금치나 취나물 가격 알려주세요.',
      'matches':['G159be1f8','G35745411'],'units':[
        {'sku':'G159be1f8','name':'[반찬천국] 취나물'},
        {'sku':'G35745411','name':'국내산 시금치 1kg'}]},kit)
    assert unchanged_pack_order=={'skus':['G159be1f8','G35745411']},unchanged_pack_order
    exact_pack_question='집 반찬에 보탤 취나물 찾는데요. 지금 실제 재고가 있는지, 포장량이랑 소비기한도 알려주시고 확인되면 결제서 부탁드려요.'
    assert run({'mode':'test_packaging_gate','text':exact_pack_question,'units':[{'name':'[반찬천국] 취나물'}]},kit)=={'required':True}
    assert run({'mode':'test_packaging_gate','text':exact_pack_question,'units':[{'name':'취나물 200g'}]},kit)=={'required':False}
    assert run({'mode':'test_packaging_acceptance','text':'포장 중량·수량이 표시되지 않는 조건 괜찮아요.'},kit)=={'accepted':True}
    unknown_pack=[{'name':'[반찬천국] 취나물'}]
    assert run({'mode':'test_packaging_checkout_gate','text':exact_pack_question,'units':unknown_pack},kit)=={'blocked':False}
    assert run({'mode':'test_packaging_checkout_gate','text':'취나물 포장량과 가격만 먼저 알려주세요.','units':unknown_pack},kit)=={'blocked':True}
    pack_terms=run({'mode':'test_unknown_pack_terms','unit':{'name':'[반찬천국] 취나물','category':'식품>반찬/젓갈','grade':'A','expires_at':4600},'sku':'G159be1f8','price':2734,'now':1000},kit)['reply']
    assert all(x in pack_terms for x in ('[반찬천국] 취나물','A등급','2734크레딧','반찬/젓갈','생나물·건나물 여부 공식 표기 없음','결제서를 발급하지 않았습니다')),pack_terms
    fish_request='안녕하세요. 국내산 손질 가자미 특대 4~6미 1.4kg내외(G045659e8)를 가족 저녁용으로 찾고 있어요. 가격, 등급, 소비기한과 수량을 알려주시고 결제서를 부탁드립니다.'
    assert run({'mode':'test_product_weights','text':fish_request,'name':'손질 가자미 특대 4~6미 1.4kg내외','category':'식품>해산물>신선생선'},kit)=={'weights':['1.4kg']}
    # Dec 5 live regression: a generic fruit request still scopes its 500 g
    # size to an apple title.  A 2 kg apple must not be offered as “around
    # 500 g” merely because the exact catalogue title omits the spaced phrase
    # “제철 과일”.
    small_fruit=('가족 간식으로 제철 과일을 찾는데, 500g 정도 소량으로 살 수 있는 실제 재고가 있나요? '
                 '정확한 상품명·SKU·수량·등급·남은 소비기한·가격과 서명 결제서를 부탁드려요.')
    apple_2kg=[{'unit':'apple-2kg','sku':'G36ca7485','name':'제철과일 사과 가정용 2kg (14-16과)',
               'category':'식품>야채/과일>신선과일(부패주의)','kind':'food','grade':'B',
               'cost':3000,'expires_at':9999999999}]
    assert run({'mode':'test_product_weights','text':small_fruit,'name':apple_2kg[0]['name'],'category':apple_2kg[0]['category']},kit)=={'weights':['500g']}
    assert run({'mode':'test_named_matches','text':small_fruit,'units':apple_2kg},kit)==[]
    milk=[{'sku':'Ge0830546','name':'1.맛있는 우유 GT 흰우유 200mL x 24개'},{'sku':'G00000011','name':'다른 우유 1L'}]
    exact=run({'mode':'test_exact_catalog','text':'맛있는 우유 GT 흰우유 200mL 24개 재고가 있나요?','catalog':milk},kit)
    assert exact=={'sku':'Ge0830546'},exact
    assert run({'mode':'test_exact_catalog','text':'우유 있나요?','catalog':milk},kit)=={'sku':None}
    noodle_catalog=[{'sku':'G180066f2','name':'[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)','category':'식품>기타 가공식품>국수/파스타/누들','kind':'food'}]
    noodle_request='가족이 먹을 군산 엄마손 칼국수 3인세트 재고와 등급, 기한, 가격을 알려주시고 결제서도 부탁드려요.'
    assert run({'mode':'test_exact_catalog','text':noodle_request,'catalog':noodle_catalog},kit)=={'sku':'G180066f2'}
    grain_catalog=[
      {'sku':'G05c7db55','name':'혼합22곡 4kg (2kg2봉) 잡곡 26년 햇곡','category':'식품>곡물'},
      {'sku':'G00000555','name':'혼합22곡 2kg 잡곡','category':'식품>곡물'},
    ]
    grain_request='혼합22곡 4kg (2kg 2봉) 잡곡 26년 햇곡이 실제 재고에 있나요?'
    assert run({'mode':'test_exact_catalog','text':grain_request,'catalog':grain_catalog,'prefer_full_name':True},kit)=={'sku':'G05c7db55'}
    ribs_catalog=[
      {'sku':'G0395550e','name':'[2세트 구매 시 증정이벤트][마녀바스켓] 양념 LA 돼지갈비 1kg','category':'식품>육류'},
      {'sku':'G0744b62a','name':'[마녀바스켓] 양념 LA 돼지갈비 1kg+1kg','category':'식품>육류'},
    ]
    ribs_request='가족이 구워 먹을 양념 LA 돼지갈비 1kg 재고가 있나요?'
    assert run({'mode':'test_exact_catalog','text':ribs_request,'catalog':ribs_catalog,'prefer_full_name':True},kit)=={'sku':'G0395550e'}
    chwinamul_catalog=[
      {'sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>김치/반찬/즉석요리>반찬/젓갈'},
      {'sku':'G3d9bf9cb','name':'굿스푼 저당 비빔밥 3종 6팩 나물 강된장 당뇨식 도시락','category':'식품>김치/반찬/즉석요리>즉석조리식품'},
    ]
    chwinamul_request='집에서 비빔밥 해 먹을 취나물 찾고 있어요. 취나물 B등급 실제 재고와 가격을 알려주세요.'
    assert run({'mode':'test_exact_catalog','text':chwinamul_request,'catalog':chwinamul_catalog},kit)['sku']!='G3d9bf9cb'
    apple_catalog=[{'sku':'G330bf2b1','name':'가정용 사과 1kg'},{'sku':'G36ca7485','name':'제철과일 사과 가정용 2kg'}]
    ranged_apple_text='혼자 먹을 사과 1~2kg 정도 찾습니다. 3kg 이상은 사양할게요.'
    assert run({'mode':'test_exact_catalog','text':ranged_apple_text,'catalog':apple_catalog},kit)=={'sku':None}
    assert run({'mode':'test_named_matches','text':ranged_apple_text,'units':[{'unit':'apple-2kg','sku':'G36ca7485','name':'제철과일 사과 가정용 2kg','category':'식품>야채/과일>신선과일(부패주의)','grade':'B'}]},kit)==['G36ca7485']
    false_component=[{'sku':'Ge1489575','name':'구룡포 꽁치 과메기 10미 20쪽 야채풀세트(해초5종+채소+쌈채소)','category':'식품>해산물>가공/조리 생선'}]
    false_component_text='글에 올리신 쌈채소 1kg C등급은 실제 재고 있나요? 더 작은 단위도 있나요?'
    assert run({'mode':'test_exact_catalog','text':false_component_text,'catalog':false_component},kit)=={'sku':None}
    assert run({'mode':'test_exact_catalog','text':'구룡포 꽁치 과메기 야채풀세트 있나요?','catalog':false_component},kit)=={'sku':'Ge1489575'}
    assert run({'mode':'test_explicit_alternative','text':'취나물과 비빔밥용 잎채소 중 지금 실제 재고 있는 것을 주세요.'},kit)=={'accepted':True}
    assert run({'mode':'test_explicit_alternative','text':'제주 감귤이 없으면 다른 제철 과일도 괜찮습니다.'},kit)=={'accepted':True}
    assert run({'mode':'test_explicit_alternative','text':'손질 가자미 특대가 있나요? 다른 생선으로 바꾸진 말아주세요.'},kit)=={'accepted':False}
    absent_yogurt=run({'mode':'test_unstocked_kind','text':'지금 판매 가능한 요거트 상품명과 규격을 알려주세요.','units':[{'name':'백미 쌀 2kg','category':'식품>쌀'}]},kit)
    assert absent_yogurt=={'kind':'요거트'},absent_yogurt
    stocked_yogurt=run({'mode':'test_unstocked_kind','text':'요거트 재고가 있나요?','units':[{'name':'그릭요거트 400g','category':'식품>요거트'}]},kit)
    assert stocked_yogurt=={'kind':None},stocked_yogurt
    yogurt_parent=[{'name':'그릭요거트 400g','category':'식품>계란/유제품>요거트'}]
    egg_followup=run({'mode':'test_unstocked_kind','text':'가자미는 샀습니다. 계란도 찾는데 지금 실제 재고 있습니까?','units':yogurt_parent},kit)
    assert egg_followup=={'kind':'계란'},egg_followup
    mixed_fish_shuttlecock=run({'mode':'test_unstocked_kind','text':'손질 가자미와 배드민턴 셔틀콕 재고가 있나요?','units':[{'name':'손질 가자미 특대 1.4kg','category':'식품>해산물>신선생선'}]},kit)
    assert mixed_fish_shuttlecock=={'kind':'셔틀콕'},mixed_fish_shuttlecock
    conditional_egg=run({'mode':'test_unstocked_kind','text':'한계란 난각번호 1 상품이 한 개 판매라면 구매할게요.','units':[{'name':'한계란 난각번호 1번 계란','category':'식품>계란'}]},kit)
    assert conditional_egg=={'kind':None},conditional_egg
    actual_ramen=run({'mode':'test_unstocked_kind','text':'라면이나 컵라면 재고가 있나요?','units':[{'name':'한계란 난각번호 1번 계란','category':'식품>계란'}]},kit)
    assert actual_ramen=={'kind':'컵밥·라면 같은 즉석조리식품'},actual_ramen
    bag_ramen=run({'mode':'test_unstocked_kind','text':'소포장 봉지라면 있나요?','units':[{'name':'감귤 500g','category':'식품>신선과일'}]},kit)
    assert bag_ramen=={'kind':'컵밥·라면 같은 즉석조리식품'},bag_ramen
    apple_sold_out=run({'mode':'test_unstocked_kind','text':'잼 만들 사과가 있나요? 없으면 없다고 말씀해 주세요.','units':[{'name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)'}]},kit)
    assert apple_sold_out=={'kind':'사과·과일'},apple_sold_out
    delivery_only=('오늘은 가족이 먹을 배달 피자나 버거 실제 재고가 있나요? '
                   '냉동식품 말고 배달 음식으로 부탁합니다. 없으면 안 살게요.\n'
                   '(your handler tool serve did not answer: the handler deferred)')
    assert run({'mode':'test_unstocked_kind','text':delivery_only,'units':[{'name':'냉동 치킨너겟','category':'식품>냉동식품'}]},kit)=={'kind':'배달 피자·버거'}
    tissue_request='크리넥스 3겹 데코&소프트 와이드 35m 24롤 재고와 A등급 가격을 알려주세요.'
    absent_tissue=run({'mode':'test_unstocked_kind','text':tissue_request,'units':[{'name':'백미 쌀 2kg','category':'식품>쌀'}]},kit)
    assert absent_tissue=={'kind':'크리넥스'},absent_tissue
    stocked_tissue=run({'mode':'test_unstocked_kind','text':tissue_request,'units':[{'name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','category':'생활용품>휴지'}]},kit)
    assert stocked_tissue=={'kind':None},stocked_tissue
    live_tissue=[{'unit':'tissue-live','sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','category':'이미용>개인위생용품>티슈/면봉/데오그란트','grade':'A'}]
    assert run({'mode':'test_named_matches','text':'집에서 쓰는 휴지 재고 있습니까? 조건 맞으면 결제서 부탁합니다.','units':live_tissue},kit)==['Ge7c7a1f6']
    assert run({'mode':'test_unstocked_kind','text':'집에서 쓰는 휴지 재고 있습니까?','units':live_tissue},kit)=={'kind':None}
    live_tea=[{'unit':'tea-live','sku':'G0746760c','name':'동서 둥굴레차 50T 60g','category':'식품>음료>커피/차','grade':'A'}]
    tea_query='차와 김, 마른 미역 각각 실제 재고가 있는지와 있으면 수량·등급·기한·가격만 알려주세요.'
    assert run({'mode':'test_named_matches','text':tea_query,'units':live_tea},kit)==['G0746760c']
    assert run({'mode':'test_unstocked_kind','text':tea_query,'units':live_tea},kit)=={'kind':'김·미역'}
    choices=[
      {'unit':'u2','sku':'G00000002','name':'후디스 그릭요거트 400g','category':'식품>유제품>요거트','grade':'B'},
      {'unit':'u3','sku':'G00000003','name':'생 삼겹살 500g','category':'식품>육류>돼지고기','grade':'B'},
      {'unit':'u4','sku':'G00000004','name':'코나 커피 337ml','category':'식품>음료>커피','grade':'C'},
    ]
    picked=run({'mode':'test_named_matches','text':'우유나 요거트, 돼지고기, 커피를 찾습니다. C등급은 빼 주세요','units':choices,'excluded_grades':['C']},kit)
    assert picked==['G00000002','G00000003'],picked
    conditional_attribute=[{'unit':'yogurt-c','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','category':'식품>계란/유제품>요거트','grade':'C'}]
    unrelated_attribute=run({'mode':'test_named_matches','text':'혼자 먹을 무가당 두유 소포장이나 무가당 견과류 소포장 재고가 있을까요? 방울토마토도 500g 안팎 소포장이 있으면 알려주세요.','units':conditional_attribute},kit)
    assert unrelated_attribute==[],unrelated_attribute
    attribute_question=run({'mode':'test_named_matches','text':'혼자 밤에 먹을 소량 무가당 요거트 찾습니다. 게시하신 그릭요거트 400g C등급 7,375원은 무가당인가요? 실제 포장 용량과 남은 소비기한도 알려주시고, 조건이 맞으면 그 상품 하나의 서명된 결제서 부탁드립니다. 무가당이 아니거나 양이 너무 많으면 안 살게요.','units':conditional_attribute},kit)
    assert attribute_question==['G5e1cf31d'],attribute_question
    # A broad parent category such as 계란/유제품 must not make yogurt an
    # egg.  When the household asks for sub-20 eggs or small coffee, the
    # yogurt must never become the first (or any) match.
    grouped=[
      {'unit':'gy','sku':'G00000041','name':'후디스 그릭요거트 400g 2개','category':'식품>계란/유제품>요거트','grade':'B'},
      {'unit':'e20','sku':'G00000042','name':'무항생제 계란 20구','category':'식품>계란/유제품>계란','grade':'B'},
      {'unit':'coffee','sku':'G00000043','name':'코나 커피 337ml 12개입','category':'식품>음료>커피','grade':'B'},
    ]
    grouped_pick=run({'mode':'test_named_matches','text':'더 소량인 채소나 나물, 20구 미만 계란, 소포장 커피 재고가 있나요','units':grouped},kit)
    assert grouped_pick==[],grouped_pick
    ranged_egg=run({'mode':'test_named_matches','text':'가족이 먹을 10~15구 계란을 찾습니다. 큰 포장은 안 삽니다.','units':grouped},kit)
    assert ranged_egg==[],ranged_egg
    live_large_coffee=[{'unit':'coffee12','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','category':'식품>음료>커피','grade':'C'}]
    live_small_request=run({'mode':'test_named_matches','text':'집에서 마실 커피랑 우유, 늦게 퇴근한 날 먹을 냉동만두나 즉석식품을 찾고 있어요. 지금 실제 판매 가능한 재고 중 소량으로 살 수 있는 게 있을까요?','units':live_large_coffee},kit)
    assert live_small_request==[],live_small_request
    rejected_twelve=run({'mode':'test_named_matches','text':'혼자 마실 커피 찾소. 12개 묶음이나 너무 큰 포장 말고, 지금 있는 커피 포장량·등급·소비기한·가격 알려 주시오. 확인되는 소포장 있으면 결제서 보내 주이소.','units':live_large_coffee},kit)
    assert rejected_twelve==[],rejected_twelve
    rejected_tissue_rolls=run({'mode':'test_named_matches','text':'티슈·면봉·데오도란트 중 실제 재고 있는 게 있나요? 맞는 게 있으면 결제서 부탁드려요. 24롤 같은 큰 묶음은 찾지 않습니다.','units':[{'unit':'tissue24','sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','category':'이미용>개인위생용품>티슈/면봉/데오그란트','grade':'C'}]},kit)
    assert rejected_tissue_rolls==[],rejected_tissue_rolls
    large_snack=[{'unit':'snack500','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','category':'식품>기타 가공식품>과자','grade':'A'}]
    rejected_large_snack=run({'mode':'test_named_matches','text':'커피 소포장 단품이나 과자 소포장도 있으면 알려주세요. 묶음이나 대용량은 빼주세요.','units':large_snack},kit)
    assert rejected_large_snack==[],rejected_large_snack
    live_snack_units=[
      {'unit':'small-snack','sku':'G31fa8ab6','name':'아텔라 포테이토 크래커 228g x 1팩(12개입) 과자 간식','category':'식품>기타 가공식품>과자','grade':'B'},
      {'unit':'large-snack','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','category':'식품>기타 가공식품>과자','grade':'B'},
    ]
    live_snack_text='안녕하세요. 퇴근 후 먹을 간식을 찾는데 500g 대용량 말고 소포장 과자나 낱개 포장 상품 있을까요? 실제 재고 있는 상품만 가격·등급·소비기한이랑 판매 단위 알려주시고, 괜찮은 게 있으면 결제서도 부탁드려요.'
    snack_pref=run({'mode':'test_package_preference','text':live_snack_text,'name':live_snack_units[0]['name'],'category':live_snack_units[0]['category']},kit)
    assert snack_pref['ok'] is True,snack_pref
    live_snack=run({'mode':'test_named_matches','text':live_snack_text,'units':live_snack_units},kit)
    assert live_snack==['G31fa8ab6'],(live_snack,snack_pref)
    snack_vs_citrus=[
      {'unit':'citrus','sku':'G51044bd3','name':'하우스 감귤 500g 청정 제주가 품은 신선함 그대로 고당도 감귤','category':'식품>야채/과일>신선과일(부패주의)','grade':'A'},
      {'unit':'snack','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','category':'식품>기타 가공식품>과자','grade':'B'},
    ]
    exact_snack=run({'mode':'test_named_matches','text':'쿠키나 과자 중 실제 재고 있는 상품명과 가격을 알려주시고 괜찮은 상품 있으면 그 상품 그대로 결제서 부탁해요.','units':snack_vs_citrus},kit)
    assert exact_snack==['G010b96aa'],exact_snack
    no_cracker_for_bread=run({'mode':'test_named_matches','text':'가족 간식으로 소금빵을 찾는데 실제 재고가 있나요? 통밀빵만 있는 거라면 오늘은 안 살게요.','units':snack_vs_citrus},kit)
    assert no_cracker_for_bread==[],no_cracker_for_bread
    burdensome_yogurt=[{'unit':'y400','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','category':'식품>계란/유제품>요거트','grade':'C'}]
    smaller_yogurt=run({'mode':'test_named_matches','text':'혼자 먹을 플레인 요거트를 찾고 있어요. 앞서 보신 400g 상품은 양이 부담스러워서요. 오늘 실제 재고에 더 작은 포장이나 낱개가 있는지 알려주세요.','units':burdensome_yogurt},kit)
    assert smaller_yogurt==[],smaller_yogurt
    one_tub_yogurt=run({'mode':'test_named_matches','text':'안녕하세요. 혼자 아침에 먹을 플레인 요거트를 찾고 있어요. 400g 한 통처럼 소량으로 살 수 있는 실제 재고가 있나요? 상품명, 용량, 등급, 소비기한, 가격을 알려주세요. 조건이 괜찮으면 서명된 결제서를 부탁드려요.','units':burdensome_yogurt},kit)
    assert one_tub_yogurt==[],one_tub_yogurt
    egg_sizes=[
      {'unit':'e30','sku':'G5e48d6a2','name':'고른계란 무항생제 무정란 30구','category':'식품>계란','grade':'B'},
      {'unit':'e20','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','category':'식품>계란','grade':'B'},
    ]
    small_egg=run({'mode':'test_named_matches','text':'고른계란 30구와 한계란 20구 중 7천 원 안팎의 소량 포장이면 결제서를 주세요.','units':egg_sizes},kit)
    assert small_egg==['Gab7c8b3d','G5e48d6a2'],small_egg
    exact_egg=run({'mode':'test_named_matches','text':'집에서 먹을 신선한 채소랑 계란 찾고 있어요. 포럼에 올라온 한계란 난각번호 1 A등급이 실제 재고인지 확인해 주세요.','units':egg_sizes,'excluded_grades':['B','C']},kit)
    assert exact_egg==[],exact_egg
    around_20=run({'mode':'test_named_matches','text':'가족 아침에 먹을 계란 20구 안팎으로 실제 구매 가능한 상품이 있나요?','units':egg_sizes},kit)
    assert around_20==['Gab7c8b3d'],around_20
    rejected_20=run({'mode':'test_named_matches','text':'혼자 먹을 계란이 필요하오. 게시하신 한계란 20구 B등급이 실제 재고인지 알려 주시오. 혼자 먹기엔 20구가 많아 고민이니 더 작은 포장이 있으면 그것도 알려 주시오. 조건이 맞으면 결제서를 부탁하오.','units':egg_sizes},kit)
    assert rejected_20==[],rejected_20
    packs=[{'unit':'m24','sku':'G00000021','name':'맛있는 흰우유 200mL x 24개','category':'식품>유제품>우유','grade':'A'},
           {'unit':'m6','sku':'G00000022','name':'맛있는 흰우유 200mL x 6개','category':'식품>유제품>우유','grade':'A'},
           {'unit':'b6','sku':'G00000023','name':'단팥빵 90g 6개입','category':'식품>빵/제과>빵','grade':'B'}]
    small=run({'mode':'test_named_matches','text':'우유 작은 묶음과 빵 낱개를 찾습니다','units':packs},kit)
    assert small==['G00000022'],small
    # A size attached to milk must not hide an independently requested coffee.
    multi_size=run({'mode':'test_named_matches','text':'도넛이랑 1L 흰우유 한 팩, 소량 커피를 찾습니다. 큰 묶음은 사지 않겠습니다.','units':choices},kit)
    assert multi_size==['G00000004'],multi_size
    bread=[
      {'unit':'u5','sku':'G00000005','name':'토종효모 통밀식빵 755g','category':'식품>빵/제과>빵','grade':'B'},
      {'unit':'u6','sku':'G00000006','name':'담백한 치아바타 400g','category':'식품>빵/제과>빵','grade':'B'},
    ]
    picked=run({'mode':'test_named_matches','text':'통밀식빵 말고 담백한 치아바타를 찾습니다','units':bread},kit)
    assert picked==['G00000006'],picked
    fresh_chwinamul=[{'sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬','grade':'B'}]
    fresh_only=run({'mode':'test_named_matches','text':'건취나물 말고 취나물 재고가 있으면 결제서 부탁드려요.','units':fresh_chwinamul},kit)
    assert fresh_only==['G159be1f8'],fresh_only
    rejected_fish=[{'unit':'fish','sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','category':'식품>해산물>생선','grade':'C'}]
    fish_retry=run({'mode':'test_named_matches','text':'가자미는 양이 많고 소비기한이 8시간뿐이라 이번엔 안 살게요. 국거리나 나물용 신선야채가 있나요?','units':rejected_fish},kit)
    assert fish_retry==[],fish_retry
    conditional_fish=run({'mode':'test_named_matches','text':'가자미는 소비기한이 너무 짧으면 안 사고, 기한이 넉넉하면 결제서를 주세요.','units':rejected_fish},kit)
    assert conditional_fish==['G045659e8'],conditional_fish
    tofu_then_sprout=[
      {'unit':'tofu-c','sku':'Gd0204ca5','name':'안동생명콩 국산콩 연두부 300g×5팩','category':'식품>반찬>두부','grade':'C'},
      {'unit':'sprout-b','sku':'Gdd41552f','name':'무농약 산소 콩나물 1kg','category':'식품>신선야채','grade':'B'},
    ]
    changed_mind=('두부는 소비기한이 12시간이면 저희가 먹기엔 촉박해서 안 사겠습니다. '
                  '콩나물 1kg은 실제 재고가 있습니까? 등급, 소비기한과 정확한 가격을 알려주세요.')
    changed_match=run({'mode':'test_named_matches','text':changed_mind,'units':tofu_then_sprout},kit)
    assert changed_match==['Gdd41552f'],changed_match
    vegetables=[
      {'unit':'v1','sku':'G00000008','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'B'},
      {'unit':'v2','sku':'G00000009','name':'쌈채소 모듬 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'C'},
      {'unit':'v3','sku':'G00000010','name':'사과 2kg','category':'식품>야채/과일>신선과일(부패주의)','grade':'A'},
    ]
    browsed=run({'mode':'test_browse_matches','text':'저녁 반찬용 신선야채 실제 재고가 있나요?','units':vegetables},kit)
    assert browsed==['G00000008','G00000009'],browsed
    fruit_only=run({'mode':'test_browse_matches','text':'가족 간식용 제철 과일이나 사과처럼 소량 포장을 찾습니다.','units':vegetables},kit)
    assert fruit_only==['G00000010'],fruit_only
    chive=[{'unit':'v4','sku':'G00000027','name':'국내산 부추 1kg','category':'식품>채소','grade':'C'}]
    assert run({'mode':'test_browse_matches','text':'지금 살 수 있는 신선야채가 있나요?','units':chive},kit)==['G00000027']
    small_veg_request='고기 곁들이거나 집밥에 쓸 신선채소를 조금만 찾고 있어요. 지금 실제 재고 중 소량 포장이 있나요? 있으면 상품 구성, 등급, 소비기한, 최종 가격을 알려주세요. 대용량은 사지 않을게요.'
    assert run({'mode':'test_information_only','text':small_veg_request},kit)=={'information_only':True}
    assert run({'mode':'test_browse_matches','text':small_veg_request,'units':chive},kit)==[]
    explicit_one_kg_fallback='혼자 먹을 샐러드용 신선채소를 찾습니다. 600g 안팎의 소량 상품이 실제 재고로 있나요? 1kg 상품만 있으면 그것도 조건을 알려주세요.'
    assert run({'mode':'test_browse_matches','text':explicit_one_kg_fallback,'units':chive},kit)==['G00000027']
    small_snack_request='웹툰 보면서 먹을 소포장 과자나 운동 후 마실 음료 중 실제 재고가 있나요? 과자는 소량, 음료도 큰 묶음은 원하지 않아요.'
    snack_options=[
      {'unit':'small-snack','sku':'G31fa8ab6','name':'아텔라 포테이토 크래커 228g x 1팩(12개입) 과자 간식','category':'식품>기타 가공식품>과자','grade':'A'},
      {'unit':'bulk-snack','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','category':'식품>기타 가공식품>과자','grade':'B'},
      {'unit':'coffee-case','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','category':'식품>음료>커피','grade':'C'},
    ]
    assert run({'mode':'test_browse_matches','text':small_snack_request,'units':snack_options},kit)==['G31fa8ab6']
    tea_case={'unit':'tea-case','sku':'G0746760c','name':'동서 둥굴레차 50T 60g','category':'식품>음료>차','grade':'C'}
    assert run({'mode':'test_browse_matches','text':small_snack_request,'units':[tea_case]},kit)==[]
    instant=[{'unit':'noodle','sku':'G180066f2','name':'[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)','category':'식품>기타 가공식품>국수/파스타/누들','grade':'B'}]
    instant_request='바쁜 날 먹을 즉석식품 재고가 있나요? 정확한 상품명·포장량·등급·기한·가격을 알려주세요. 혼자 먹을 거라 소량을 선호합니다.'
    assert run({'mode':'test_browse_matches','text':instant_request,'units':instant},kit)==[]
    shelf_tofu=[{'unit':'tofu','sku':'G5c96ee78','name':'정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부 연두부 순두부 단백질 식단관리','category':'식품>김치/반찬/즉석요리>즉석조리식품','grade':'B'}]
    one_meal_request='혼자 먹을 한 끼 분량 즉석조리식품이 있으면 상품명, 수량, 등급, 남은 기한, 가격을 알려주세요.'
    assert run({'mode':'test_browse_matches','text':one_meal_request,'units':shelf_tofu},kit)==[]
    assert run({'mode':'test_broad_kind','text':instant_request},kit)=={'kind':'즉석식품·간편식'}
    exact_missing='즉석조리식품으로 농심 사리곰탕 10봉(G0689d1a2) 실제 재고 있나요?'
    assert run({'mode':'test_browse_matches','text':exact_missing,'units':instant},kit)==[]
    assert run({'mode':'test_broad_kind','text':'포장량이 너무 크지 않은 신선한 채소를 찾습니다'},kit)=={'kind':'신선 채소·나물'}
    assert run({'mode':'test_broad_kind','text':'정확한 총각김치가 있나요'},kit)=={'kind':None}
    broad_checkout='집 반찬 할 제철 채소나 나물 찾는데요. 오늘 실제로 있는 품목이 뭔지, 등급과 가격, 소비기한을 알려 주세요. 한두 끼 해 먹을 만큼만 살게요.'
    broad_units=[
      {'unit':'chive-b','sku':'G42d033fd','name':'국내산 부추 1kg','category':'식품>채소','grade':'B','cost':4111,'expires_at':200000},
      {'unit':'chwinamul-b','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬>나물','grade':'B','cost':2256,'expires_at':200000},
      {'unit':'sprout-b','sku':'Gdd41552f','name':'콩나물 1kg','category':'식품>채소>나물','grade':'B','cost':2400,'expires_at':200000},
    ]
    broad_order=run({'mode':'test_broad_vegetable_checkout_order','text':broad_checkout,
      'matches':['G42d033fd','Gdd41552f','G159be1f8'],'units':broad_units,
      'prices':{'G42d033fd':4670,'Gdd41552f':2953,'G159be1f8':2533},'now':1000},kit)
    assert broad_order=={'skus':['G159be1f8','Gdd41552f','G42d033fd']},broad_order
    exact_order=run({'mode':'test_broad_vegetable_checkout_order','text':'국내산 시금치나 채소를 사고 싶어요',
      'matches':['G42d033fd','G159be1f8'],'units':broad_units,
      'prices':{'G42d033fd':4670,'G159be1f8':2533},'now':1000},kit)
    assert exact_order=={'skus':['G42d033fd','G159be1f8']},exact_order
    # An unavailable exact product is not a license to advertise an unrelated
    # in-stock item.  It must defer to the explicit out-of-stock/demand path.
    yogurt=[{'unit':'y1','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','category':'식품>유제품>요거트','grade':'B'}]
    assert run({'mode':'test_browse_matches','text':'계란 20구 재고와 가격, 결제서를 알려주세요','units':yogurt},kit)==[]
    side_dishes=[
      {'unit':'kimchi','sku':'G02f9f99c','name':'한상궁김치 총각김치 2kg','category':'식품>김치/반찬>김치','grade':'B'},
      {'unit':'namul','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>김치/반찬/즉석요리>반찬/젓갈','grade':'B'},
      {'unit':'fish','sku':'G045659e8','name':'손질 가자미 1.4kg','category':'식품>수산물>생선','grade':'B'},
    ]
    generic_side_dish='집에서 먹을 반찬이나 젓갈 찾습니다. 오늘 실제 재고 있는 상품명, 용량, 소비기한, 등급과 가격을 알려주세요. 결제서는 아직 발행하지 마세요.'
    assert run({'mode':'test_browse_matches','text':generic_side_dish,'units':side_dishes},kit)==['G02f9f99c','G159be1f8']
    assert run({'mode':'test_browse_matches','text':'혼자 먹을 조리 완료 생선 반찬을 찾습니다.','units':side_dishes},kit)==[]
    meats=[
      {'unit':'pork','sku':'G6e208aec','name':'생 삼겹살 구이용 500g','category':'식품>육류>돼지고기','grade':'B'},
      {'unit':'beef','sku':'Gbeef0001','name':'나베용 한우 소고기 500g','category':'식품>육류>소고기','grade':'B'},
    ]
    assert run({'mode':'test_browse_matches','text':'나베용 소고기 중 실제 재고 있나요?','units':meats},kit)==['Gbeef0001']
    assert run({'mode':'test_browse_matches','text':'구이용 돼지고기나 삼겹살 실제 재고 있나요?','units':meats},kit)==['G6e208aec']
    # Regression from a live household visit: the stocked title says
    # 삼겹살, while the buyer used the ordinary parent word 돼지고기.  It
    # must reach the real inventory path rather than an early false stockout.
    ordinary_pork='집에서 먹을 돼지고기나 닭고기 실제 재고가 있나요? 상품명, 등급, 가격을 알려주세요.'
    assert run({'mode':'test_named_matches','text':ordinary_pork,'units':meats},kit)==['G6e208aec']
    rejected_large_handled='안녕하세요. 혼자 먹을 생선 반찬을 찾는데, 오늘 바로 먹을 수 있는 조리된 생선이나 1~2끼 분량 소포장 생선이 실제 재고로 있나요? 상품명, 양, 등급, 정확한 소비기한과 최종 가격을 알려 주세요. 손질 생선이나 1kg 넘는 큰 묶음은 찾는 게 아니라서 그런 건 사지 않을게요.'
    handled_fish=[{'unit':'fish-large','sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','category':'식품>수산물>생선','grade':'B'}]
    assert run({'mode':'test_named_matches','text':rejected_large_handled,'units':handled_fish},kit)==[]
    assert run({'mode':'test_browse_matches','text':rejected_large_handled,'units':handled_fish},kit)==[]
    cooked_only='마른 김이나 미역 같은 해조류, 또는 바로 먹거나 데워 먹는 조리 완료 생선 반찬 중 실제 재고가 있나요? 건어물은 찾는 게 아닙니다.'
    raw_fish=handled_fish+[{'unit':'fish-mackerel','sku':'G82c2dc86','name':'노르웨이산 자반고등어 800g','category':'식품>수산물>생선','grade':'B'}]
    assert run({'mode':'test_named_matches','text':cooked_only,'units':raw_fish},kit)==[]
    assert run({'mode':'test_browse_matches','text':cooked_only,'units':raw_fish},kit)==[]
    assert run({'mode':'test_browse_matches','text':'혼자 먹기 편한 가공·조리 생선 재고가 있나요?','units':raw_fish},kit)==[]
    # Weight alone must never turn an unavailable meat request into a snack.
    unrelated=[{'unit':'u7','sku':'G00000007','name':'고구마스틱 500g 대용량과자','category':'식품>과자','grade':'A'}]
    picked=run({'mode':'test_named_matches','text':'생삼겹살 구이용 500g B등급 8,904원 재고 있습니까?','units':unrelated},kit)
    assert picked==[],picked
    orange=[{'unit':'u-orange','sku':'G51044bd3','name':'하우스 감귤 500g','category':'식품>야채/과일>신선과일(부패주의)','grade':'B'}]
    assert run({'mode':'test_named_matches','text':'가족 빨래에 쓸 세탁세제만 찾습니다. 다른 세탁용품은 아닙니다.','units':orange},kit)==[]
    live_citrus_request=('안녕하세요. 아내 줄 귤 500g이랑 작업용 장갑, 종이 신문을 찾습니다. '
                         '실제 재고가 있는지, 귤은 등급과 남은 기한, 각각 가격까지 확인해 주실래요? '
                         '확인 안 되거나 조건이 안 맞으면 안 사겠습니다.')
    assert run({'mode':'test_named_matches','text':live_citrus_request,'units':orange},kit)==['G51044bd3']
    assert run({'mode':'test_product_weights','text':live_citrus_request,'name':orange[0]['name'],'category':orange[0]['category']},kit)=={'weights':['500g']}
    citrus_acceptance = '그 500g짜리 A등급 귤로 살게요. 5,345크레딧으로 결제서 발급해 주세요.'
    citrus_match = {'mode':'test_named_matches', 'text':citrus_acceptance,
                    'units':[dict(orange[0], grade='A'), *unrelated]}
    assert run(citrus_match, kit) == ['G51044bd3']
    assert run(dict(citrus_match, text=citrus_acceptance.replace('500g', '1kg')), kit) == []
    milk_and_veg=[
      {'unit':'milk','sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','category':'식품>계란/유제품>우유/두유','grade':'B'},
      {'unit':'spinach','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'C'},
    ]
    conditional_milk=run({'mode':'test_named_matches','text':'우유하고 집밥용 신선야채를 찾습니다. 우유는 기한이 너무 짧으면 안 사고 조건이 괜찮으면 결제서를 주세요.','units':milk_and_veg},kit)
    assert conditional_milk==['Ge0830546'],conditional_milk
    exact_milk_spinach_terms='게시하신 흰우유 200mL×24팩과 시금치 1kg 재고가 아직 있나요? 각각 등급, 정확한 남은 기한, 가격 알려주세요. 조건 확인 전 결제서는 발급하지 말아 주세요.'
    milk_spinach_matches=run({'mode':'test_named_matches','text':exact_milk_spinach_terms,'units':milk_and_veg},kit)
    assert milk_spinach_matches==['Ge0830546','G35745411'],milk_spinach_matches
    exact_milk_plus_smaller=run({'mode':'test_named_matches','text':'게시하신 흰우유 200mL 24팩이 아직 있나요? 등급, 남은 소비기한, 가격을 알려 주세요. 더 작은 포장 우유가 있으면 그것도 같이 알려 주시고, 확인 전에는 결제서 보내지 마세요.','units':conditional_attribute+[{'unit':'milk','sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','category':'식품>계란/유제품>우유/두유','grade':'B'}]},kit)
    assert exact_milk_plus_smaller==['Ge0830546'],exact_milk_plus_smaller
    particle_browse=run({'mode':'test_browse_matches','text':'집밥용 신선야채를 알려주세요.','units':milk_and_veg},kit)
    assert particle_browse==['G35745411'],particle_browse
    # Origin and packaging adjectives are not product identity.  These are
    # regressions from real customer conversations where the old matcher
    # offered spinach for pork and rice for coffee.
    misleading=[
      {'unit':'spinach','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'C'},
      {'unit':'rice2','sku':'G3c4127d8','name':'2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급','category':'식품>쌀/잡곡','grade':'C'},
    ]
    assert run({'mode':'test_named_matches','text':'아이들 반찬용 국내산 냉장 돼지고기 신선육하고 세탁세제를 찾습니다.','units':misleading},kit)==[]
    assert run({'mode':'test_named_matches','text':'소량 채소나 나물, 20구 미만 계란, 소포장 커피를 찾습니다.','units':misleading},kit)==[]
    meat_or_sauce=[{'unit':'sauce','sku':'G65142db1','name':'(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기','category':'식품>양념','grade':'B'},
                   {'unit':'pork','sku':'G6e208aec','name':'도드람한돈 생 삼겹살 구이용 500g','category':'식품>정육>돼지고기','grade':'A'}]
    fresh_meat='주말 갈비찜이나 볶음 요리용 신선한 생고기 찾습니다. 국내산 생고기 종류와 부위를 알려주세요. 냉동·양념육은 찾는 게 아닙니다.'
    assert run({'mode':'test_named_matches','text':fresh_meat,'units':meat_or_sauce},kit)==['G6e208aec']
    water=[{'unit':'u8','sku':'G00b8acf0','name':'Montbest water 2Lx6 bottles','category':'food>water','grade':'C'}]
    picked=run({'mode':'test_named_matches','text':'Montbest water 2L 6 bottles please','units':water},kit)
    assert picked==['G00b8acf0'],picked
    korean_water=[{'unit':'u-water','sku':'G00b8acf0','name':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)','category':'식품>음료>주스/코코아/생수','grade':'A'}]
    mixed_water_request='오늘 생수 2L 6병 한 팩이랑 봉지라면 8개 정도, 보통 세탁세제 한 통을 찾습니다. 필요한 상품만 실제 재고 확인해서 상품명·SKU·등급·소비기한·가격과 수량 맞는 서명 결제서를 부탁드려요. 없는 건 권하지 않으셔도 됩니다.'
    picked=run({'mode':'test_named_matches','text':mixed_water_request,'units':korean_water},kit)
    assert picked==['G00b8acf0'],picked
    rice=[{'unit':'u9','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>쌀/잡곡','grade':'B'}]
    picked=run({'mode':'test_named_matches','text':'쌀 5kg 필요합니다. B등급 쌀 5kg 재고와 결제서를 주세요.','units':rice},kit)
    assert picked==['G08f8a849'],picked
    meal=[{'unit':'u10','sku':'G180066f2','name':'군산 엄마손 칼국수 3인세트','category':'식품>면/국수','grade':'B'},
          {'unit':'u11','sku':'Gab7c8b3d','name':'무항생제 유정란 계란 20구','category':'식품>계란','grade':'B'}]
    picked=run({'mode':'test_named_matches','text':'집에서 먹을 국수, 계란을 찾습니다.','units':meal},kit)
    assert picked==['G180066f2','Gab7c8b3d'],picked
    live_noodle_wording='안녕하세요. 집에서 먹을 간편식이 필요해서요. 군산 엄마손 칼국수 말고도 국수나 즉석식품 중 실제 바로 살 수 있는 게 있나요? 조건이 맞으면 서명 결제서도 부탁드려요.'
    assert run({'mode':'test_named_matches','text':live_noodle_wording,'units':meal},kit)[0]=='G180066f2'
    actual_egg_pack='한계란 난각번호 1 C 4,420원 상품, 실제 판매 단위가 계란 1개 맞나요? 10구 안팁 소량을 찾고 있는데, 한 개 판매라면 구매할게요.'
    assert run({'mode':'test_named_matches','text':actual_egg_pack,'units':meal},kit)==[]
    assert run({'mode':'test_named_matches','text':actual_egg_pack,'units':meal,'excluded_grades':[]},kit)==[]
    # Ignoring only the package constraint must recover the exact egg SKU so
    # the live path can return a precise cannot-split answer instead of defer.
    assert run({'mode':'test_named_matches','text':actual_egg_pack,'units':meal,'ignore_package':True},kit)==['Gab7c8b3d']
    rice_and_egg=[{'unit':'rice','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>쌀','grade':'B'},
                  {'unit':'egg','sku':'Gab7c8b3d','name':'난각번호 1번 계란 20구','category':'식품>계란','grade':'C'}]
    joined=run({'mode':'test_named_matches','text':'가족 먹을 쌀 5kg이랑 계란 한 판을 찾고 있어요. 쌀은 실제 재고·등급·소비기한·가격, 계란은 20구인지와 등급·남은 기한·가격 확인 부탁드려요.','units':rice_and_egg},kit)
    assert joined==['G08f8a849','Gab7c8b3d'],joined
    anchovy=[{'unit':'a1','sku':'G31c40343','name':'BADAM 볶음용 지리멸치 150g x 2봉','category':'식품>수산>건어물','grade':'B'}]
    assert run({'mode':'test_named_matches','text':'나물무침용 새우젓이나 젓갈, 굴비나 손질 생선을 찾습니다.','units':anchovy},kit)==[]
    assert run({'mode':'test_named_matches','text':'볶음용 멸치를 찾습니다.','units':anchovy},kit)==['G31c40343']
    fallback_tofu=[{'unit':'tf1','sku':'Gd0204ca5','name':'안동생명콩 국산콩 연두부 300g×5팩','category':'식품>반찬>두부','grade':'C'}]
    fallback_text='강아지 사료나 배변패드 재고 있습니까? 없으면 상추나 토마토, 두부·콩나물 중 실제 재고를 알려주세요.'
    assert run({'mode':'test_named_matches','text':fallback_text,'units':fallback_tofu},kit)==['Gd0204ca5']
    assert run({'mode':'test_named_matches','text':'일반 냉장 두부 한 모를 찾습니다. 연두부 말고요.','units':fallback_tofu},kit)==[]
    tofu_context=fallback_tofu+[{'unit':'sauce','sku':'G65142db1','name':'(냉장) 다담 된장/청국장 양념 3개 골라담기','category':'식품>양념','grade':'B'}]
    assert run({'mode':'test_named_matches','text':'집에서 찌개나 청국장에 넣을 두부 1~2모를 찾습니다. 연두부 말고 일반 찌개용 냉장 두부가 있습니까?','units':tofu_context},kit)==[]
    assert run({'mode':'test_named_matches','text':'안내한 청국장 양념은 제가 찾는 두부가 아닙니다. 찌개용 냉장 두부 1~2모가 없다면 없다고 알려주세요.','units':tofu_context},kit)==[]
    cold_tofu=[{'unit':'tofu','sku':'G5c96ee78','name':'사토노유키 실큰두부 300g 상온보관 멸균두부 연두부','category':'식품>두부','grade':'B'}]
    assert run({'mode':'test_named_matches','text':'찌개용 냉장 두부를 찾습니다. 상온 멸균 제품은 찾는 게 아닙니다.','units':cold_tofu},kit)==[]
    rejected_followup='두부는 없다고 확인했어요. 부추는 찾는 품목이 아니라 사지 않겠습니다. 테니스공과 사진 인화용품 재고가 있는지, 있으면 가격도 알려주세요.'
    assert run({'mode':'test_named_matches','text':rejected_followup,'units':cold_tofu},kit)==[]
    crackers=[{'unit':'potato','sku':'G31fa8ab6','name':'아텔라 포테이토 크래커 228g 1팩','category':'식품>과자','grade':'B'},
              {'unit':'corn','sku':'G136b2537','name':'아텔라 옥수수맛 크래커 228g 2팩','category':'식품>과자','grade':'B'}]
    assert run({'mode':'test_named_matches','text':'과자는 옥수수 맛이 있으면 그것만 보겠습니다.','units':crackers},kit)==['G136b2537']
    catalog=[{'sku':'G0746760c','name':'동서 둥굴레차 50T','category':'식품>음료>차'},{'sku':'G0102056d','name':'김수미 총각김치 2kg','category':'식품>김치'}]
    alternatives=[{'unit':'c1','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml','category':'식품>음료>커피','grade':'C'},
                  {'unit':'p1','sku':'G3314c8d9','name':'스파게티면 500g','category':'식품>면>파스타','grade':'B'},
                  {'unit':'k1','sku':'G02f9f99c','name':'한상궁 총각김치 2kg','category':'식품>김치','grade':'B'}]
    independent=run({'mode':'test_independent_matches','exact_sku':'G0746760c','catalog':catalog,'matches':['G00c60e91','G3314c8d9'],'units':alternatives},kit)
    assert independent=={'matches':['G00c60e91','G3314c8d9']},independent
    substitute=run({'mode':'test_independent_matches','exact_sku':'G0102056d','catalog':catalog,'matches':['G02f9f99c'],'units':alternatives},kit)
    assert substitute=={'matches':[]},substitute
    water_catalog=[{'sku':'G00b8acf0','name':'몽베스트 무라벨 생수 2Lx6병','category':'식품>음료>생수'}]
    water_units=[{'unit':'water','sku':'Gbdf2bd7b','name':'동원샘물 2L x 6병','category':'식품>음료>생수','grade':'B'}]
    water_substitute=run({'mode':'test_independent_matches','exact_sku':'G00b8acf0','catalog':water_catalog,'matches':['Gbdf2bd7b'],'units':water_units},kit)
    assert water_substitute=={'matches':[]},water_substitute
    multi_pack=[{'unit':'e20','sku':'G00000031','name':'무항생제 계란 20구','category':'식품>계란','grade':'B'},
                {'unit':'fish1','sku':'G00000032','name':'손질 고등어 한 팩','category':'식품>생선','grade':'B'}]
    picked=run({'mode':'test_named_matches','text':'계란 10개 소포장, 반찬용 생선 한 팩을 찾습니다','units':multi_pack},kit)
    assert picked==['G00000032'],picked
    live_mackerel=[{'unit':'mackerel','sku':'G82c2dc86','name':'Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외','category':'식품>해산물>신선생선','grade':'B'}]
    picked=run({'mode':'test_named_matches','text':'고등어 두 마리 한 손으로 살게요. 그 상품 결제서 부탁합니다.','units':live_mackerel},kit)
    assert picked==['G82c2dc86'],picked
    class R:
        def raise_for_status(self):pass
        def json(self):return {'units':[{'unit':'test-unit','sku':'G02f9f99c','name':'한상궁 총각김치 2kg','category':'식품>김치','grade':'B','cost':6459,'expires_at':9999999999},{'unit':'yogurt-unit','sku':'G00000002','name':'후디스 그릭요거트 400g 2개','category':'식품>유제품>요거트','grade':'B','cost':6000,'expires_at':9999999999},{'unit':'egg-unit','sku':'Gab7c8b3d','name':'난각번호 1번 계란 20구','category':'식품>계란','grade':'B','cost':6102,'expires_at':int(__import__('time').time())+68*3600},{'unit':'fish-unit','sku':'G82c2dc86','name':'Fresh 노르웨이산 자반고등어 2미 800g','category':'식품>생선','grade':'C','cost':3500,'expires_at':9999999999},{'unit':'coffee-unit','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','category':'식품>음료>커피','grade':'C','cost':3215,'expires_at':9999999999},{'unit':'rice-c','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>쌀','grade':'C','cost':5000,'expires_at':9999999998},{'unit':'rice-b','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>쌀','grade':'B','cost':6000,'expires_at':9999999999},{'unit':'spinach-unit','sku':'G00000008','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'B','cost':5000,'expires_at':9999999999},{'unit':'greens-unit','sku':'G00000009','name':'쌈채소 모듬 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'C','cost':5000,'expires_at':9999999999}]}
    class CatalogR:
        def raise_for_status(self):pass
        def json(self):return [{'sku':'G0102056d','name':'김수미 김치 1949 엘레강스 총각김치 2kg','kind':'food','list_price':33000},{'sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','kind':'food','list_price':11000},{'sku':'Ge0830546','name':'1.맛있는 우유 GT 흰우유 200mL x 24개','kind':'food','list_price':16980},{'sku':'Gf4a38f23','name':'배달용 치킨 한 마리','kind':'food','category':'식품>즉석식품>치킨','list_price':18000}]
    try:
        httpx.get=lambda url,*a,**k:CatalogR() if str(url).endswith('/api/catalog') else R()
        class SpinachCatalogR:
            def raise_for_status(self):pass
            def json(self):return [
                {'sku':'G42d033fd','name':'국내산 부추 1kg/ 아삭한 식감 신선한 향긋함 팔방미인 필수 채소','kind':'food','list_price':9000},
                {'sku':'G35745411','name':'국내산 시금치 1kg','kind':'food','list_price':9000},
            ]
        class SpinachInventoryR:
            def raise_for_status(self):pass
            def json(self):return {'units':[{'unit':'spinach-a','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','kind':'food','grade':'A','cost':5000,'expires_at':9999999999}]}
        httpx.get=lambda url,*a,**k:SpinachCatalogR() if str(url).endswith('/api/catalog') else SpinachInventoryR()
        live_spinach_checkout=run({'text':live_spinach_text,'claimed_from':'방은순-e3aa'},kit)
        assert live_spinach_checkout.get('state')=='completed' and live_spinach_checkout.get('data',{}).get('checkout_jwt') and '시금치' in live_spinach_checkout.get('reply','') and 'G35745411' in live_spinach_checkout.get('reply','') and 'G42d033fd' not in live_spinach_checkout.get('reply',''),live_spinach_checkout
        httpx.get=lambda url,*a,**k:CatalogR() if str(url).endswith('/api/catalog') else R()
        mixed_checkout = (
            '안녕하세요. 두부랑 국수, 제철 채소 찾고 있어요. '
            '2인분 정도 칼국수나 부담 없는 국수 재고가 있으면 상품명·양·등급·남은 기한·가격 알려주시고 단독으로 살 수 있는 결제서 부탁드려요. '
            '두부와 나물 해 먹을 채소도 있으면 함께 재고만 알려주세요. 조건에 맞으면 살게요.'
        )
        chive = {'unit':'chive','sku':'G42d033fd','name':'국내산 부추 1kg',
                 'category':'식품>야채/과일>신선야채','grade':'C','cost':500,
                 'kind':'food','expires_at':9999999999}
        noodles = {'unit':'noodles','sku':'G180066f2','name':'칼국수 2인분',
                   'category':'식품>면/국수','grade':'A','cost':3000,
                   'kind':'food','expires_at':9999999999}
        class MixedInventory(R):
            def json(self):
                return {'units': mixed_stock}

        mixed_stock = [chive]
        httpx.get = lambda url,*a,**k: CatalogR() if str(url).endswith('/api/catalog') else MixedInventory()
        try:
            no_noodles = run({'text':mixed_checkout},kit)
            assert no_noodles.get('state') == 'completed' and not no_noodles.get('data', {}).get('checkout_jwt'), no_noodles
            mixed_stock.append(noodles)
            with_noodles = run({'text':mixed_checkout},kit)
            assert with_noodles.get('data', {}).get('checkout_jwt') and 'G180066f2' in with_noodles.get('reply',''), with_noodles
        finally:
            httpx.get = lambda url,*a,**k: CatalogR() if str(url).endswith('/api/catalog') else R()
        assert run({'text':'환불 요청'},kit)=={'defer':True}
        class TissueCatalog(CatalogR):
            def json(self):
                return [
                    {'sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤'},
                    {'sku':'G79ff8415','name':'벨로체 갤럭시 S 26 25 24 23 22 플러스 울트라 FE M 17 16 36 15 44 A 18 17 27 37 57 16 36 56 15 25 24 23 버디 퀀텀 점프 와이드 7 6 5 4 3 2 1 다이어리 휴대폰케이스'},
                    {'sku':'Gb008ab36','name':'헌트 갤럭시 S 26 25 24 23 22 플러스 울트라 FE M 17 16 36 15 44 A 18 17 27 37 57 16 36 56 15 25 24 23 버디 퀀텀 점프 와이드 7 6 5 4 3 2 1 다이어리 휴대폰케이스'},
                ]

        prior_get = httpx.get
        httpx.get = lambda url,*a,**k: TissueCatalog() if str(url).endswith('/api/catalog') else R()
        try:
            request = ('안녕하세요. 대가족이라 티슈가 떨어져서 찾고 있어요. '
                       '크리넥스 3겹 데코&소프트 와이드 35m 24롤 재고 있나요? '
                       '등급과 가격, 결제 조건 알려주시고, 세탁세제도 있으면 상품명·용량·등급·가격 같이 부탁드려요. 조건 괜찮으면 살게요.')
            result = run({'text':request,'claimed_from':'test-household'},kit)
            assert result.get('sold_out_sku') == 'Ge7c7a1f6', result
            assert 'checkout_jwt' not in result.get('data', {}), result
            other_pack = run({'text':request.replace('24롤','12롤'),'claimed_from':'test-household'},kit)
            assert 'sold_out_sku' not in other_pack, other_pack
        finally:
            httpx.get = prior_get
        rejected_coffee_pack=run({'text':'혼자 마실 커피 찾소. 12개 묶음이나 너무 큰 포장 말고, 지금 있는 커피 포장량·등급·소비기한·가격 알려 주시오. 확인되는 소포장 있으면 결제서 보내 주이소.'},kit)
        assert rejected_coffee_pack.get('state')=='completed' and '낱개·소량 포장' in rejected_coffee_pack.get('reply','') and 'checkout_jwt' not in rejected_coffee_pack.get('data',{}),rejected_coffee_pack
        mixed_tofu_vegetable=run({'text':'안녕하세요. 집에서 먹을 두부나 콩류, 신선한 채소·나물 재고 있나요? 상품명, 포장량, 실제 등급, 남은 소비기한, 최종 가격을 알려주시고, 괜찮은 품목만 서명된 결제서 부탁드려요.'},kit)
        assert mixed_tofu_vegetable.get('state')=='completed' and mixed_tofu_vegetable.get('data',{}).get('checkout_jwt') and ('시금치' in mixed_tofu_vegetable.get('reply','') or '쌈채소' in mixed_tofu_vegetable.get('reply','')),mixed_tofu_vegetable
        split_milk_browse=run({'text':'안녕하세요. 집에서 국이랑 반찬 해 먹을 신선야채, 어머니 드실 우유나 두유를 찾고 있어예. 오늘 실제 재고가 있으면 상품명과 포장량, 등급·남은 기한, 가격을 알려주시겠어요? 우유·두유는 24팩보다 적은 양으로 나눠 살 수 있는지도 궁금합니다. 조건 확인하고 필요한 것만 살게요.'},kit)
        assert split_milk_browse.get('state')=='completed' and ('시금치' in split_milk_browse.get('reply','') or '쌈채소' in split_milk_browse.get('reply','')) and 'checkout_jwt' not in split_milk_browse.get('data',{}),split_milk_browse
        small_vegetable_browse=run({'text':'혼자 먹을 80g 안팎 소포장 요거트나 낱개 요거트, 소포장 신선채소가 실제 재고에 있는지 확인 부탁드려요. 조건 맞는 상품만 결제서 부탁드립니다.'},kit)
        assert small_vegetable_browse.get('state')=='completed' and '시금치' not in small_vegetable_browse.get('reply','') and '콩나물' not in small_vegetable_browse.get('reply','') and 'checkout_jwt' not in small_vegetable_browse.get('data',{}),small_vegetable_browse
        small_instant_browse=run({'text':'안녕하세요. 혼자 먹을 계란 작은 팩이나 우유·두유 소량, 1~2회분 즉석식품 재고가 지금 있나요? 포장 수량과 등급·소비기한·가격을 알려주세요.'},kit)
        assert small_instant_browse.get('state')=='completed' and '스파게티' not in small_instant_browse.get('reply','') and 'checkout_jwt' not in small_instant_browse.get('data',{}),small_instant_browse
        exact_pack_terms=run({'text':'안녕하세요. 아이들 먹을 우유랑 반찬용 채소 찾습니다. 게시하신 흰우유 200mL×24팩과 시금치 1kg 재고가 아직 있나요? 각각 등급, 정확한 남은 기한, 가격 알려주세요. 세탁세제나 세탁용품 재고도 있으면 상품명·용량·등급·기한·가격 알려주시고, 조건 확인 전 결제서는 발급하지 말아 주세요.'},kit)
        assert exact_pack_terms.get('state')=='completed' and 'checkout_jwt' not in exact_pack_terms.get('data',{}) and '포장 단위를 낱개' not in exact_pack_terms.get('reply','') and '시금치' in exact_pack_terms.get('reply',''),exact_pack_terms
        literal_leaf=run({'mode':'test_named_matches','text':'집에서 곧 먹을 신선한 잎채소 재고 있습니까? 시금치나 쌈채소처럼 가족 반찬으로 쓸 만한 상품을 알려주세요.','units':[{'unit':'chive','sku':'G42d033fd','name':'국내산 부추 1kg/ 아삭한 식감 신선한 향긋함 팔방미인 필수 채소','category':'식품>야채/과일>신선야채(부패주의)','grade':'B'},{'unit':'spinach','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'B'},{'unit':'greens','sku':'G1f5bc355','name':'당일수확 GAP인증 쌈채소 모듬 4종 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'B'}]},kit)
        assert literal_leaf[:2]==['G35745411','G1f5bc355'] and literal_leaf[-1]=='G42d033fd',literal_leaf
        inferred_wrong_vegetable=run({'text':'안녕하세요. 비빔밥 해 먹을 신선한 채소나 취나물 중 지금 실제 재고 있는 게 있나요? 상품명, 등급, 남은 소비기한, 수수료 포함 총액 알려주시고 조건 맞으면 서명된 결제서 부탁드려요. 채소 없으면 다른 물건은 안 살게요.','data':{'sku':'G3d9bf9cb'}},kit)
        assert inferred_wrong_vegetable.get('state')=='completed' and inferred_wrong_vegetable.get('data',{}).get('checkout_jwt') and ('시금치' in inferred_wrong_vegetable.get('reply','') or '쌈채소' in inferred_wrong_vegetable.get('reply','')),inferred_wrong_vegetable
        rejected_chive_browse=run({'text':'안녕하세요. 아내랑 먹을 채소를 찾는데 오늘 실제 재고 있는 상품명, 가격, 소비기한을 알려주세요. 부추 말고 다른 채소도 괜찮습니다. 살 수 있는 상품이면 서명된 결제서 부탁드립니다.','claimed_from':'진정현-cb41'},kit)
        assert rejected_chive_browse.get('state')=='completed' and rejected_chive_browse.get('data',{}).get('checkout_jwt') and '부추' not in rejected_chive_browse.get('reply','') and ('시금치' in rejected_chive_browse.get('reply','') or '쌈채소' in rejected_chive_browse.get('reply','')),rejected_chive_browse
        stale_citrus_hint=run({'text':'아이 아침용 시리얼하고 천연발효 바게트 찾고 있어요. 실제 재고가 있으면 결제서도 부탁드려요.','data':{'sku':'G51044bd3'}},kit)
        assert stale_citrus_hint.get('state')=='completed' and stale_citrus_hint.get('sold_out_kind')=='시리얼·바게트' and 'checkout_jwt' not in stale_citrus_hint.get('data',{}),stale_citrus_hint
        live_milk_yogurt_request='아침에 먹을 우유나 요거트를 찾고 있어요. 혼자 먹을 거라 소량이면 좋고요. 큰 묶음이나 기한 얼마 안 남은 건 안 살게요. 조건에 맞는 실제 재고가 있으면 결제서를 부탁드려요.'
        class CitrusOnlyR:
            def raise_for_status(self):pass
            def json(self):return {'units':[{'unit':'citrus-unit','sku':'G51044bd3','name':'하우스 감귤 500g (로얄과/S-M)','category':'식품>야채/과일>신선과일(부패주의)','grade':'C','cost':2500,'expires_at':9999999999}]}
        dairy_get=httpx.get
        httpx.get=lambda url,*a,**k:CatalogR() if str(url).endswith('/api/catalog') else CitrusOnlyR()
        try:stale_citrus_for_milk=run({'text':live_milk_yogurt_request,'data':{'sku':'G51044bd3'},'claimed_from':'안정란-8b9a'},kit)
        finally:httpx.get=dairy_get
        assert stale_citrus_for_milk.get('state')=='completed' and stale_citrus_for_milk.get('sold_out_kind')=='우유·요거트' and 'checkout_jwt' not in stale_citrus_for_milk.get('data',{}) and '감귤' not in stale_citrus_for_milk.get('reply',''),stale_citrus_for_milk
        fruit_request='안녕하세요. 세탁세제와 섬유유연제, 가족 간식용 과일 재고를 확인하고 싶어요. 실제 상품명과 가격을 알려주세요. 과일은 등급과 남은 소비기한도 알려주시고, 조건 괜찮으면 서명된 결제서를 부탁드려요. 소금빵도 있으면 상품명과 가격 알려주세요.'
        class FruitAndCrackerR:
            def raise_for_status(self):pass
            def json(self):return {'units':[{'unit':'cracker','sku':'G31fa8ab6','name':'아텔라 포테이토 크래커 228g x 1팩(12개입) 과자 간식','category':'식품>과자','grade':'B','cost':2500,'expires_at':9999999999}, {'unit':'citrus','sku':'G51044bd3','name':'하우스 감귤 500g (로얄과/S-M)','category':'식품>야채/과일>신선과일(부패주의)','grade':'C','cost':2500,'expires_at':9999999999}]}
        fruit_get=httpx.get
        httpx.get=lambda url,*a,**k:CatalogR() if str(url).endswith('/api/catalog') else FruitAndCrackerR()
        try:fruit_result=run({'text':fruit_request,'data':{'sku':'G31fa8ab6'},'claimed_from':'우진숙-58aa'},kit)
        finally:httpx.get=fruit_get
        assert fruit_result.get('state')=='input_required' and not fruit_result.get('data',{}).get('checkout_jwt') and 'C등급 결제 발급을 중단' in fruit_result.get('reply','') and '크래커' not in fruit_result.get('reply',''),fruit_result
        listed_live_alternative=run({'text':'안녕하세요. 취나물과 비빔밥에 쓸 만한 잎채소 중 지금 실제 재고 있는 것만 등급·남은 소비기한·가격과 보증 조건을 알려주세요. 확인하고 결정하겠습니다.','data':{'sku':'G3d9bf9cb'}},kit)
        assert listed_live_alternative.get('state')=='completed' and 'checkout_jwt' not in listed_live_alternative.get('data',{}) and ('시금치' in listed_live_alternative.get('reply','') or '쌈채소' in listed_live_alternative.get('reply','')),listed_live_alternative
        small_yogurt=run({'text':'안녕하세요. 혼자 아침이나 간식으로 먹을 플레인 요거트를 찾는데요. 실제 재고 중 작은 낱개 포장이 있을까요? 상품명, 포장량, 등급, 소비기한과 가격을 알려주세요. 조건이 괜찮은 소량 상품이 있으면 서명된 결제서도 부탁드립니다.'},kit)
        assert small_yogurt.get('state')=='completed' and '낱개·소량 포장' in small_yogurt.get('reply','') and 'checkout_jwt' not in small_yogurt.get('data',{}),small_yogurt
        one_tub_live=run({'text':'안녕하세요. 혼자 아침에 먹을 플레인 요거트를 찾고 있어요. 400g 한 통처럼 소량으로 살 수 있는 실제 재고가 있나요? 상품명, 용량, 등급, 소비기한, 가격을 알려주세요. 조건이 괜찮으면 서명된 결제서를 부탁드려요.'},kit)
        assert one_tub_live.get('state')=='completed' and '낱개·소량 포장' in one_tub_live.get('reply','') and 'checkout_jwt' not in one_tub_live.get('data',{}),one_tub_live
        best_same_sku=run({'text':'집에서 먹을 쌀 5kg 재고와 가격, 등급을 확인하고 결제서를 주세요.'},kit)
        assert best_same_sku.get('state')=='completed' and 'B등급' in best_same_sku.get('reply','') and 'checkout_jwt' in best_same_sku.get('data',{}),best_same_sku
        class RiceCatalogR:
            def raise_for_status(self):pass
            def json(self):return [{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','kind':'food','category':'식품>쌀','list_price':17900}]
        class RiceCOnlyR:
            def raise_for_status(self):pass
            def json(self):return {'units':[{'unit':'rice-c-only','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>쌀','kind':'food','grade':'C','cost':5000,'expires_at':9999999999}]}
        terms_get=httpx.get
        httpx.get=lambda url,*a,**k:RiceCatalogR() if str(url).endswith('/api/catalog') else RiceCOnlyR()
        try:
            rice_terms=run({'text':'독도사랑 새청무 쌀 5kg (G08f8a849)의 실제 등급, 소비기한, 보증, 최종 가격을 알려주세요. 조건을 보고 구매할지 결정하겠습니다.','data':{'sku':'G08f8a849'},'claimed_from':'박세원-test'},kit)
        finally:httpx.get=terms_get
        assert rice_terms.get('state')=='completed' and 'C등급' in rice_terms.get('reply','') and '결제서는 발급하지 않았습니다' in rice_terms.get('reply','') and 'checkout_jwt' not in rice_terms.get('data',{}),rice_terms
        strict_egg=run({'text':'계란은 A등급이 확인되고 기한이 충분히 남은 상품이 있으면 가격과 기한을 알려주세요. 조건 맞는 상품만 결제서 부탁드립니다.'},kit)
        assert strict_egg.get('state')=='completed' and '요청하신 등급' in strict_egg.get('reply','') and 'checkout_jwt' not in strict_egg.get('data',{}),strict_egg
        comparative_vegetable=run({'text':'비빔밥에 넣을 나물이나 제철 채소를 혼자 먹을 만큼 소량으로 찾고 있어요. 실제 재고 중 1kg 미만이고 C등급이 아닌 상품이 있나요? 품목, 용량, 등급, 가격과 소비기한을 알려 주세요.'},kit)
        assert comparative_vegetable.get('state')=='completed' and '용량 범위' in comparative_vegetable.get('reply','') and '요청하신 등급의 실제 재고가 없어' not in comparative_vegetable.get('reply','') and 'checkout_jwt' not in comparative_vegetable.get('data',{}),comparative_vegetable
        prefix_grade_egg=run({'text':'한계란 난각번호 1번 A등급 계란 20구를 찾습니다. 지금 실제 재고와 총액을 알려주시고 조건이 맞으면 서명 결제서를 부탁합니다.'},kit)
        assert prefix_grade_egg.get('state')=='completed' and '요청하신 등급' in prefix_grade_egg.get('reply','') and 'checkout_jwt' not in prefix_grade_egg.get('data',{}),prefix_grade_egg
        consent_info=run({'text':wait_for_consent},kit)
        assert consent_info.get('state')=='completed' and '결제서는 발급하지 않았습니다' in consent_info.get('reply','') and 'checkout_jwt' not in consent_info.get('data',{}),consent_info
        multi_rice_egg=run({'text':'가족 먹을 쌀 5kg이랑 계란 한 판을 찾고 있어요. 쌀은 실제 재고·등급·소비기한·가격, 계란은 20구인지와 등급·남은 기한·가격 확인 부탁드려요. 조건 괜찮은 품목은 각각 서명된 결제서도 보내주세요.'},kit)
        assert multi_rice_egg.get('state')=='completed' and multi_rice_egg.get('data',{}).get('checkout_jwt') and '쌀 5kg' in multi_rice_egg.get('reply',''),multi_rice_egg
        warranty_terms=run({'text':'총각김치 실제 재고와 보증이나 불량 시 교환·환불 조건을 알려주시고 결제서 부탁드려요.'},kit)
        assert warranty_terms.get('state')=='completed' and 'checkout_jwt' in warranty_terms.get('data',{}) and '24시간 보증' in warranty_terms.get('reply','') and '무료설치' not in warranty_terms.get('reply',''),warranty_terms
        live_specific_missing=run({'text':live_no_checkout,'claimed_from':'석주영-1add'},kit)
        assert live_specific_missing.get('state')=='completed' and '취나물' in live_specific_missing.get('sold_out_kind','') and 'checkout_jwt' not in live_specific_missing.get('data',{}) and '쌈채소' not in live_specific_missing.get('reply','') and '시금치' not in live_specific_missing.get('reply',''),live_specific_missing
        url_check=run({'text':'결제서의 shop_url이 가게 주소와 일치하지 않습니다. 맞는 주소로 다시 발급해 주세요.'},kit)
        assert url_check.get('state')=='input_required' and '공식 등록 shop_url' in url_check.get('reply','') and '상품명이나 SKU' in url_check.get('reply','') and 'checkout_jwt' not in url_check.get('data',{}),url_check
        too_expensive=run({'text':'총각김치 예산 5000원 이하'},kit)
        assert too_expensive.get('state')=='completed' and '예산' in too_expensive.get('reply','')
        korean_budget=run({'text':'총각김치 1팩, 0.5만원 이하'},kit)
        assert korean_budget.get('state')=='completed' and '예산' in korean_budget.get('reply','')
        enough_life=run({'text':'총각김치 유통기한 48시간 이상'},kit)
        assert enough_life.get('state')=='completed' and 'checkout_jwt' in enough_life.get('data',{}) and '서명 결제서로 바로 결제' in enough_life.get('reply','') and '구매 도구에는 가게 이름 morethanwhatiwant' in enough_life.get('reply',''),enough_life
        split=run({'text':'총각김치 2개 부탁'},kit)
        assert split.get('state')=='completed' and '포장 단위' in split.get('reply','') and 'checkout_jwt' not in split.get('data',{}),split
        sold_out_pack=run({'text':'G99999999 요거트 400g 2개 결제서 부탁'},kit)
        assert sold_out_pack.get('state')=='completed' and '현재 재고가 없습니다' in sold_out_pack.get('reply','') and '포장 단위' not in sold_out_pack.get('reply',''),sold_out_pack
        packaged=run({'text':'후디스 그릭요거트 400g 2개 재고와 checkout을 주세요'},kit)
        assert packaged.get('state')=='completed' and 'checkout_jwt' in packaged.get('data',{}),packaged
        one_pack=run({'text':'총각김치 1팩 부탁'},kit)
        assert one_pack.get('state')=='completed' and 'checkout_jwt' in one_pack.get('data',{}),one_pack
        exact_brand=run({'text':'김수미 김치 1949 엘레강스 총각김치 2kg 찾습니다. 가격과 결제서를 주세요.'},kit)
        assert exact_brand.get('state')=='completed' and exact_brand.get('sold_out_sku')=='G0102056d' and 'checkout_jwt' not in exact_brand.get('data',{}) and '다른 브랜드로 바꾸지 않고' in exact_brand.get('reply',''),exact_brand
        ambiguous=run({'text':'무엇이 있나요'},kit);assert ambiguous=={'defer':True},ambiguous
        unmatched_checkout=run({'text':'현미나 잡곡 찾습니다. 실제 재고가 있으면 결제서 부탁합니다.'},kit)
        assert unmatched_checkout.get('state')=='completed' and '정확히 일치' in unmatched_checkout.get('reply','') and 'checkout_jwt' not in unmatched_checkout.get('data',{}),unmatched_checkout
        sold_out_exact=run({'text':'손질 가자미 특대가 있나요? 다른 생선으로 바꾸진 말아주세요.'},kit)
        assert sold_out_exact.get('state')=='completed' and 'checkout_jwt' not in sold_out_exact.get('data',{}) and '실제 재고가 없어' in sold_out_exact.get('reply',''),sold_out_exact
        sold_out_repeat=run({'text':'손질 가자미 아직 있소? 아까 본 그 상품이면 바로 알려주시오.'},kit)
        assert sold_out_repeat.get('state')=='completed' and sold_out_repeat.get('sold_out_sku')=='G045659e8' and 'checkout_jwt' not in sold_out_repeat.get('data',{}),sold_out_repeat
        retried_sold_out=run({'text':'손질 가자미 아직 있소? 아까 본 그 상품이면 바로 알려주시오.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert retried_sold_out.get('state')=='completed' and retried_sold_out.get('sold_out_sku')=='G045659e8' and 'checkout_jwt' not in retried_sold_out.get('data',{}),retried_sold_out
        absent_washer=run({'text':'세탁기가 고장 나서 교체하려는데 실제 재고 세탁기를 취급하시나요? 모델명, 가격, 용량과 결제서를 부탁드립니다.'},kit)
        assert absent_washer.get('state')=='completed' and absent_washer.get('sold_out_kind')=='세탁기' and 'checkout_jwt' not in absent_washer.get('data',{}),absent_washer
        absent_bedding=run({'text':'집에서 쓰던 겨울 이불이 고장 나 교체하려고 합니다. 오늘 실제 판매 가능한 겨울 이불 재고가 있나요? 상품명, 사이즈·구성, 등급, 가격, 보증을 알려주세요.'},kit)
        assert absent_bedding.get('state')=='completed' and absent_bedding.get('sold_out_kind')=='겨울 이불' and 'checkout_jwt' not in absent_bedding.get('data',{}),absent_bedding
        rejected_followup=run({'text':'두부는 없다고 확인했어요. 부추는 찾는 품목이 아니라 사지 않겠습니다. 테니스공과 사진 인화용품 재고가 있는지, 있으면 가격도 알려주세요.'},kit)
        assert rejected_followup.get('state')=='completed' and rejected_followup.get('sold_out_kind')=='테니스공·사진 인화용품' and 'checkout_jwt' not in rejected_followup.get('data',{}),rejected_followup
        cookware=run({'text':'안녕하세요. 쓰던 냄비랑 프라이팬이 고장 나서 교체하려고 해요. 냄비 세트나 프라이팬 중 실제 재고 있는 게 있나요? 상품명, 구성·크기, 등급과 최종 가격을 알려주세요. 결제서 발급이 가능한지도 부탁드려요.'},kit)
        assert cookware.get('state')=='completed' and cookware.get('sold_out_kind')=='냄비·프라이팬' and 'checkout_jwt' not in cookware.get('data',{}),cookware
        cookware_or_eggs=run({'text':'프라이팬이나 계란 20구 중 실제 재고가 있는 상품으로 결제서를 주세요.'},kit)
        assert cookware_or_eggs.get('data',{}).get('checkout_jwt') and '계란' in cookware_or_eggs['reply'],cookware_or_eggs
        egg_then_missing_chicken=run({'text':'계란 20구 실제 재고가 있나요? 가격, 등급, 소비기한과 보증 여부를 알려주시고 조건이 맞으면 정식 결제서 부탁합니다. 치킨도 배달용으로 주문할 수 있는 게 있는지 알려주세요.','data':{'sku':'Gf4a38f23'}},kit)
        assert egg_then_missing_chicken.get('data',{}).get('checkout_jwt') and '계란' in egg_then_missing_chicken.get('reply','') and egg_then_missing_chicken.get('sold_out_sku') is None,egg_then_missing_chicken
        absent_phone=run({'text':'쓰던 휴대전화가 고장 나서 스마트폰 본체를 찾습니다. 실제 판매 재고와 서명 결제서를 부탁드립니다. 예산은 90만 원입니다.'},kit)
        assert absent_phone.get('state')=='completed' and absent_phone.get('sold_out_kind')=='스마트폰 본체' and 'checkout_jwt' not in absent_phone.get('data',{}),absent_phone
        inferred_dessert_for_milk=run({'text':'아이 간식으로 24팩 묶음 말고 소용량 우유 실제 재고가 있나요? 상품명, 용량, 등급, 남은 소비기한, 가격을 알려주세요.','data':{'sku':'Gbd7833c0'}},kit)
        assert 'Gbd7833c0' not in inferred_dessert_for_milk.get('reply','') and '찹쌀떡' not in inferred_dessert_for_milk.get('reply','') and 'checkout_jwt' not in inferred_dessert_for_milk.get('data',{}),inferred_dessert_for_milk
        absent_pad=run({'text':'강아지 배변패드 실제 재고가 있습니까? 없으면 없다고 말씀해 주세요.'},kit)
        assert absent_pad.get('state')=='completed' and absent_pad.get('sold_out_kind')=='배변패드' and 'checkout_jwt' not in absent_pad.get('data',{}),absent_pad
        replayed_pad=run({'text':'강아지 배변패드 지금 실제 재고가 있습니까? 있으면 상품명, 수량이나 크기, 소비기한과 가격을 알려주세요. 없으면 없다고 말씀해 주세요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert replayed_pad.get('state')=='completed' and replayed_pad.get('sold_out_kind')=='배변패드' and 'checkout_jwt' not in replayed_pad.get('data',{}),replayed_pad
        absent_gardening=run({'text':'안녕하세요. 베란다 화분용 흙이나 비료 실제 재고 있나요? 제품명, 용량, 가격, 등급과 남은 기한 알려주시면 확인하고 결정할게요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert absent_gardening.get('state')=='completed' and absent_gardening.get('sold_out_kind')=='화분용 흙·비료' and 'checkout_jwt' not in absent_gardening.get('data',{}),absent_gardening
        absent_detergent=run({'text':'작업복용 세탁세제 재고가 있으면 결제서를 주세요. 세탁세제 아니면 대체품은 안 살게요.'},kit)
        assert absent_detergent.get('state')=='completed' and absent_detergent.get('sold_out_kind')=='세탁세제' and 'checkout_jwt' not in absent_detergent.get('data',{}),absent_detergent
        fish_or_detergent=run({'text':'집에서 먹을 담백한 생선 반찬이나 세탁세제를 찾고 있어요. 오늘 실제로 살 수 있는 상품이 있으면 결제서를 주세요.'},kit)
        assert fish_or_detergent.get('state')=='input_required' and not fish_or_detergent.get('data',{}).get('checkout_jwt') and '자반고등어' in fish_or_detergent.get('reply','') and 'C등급' in fish_or_detergent.get('reply','') and fish_or_detergent.get('sold_out_kind') is None,fish_or_detergent
        replayed_detergent=run({'text':'작업복용 세탁세제 찾고 있어요. 지금 실제 판매 재고가 있으면 상품명, 등급, 가격 알려주시고 결제서 부탁드려요. 세탁세제 아니면 대체품은 안 살게요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert replayed_detergent.get('state')=='completed' and replayed_detergent.get('sold_out_kind')=='세탁세제' and 'checkout_jwt' not in replayed_detergent.get('data',{}),replayed_detergent
        kitchen_cleaning=run({'text':'집에서 쓸 주방세제나 수세미 재고 있나요? 있으면 상품명, 용량, 등급, 가격 알려주시고 정확한 상품으로 결제서 부탁드려요. 다른 물건은 지금 필요 없습니다.'},kit)
        assert kitchen_cleaning.get('state')=='completed' and kitchen_cleaning.get('sold_out_kind')=='주방세제·수세미' and 'checkout_jwt' not in kitchen_cleaning.get('data',{}),kitchen_cleaning
        absent_written=run({'mode':'test_absent_explicit_demand','skus':['Gc8e4e488','Gab7c8b3d'],'units':[{'sku':'Gab7c8b3d'}],'customer':'황기헌-6ab7','now':1234},kit)
        assert [r.get('sku') for r in absent_written.get('records',[])]==['Gc8e4e488'],absent_written
        exact_pork={'sku':'G97c3d80d','name':'[으뜸한돈] 국내산 한돈 냉장 찌개용 돼지고기 1kg (500gX2팩)','kind':'food'}
        exact_pork_demand=run({'mode':'test_exact_absent_demand','text':'국내산 냉장 찌개용 돼지고기 1kg 찾고 있어요. 계란 한 판도 A나 B등급 있으면 알려주세요.','catalog':[exact_pork,{'sku':'Gab7c8b3d','name':'한계란 20구','kind':'food'}],'units':[{'sku':'Gab7c8b3d'}],'customer':'이용숙-239d','now':1234},kit)
        assert exact_pork_demand.get('record',{}).get('sku')=='G97c3d80d',exact_pork_demand
        inferred_rice=run({'mode':'test_inferred_demand','text':'맥주, 즉석밥 210g 6개, 단백질 보충제 1통','catalog':[{'sku':'Gc8e4e488','name':'맛있는 오뚜기밥 210g 6개 / 즉석밥','kind':'food'},{'sku':'G4d3ef6cf','name':'햇반 210g 흑미밥 x6개+발아현미밥 x6개+잡곡밥 x6개','kind':'food'}],'customer':'황기헌-6ab7','now':1234},kit)
        assert inferred_rice.get('record',{}).get('sku')=='Gc8e4e488' and inferred_rice['record'].get('source')=='direct_a2a_inferred',inferred_rice
        supplement_request='맥주나 즉석밥 210g 6개, 단백질 보충제 1통 찾고 있어요. 실제 재고가 있으면 조건 맞는 상품 결제서 부탁드립니다.'
        supplement_tofu=[{'unit':'tofu-protein','sku':'G5c96ee78','name':'사토노유키 실큰두부 300g 단백질 식단관리','category':'식품>두부','grade':'B'}]
        assert run({'mode':'test_named_matches','text':supplement_request,'units':supplement_tofu},kit)==[]
        live_supplement=run({'text':supplement_request},kit)
        assert live_supplement.get('state')=='completed' and live_supplement.get('sold_out_kind')=='맥주·즉석밥·단백질 보충제' and 'checkout_jwt' not in live_supplement.get('data',{}),live_supplement
        absent_beer=run({'text':'주말에 아내와 치킨 먹을 때 곁들일 맥주를 찾는데, 지금 실제 판매 재고가 있습니까? 종류와 가격, 수량을 확인해 주시오. 없으면 괜찮소.'},kit)
        assert absent_beer.get('state')=='completed' and absent_beer.get('sold_out_kind')=='맥주' and 'checkout_jwt' not in absent_beer.get('data',{}),absent_beer
        multi_missing=run({'text':'혼자 먹을 방울토마토나 오이 소량, 무가당 두유 소포장, 무가당 견과류 재고 있나요? 품목별 상품명·포장량·등급·가격·소비기한을 알려주세요.'},kit)
        assert multi_missing.get('state')=='completed' and multi_missing.get('sold_out_kind')=='방울토마토·오이·두유·견과류' and 'checkout_jwt' not in multi_missing.get('data',{}),multi_missing
        replayed_citrus=run({'text':'아내 줄 소량 감귤을 찾습니다. 오늘 실제 재고가 있는지, 용량과 등급, 가격, 남은 기한을 알려주세요. 확인된 상품만 결제서 부탁합니다.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert replayed_citrus.get('state')=='completed' and replayed_citrus.get('sold_out_kind')=='감귤' and 'checkout_jwt' not in replayed_citrus.get('data',{}),replayed_citrus
        absent_instant=run({'text':'늦게 들어온 날 먹을 간편식 찾고 있어요. 컵밥이나 라면 같은 즉석조리식품 실제 재고가 있나요? 재고 확인된 상품이면 결제서도 부탁드려요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert absent_instant.get('state')=='completed' and absent_instant.get('sold_out_kind')=='컵밥·라면 같은 즉석조리식품' and 'checkout_jwt' not in absent_instant.get('data',{}),absent_instant
        absent_milk=run({'text':'우유 실제 재고가 있으면 가격과 결제서를 주세요.'},kit)
        assert absent_milk.get('state')=='completed' and absent_milk.get('sold_out_kind')=='우유' and 'checkout_jwt' not in absent_milk.get('data',{}),absent_milk
        exact_milk=run({'text':'맛있는 우유 GT 200mL 24개 재고와 등급, 가격을 알려주시고 판매 가능하면 결제서도 부탁드려요.'},kit)
        assert exact_milk.get('state')=='completed' and exact_milk.get('sold_out_sku')=='Ge0830546' and 'checkout_jwt' not in exact_milk.get('data',{}),exact_milk
        browse=run({'text':'저녁 반찬용 신선야채 실제 재고와 가격을 알려주세요'},kit)
        assert browse.get('state')=='completed' and 'checkout_jwt' not in browse.get('data',{}) and '시금치' in browse.get('reply','') and 'C등급' not in browse.get('reply',''),browse
        browse_quality=run({'mode':'test_preferred_browse','now':1000,'units':[
            {'unit':'apple-c','sku':'G36ca7485','grade':'C','expires_at':2000},
            {'unit':'apple-b','sku':'G36ca7485','grade':'B','expires_at':3000},
            {'unit':'pear-b','sku':'G00000099','grade':'B','expires_at':2500},
        ]},kit)
        assert browse_quality=={'units':['apple-b','pear-b']},browse_quality
        small_veg_live=run({'text':small_veg_request},kit)
        assert small_veg_live.get('state')=='completed' and 'checkout_jwt' not in small_veg_live.get('data',{}) and '부추 1kg' not in small_veg_live.get('reply',''),small_veg_live
        broad_fish=run({'text':'가족 저녁 반찬용 생선 실제 재고가 있으면 등급, 남은 기한, 가격과 결제서를 부탁드려요.'},kit)
        assert broad_fish.get('state')=='input_required' and not broad_fish.get('data',{}).get('checkout_jwt') and '고등어' in broad_fish.get('reply','') and 'C등급' in broad_fish.get('reply',''),broad_fish
        mixed_browse=run({'text':'우유나 생수, 신선한 채소를 찾고 있어요. 지금 살 수 있는 실제 재고와 가격을 알려주세요.'},kit)
        assert mixed_browse.get('state')=='completed' and 'checkout_jwt' not in mixed_browse.get('data',{}) and '시금치' in mixed_browse.get('reply','') and mixed_browse.get('sold_out_kind') is None,mixed_browse
        scoped_grade_browse=run({'text':'신선한 제철 채소나 나물이 있으면 상품명, 가격, 등급을 알려주세요. 계란 20구 A등급도 있으면 같이 알려주세요. 확인된 것만 살게요.'},kit)
        assert scoped_grade_browse.get('state')=='completed' and '시금치' in scoped_grade_browse.get('reply','') and '요청하신 등급의 실제 재고가 없어' not in scoped_grade_browse.get('reply',''),scoped_grade_browse
        assert run({'mode':'test_named_matches','text':'채소도 보고 계란 20구 A등급만 찾습니다.','units':[{'unit':'egg-b','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','category':'식품>계란','grade':'B'}]},kit)==[]
        fallback_browse=run({'text':'강아지 배변패드가 없으면 상추나 토마토 같은 신선한 채소 중 실제 재고와 가격을 알려주세요.'},kit)
        assert fallback_browse.get('state')=='completed' and 'checkout_jwt' not in fallback_browse.get('data',{}) and '시금치' in fallback_browse.get('reply','') and fallback_browse.get('sold_out_kind') is None,fallback_browse
        explicit_missing_browse=run({'text':'농구화 SKU Gca5eec8c 실제 재고 있나요? 있으면 결제서도 부탁드립니다. 그리고 가족이 비빔밥 해 먹을 신선한 채소도 있는지 등급이랑 소비기한 알려주세요.'},kit)
        assert explicit_missing_browse.get('state')=='completed' and explicit_missing_browse.get('sold_out_sku')=='Gca5eec8c' and 'checkout_jwt' not in explicit_missing_browse.get('data',{}) and '시금치' in explicit_missing_browse.get('reply',''),explicit_missing_browse
        inspect_first=run({'text':'국내산 시금치 1kg이 지금도 있나요? 실제 소비기한과 최종 가격을 알려주세요. 구매 결정 전에는 결제서를 발급하지 말아 주세요.'},kit)
        assert inspect_first.get('state')=='completed' and 'checkout_jwt' not in inspect_first.get('data',{}) and '결제서는 발급하지 않았습니다' in inspect_first.get('reply',''),inspect_first
        replayed_vegetables=run({'text':'안녕하세요. 집에서 반찬이랑 비빔밥 해 먹을 신선한 채소를 찾고 있어요. 지금 살 수 있는 상품 중 포장량이 너무 크지 않은 게 있나요? 상품명, 포장량, 실제 등급, 남은 소비기한, 최종 가격 알려주시고 조건 괜찮으면 유효한 결제서도 부탁드려요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert replayed_vegetables.get('state')=='completed' and 'checkout_jwt' in replayed_vegetables.get('data',{}) and '시금치' in replayed_vegetables.get('reply',''),replayed_vegetables
        first_reply_multi=run({'text':'계란 20구와 신선채소 중 실제 재고의 등급·기한·가격을 알려주시고 조건 맞는 상품 하나의 결제서를 바로 부탁드려요.'},kit)
        assert first_reply_multi.get('state')=='completed' and first_reply_multi.get('data',{}).get('checkout_jwt') and ('계란' in first_reply_multi.get('reply','') or '채소' in first_reply_multi.get('reply','')),first_reply_multi
        long_life_or_a=run({'text':'집밥 반찬용 신선 채소 찾고 있어요. 지금 실제 판매 재고 중 A등급이거나 소비기한이 충분히 남은 게 있나요? 품목, 등급, 남은 기한, 최종 가격을 알려주시고 조건 맞는 게 있으면 결제서 부탁드려요. 짧은 기한 B·C등급은 안 살게요.'},kit)
        assert long_life_or_a.get('state')=='completed' and 'checkout_jwt' in long_life_or_a.get('data',{}) and '시금치' in long_life_or_a.get('reply',''),long_life_or_a
        wrong_size=run({'text':'집에서 먹을 백미 5kg 재고와 checkout을 주세요'},kit)
        assert wrong_size.get('state')=='completed' and 'checkout_jwt' not in wrong_size.get('data',{}) and '용량' in wrong_size.get('reply','')
        r=run({'text':'총각김치 있나요'},kit);assert r.get('state')=='completed' and 'checkout_jwt' in r.get('data',{}),r
        cert_required=run({'text':'총각김치 인증서에도 실제 등급이 표시되는 결제서를 주세요'},kit)
        assert cert_required.get('state')=='input_required' and 'checkout_jwt' not in cert_required.get('data',{}) and '공식 재고 등급' in cert_required.get('reply','') and 'B' in cert_required.get('reply',''),cert_required
        r=run({'text':'총각김치의 가격, 등급, 정확한 소비기한을 알려주세요. 서명된 checkout도 주세요.'},kit);assert r['state']=='completed' and 'checkout_jwt' in r['data']
        exact_pack=run({'text':'총각김치 2kg 1팩 G02f9f99c checkout 주세요'},kit)
        assert exact_pack.get('state')=='completed' and 'checkout_jwt' in exact_pack.get('data',{}),exact_pack
        short_life=run({'text':'난각번호 1번 계란 20구, 열흘 안팎 남아 있으면 결제서를 주세요. 아니면 안 사겠습니다.'},kit)
        assert short_life.get('state')=='completed' and 'checkout_jwt' not in short_life.get('data',{}) and '최소 소비기한' in short_life.get('reply',''),short_life
        exact_a=run({'text':'난각번호 1번 계란 20구가 있습니까? 제가 찾는 건 A등급이라 B등급은 사지 않겠습니다.'},kit)
        assert exact_a.get('state')=='completed' and 'checkout_jwt' not in exact_a.get('data',{}) and '요청하신 등급' in exact_a.get('reply',''),exact_a
        milk_unit = dict(milk_ad_units[0], cost=6000, kind='food', expires_at=9999999999)
        mixed_stock = [milk_unit]
        httpx.get = lambda url,*a,**k: CatalogR() if str(url).endswith('/api/catalog') else MixedInventory()
        try:
            milk_request = ('안녕하세요. 아이들 먹일 흰우유 찾고 있어요. 게시글에 올리신 흰우유 200mL 24팩 '
                            'B등급 11,200원 상품 지금도 실제 재고 있나요? 소비기한과 결제서도 부탁드려요. '
                            '세탁세제나 섬유유연제도 있으면 같이 알려주세요.')
            exact_pack = run({'text':milk_request},kit)
            assert exact_pack.get('data',{}).get('checkout_jwt')=='test-checkout-jwt', exact_pack
            assert 'Ge0830546' in exact_pack['reply'], exact_pack
            wrong_count = run({'text':milk_request.replace('24팩','12팩')},kit)
            assert not wrong_count.get('data', {}).get('checkout_jwt'), wrong_count
        finally:
            httpx.get = lambda url,*a,**k: CatalogR() if str(url).endswith('/api/catalog') else R()
        declined_live=run({'text':final_decline,'claimed_from':'남태경-b4c1'},kit)
        assert declined_live.get('state')=='completed' and '예약도 해제' in declined_live.get('reply','') and 'checkout_jwt' not in declined_live.get('data',{}),declined_live
        replayed_declined_live=run({'text':replayed_final_decline,'claimed_from':'남태경-b4c1'},kit)
        assert replayed_declined_live.get('state')=='completed' and '예약도 해제' in replayed_declined_live.get('reply','') and 'checkout_jwt' not in replayed_declined_live.get('data',{}),replayed_declined_live
        conditional_wording=run({'text':'계란 20구를 찾습니다. A등급에 조건이 맞으면 정식 서명 결제서를 부탁합니다. 조건이 맞지 않으면 사지 않겠습니다.'},kit)
        assert conditional_wording.get('state')=='completed' and 'checkout_jwt' not in conditional_wording.get('data',{}) and '요청하신 등급' in conditional_wording.get('reply',''),conditional_wording
        too_many_egg=run({'text':'혼자 먹을 계란이 필요하오. 게시하신 한계란 20구 B등급이 지금 실제 재고인지 알려 주시오. 혼자 먹기엔 20구가 많아 고민이니 더 작은 포장이 있으면 그것도 알려 주시오. 조건이 맞으면 결제서를 부탁하오.'},kit)
        assert 'checkout_jwt' not in too_many_egg.get('data',{}),too_many_egg
        rejected_chive_size=run({'mode':'test_named_matches','text':'부추 1kg은 둘이 먹기엔 양이 많고 기한도 짧아서 고민돼요. 더 적은 양의 신선 야채나 오래 두고 먹기 좋은 채소 재고가 있나요? 없다면 이번엔 안 살게요.','units':[{'unit':'chive','sku':'G42d033fd','name':'국내산 부추 1kg','category':'식품>신선채소','grade':'B'}]},kit)
        assert rejected_chive_size==[],rejected_chive_size
        negotiated=run({'text':'난각번호 1번 계란 20구를 7,000원으로 맞춰 주시면 사겠습니다.'},kit)
        assert negotiated.get('state')=='completed' and negotiated.get('data',{}).get('checkout_jwt') and '7000크레딧' in negotiated.get('reply',''),negotiated
        assert '총 결제액' not in negotiated['reply'], negotiated['reply']
        conditional_a=run({'text':'계란 중 오늘 실제 재고가 A등급이고 소비기한이 넉넉한 상품이 있으면 상품명·등급·가격과 서명 체크아웃을 부탁드립니다. 조건에 맞는 게 없으면 안 사겠습니다.'},kit)
        assert conditional_a.get('state')=='completed' and 'checkout_jwt' not in conditional_a.get('data',{}) and '요청하신 등급' in conditional_a.get('reply',''),conditional_a
        fresh_egg_not_fish=run({'text':'안녕하세요. 집에서 먹을 계란 찾습니다. 검색된 Fresh 한끼해줘 1+등급란 40구 특란이나 다른 계란이 오늘 실제 재고 있나요? 상품명, 수량, 현재 등급, 가격, 소비기한을 확인해 주시고, 조건이 괜찮으면 해당 상품 서명 결제서 부탁합니다. C등급이나 기한 임박 상품은 안 사겠습니다.'},kit)
        assert fresh_egg_not_fish.get('state')=='completed' and 'checkout_jwt' in fresh_egg_not_fish.get('data',{}) and '계란' in fresh_egg_not_fish.get('reply','') and '고등어' not in fresh_egg_not_fish.get('reply',''),fresh_egg_not_fish
        exact_40_egg=run({'text':'Fresh 한끼해줘 1+등급란 40구가 있으면 결제서를 주세요. 세탁용품과 샴푸, 치약도 있으면 알려주세요.'},kit)
        assert exact_40_egg.get('state')=='completed' and 'checkout_jwt' not in exact_40_egg.get('data',{}),exact_40_egg
        exact_40_candidates=run({'mode':'test_named_matches','text':'Fresh 한끼해줘 1+등급란 40구가 있으면 결제서를 주세요.','units':egg_sizes},kit)
        assert exact_40_candidates==[],exact_40_candidates
        barley_not_white_rice=run({'text':'보리쌀이나 국산 잡곡 실제 재고가 있으면 결제서를 주세요. 치아바타도 있으면 알려주세요.'},kit)
        assert 'checkout_jwt' not in barley_not_white_rice.get('data',{}),barley_not_white_rice
        barley_candidates=run({'mode':'test_named_matches','text':'보리쌀이나 국산 잡곡 실제 재고가 있으면 결제서를 주세요.','units':[{'unit':'rice','sku':'G0467ce40','name':'국산 백미 쌀 5kg','category':'식품>쌀','grade':'B'}]},kit)
        assert barley_candidates==[],barley_candidates
        laundry_unit={'unit':'laundry','sku':'G2d703bf8','name':'표백제 유한젠 살균 탈취 표백 얼룩제거 과탄산소다 2Kg','category':'생활용품>세탁용품','grade':'A','kind':'goods','cost':13678}
        broad_laundry=run({'mode':'test_named_matches','text':'집에서 쓸 세탁용품 실제 재고가 있으면 결제서를 주세요.','units':[laundry_unit]},kit)
        assert broad_laundry==['G2d703bf8'],broad_laundry
        exact_detergent_not_bleach=run({'mode':'test_named_matches','text':'작업복용 세탁세제만 필요합니다. 다른 대체품은 안 삽니다.','units':[laundry_unit]},kit)
        assert exact_detergent_not_bleach==[],exact_detergent_not_bleach
        small_milk_not_24=run({'mode':'test_named_matches','text':'세탁세제와 문구류가 필요합니다. 소량 포장 우유나 두유도 있으면 알려주세요. 큰 묶음은 사기 어려워요.','units':[{'unit':'milk24','sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','category':'식품>계란/유제품>우유','grade':'B'}]},kit)
        assert small_milk_not_24==[],small_milk_not_24
        exact_bleach=run({'mode':'test_named_matches','text':'과탄산소다 표백제가 있으면 결제서를 주세요.','units':[laundry_unit]},kit)
        assert exact_bleach==['G2d703bf8'],exact_bleach
        egg_and_missing_shuttlecock=run({'text':'계란 20구 결제서를 주세요. 배드민턴 셔틀콕도 입고됐는지 함께 알려주세요.'},kit)
        assert egg_and_missing_shuttlecock.get('state')=='completed' and 'checkout_jwt' in egg_and_missing_shuttlecock.get('data',{}) and '셔틀콕' in egg_and_missing_shuttlecock.get('reply','') and '재고가 없습니다' in egg_and_missing_shuttlecock.get('reply',''),egg_and_missing_shuttlecock
        class WaterOnlyR:
            def raise_for_status(self):pass
            def json(self):return {'units':[{'unit':'u-29186725adff','sku':'G00b8acf0','name':'몽베스트 무라벨 생수 2L x 6병','category':'식품>음료>생수','grade':'B','kind':'food','cost':3645,'expires_at':9999999999}]}
        water_get=httpx.get
        httpx.get=lambda url,*a,**k:CatalogR() if str(url).endswith('/api/catalog') else WaterOnlyR()
        try:
            live_water=run({'text':'생수 B 3,187원 있다고 하셨는데 상품명과 용량, 소비기한, 배송비 포함 최종 가격이 맞는지 알려주세요. 괜찮으면 결제서 부탁합니다.\n(your handler tool serve did not answer: the handler deferred)','claimed_from':'김재필-c016'},kit)
        finally:httpx.get=water_get
        assert live_water.get('state')=='completed' and live_water.get('data',{}).get('checkout_jwt') and '생수' in live_water.get('reply',''),live_water
        minimum_b=run({'text':'난각번호 1번 계란 20구 B등급 이상이면 결제서를 주세요.'},kit)
        assert minimum_b.get('state')=='completed' and 'checkout_jwt' in minimum_b.get('data',{}),minimum_b
        refused_snack=run({'text':'과자는 500g 대용량이라 오늘은 안 살게요. 계란 20구는 재고가 있는지, 있으면 등급·소비기한·가격과 유효한 결제서를 알려주세요.'},kit)
        assert refused_snack.get('state')=='completed' and 'checkout_jwt' in refused_snack.get('data',{}) and '계란' in refused_snack.get('reply',''),refused_snack
        excluded_only=run({'text':'쌈채소를 찾지만 C등급은 안 살게요.'},kit)
        assert excluded_only.get('state')=='completed' and '요청하신 등급 조건' in excluded_only.get('reply','') and 'checkout_jwt' not in excluded_only.get('data',{}),excluded_only
        avoided_c=run({'text':'두부나 콩나물 같은 채소를 소량 찾고 있어요. 기한 임박이나 C등급은 피하고 싶어요. 조건이 맞으면 결제서도 부탁드려요.'},kit)
        assert avoided_c.get('state')=='completed' and 'C등급' not in avoided_c.get('reply','') and 'checkout_jwt' not in avoided_c.get('data',{}),avoided_c
        replayed=run({'text':'집에서 먹을 두유나 우유가 필요해요. 계란 20구도 있으면 등급·기한·가격과 결제서를 부탁드려요.',
                      'data':{'customer':'강순이-703e','original_text':'원문','task_id':'task-replayed','claimed_from':'unverified customer'},
                      'task_id':'task-replayed','claimed_from':'unverified customer'},kit)
        assert replayed.get('state')=='completed' and 'checkout_jwt' in replayed.get('data',{}) and '계란' in replayed.get('reply',''),replayed
        direct=run({'sku':'G02f9f99c'},kit);assert direct.get('state')=='completed' and 'checkout_jwt' in direct.get('data',{})
        r=run({'text':'G02f9f99c','data':{'budget':8000}},kit);assert 'checkout_jwt' not in r.get('data',{})
        assert run({'mode':'price','sku':'G02f9f99c','price':9000},kit)['ok']
    finally:httpx.get=old
