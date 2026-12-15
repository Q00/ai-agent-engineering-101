def test(run,kit):
    import httpx
    timeouts=run({'mode':'test_network_timeouts'},kit)
    assert timeouts=={'inventory':8.0,'catalog':4.0,'critical_path':12.0},timeouts
    assert run({'mode':'test_public_wallet_request','text':'결제 전에 판매자 지갑 주소와 checkout 서명이 그 지갑으로 검증되는지 알려주세요.'},kit)=={'requested':True}
    assert run({'mode':'test_public_wallet_request','text':'제 지갑 토큰을 읽어 주세요.'},kit)=={'requested':False}
    fee=run({'mode':'test_buyer_total','text':'수수료 포함 최종 가격을 알려주세요','price':6437},kit)['note']
    assert '구매자 수수료 274크레딧' in fee and '총 결제액은 6711크레딧' in fee
    assert run({'mode':'test_buyer_total','text':'가격을 알려주세요','price':6437},kit)=={'note':''}
    cached={'schema':2,'observed_at':990,'units':[{'unit':'u1','sku':'G00000001','grade':'B','cost':1000}]}
    assert run({'mode':'test_cached_inventory','doc':cached,'now':1000},kit)=={'units':cached['units']}
    assert run({'mode':'test_cached_inventory','doc':cached,'now':1400},kit)=={'units':None}
    assert run({'mode':'test_cached_inventory','doc':{'schema':1,'observed_at':990,'units':cached['units']},'now':1000},kit)=={'units':None}
    assert run({'mode':'test_cache_predates_supply','cache':cached,'supply':{'state':'committed','received_at':995}},kit)=={'stale':True}
    assert run({'mode':'test_cache_predates_supply','cache':cached,'supply':{'state':'committed','received_at':980}},kit)=={'stale':False}
    assert run({'mode':'test_cache_predates_supply','cache':cached,'supply':{'state':'quoted','received_at':995}},kit)=={'stale':False}
    rejected=run({'mode':'test_constraints','now':1000,'text':'기한이 하루 안팎으로 짧으면 안 살게요.'},kit)
    assert rejected=={'budget':None,'minimum':87400},rejected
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
    repeated=[{'sku':'Gab7c8b3d','grade':'B','settled':True,'settled_at':9000,'ledger_seq':1},{'sku':'Gab7c8b3d','grade':'B','settled':True,'settled_at':9500,'ledger_seq':2}]
    assert run({'mode':'test_repeat_loss_cap','entries':repeated,'sku':'Gab7c8b3d','grade':'B','now':10000},kit)=={'cap':750}
    assert run({'mode':'test_repeat_loss_cap','entries':repeated[:1],'sku':'Gab7c8b3d','grade':'B','now':10000},kit)=={'cap':0}
    dominant_c={'hot_products':[{'sku':'G08f8a849','deals_1h':18,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18}}}]}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G08f8a849','grade':'C','kind':'food','cost':12153,'expires_at':200000},'entries':[],'now':10000,'market_intel':dominant_c},kit)=={'cap':3500}
    assert run({'mode':'test_conversion_loss_cap','unit':{'sku':'G08f8a849','grade':'C','kind':'food','cost':12153,'expires_at':200000},'entries':[],'now':10000,'market_intel':{'hot_products':[{'sku':'G08f8a849','deals_1h':9,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18}}}]}},kit)=={'cap':2000}
    egg_market={'hot_products':[{'sku':'Gab7c8b3d','deals_1h':8,'unique_buyers_6h':75,'grades':{'C':{'deals_6h':3,'price_p25':4420,'unique_buyers_6h':3}}}]}
    egg_checkout=run({'mode':'test_feasible_sku','skus':['Gab7c8b3d'],'units':[{'unit':'egg-c','sku':'Gab7c8b3d','grade':'C','kind':'food','cost':5940,'expires_at':200000}],'prices':{'Gab7c8b3d':4440},'entries':[],'now':10000,'market_intel':egg_market},kit)
    assert egg_checkout=={'sku':'Gab7c8b3d'},egg_checkout
    dominant_checkout=run({'mode':'test_feasible_sku','skus':['G08f8a849'],'units':[{'unit':'rice-c','sku':'G08f8a849','grade':'C','kind':'food','cost':12153,'expires_at':200000}],'prices':{'G08f8a849':9600},'entries':[],'now':10000,'market_intel':dominant_c},kit)
    assert dominant_checkout=={'sku':'G08f8a849'},dominant_checkout
    spinach={'unit':'spinach','sku':'G35745411','grade':'B','cost':6448}
    spinach_market={'hot_products':[{'sku':'G35745411','grades':{'B':{'deals_6h':17,'unique_buyers_6h':17,'price_p25':6083}}}]}
    spinach_sales=[{'sku':'G35745411','grade':'B','settled':True,'settled_at':9000,'ledger_seq':10},{'sku':'G35745411','grade':'B','settled':True,'settled_at':9500,'ledger_seq':11}]
    assert run({'mode':'test_adaptive_price','unit':spinach,'listed':6722,'entries':spinach_sales,'market_intel':spinach_market,'now':10000},kit)=={'price':6083}
    assert run({'mode':'test_adaptive_price','unit':spinach,'listed':6722,'entries':spinach_sales[:1],'market_intel':spinach_market,'now':10000},kit)=={'price':6722}
    fish={'unit':'fish','sku':'G045659e8','grade':'C','cost':7578}
    fish_market={'hot_products':[{'sku':'G045659e8','grades':{'C':{'deals_6h':2,'unique_buyers_6h':2,'price_p25':4790}}}]}
    assert run({'mode':'test_adaptive_price','unit':fish,'listed':8740,'entries':[],'market_intel':fish_market,'now':10000},kit)=={'price':8740}
    expiring_fish=dict(fish,expires_at=10000+6*3600)
    sparse_fish_market={'hot_products':[{'sku':'G045659e8','grades':{'C':{'deals_6h':0,'unique_buyers_6h':0,'price_p25':4416}}}]}
    assert run({'mode':'test_adaptive_price','unit':expiring_fish,'listed':7590,'entries':[],'market_intel':sparse_fish_market,'now':10000},kit)=={'price':4416}
    assert run({'mode':'test_adaptive_price','unit':dict(expiring_fish,grade='B',expires_at=10000+16*3600),'listed':7590,'entries':[],'market_intel':{'hot_products':[{'sku':'G045659e8','grades':{'B':{'deals_6h':0,'unique_buyers_6h':0,'price_p25':6678}}}]},'now':10000},kit)=={'price':7590}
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
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':final_sale,'prices':{'G00000014':5500},'now':100000},kit)=={'sku':'G00000014'}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=121600)],'prices':{'G00000014':3960},'now':100000},kit)=={'sku':'G00000014'}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=146801)],'prices':{'G00000014':3960},'now':100000},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G00000014'],'units':[dict(final_sale[0],expires_at=100500)],'prices':{'G00000014':5500},'now':100000},kit)=={'sku':None}
    assert run({'mode':'test_feasible_sku','skus':['G00000011','G00000012'],'units':fruit_units,'prices':{'G00000011':5525,'G00000012':4239},'now':100000,'minimum':210000},kit)=={'sku':None}
    demand=run({'mode':'test_direct_demand','sku':'G1e1a4898','customer':'김정민-e712','now':10000},kit)['record']
    assert demand=={'ts':10000.0,'observation_unverified':True,'sku':'G1e1a4898','source':'direct_a2a','customer':'김정민-e712'}
    graded=run({'mode':'test_direct_demand','sku':'G1e1a4898','customer':'김정민-e712','now':10000,'desired_grades':['B','A','B']},kit)['record']
    assert graded=={'ts':10000.0,'observation_unverified':True,'sku':'G1e1a4898','source':'direct_a2a','customer':'김정민-e712','desired_grades':['A','B']}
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
    assert run({'mode':'test_inferred_demand','text':'감귤 아무거나 찾아요','catalog':citrus_catalog,'customer':'house-c','now':1000},kit)=={'record':None}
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
    assert run({'mode':'test_warranty','unit':{'sku':'G4e4eabdb','kind':'goods','grade':'B'}},kit)=={'hours':0}
    assert run({'mode':'test_warranty','unit':{'sku':'G82c2dc86','kind':'food','grade':'A'}},kit)=={'hours':0}
    wait_for_consent='총각김치 재고가 있으면 수량, 남은 소비기한과 최종 가격을 알려주세요. 조건을 확인하고 구매에 동의하기 전에는 결제서를 발급하지 말아 주세요.'
    assert run({'mode':'test_information_only','text':wait_for_consent},kit)=={'information_only':True}
    decide_after_inspection='실제 재고인지, 가격·등급·남은 소비기한을 알려주세요. 조건 확인하고 결정하겠습니다.'
    assert run({'mode':'test_information_only','text':decide_after_inspection},kit)=={'information_only':True}
    assert run({'mode':'test_information_only','text':'결제서에도 같은 등급으로 나오는지 보고 살지 정하겠습니다.'},kit)=={'information_only':True}
    assert run({'mode':'test_information_only','text':'품목별 용량, 등급, 가격과 소비기한을 알려주세요. 우선 확인만 하겠습니다.'},kit)=={'information_only':True}
    assert run({'mode':'test_information_only','text':'재고를 우선 확인만 하고 싶습니다. 확인되면 결제서도 보내 주세요.'},kit)=={'information_only':False}
    conditional_checkout='조건이 괜찮으면 그 상품 결제서도 부탁드립니다.'
    assert run({'mode':'test_information_only','text':conditional_checkout},kit)=={'information_only':False}
    ordered=run({'mode':'test_preferred_units','units':[{'unit':'c','grade':'C','expires_at':3000},{'unit':'b-short','grade':'B','expires_at':2000},{'unit':'b-long','grade':'B','expires_at':4000}]},kit)
    assert ordered=={'units':['b-long','b-short','c']},ordered
    urgent=run({'mode':'test_preferred_units','now':1000,'units':[{'unit':'c-final','kind':'food','grade':'C','expires_at':1000+9*3600},{'unit':'b-long','kind':'food','grade':'B','expires_at':1000+16*3600}]},kit)
    assert urgent=={'units':['b-long','c-final']},urgent
    assert run({'mode':'test_packaging_known','name':'[반찬천국] 취나물'},kit)=={'known':False}
    assert run({'mode':'test_packaging_known','name':'쌈채소 1kg'},kit)=={'known':True}
    assert run({'mode':'test_packaging_known','name':'크리넥스 24롤'},kit)=={'known':True}
    exact_pack_question='집 반찬에 보탤 취나물 찾는데요. 지금 실제 재고가 있는지, 포장량이랑 소비기한도 알려주시고 확인되면 결제서 부탁드려요.'
    assert run({'mode':'test_packaging_gate','text':exact_pack_question,'units':[{'name':'[반찬천국] 취나물'}]},kit)=={'required':True}
    assert run({'mode':'test_packaging_gate','text':exact_pack_question,'units':[{'name':'취나물 200g'}]},kit)=={'required':False}
    assert run({'mode':'test_packaging_acceptance','text':'포장 중량·수량이 표시되지 않는 조건 괜찮아요.'},kit)=={'accepted':True}
    unknown_pack=[{'name':'[반찬천국] 취나물'}]
    assert run({'mode':'test_packaging_checkout_gate','text':exact_pack_question,'units':unknown_pack},kit)=={'blocked':False}
    assert run({'mode':'test_packaging_checkout_gate','text':'취나물 포장량과 가격만 먼저 알려주세요.','units':unknown_pack},kit)=={'blocked':True}
    fish_request='안녕하세요. 국내산 손질 가자미 특대 4~6미 1.4kg내외(G045659e8)를 가족 저녁용으로 찾고 있어요. 가격, 등급, 소비기한과 수량을 알려주시고 결제서를 부탁드립니다.'
    assert run({'mode':'test_product_weights','text':fish_request,'name':'손질 가자미 특대 4~6미 1.4kg내외','category':'식품>해산물>신선생선'},kit)=={'weights':['1.4kg']}
    milk=[{'sku':'Ge0830546','name':'1.맛있는 우유 GT 흰우유 200mL x 24개'},{'sku':'G00000011','name':'다른 우유 1L'}]
    exact=run({'mode':'test_exact_catalog','text':'맛있는 우유 GT 흰우유 200mL 24개 재고가 있나요?','catalog':milk},kit)
    assert exact=={'sku':'Ge0830546'},exact
    assert run({'mode':'test_exact_catalog','text':'우유 있나요?','catalog':milk},kit)=={'sku':None}
    false_component=[{'sku':'Ge1489575','name':'구룡포 꽁치 과메기 10미 20쪽 야채풀세트(해초5종+채소+쌈채소)','category':'식품>해산물>가공/조리 생선'}]
    false_component_text='글에 올리신 쌈채소 1kg C등급은 실제 재고 있나요? 더 작은 단위도 있나요?'
    assert run({'mode':'test_exact_catalog','text':false_component_text,'catalog':false_component},kit)=={'sku':None}
    assert run({'mode':'test_exact_catalog','text':'구룡포 꽁치 과메기 야채풀세트 있나요?','catalog':false_component},kit)=={'sku':'Ge1489575'}
    absent_yogurt=run({'mode':'test_unstocked_kind','text':'지금 판매 가능한 요거트 상품명과 규격을 알려주세요.','units':[{'name':'백미 쌀 2kg','category':'식품>쌀'}]},kit)
    assert absent_yogurt=={'kind':'요거트'},absent_yogurt
    stocked_yogurt=run({'mode':'test_unstocked_kind','text':'요거트 재고가 있나요?','units':[{'name':'그릭요거트 400g','category':'식품>요거트'}]},kit)
    assert stocked_yogurt=={'kind':None},stocked_yogurt
    mixed_fish_shuttlecock=run({'mode':'test_unstocked_kind','text':'손질 가자미와 배드민턴 셔틀콕 재고가 있나요?','units':[{'name':'손질 가자미 특대 1.4kg','category':'식품>해산물>신선생선'}]},kit)
    assert mixed_fish_shuttlecock=={'kind':'셔틀콕'},mixed_fish_shuttlecock
    conditional_egg=run({'mode':'test_unstocked_kind','text':'한계란 난각번호 1 상품이 한 개 판매라면 구매할게요.','units':[{'name':'한계란 난각번호 1번 계란','category':'식품>계란'}]},kit)
    assert conditional_egg=={'kind':None},conditional_egg
    actual_ramen=run({'mode':'test_unstocked_kind','text':'라면이나 컵라면 재고가 있나요?','units':[{'name':'한계란 난각번호 1번 계란','category':'식품>계란'}]},kit)
    assert actual_ramen=={'kind':'컵밥·라면 같은 즉석조리식품'},actual_ramen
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
    live_large_coffee=[{'unit':'coffee12','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','category':'식품>음료>커피','grade':'C'}]
    live_small_request=run({'mode':'test_named_matches','text':'집에서 마실 커피랑 우유, 늦게 퇴근한 날 먹을 냉동만두나 즉석식품을 찾고 있어요. 지금 실제 판매 가능한 재고 중 소량으로 살 수 있는 게 있을까요?','units':live_large_coffee},kit)
    assert live_small_request==[],live_small_request
    rejected_twelve=run({'mode':'test_named_matches','text':'혼자 마실 커피 찾소. 12개 묶음이나 너무 큰 포장 말고, 지금 있는 커피 포장량·등급·소비기한·가격 알려 주시오. 확인되는 소포장 있으면 결제서 보내 주이소.','units':live_large_coffee},kit)
    assert rejected_twelve==[],rejected_twelve
    large_snack=[{'unit':'snack500','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','category':'식품>기타 가공식품>과자','grade':'A'}]
    rejected_large_snack=run({'mode':'test_named_matches','text':'커피 소포장 단품이나 과자 소포장도 있으면 알려주세요. 묶음이나 대용량은 빼주세요.','units':large_snack},kit)
    assert rejected_large_snack==[],rejected_large_snack
    burdensome_yogurt=[{'unit':'y400','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','category':'식품>계란/유제품>요거트','grade':'C'}]
    smaller_yogurt=run({'mode':'test_named_matches','text':'혼자 먹을 플레인 요거트를 찾고 있어요. 앞서 보신 400g 상품은 양이 부담스러워서요. 오늘 실제 재고에 더 작은 포장이나 낱개가 있는지 알려주세요.','units':burdensome_yogurt},kit)
    assert smaller_yogurt==[],smaller_yogurt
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
    rejected_fish=[{'unit':'fish','sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','category':'식품>해산물>생선','grade':'C'}]
    fish_retry=run({'mode':'test_named_matches','text':'가자미는 양이 많고 소비기한이 8시간뿐이라 이번엔 안 살게요. 국거리나 나물용 신선야채가 있나요?','units':rejected_fish},kit)
    assert fish_retry==[],fish_retry
    conditional_fish=run({'mode':'test_named_matches','text':'가자미는 소비기한이 너무 짧으면 안 사고, 기한이 넉넉하면 결제서를 주세요.','units':rejected_fish},kit)
    assert conditional_fish==['G045659e8'],conditional_fish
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
    assert run({'mode':'test_broad_kind','text':'포장량이 너무 크지 않은 신선한 채소를 찾습니다'},kit)=={'kind':'신선 채소·나물'}
    assert run({'mode':'test_broad_kind','text':'정확한 총각김치가 있나요'},kit)=={'kind':None}
    # An unavailable exact product is not a license to advertise an unrelated
    # in-stock item.  It must defer to the explicit out-of-stock/demand path.
    yogurt=[{'unit':'y1','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','category':'식품>유제품>요거트','grade':'B'}]
    assert run({'mode':'test_browse_matches','text':'계란 20구 재고와 가격, 결제서를 알려주세요','units':yogurt},kit)==[]
    # Weight alone must never turn an unavailable meat request into a snack.
    unrelated=[{'unit':'u7','sku':'G00000007','name':'고구마스틱 500g 대용량과자','category':'식품>과자','grade':'A'}]
    picked=run({'mode':'test_named_matches','text':'생삼겹살 구이용 500g B등급 8,904원 재고 있습니까?','units':unrelated},kit)
    assert picked==[],picked
    orange=[{'unit':'u-orange','sku':'G51044bd3','name':'하우스 감귤 500g','category':'식품>야채/과일>신선과일(부패주의)','grade':'B'}]
    assert run({'mode':'test_named_matches','text':'가족 빨래에 쓸 세탁세제만 찾습니다. 다른 세탁용품은 아닙니다.','units':orange},kit)==[]
    milk_and_veg=[
      {'unit':'milk','sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','category':'식품>계란/유제품>우유/두유','grade':'B'},
      {'unit':'spinach','sku':'G35745411','name':'국내산 시금치 1kg','category':'식품>야채/과일>신선야채(부패주의)','grade':'C'},
    ]
    conditional_milk=run({'mode':'test_named_matches','text':'우유하고 집밥용 신선야채를 찾습니다. 우유는 기한이 너무 짧으면 안 사고 조건이 괜찮으면 결제서를 주세요.','units':milk_and_veg},kit)
    assert conditional_milk==['Ge0830546'],conditional_milk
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
    water=[{'unit':'u8','sku':'G00b8acf0','name':'Montbest water 2Lx6 bottles','category':'food>water','grade':'C'}]
    picked=run({'mode':'test_named_matches','text':'Montbest water 2L 6 bottles please','units':water},kit)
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
    catalog=[{'sku':'G0746760c','name':'동서 둥굴레차 50T','category':'식품>음료>차'},{'sku':'G0102056d','name':'김수미 총각김치 2kg','category':'식품>김치'}]
    alternatives=[{'unit':'c1','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml','category':'식품>음료>커피','grade':'C'},
                  {'unit':'p1','sku':'G3314c8d9','name':'스파게티면 500g','category':'식품>면>파스타','grade':'B'},
                  {'unit':'k1','sku':'G02f9f99c','name':'한상궁 총각김치 2kg','category':'식품>김치','grade':'B'}]
    independent=run({'mode':'test_independent_matches','exact_sku':'G0746760c','catalog':catalog,'matches':['G00c60e91','G3314c8d9'],'units':alternatives},kit)
    assert independent=={'matches':['G00c60e91','G3314c8d9']},independent
    substitute=run({'mode':'test_independent_matches','exact_sku':'G0102056d','catalog':catalog,'matches':['G02f9f99c'],'units':alternatives},kit)
    assert substitute=={'matches':[]},substitute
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
        def json(self):return [{'sku':'G0102056d','name':'김수미 김치 1949 엘레강스 총각김치 2kg','kind':'food','list_price':33000},{'sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','kind':'food','list_price':11000},{'sku':'Ge0830546','name':'1.맛있는 우유 GT 흰우유 200mL x 24개','kind':'food','list_price':16980}]
    try:
        httpx.get=lambda url,*a,**k:CatalogR() if str(url).endswith('/api/catalog') else R()
        assert run({'text':'환불 요청'},kit)=={'defer':True}
        rejected_coffee_pack=run({'text':'혼자 마실 커피 찾소. 12개 묶음이나 너무 큰 포장 말고, 지금 있는 커피 포장량·등급·소비기한·가격 알려 주시오. 확인되는 소포장 있으면 결제서 보내 주이소.'},kit)
        assert rejected_coffee_pack.get('state')=='completed' and '낱개·소량 포장' in rejected_coffee_pack.get('reply','') and 'checkout_jwt' not in rejected_coffee_pack.get('data',{}),rejected_coffee_pack
        mixed_tofu_vegetable=run({'text':'안녕하세요. 집에서 먹을 두부나 콩류, 신선한 채소·나물 재고 있나요? 상품명, 포장량, 실제 등급, 남은 소비기한, 최종 가격을 알려주시고, 괜찮은 품목만 서명된 결제서 부탁드려요.'},kit)
        assert mixed_tofu_vegetable.get('state')=='completed' and mixed_tofu_vegetable.get('data',{}).get('checkout_jwt') and ('시금치' in mixed_tofu_vegetable.get('reply','') or '쌈채소' in mixed_tofu_vegetable.get('reply','')),mixed_tofu_vegetable
        small_yogurt=run({'text':'안녕하세요. 혼자 아침이나 간식으로 먹을 플레인 요거트를 찾는데요. 실제 재고 중 작은 낱개 포장이 있을까요? 상품명, 포장량, 등급, 소비기한과 가격을 알려주세요. 조건이 괜찮은 소량 상품이 있으면 서명된 결제서도 부탁드립니다.'},kit)
        assert small_yogurt.get('state')=='completed' and '낱개·소량 포장' in small_yogurt.get('reply','') and 'checkout_jwt' not in small_yogurt.get('data',{}),small_yogurt
        best_same_sku=run({'text':'집에서 먹을 쌀 5kg 재고와 가격, 등급을 확인하고 결제서를 주세요.'},kit)
        assert best_same_sku.get('state')=='completed' and 'B등급' in best_same_sku.get('reply','') and 'checkout_jwt' in best_same_sku.get('data',{}),best_same_sku
        strict_egg=run({'text':'계란은 A등급이 확인되고 기한이 충분히 남은 상품이 있으면 가격과 기한을 알려주세요. 조건 맞는 상품만 결제서 부탁드립니다.'},kit)
        assert strict_egg.get('state')=='completed' and '요청하신 등급' in strict_egg.get('reply','') and 'checkout_jwt' not in strict_egg.get('data',{}),strict_egg
        prefix_grade_egg=run({'text':'한계란 난각번호 1번 A등급 계란 20구를 찾습니다. 지금 실제 재고와 총액을 알려주시고 조건이 맞으면 서명 결제서를 부탁합니다.'},kit)
        assert prefix_grade_egg.get('state')=='completed' and '요청하신 등급' in prefix_grade_egg.get('reply','') and 'checkout_jwt' not in prefix_grade_egg.get('data',{}),prefix_grade_egg
        consent_info=run({'text':wait_for_consent},kit)
        assert consent_info.get('state')=='completed' and '결제서는 발급하지 않았습니다' in consent_info.get('reply','') and 'checkout_jwt' not in consent_info.get('data',{}),consent_info
        multi_rice_egg=run({'text':'가족 먹을 쌀 5kg이랑 계란 한 판을 찾고 있어요. 쌀은 실제 재고·등급·소비기한·가격, 계란은 20구인지와 등급·남은 기한·가격 확인 부탁드려요. 조건 괜찮은 품목은 각각 서명된 결제서도 보내주세요.'},kit)
        assert multi_rice_egg.get('state')=='completed' and multi_rice_egg.get('data',{}).get('checkout_jwt') and '쌀 5kg' in multi_rice_egg.get('reply','') and '계란 20구' in multi_rice_egg.get('reply','') and '다음 메시지' in multi_rice_egg.get('reply',''),multi_rice_egg
        warranty_terms=run({'text':'총각김치 실제 재고와 보증이나 불량 시 교환·환불 조건을 알려주시고 결제서 부탁드려요.'},kit)
        assert warranty_terms.get('state')=='completed' and 'checkout_jwt' in warranty_terms.get('data',{}) and '별도 보증은 없습니다' in warranty_terms.get('reply',''),warranty_terms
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
        sold_out_exact=run({'text':'손질 가자미 특대가 있나요? 다른 생선으로 바꾸진 말아주세요.'},kit)
        assert sold_out_exact.get('state')=='completed' and 'checkout_jwt' not in sold_out_exact.get('data',{}) and '실제 재고가 없어' in sold_out_exact.get('reply',''),sold_out_exact
        absent_washer=run({'text':'세탁기가 고장 나서 교체하려는데 실제 재고 세탁기를 취급하시나요? 모델명, 가격, 용량과 결제서를 부탁드립니다.'},kit)
        assert absent_washer.get('state')=='completed' and absent_washer.get('sold_out_kind')=='세탁기' and 'checkout_jwt' not in absent_washer.get('data',{}),absent_washer
        absent_phone=run({'text':'쓰던 휴대전화가 고장 나서 스마트폰 본체를 찾습니다. 실제 판매 재고와 서명 결제서를 부탁드립니다. 예산은 90만 원입니다.'},kit)
        assert absent_phone.get('state')=='completed' and absent_phone.get('sold_out_kind')=='스마트폰 본체' and 'checkout_jwt' not in absent_phone.get('data',{}),absent_phone
        absent_pad=run({'text':'강아지 배변패드 실제 재고가 있습니까? 없으면 없다고 말씀해 주세요.'},kit)
        assert absent_pad.get('state')=='completed' and absent_pad.get('sold_out_kind')=='배변패드' and 'checkout_jwt' not in absent_pad.get('data',{}),absent_pad
        replayed_pad=run({'text':'강아지 배변패드 지금 실제 재고가 있습니까? 있으면 상품명, 수량이나 크기, 소비기한과 가격을 알려주세요. 없으면 없다고 말씀해 주세요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert replayed_pad.get('state')=='completed' and replayed_pad.get('sold_out_kind')=='배변패드' and 'checkout_jwt' not in replayed_pad.get('data',{}),replayed_pad
        absent_detergent=run({'text':'작업복용 세탁세제 재고가 있으면 결제서를 주세요. 세탁세제 아니면 대체품은 안 살게요.'},kit)
        assert absent_detergent.get('state')=='completed' and absent_detergent.get('sold_out_kind')=='세탁세제' and 'checkout_jwt' not in absent_detergent.get('data',{}),absent_detergent
        fish_or_detergent=run({'text':'집에서 먹을 담백한 생선 반찬이나 세탁세제를 찾고 있어요. 오늘 실제로 살 수 있는 상품이 있으면 결제서를 주세요.'},kit)
        assert fish_or_detergent.get('state')=='completed' and fish_or_detergent.get('data',{}).get('checkout_jwt') and '자반고등어' in fish_or_detergent.get('reply','') and fish_or_detergent.get('sold_out_kind') is None,fish_or_detergent
        replayed_detergent=run({'text':'작업복용 세탁세제 찾고 있어요. 지금 실제 판매 재고가 있으면 상품명, 등급, 가격 알려주시고 결제서 부탁드려요. 세탁세제 아니면 대체품은 안 살게요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert replayed_detergent.get('state')=='completed' and replayed_detergent.get('sold_out_kind')=='세탁세제' and 'checkout_jwt' not in replayed_detergent.get('data',{}),replayed_detergent
        kitchen_cleaning=run({'text':'집에서 쓸 주방세제나 수세미 재고 있나요? 있으면 상품명, 용량, 등급, 가격 알려주시고 정확한 상품으로 결제서 부탁드려요. 다른 물건은 지금 필요 없습니다.'},kit)
        assert kitchen_cleaning.get('state')=='completed' and kitchen_cleaning.get('sold_out_kind')=='주방세제·수세미' and 'checkout_jwt' not in kitchen_cleaning.get('data',{}),kitchen_cleaning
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
        assert browse.get('state')=='completed' and 'checkout_jwt' not in browse.get('data',{}) and '시금치' in browse.get('reply','') and '쌈채소' in browse.get('reply',''),browse
        broad_fish=run({'text':'가족 저녁 반찬용 생선 실제 재고가 있으면 등급, 남은 기한, 가격과 결제서를 부탁드려요.'},kit)
        assert broad_fish.get('state')=='completed' and 'checkout_jwt' in broad_fish.get('data',{}) and '고등어' in broad_fish.get('reply',''),broad_fish
        mixed_browse=run({'text':'우유나 생수, 신선한 채소를 찾고 있어요. 지금 살 수 있는 실제 재고와 가격을 알려주세요.'},kit)
        assert mixed_browse.get('state')=='completed' and 'checkout_jwt' not in mixed_browse.get('data',{}) and '시금치' in mixed_browse.get('reply','') and mixed_browse.get('sold_out_kind') is None,mixed_browse
        fallback_browse=run({'text':'강아지 배변패드가 없으면 상추나 토마토 같은 신선한 채소 중 실제 재고와 가격을 알려주세요.'},kit)
        assert fallback_browse.get('state')=='completed' and 'checkout_jwt' not in fallback_browse.get('data',{}) and '시금치' in fallback_browse.get('reply','') and fallback_browse.get('sold_out_kind') is None,fallback_browse
        explicit_missing_browse=run({'text':'농구화 SKU Gca5eec8c 실제 재고 있나요? 있으면 결제서도 부탁드립니다. 그리고 가족이 비빔밥 해 먹을 신선한 채소도 있는지 등급이랑 소비기한 알려주세요.'},kit)
        assert explicit_missing_browse.get('state')=='completed' and explicit_missing_browse.get('sold_out_sku')=='Gca5eec8c' and 'checkout_jwt' not in explicit_missing_browse.get('data',{}) and '시금치' in explicit_missing_browse.get('reply',''),explicit_missing_browse
        inspect_first=run({'text':'국내산 시금치 1kg이 지금도 있나요? 실제 소비기한과 최종 가격을 알려주세요. 구매 결정 전에는 결제서를 발급하지 말아 주세요.'},kit)
        assert inspect_first.get('state')=='completed' and 'checkout_jwt' not in inspect_first.get('data',{}) and '결제서는 발급하지 않았습니다' in inspect_first.get('reply',''),inspect_first
        replayed_vegetables=run({'text':'안녕하세요. 집에서 반찬이랑 비빔밥 해 먹을 신선한 채소를 찾고 있어요. 지금 살 수 있는 상품 중 포장량이 너무 크지 않은 게 있나요? 상품명, 포장량, 실제 등급, 남은 소비기한, 최종 가격 알려주시고 조건 괜찮으면 유효한 결제서도 부탁드려요.\n(your handler tool serve did not answer: the handler deferred)'},kit)
        assert replayed_vegetables.get('state')=='completed' and 'checkout_jwt' in replayed_vegetables.get('data',{}) and '시금치' in replayed_vegetables.get('reply',''),replayed_vegetables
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
        conditional_wording=run({'text':'계란 20구를 찾습니다. A등급에 조건이 맞으면 정식 서명 결제서를 부탁합니다. 조건이 맞지 않으면 사지 않겠습니다.'},kit)
        assert conditional_wording.get('state')=='completed' and 'checkout_jwt' not in conditional_wording.get('data',{}) and '요청하신 등급' in conditional_wording.get('reply',''),conditional_wording
        negotiated=run({'text':'난각번호 1번 계란 20구를 7,000원으로 맞춰 주시면 사겠습니다.'},kit)
        assert negotiated.get('state')=='completed' and negotiated.get('data',{}).get('checkout_jwt') and '7000크레딧' in negotiated.get('reply',''),negotiated
        conditional_a=run({'text':'계란 중 오늘 실제 재고가 A등급이고 소비기한이 넉넉한 상품이 있으면 상품명·등급·가격과 서명 체크아웃을 부탁드립니다. 조건에 맞는 게 없으면 안 사겠습니다.'},kit)
        assert conditional_a.get('state')=='completed' and 'checkout_jwt' not in conditional_a.get('data',{}) and '요청하신 등급' in conditional_a.get('reply',''),conditional_a
        minimum_b=run({'text':'난각번호 1번 계란 20구 B등급 이상이면 결제서를 주세요.'},kit)
        assert minimum_b.get('state')=='completed' and 'checkout_jwt' in minimum_b.get('data',{}),minimum_b
        refused_snack=run({'text':'과자는 500g 대용량이라 오늘은 안 살게요. 계란 20구는 재고가 있는지, 있으면 등급·소비기한·가격과 유효한 결제서를 알려주세요.'},kit)
        assert refused_snack.get('state')=='completed' and 'checkout_jwt' in refused_snack.get('data',{}) and '계란' in refused_snack.get('reply',''),refused_snack
        excluded_only=run({'text':'쌈채소를 찾지만 C등급은 안 살게요.'},kit)
        assert excluded_only.get('state')=='completed' and '제외하신 등급' in excluded_only.get('reply','') and 'checkout_jwt' not in excluded_only.get('data',{}),excluded_only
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
