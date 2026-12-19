def test(run,kit):
 assert {'G02f9f99c','G0746760c'} <= run.__globals__['HOT_DEPTH_SKUS']
 assert {'G08f8a849','G3c4127d8'} <= run.__globals__['HOT_DEPTH_SKUS']
 actual_active_needs=run({'mode':'test_active_needs','products':[
   {'name':'그릭요거트 450g','category':'식품>계란/유제품>요거트'},
   {'name':'한계란 20구','category':'식품>계란/유제품>계란'},
   {'name':'흰우유 200ml 24개','category':'식품>계란/유제품>우유/두유'},
   {'name':'담백한 두유 190ml 24개','category':'식품>계란/유제품>우유/두유'},
   {'name':'백미 쌀 5kg','category':'식품>시리얼/곡물/콩류>곡물'},
   {'name':'국산 현미 2kg','category':'식품>시리얼/곡물/콩류>곡물'},
   {'name':'산소계 과탄산소다 표백제','category':'생활용품>세탁용품>표백제'}],
   'thoughts':['계란이 필요해요','우유가 떨어졌어요','무가당 두유와 잡곡, 비빔밥 재료가 필요해요','세탁용품이 다 떨어졌어요']},kit)
 assert actual_active_needs=={'counts':[0,1,1,1,0,1,1]},actual_active_needs
 assert run({'mode':'test_market_verified_exact','exact':['G00000001','G00000002','G00000003'],'products':[{'sku':'G00000001','deals_6h':2,'unique_buyers_6h':2},{'sku':'G00000002','deals_6h':8,'unique_buyers_6h':1},{'sku':'G00000003','deals_6h':1,'unique_buyers_6h':8}]},kit)=={'skus':['G00000001']}
 assert run({'mode':'test_market_verified_exact','exact':['G00000003'],'products':[{'sku':'G00000003','deals_6h':1,'unique_buyers_6h':1}],'min_deals_6h':1,'min_buyers_6h':1},kit)=={'skus':['G00000003']}
 proxy=run({'mode':'test_unfulfilled_exact','entries':[{'ts':9000,'sku':'G00c60e91','customer':'house-coffee','source':'direct_a2a_category_proxy'}],
            'settlements':[],'now':10000},kit)
 assert proxy=={'skus':['G00c60e91']},proxy
 expired_proxy=run({'mode':'test_unfulfilled_exact','entries':[{'ts':6000,'sku':'G00c60e91','customer':'house-coffee','source':'direct_a2a_category_proxy'}],
                    'settlements':[],'now':10000},kit)
 assert expired_proxy=={'skus':[]},expired_proxy
 r=run({'sku':'NONEXISTENT','mode':'hot'},kit)
 assert isinstance(r.get('available'),bool)
 if r.get('available'): assert r['hot_products']==[] and 'households' not in r
 products=[
  {'sku':'G00000001','name':'owned','deals_1h':9,'deals_6h':20,'unique_buyers_6h':20,'grades':{'B':{'deals_6h':10,'unique_buyers_6h':10}}},
  {'sku':'G00000002','name':'eligible','deals_1h':8,'deals_6h':10,'unique_buyers_6h':9,'grades':{'B':{'deals_6h':5,'unique_buyers_6h':5}}},
  {'sku':'G00000003','name':'weak grade','deals_1h':7,'deals_6h':10,'unique_buyers_6h':9,'grades':{'B':{'deals_6h':2,'unique_buyers_6h':2}}},
  {'sku':'G00000004','name':'eligible two','deals_1h':6,'deals_6h':9,'unique_buyers_6h':8,'grades':{'A':{'deals_6h':3,'unique_buyers_6h':3}}},
 ]
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001']},kit)['candidates']
 assert [x['sku'] for x in c]==['G00000002','G00000003','G00000004']
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'regrade_owned':['G00000001']},kit)['candidates']
 assert [x['sku'] for x in c][:2]==['G00000001','G00000002']
 # A recent verified sale or attributable direct request is stronger than
 # breadth, so a proven regrade still wins the next single experiment.
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'regrade_owned':['G00000001'],'proven':['G00000001']},kit)['candidates']
 assert c[0]['sku']=='G00000001'
 # Exact requests arrive newest-first.  Recency must win inside the exact
 # cohort; otherwise high aggregate volume can consume all quote slots while
 # a concrete checkout-ready request silently expires.
 recent_exact={'sku':'G00000006','name':'recent exact','deals_1h':1,'deals_6h':4,'unique_buyers_6h':4,
               'grades':{'B':{'deals_6h':4,'unique_buyers_6h':4,'public_deals':4,'price_p25':5000}}}
 older_busy={'sku':'G00000007','name':'older busy exact','deals_1h':12,'deals_6h':30,'unique_buyers_6h':30,
             'grades':{'B':{'deals_6h':20,'unique_buyers_6h':20,'public_deals':20,'price_p25':5000}}}
 c=run({'mode':'test_candidates','products':[older_busy,recent_exact],'owned':[],
        'exact':['G00000006','G00000007']},kit)['candidates']
 assert [x['sku'] for x in c[:2]]==['G00000006','G00000007'],c
 held_recent=dict(recent_exact,sku='G00000016',name='held recent exact')
 missing_older=dict(older_busy,sku='G00000017',name='missing older exact')
 c=run({'mode':'test_candidates','products':[held_recent,missing_older],
        'owned':['G00000016'],'regrade_owned':['G00000016'],
        'exact':['G00000016','G00000017']},kit)['candidates']
 assert [x['sku'] for x in c[:2]]==['G00000017','G00000016'],c
 sparse_exact={'sku':'G00000008','name':'one-clearing exact','deals_1h':1,'deals_6h':1,'unique_buyers_6h':1,
               'grades':{'B':{'deals_6h':1,'unique_buyers_6h':1,'public_deals':1,'price_p25':4459}}}
 c=run({'mode':'test_candidates','products':[sparse_exact],'owned':[],
        'exact':['G00000008']},kit)['candidates']
 assert c and c[0]['sku']=='G00000008' and c[0]['eligible_grades']==['B'],c
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'tried':['G00000002']},kit)['candidates']
 assert [x['sku'] for x in c]==['G00000003','G00000004']
 c=run({'mode':'test_candidates','products':products,'owned':['G00000001'],'tried':[]},kit)['candidates']
 assert [x['sku'] for x in c]==['G00000002','G00000003','G00000004']
 current_need={'sku':'G00000009','name':'생수','active_needs':11,'deals_1h':0,'deals_6h':3,'unique_buyers_6h':3,'grades':{'B':{'deals_6h':3,'unique_buyers_6h':3}}}
 c=run({'mode':'test_candidates','products':products+[current_need],'owned':['G00000001'],'tried':[]},kit)['candidates']
 assert c[0]['sku']=='G00000009' and c[0]['active_needs']==11
 # Below the exceptional market-wide tier, one verified missing family must
 # precede another grade of an already-held family even when the latter has
 # more generic village mentions.  This prevents all three supply slots from
 # being consumed by rice/greens regrades while current yogurt demand remains
 # completely unserved.
 held_regrade={'sku':'G00000020','name':'held greens','active_needs':13,'deals_1h':2,'deals_6h':8,'unique_buyers_6h':8,
               'grades':{'B':{'deals_6h':8,'unique_buyers_6h':8}}}
 missing_family={'sku':'G00000021','name':'missing yogurt','active_needs':5,'deals_1h':0,'deals_6h':5,'unique_buyers_6h':5,
                 'grades':{'B':{'deals_6h':4,'unique_buyers_6h':4}}}
 c=run({'mode':'test_candidates','products':[held_regrade,missing_family],
        'owned':['G00000020'],'regrade_owned':['G00000020'],'tried':[]},kit)['candidates']
 assert [x['sku'] for x in c[:2]]==['G00000021','G00000020'],c
 milk={'sku':'Ge0830546','name':'흰우유 200mL x 24개','active_needs':3,
       'public_deals':1,'unique_buyers':1,'deals_1h':0,'deals_6h':1,'unique_buyers_6h':1,
       'grades':{'B':{'public_deals':1,'deals_6h':1,'unique_buyers_6h':1,'price_p25':9242}}}
 milk_candidates=run({'mode':'test_candidates','products':[milk],'owned':[]},kit)['candidates']
 assert [x['sku'] for x in milk_candidates]==['Ge0830546'],milk_candidates
 laundry={'sku':'G2d703bf8','name':'산소계 과탄산소다 표백제','active_needs':28,
          'public_deals':1,'unique_buyers':1,'deals_1h':0,'deals_6h':1,'unique_buyers_6h':1,
          'grades':{'A':{'public_deals':1,'deals_6h':1,'unique_buyers_6h':1,'price_p25':21735}}}
 laundry_candidates=run({'mode':'test_candidates','products':[laundry],'owned':[]},kit)['candidates']
 assert [x['sku'] for x in laundry_candidates]==['G2d703bf8'],laundry_candidates
 assert run({'mode':'test_candidates','products':[dict(laundry,active_needs=4)],'owned':[]},kit)['candidates']==[]
 assert [x['sku'] for x in run({'mode':'test_candidates','products':[dict(laundry,active_needs=5)],'owned':[]},kit)['candidates']]==['G2d703bf8']
 verified_laundry=run({'mode':'test_verified_laundry',
   'catalog':[{'sku':'G2d703bf8','name':'유한젠 과탄산소다 표백제 2kg','category':'생활용품>세탁용품>표백제','kind':'goods','list_price':31900}],
   'entries':[{'sku':'G2d703bf8','grade':'A','price':21082,'settled':True,'settled_at':9000,'ledger_seq':74958}],
   'thoughts':['세탁용품이 필요해요']*15},kit)['product']
 assert verified_laundry and verified_laundry['active_needs']==15 and verified_laundry['verified_shop_deals']==1,verified_laundry
 verified_candidates=run({'mode':'test_candidates','products':[verified_laundry],'owned':[]},kit)['candidates']
 assert [x['sku'] for x in verified_candidates]==['G2d703bf8'],verified_candidates
 assert run({'mode':'test_village_pioneer','products':[milk]},kit)=={'skus':['Ge0830546']}
 assert run({'mode':'test_village_pioneer','products':[dict(milk,active_needs=2)]},kit)=={'skus':[]}
 verified_milk=run({'mode':'test_verified_milk',
   'catalog':[{'sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','category':'식품>계란/유제품>우유/두유','kind':'food','list_price':16000}],
   'entries':[{'sku':'Ge0830546','grade':'B','price':11200,'settled':True,'settled_at':9000,'ledger_seq':75783}],
   'thoughts':['아침에 먹을 우유가 떨어졌어요']*3},kit)['product']
 assert verified_milk and verified_milk['active_needs']==3 and verified_milk['verified_shop_deals']==1,verified_milk
 assert [x['sku'] for x in run({'mode':'test_candidates','products':[verified_milk],'owned':[]},kit)['candidates']]==['Ge0830546']
 products.append({'sku':'G00000005','name':'private proven','deals_1h':0,'deals_6h':5,'unique_buyers_6h':5,'grades':{'B':{'deals_6h':4,'unique_buyers_6h':4}}})
 c=run({'mode':'test_candidates','products':products,'owned':[],'tried':[],'proven':['G00000005']},kit)['candidates']
 assert any(x['sku']=='G00000005' and x['proven_private_sale'] is True for x in c)
 strong={'sku':'G00000010','name':'strong live demand','deals_1h':10,'deals_6h':60,'unique_buyers_6h':55,'grades':{'B':{'deals_6h':30,'unique_buyers_6h':30}}}
 c=run({'mode':'test_candidates','products':[products[-1],strong],'owned':[],'tried':[],'proven':['G00000005']},kit)['candidates']
 assert c[0]['sku']=='G00000010',c
 high_value=dict(strong,sku='G00000015',name='rice',deals_1h=14,active_needs=13)
 broad_words=dict(strong,sku='G00000016',name='greens',deals_1h=10,active_needs=17)
 c=run({'mode':'test_candidates','products':[broad_words,high_value],'owned':[],'tried':[]},kit)['candidates']
 assert [x['sku'] for x in c[:2]]==['G00000015','G00000016'],c
 c=run({'mode':'test_candidates','products':[products[-1],strong],'owned':[],'tried':[],'proven':['G00000005'],'exact':['G00000005']},kit)['candidates']
 # Round 4 persistent household memory makes a recent direct exact request
 # more actionable than anonymous market-wide volume.
 assert [x['sku'] for x in c[:2]]==['G00000005','G00000010'],c
 exact_sparse={'sku':'G00000011','name':'directly requested pork','deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,'grades':{'B':{'public_deals':3,'deals_6h':0,'unique_buyers_6h':0,'price_p25':7000}}}
 c=run({'mode':'test_candidates','products':[exact_sparse],'owned':[],'tried':[],'proven':['G00000011'],'exact':['G00000011']},kit)['candidates']
 assert c and c[0]['sku']=='G00000011' and c[0]['eligible_grades']==['B'],c
 exact_catalog=[{'sku':'Gafd47283','name':'코스트코 CJ 고메 소바바 양념 순살 치킨 1.1kg','category':'식품>즉석조리식품','list_price':24500,'kind':'food','shelf_hours':24},
                {'sku':'G00000012','name':'미검토 상품','kind':'food'}]
 bootstrap=run({'mode':'test_exact_bootstrap_products','catalog':exact_catalog,'exact':['Gafd47283','G00000012']},kit)['products']
 assert [p['sku'] for p in bootstrap]==['Gafd47283'] and bootstrap[0]['exact_bootstrap'] is True,bootstrap
 barley_bootstrap=run({'mode':'test_exact_bootstrap_products','catalog':[{'sku':'G867fb7e9','name':'2026년 햇곡 국산 늘보리 5kg 겉보리쌀 꽁보리밥','list_price':11300,'kind':'food','shelf_hours':720}],'exact':['G867fb7e9']},kit)['products']
 assert [p['sku'] for p in barley_bootstrap]==['G867fb7e9'] and barley_bootstrap[0]['exact_bootstrap'] is True,barley_bootstrap
 cleaning_bootstrap=run({'mode':'test_exact_bootstrap_products','catalog':[{'sku':'G51cdde1a','name':'일회용물걸레 대형 일회용청소포','list_price':7290,'kind':'goods'}],'exact':['G51cdde1a']},kit)['products']
 assert [p['sku'] for p in cleaning_bootstrap]==['G51cdde1a'] and cleaning_bootstrap[0]['exact_bootstrap'] is True,cleaning_bootstrap
 bootstrap_candidates=run({'mode':'test_candidates','products':bootstrap,'owned':[],'tried':[],'limit':1,
                           'proven':[],'regrade_owned':[],'exact':['Gafd47283']},kit)['candidates']
 assert bootstrap_candidates and bootstrap_candidates[0]['sku']=='Gafd47283' and bootstrap_candidates[0]['eligible_grades']==['A','B'],bootstrap_candidates
 pioneer={'sku':'G00000013','name':'담백한 두유','active_needs':3,'public_deals':2,'unique_buyers':2,'deals_1h':0,'deals_6h':1,'unique_buyers_6h':1,'grades':{'B':{'public_deals':2,'price_p25':5616,'deals_6h':1,'unique_buyers_6h':1}}}
 c=run({'mode':'test_candidates','products':[pioneer],'owned':[],'tried':[]},kit)['candidates']
 assert c and c[0]['sku']=='G00000013' and c[0]['eligible_grades']==['B'],c
 assert run({'mode':'test_village_pioneer','products':[pioneer,dict(pioneer,sku='G00000014',active_needs=2)]},kit)=={'skus':['G00000013']}
 unpriced=dict(exact_sparse,sku='G00000012',grades={'B':{'public_deals':0,'deals_6h':0,'unique_buyers_6h':0}})
 assert run({'mode':'test_candidates','products':[unpriced],'owned':[],'tried':[],'proven':['G00000012'],'exact':['G00000012']},kit)['candidates']==[]
 # Among proven products, current household need outranks mere recency.
 recent=dict(products[-1],sku='G00000006',name='just sold',active_needs=1)
 older=dict(products[1],active_needs=99)
 c=run({'mode':'test_candidates','products':[older,recent],'owned':[],'tried':[],
        'proven':['G00000006','G00000002']},kit)['candidates']
 assert [x['sku'] for x in c[:2]]==['G00000002','G00000006']
 extra=[{'sku':f'G0000000{i}','name':str(i),'deals_1h':1,'deals_6h':5,'unique_buyers_6h':5,'grades':{'B':{'deals_6h':3,'unique_buyers_6h':3}}} for i in range(6,10)]
 c=run({'mode':'test_candidates','products':products+extra,'owned':[],'tried':[]},kit)['candidates']
 assert len(c)==6
 bean_a={'sku':'G11111111','name':'국산콩 산소 콩나물 1kg','active_needs':6,'public_deals':8,'unique_buyers':8,'deals_1h':2,'deals_6h':6,'unique_buyers_6h':6,'grades':{'B':{'deals_6h':4,'unique_buyers_6h':4}}}
 bean_b={'sku':'G22222222','name':'천연암반수 꼬불이 콩나물 1kg','active_needs':5,'public_deals':12,'unique_buyers':12,'deals_1h':1,'deals_6h':5,'unique_buyers_6h':5,'grades':{'B':{'deals_6h':3,'unique_buyers_6h':3}}}
 c=run({'mode':'test_candidates','products':[bean_a,bean_b],'owned':[],'tried':[]},kit)['candidates']
 assert [x['sku'] for x in c]==['G11111111'],c
 c=run({'mode':'test_candidates','products':[bean_a,bean_b],'owned':[],'tried':['G11111111']},kit)['candidates']
 assert c==[],c
 c=run({'mode':'test_candidates','products':[bean_a,bean_b],'owned':['G11111111'],'tried':[]},kit)['candidates']
 assert c==[],c
 assert run({'mode':'test_proven','now':10000,'entries':[{'sku':'G00000005','settled':True,'settled_at':9000},{'sku':'G00000006','settled':True,'settled_at':-20000}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_proven','now':10000,'entries':[{'sku':'G00000005','settled':True,'settled_at':8099}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_proven','now':30000,'entries':[{'sku':'G00000005','settled':True,'settled_at':8399}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'forum:public_talk','customer':'house-1','ts':9999,'observed_at':9000}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'forum:public_talk','customer':'house-1','ts':9999,'observed_at':8199}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'observed_at':8199}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'observed_at':6399}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':2799}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'observed_at':-801}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a_inferred','customer':'house-1','ts':9999,'inference':'unique_citrus_pack_at_most_1kg'}]},kit)=={'skus':['G00000005']}
 fulfilled_request={'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9000}
 fulfilled_sale={'sku':'G00000005','buyer':'house-1','settled':True,'settled_at':9100}
 assert run({'mode':'test_unfulfilled_exact','now':10000,'entries':[fulfilled_request],'settlements':[fulfilled_sale]},kit)=={'skus':[]}
 assert run({'mode':'test_unfulfilled_exact','now':10000,'entries':[dict(fulfilled_request,ts=9200)],'settlements':[fulfilled_sale]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_unfulfilled_exact','now':10000,'entries':[fulfilled_request],'settlements':[dict(fulfilled_sale,buyer='house-2')]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9999,'invalidated':'false_match'}]},kit)=={'skus':[]}
 assert run({'mode':'test_exact_demand','now':10000,'entries':[{'sku':'G00000005','source':'forum:public_talk','ts':9999},{'sku':'bad','source':'direct_a2a','customer':'house-1','ts':9999}]},kit)=={'skus':[]}
 repeat_demand=[{'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9900}]
 repeat_proven=[{'sku':'G00000005','buyer':'house-1','settled':True,'settled_at':1000}]
 assert run({'mode':'test_repeat_customer','now':10000,'demand':repeat_demand,'proven':repeat_proven},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_repeat_customer','now':10000,'demand':repeat_demand,'proven':[dict(repeat_proven[0],buyer='house-2')]},kit)=={'skus':[]}
 assert run({'mode':'test_repeat_customer','now':18000,'demand':repeat_demand,'proven':repeat_proven},kit)=={'skus':[]}
 assert run({'mode':'test_repeat_customer','now':10000,'demand':[dict(repeat_demand[0],source='forum:public_talk')],'proven':repeat_proven},kit)=={'skus':[]}
 contended=[
  {'sku':'G00000005','source':'direct_a2a','customer':'house-1','ts':9900},
  {'sku':'G00000005','source':'direct_a2a','customer':'house-2','ts':9950},
 ]
 assert run({'mode':'test_contended_demand','now':10000,'entries':contended},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_contended_demand','now':10000,'entries':[contended[0],dict(contended[1],customer='house-1')]},kit)=={'skus':[]}
 assert run({'mode':'test_contended_demand','now':20000,'entries':contended},kit)=={'skus':[]}
 strong_owned=[
  {'sku':'G00000005','deals_1h':5,'unique_buyers_6h':20},
  {'sku':'G00000006','deals_1h':9,'unique_buyers_6h':40},
  {'sku':'G00000007','deals_1h':4,'unique_buyers_6h':99},
 ]
 assert run({'mode':'test_strong_owned_regrade','products':strong_owned,'owned':['G00000005','G00000007']},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_strong_owned_regrade','products':strong_owned,'owned':['G00000006']},kit)=={'skus':['G00000006']}
 assert run({'mode':'test_strong_owned_regrade','products':strong_owned,'owned':[]},kit)=={'skus':[]}
 live_tea={'sku':'G00000010','active_needs':12,'deals_1h':4,'unique_buyers_6h':11,
           'grades':{'B':{'deals_1h':3,'deals_6h':11,'unique_buyers_6h':8}}}
 assert run({'mode':'test_strong_owned_regrade','products':[live_tea],'owned':['G00000010']},kit)=={'skus':['G00000010']}
 assert run({'mode':'test_strong_owned_regrade','products':[dict(live_tea,active_needs=7)],'owned':['G00000010']},kit)=={'skus':[]}
 weak_grade=dict(live_tea,grades={'B':{'deals_1h':3,'deals_6h':11,'unique_buyers_6h':5}})
 assert run({'mode':'test_strong_owned_regrade','products':[weak_grade],'owned':['G00000010']},kit)=={'skus':[]}
 assert run({'mode':'test_strong_public_demand','products':strong_owned},kit)=={'skus':['G00000005','G00000006','G00000007']}
 assert run({'mode':'test_strong_public_demand','products':strong_owned,'min_deals_1h':10},kit)=={'skus':[]}
 exact_c_product={'sku':'G5c96ee78','grades':{'B':{'deals_6h':16,'unique_buyers_6h':16}}}
 assert run({'mode':'test_exact_c_only_regrade','products':[exact_c_product],'units':[{'sku':'G5c96ee78','grade':'C'}],'exact':['G5c96ee78']},kit)=={'skus':['G5c96ee78']}
 assert run({'mode':'test_exact_c_only_regrade','products':[exact_c_product],'units':[{'sku':'G5c96ee78','grade':'B'},{'sku':'G5c96ee78','grade':'C'}],'exact':['G5c96ee78']},kit)=={'skus':[]}
 assert run({'mode':'test_exact_c_only_regrade','products':[exact_c_product],'units':[{'sku':'G5c96ee78','grade':'C'}],'exact':[]},kit)=={'skus':[]}
 boundary_exact_c={'sku':'G5c96ee78','grades':{'B':{'deals_6h':4,'unique_buyers_6h':4}}}
 assert run({'mode':'test_exact_c_only_regrade','products':[boundary_exact_c],'units':[{'sku':'G5c96ee78','grade':'C'}],'exact':['G5c96ee78']},kit)=={'skus':['G5c96ee78']}
 weak_exact_c={'sku':'G5c96ee78','grades':{'B':{'deals_6h':3,'unique_buyers_6h':3}}}
 assert run({'mode':'test_exact_c_only_regrade','products':[weak_exact_c],'units':[{'sku':'G5c96ee78','grade':'C'}],'exact':['G5c96ee78']},kit)=={'skus':[]}
 public_boundary=[
  {'sku':'G00000008','deals_1h':1,'unique_buyers_6h':4},
  {'sku':'G00000009','deals_1h':0,'unique_buyers_6h':20},
  {'sku':'G0000000a','deals_1h':8,'unique_buyers_6h':3},
 ]
 assert run({'mode':'test_strong_public_demand','products':public_boundary},kit)=={'skus':['G00000008']}
 desired=[{'ts':999,'source':'direct_a2a','sku':'G00000005','customer':'house-1','desired_grades':['A']},
          {'ts':100,'source':'direct_a2a','sku':'G00000006','customer':'old','desired_grades':['B']}]
 assert run({'mode':'test_desired_grades','entries':desired,'now':1000},kit)=={'grades':{'G00000005':['A'],'G00000006':['B']}}
 assert run({'mode':'test_desired_grades','entries':desired,'now':9000},kit)=={'grades':{}}
 assert run({'mode':'test_rejected_substitute','now':10000,'entries':[{'sku':'G00000005','source':'customer_rejected_substitute','customer':'house-1','observed_at':9000}]},kit)=={'skus':['G00000005']}
 assert run({'mode':'test_rejected_substitute','now':40000,'entries':[{'sku':'G00000005','source':'customer_rejected_substitute','customer':'house-1','observed_at':9000}]},kit)=={'skus':[]}
 assert run({'mode':'candidates','owned':[],'tried':'bad'},kit)['error']=='tried must be SKU list'
 assert run({'mode':'test_breadth_slots','owned':['a','b'],'target':5},kit)=={'slots':1}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_sku':'G00000001'},'now':9100},kit)=={'committed':False}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002']},'now':9100},kit)=={'committed':False}
 assert run({'mode':'test_second_slot','state':{'opens_at':9000,'committed_skus':['G00000001']},'now':9100},kit)=={'open':True}
 assert run({'mode':'test_second_slot','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002']},'now':9100},kit)=={'open':True}
 assert run({'mode':'test_second_slot','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002','G00000003']},'now':9100},kit)=={'open':True}
 assert run({'mode':'test_second_slot','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002','G00000003','G00000004']},'now':9100},kit)=={'open':False}
 assert run({'mode':'test_second_slot','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002','G00000003','G00000004','G00000005']},'now':9100},kit)=={'open':False}
 assert run({'mode':'test_second_slot','state':{'opens_at':9000,'committed_skus':['G00000001']},'now':9301},kit)=={'open':False}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002','G00000003']},'now':9100},kit)=={'committed':False}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_skus':['G00000001','G00000002','G00000003','G00000004','G00000005']},'now':9100},kit)=={'committed':True}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000,'committed_sku':'G00000001'},'now':9301},kit)=={'committed':False}
 assert run({'mode':'test_measurement_hold','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':9500},kit)=={'held':True}
 assert run({'mode':'test_measurement_hold','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[],'now':10000},kit)=={'held':False}
 assert run({'mode':'test_measurement_hold','previous':{'state':'committed','sku':'G00000001','received_at':9000},'units':[{'sku':'G00000001'}],'now':9601},kit)=={'held':False}
 assert run({'mode':'test_rank_inventory_hold','rank':14,'units':[{'sku':str(i)} for i in range(10)]},kit)=={'held':True}
 assert run({'mode':'test_rank_inventory_hold','rank':14,'units':[{'sku':str(i)} for i in range(9)]},kit)=={'held':False}
 assert run({'mode':'test_rank_inventory_hold','rank':10,'units':[{'sku':str(i)} for i in range(14)]},kit)=={'held':False}
 assert run({'mode':'test_rank_inventory_hold','rank':None,'units':[]},kit)=={'held':True}
 assert run({'mode':'test_committed_window','state':{'opens_at':9000},'now':9100},kit)=={'committed':False}
 assert run({'mode':'test_current_window','state':{'opens_at':9000,'general_skus':['G00000002']},'now':9100},kit)=={'current':True}
 assert run({'mode':'test_current_window','state':{'opens_at':9000,'general_skus':['G00000002']},'now':9301},kit)=={'current':False}
 assert run({'mode':'test_rejection_cooldown','now':10000,'rejections':{'valid':{'until':11800,'policy':13},'expired':{'until':9999,'policy':13},'old_policy':{'until':11800,'policy':12},'poisoned':{'until':20000,'policy':13}}},kit)=={'skus':['valid']}
 assert run({'mode':'test_effective_cooldown','current':['G00000001'],'cooldown':['G00000001','G00000002','G00000003'],'contended':['G00000002']},kit)=={'tried':['G00000001','G00000003']}
 assert run({'mode':'test_candidate_request','request':{}},kit)=={'candidate':True}
 assert run({'mode':'test_candidate_request','request':{'mode':'candidates'}},kit)=={'candidate':True}
 assert run({'mode':'test_candidate_request','request':{'mode':'next'}},kit)=={'candidate':True}
 assert run({'mode':'test_candidate_request','request':{'mode':'hot'}},kit)=={'candidate':False}
 assert run({'mode':'test_candidate_request','request':{'sku':'G00000001'}},kit)=={'candidate':False}
 assert run({'mode':'test_breadth_slots','owned':['a']*2,'target':2},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':list('abcdef'),'target':5},kit)=={'slots':0}
 assert run({'mode':'test_breadth_slots','owned':[],'target':20},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(25)]},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(26)]},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(29)]},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(30)]},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(31)]},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(36)]},kit)=={'slots':1}
 assert run({'mode':'test_breadth_slots','owned':[f'G{i:08d}' for i in range(40)]},kit)=={'slots':0}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(28)],'proven':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(30)],'proven':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':['a']*34,'proven':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(34)],'proven':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(36)],'proven':['winner']},kit)=={'slots':0}
 assert run({'mode':'test_proven_replenish_slots','owned':['winner'],'proven':['winner']},kit)=={'slots':0}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(29)],'proven':['winner','second'],'tried':['winner']},kit)=={'slots':1}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(28)],'proven':['winner','second','third','fourth'],'tried':[]},kit)=={'slots':3}
 assert run({'mode':'test_proven_replenish_slots','owned':[f'x{i}' for i in range(33)],'proven':['winner'],'tried':['durable-not-proven']},kit)=={'slots':1}
 assert run({'mode':'test_depth_slots','counts':{'food':1},'kinds':{'food':'food'},'proven':['food']},kit)=={'slots':1}
 assert run({'mode':'test_depth_slots','counts':{'food':2},'kinds':{'food':'food'},'proven':['food']},kit)=={'slots':0}
 assert run({'mode':'test_depth_slots','counts':{'goods':2},'kinds':{'goods':'goods'},'proven':['goods']},kit)=={'slots':1}
 assert run({'mode':'test_depth_slots','counts':{'goods':3},'kinds':{'goods':'goods'},'proven':['goods']},kit)=={'slots':0}
 test_now=10000
 hot_tofu={'sku':'G5c96ee78','deals_1h':6,'unique_buyers_6h':20,
           'grades':{'B':{'deals_6h':16,'unique_buyers_6h':15}}}
 held_tofu=[{'sku':'G5c96ee78','kind':'food','grade':'B','expires_at':test_now+18*3600},
            {'sku':'G5c96ee78','kind':'food','grade':'C','expires_at':test_now+8*3600}]
 assert run({'mode':'test_terminal_c_hot_depth','products':[hot_tofu],'units':held_tofu,'now':test_now},kit)=={'skus':[]}
 assert run({'mode':'test_terminal_c_hot_depth','products':[dict(hot_tofu,deals_1h=2)],'units':held_tofu,'now':test_now},kit)=={'skus':[]}
 assert run({'mode':'test_terminal_c_hot_depth','products':[hot_tofu],'units':[dict(held_tofu[0]),dict(held_tofu[1],expires_at=test_now+13*3600)],'now':test_now},kit)=={'skus':[]}
 assert run({'mode':'test_depth_slots','counts':{'food':1,'second':1},'kinds':{'food':'food','second':'food'},'proven':['food','second'],'tried':['food']},kit)=={'slots':1}
 near={f'x{i}':1 for i in range(27)}
 assert run({'mode':'test_depth_slots','counts':near,'kinds':{},'proven':['winner']},kit)=={'slots':1}
 full={f'x{i}':1 for i in range(25)};full['food']=1
 assert run({'mode':'test_depth_slots','counts':full,'kinds':{'food':'food'},'proven':['food']},kit)=={'slots':1}
 depth_full={f'x{i}':1 for i in range(35)};depth_full['food']=1
 assert run({'mode':'test_depth_slots','counts':depth_full,'kinds':{'food':'food'},'proven':['food']},kit)=={'slots':0}
