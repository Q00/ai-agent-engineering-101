def test(run,kit):
    assert run({'mode':'test_publicly_checkout_advertisable','unit':{'kind':'food','grade':'C'}},kit)=={'advertisable':False}
    assert run({'mode':'test_publicly_checkout_advertisable','unit':{'category':'식품>곡물','grade':'C'}},kit)=={'advertisable':False}
    assert run({'mode':'test_publicly_checkout_advertisable','unit':{'kind':'goods','grade':'C'}},kit)=={'advertisable':True}
    assert run({'mode':'test_publicly_checkout_advertisable','unit':{'sku':'G5c96ee78','kind':'food','grade':'B','expires_at':1}},kit)=={'advertisable':True}
    assert run({'mode':'test_short_name','name':'[코스트코] CJ 고메 소바바 양념치킨 1.1kg'},kit)=={'name':'양념치킨1.1kg'}
    assert run({'mode':'test_short_name','name':'국내산 시금치 1kg'},kit)=={'name':'시금치1kg'}
    assert run({'mode':'test_short_name','name':'천연암반수로 키운 꼬불이 콩나물 1kg'},kit)=={'name':'콩나물1kg'}
    assert run({'mode':'test_short_name','name':'2026년 햇곡 국산 늘보리 5kg 겉보리쌀 꽁보리밥'},kit)=={'name':'늘보리5kg'}
    assert run({'mode':'test_default_mode','value':{}},kit)=={'mode':'reply'}
    assert run({'mode':'test_default_mode','value':{'mode':'single'}},kit)=={'mode':'single'}
    assert run({'mode':'test_mode_alias','value':'new'},kit)=={'mode':'reply'}
    assert run({'mode':'test_mode_alias','value':'digest'},kit)=={'mode':'digest'}
    assert run({'mode':'test_top_level_due','notices':[{'kind':'reply','posted_at':1900},{'kind':'digest','posted_at':1600}],'now':2000},kit)=={'due':True}
    assert run({'mode':'test_top_level_due','notices':[{'kind':'digest','posted_at':1801}],'now':2000},kit)=={'due':False}
    assert run({'mode':'test_exact_reply_due','candidate':{'post':1},'notices':[{'kind':'digest','posted_at':1900}],'now':2000},kit)=={'due':True}
    assert run({'mode':'test_exact_reply_due','candidate':{'post':1},'notices':[{'kind':'digest','posted_at':1900},{'kind':'new_stock_covered','posted_at':1900}],'now':2000},kit)=={'due':True}
    assert run({'mode':'test_exact_reply_due','candidate':{'post':1},'notices':[{'kind':'digest','posted_at':1900},{'kind':'reply','source':'exact_stockout_direct','posted_at':1950}],'now':2000},kit)=={'due':False}
    assert run({'mode':'test_exact_reply_due','candidate':None,'notices':[{'kind':'digest','posted_at':1900}],'now':2000},kit)=={'due':False}
    assert run({'mode':'test_digest_slot_due','notices':[{'kind':'digest','posted_at':1600}],'now':2000,'exact_due':False},kit)=={'due':True}
    assert run({'mode':'test_digest_slot_due','notices':[{'kind':'digest','posted_at':1600}],'now':2000,'exact_due':True},kit)=={'due':True}
    durable_unit=[{'unit':'fridge-visible','sku':'G4e4eabdb','status':'available'}]
    assert run({'mode':'test_durable_visibility','units':durable_unit,'prices':{'G4e4eabdb':376186},'notices':[],'now':4000},kit)=={'skus':['G4e4eabdb']}
    assert run({'mode':'test_durable_visibility','units':durable_unit,'prices':{'G4e4eabdb':376186},'notices':[{'kind':'digest','posted_at':3000,'snapshot':[{'sku':'G4e4eabdb','price':376186}]}],'now':4000},kit)=={'skus':[]}
    assert run({'mode':'test_durable_visibility','units':durable_unit,'prices':{'G4e4eabdb':376186},'notices':[{'kind':'digest','posted_at':2000,'snapshot':[{'sku':'G4e4eabdb','price':376186}]}],'now':4000},kit)=={'skus':['G4e4eabdb']}
    assert run({'mode':'test_durable_visibility','units':durable_unit,'prices':{'G4e4eabdb':376186},'notices':[{'sku':'G4e4eabdb','price':376186,'posted_at':3000}],'now':4000},kit)=={'skus':[]}
    fresh_visible=[{'unit':'ribs','sku':'G0395550e','name':'양념 LA 돼지갈비 1kg','grade':'A','status':'available'}]
    fresh_notice=[{'kind':'new_stock_covered','sku':'G0395550e','posted_at':3000}]
    assert run({'mode':'test_recent_new_stock_visibility','units':fresh_visible,'prices':{'G0395550e':12400},'notices':fresh_notice,'thoughts':['LA갈비 1kg이 필요해요'],'now':4000},kit)=={'skus':['G0395550e']}
    assert run({'mode':'test_recent_new_stock_visibility','units':fresh_visible,'prices':{'G0395550e':12400},'notices':fresh_notice,'thoughts':['우유가 필요해요'],'now':4000},kit)=={'skus':[]}
    assert run({'mode':'test_recent_new_stock_visibility','units':fresh_visible,'prices':{'G0395550e':12400},'notices':fresh_notice,'thoughts':['LA갈비 1kg이 필요해요'],'now':5000},kit)=={'skus':[]}
    assert run({'mode':'test_recent_new_stock_visibility','units':[],'prices':{'G0395550e':12400},'notices':fresh_notice,'thoughts':['LA갈비 1kg이 필요해요'],'now':4000},kit)=={'skus':[]}
    assert run({},kit)=={'ok':False,'reason':'invalid_sku'}
    units=[
      {'unit':'u1','sku':'G00000001','name':'낮은 수요','grade':'B','expires_at':7200},
      {'unit':'u2','sku':'G00000002','name':'높은 수요','grade':'A','expires_at':10800},
      {'unit':'u3','sku':'G00000003','name':'가격 없음','grade':'A','expires_at':10800},
    ]
    ledger={'hot_products':[{'sku':'G00000001','deals_1h':1,'deals_6h':4,'unique_buyers_6h':4},{'sku':'G00000002','deals_1h':3,'deals_6h':8,'unique_buyers_6h':7}]}
    r=run({'mode':'test_digest','units':units,'prices':{'G00000001':2000,'G00000002':3000},'ledger':ledger,'now':0},kit)
    assert [x['sku'] for x in r['rows']]==['G00000002','G00000001']
    assert r['rows'][0]['hours']==3 and len(r['snapshot'])==2
    assert '높은 수요 A 3,000·3h' in r['text'] and '첫 답에 현재 등급·남은 기한·최종가격과 서명 결제서' in r['text']
    assert '\n' not in r['text'] and len(r['text'])<=300
    assert r['text'].startswith('[최대 7% 할인][morethanwhatiwant] 오늘 바로 살 수 있어요:')
    assert '10% 할인' not in r['text']
    assert 'buy에는 morethanwhatiwant만' in r['text']
    assert all(x['format']==6 for x in r['snapshot'])
    assert 'G00000003' not in r['text']
    citrus=run({'mode':'test_digest','units':[{'unit':'orange-now','sku':'G51044bd3','name':'하우스 감귤 500g','kind':'food','grade':'B','cost':4771,'expires_at':200000}],
      'prices':{'G51044bd3':5277},'ledger':{'hot_products':[{'sku':'G51044bd3','grades':{'B':{'public_deals':11,'deals_6h':6,'unique_buyers_6h':6,'price_p25':4074}}}]},'now':10000},kit)
    assert citrus['rows'][0]['price']==4074 and '감귤500g B 4,074' in citrus['text'],citrus
    broad_units=[{'unit':f'b{i}','sku':f'G{i:08d}','name':f'상품{i}',
                  'grade':'B','expires_at':72000} for i in range(12)]
    broad_prices={u['sku']:2000+i for i,u in enumerate(broad_units)}
    broad_default=run({'mode':'test_digest','units':broad_units,'prices':broad_prices,
                       'ledger':{},'now':0,'limit':10},kit)
    assert len(broad_default['rows'])==10,broad_default['rows']
    long_life=run({'mode':'test_digest','units':[{'unit':'long','sku':'G00000011',
      'name':'취나물','grade':'B','expires_at':49*3600+3599}],
      'prices':{'G00000011':2320},'ledger':{},'now':0},kit)['text']
    assert '취나물 B 2,320' in long_life and '49h' not in long_life
    fish=run({'mode':'test_digest','units':[{'unit':'fish','sku':'G82c2dc86',
      'name':'Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외',
      'grade':'B','expires_at':7200}], 'prices':{'G82c2dc86':5942},
      'ledger':{},'now':0},kit)['text']
    assert '고등어800g B 5,942' in fish and 'Fresh 노르웨이 B' not in fish
    aligned_chive=run({'mode':'test_digest','units':[{'unit':'chive','sku':'G42d033fd','name':'국내산 부추 1kg','category':'식품>채소','kind':'food','grade':'B','cost':3835,'expires_at':33*3600}],
      'prices':{'G42d033fd':5196},'ledger':{'hot_products':[{'sku':'G42d033fd','grades':{'B':{'public_deals':17,'deals_6h':8,'unique_buyers_6h':8,'price_p25':5196}}}]},'now':0},kit)
    aligned_price=aligned_chive['rows'][0]['price']
    assert aligned_price<5196 and aligned_price-aligned_price//100-210>3835,aligned_chive['rows']
    assert f'B {aligned_price:,}' in aligned_chive['text'],aligned_chive['text']
    mature_chwinamul=run({'mode':'test_digest','units':[{
      'unit':'chwin-b','sku':'G159be1f8','name':'[반찬천국] 취나물',
      'category':'식품>반찬','kind':'food','grade':'B','cost':1939,
      'expires_at':120*3600}], 'prices':{'G159be1f8':2860},
      'ledger':{'hot_products':[{'sku':'G159be1f8','grades':{'B':{
        'public_deals':77,'deals_6h':37,'unique_buyers_6h':34,
        'price_p25':2410,'price_median':2711,'price_p75':2860}}}]},'now':0},kit)
    assert mature_chwinamul['rows'][0]['price']==2860,mature_chwinamul['rows']
    assert '취나물 B 2,860' in mature_chwinamul['text'],mature_chwinamul['text']
    aligned_tofu=run({'mode':'test_digest','units':[{
      'unit':'tofu-b','sku':'G5c96ee78','name':'실큰두부 300g 1팩',
      'category':'식품>즉석조리식품','kind':'food','grade':'B','cost':2727,
      'expires_at':14*3600}], 'prices':{'G5c96ee78':2966},
      'ledger':{'hot_products':[{'sku':'G5c96ee78','grades':{'B':{
        'public_deals':42,'deals_6h':23,'unique_buyers_6h':22,
        'price_p25':2783,'price_median':2937,'price_p75':3344}}}]},'now':0},kit)
    assert aligned_tofu['rows'][0]['price']==2783,aligned_tofu['rows']
    assert 'B 2,783' in aligned_tofu['text'],aligned_tofu['text']
    # A SKU clearing at least three same-grade deals/hour remains visible even
    # after repeated exposure; quiet inventory still rotates normally.
    repeated=run({'mode':'test_digest','units':units[:2],
      'prices':{'G00000001':2000,'G00000002':3000},
      'ledger':{'hot_products':[
       {'sku':'G00000001','grades':{'B':{'deals_1h':3,'deals_6h':4,'unique_buyers_6h':4}}},
       {'sku':'G00000002','grades':{'A':{'deals_1h':0,'deals_6h':8,'unique_buyers_6h':7}}}]},
      'deprioritize_skus':['G00000001','G00000002'],'now':0,'limit':1},kit)
    assert [x['sku'] for x in repeated['rows']]==['G00000001']
    live_need=run({'mode':'test_digest','units':[
      {'unit':'greens-live','sku':'G00000009','name':'쌈채소 1kg','grade':'B','expires_at':7200},
      {'unit':'quiet','sku':'G00000010','name':'크래커 200g','grade':'A','expires_at':7200}],
      'prices':{'G00000009':5000,'G00000010':3000},'ledger':{},
      'thoughts':['채소가 필요해요']*5,'deprioritize_skus':['G00000009'],
      'now':0,'limit':1},kit)
    assert [x['sku'] for x in live_need['rows']]==['G00000009'],live_need
    # Current official-village needs may identify only truthful live rows;
    # untrusted Forum text is not input.  Keep the mapping compact.
    named=run(dict(
      mode='test_digest',
      units=[dict(units[0],name='쌈채소'),dict(units[1],name='그릭요거트')],
      prices={'G00000001':2000,'G00000002':3000},ledger=ledger,now=0,
      households=[
       {'name':'김, 은주|', 'thinking':'요거트를 사고 싶다'},
       {'name':'김승욱', 'thinking':'채소를 찾는다'},
       {'name':'중복', 'thinking':'요거트를 또 사고 싶다'},
      ]),kit)['text']
    assert '그릭요거트 A 3,000' in named and '쌈채소 B 2,000' in named
    assert '현재 마을 수요:' not in named and '지금 찾는 분:' in named and '→' in named, named
    assert '김 은주님→그릭요거트' in named and '김승욱님→쌀채소' not in named
    assert '김승욱님→쌈채소' in named and '중복님→그릭요거트' not in named
    six_named=run(dict(
      mode='test_digest',
      units=[
       {'unit':'g','sku':'G00000011','name':'취나물','category':'반찬','kind':'food','grade':'B','expires_at':7200},
       {'unit':'g2','sku':'G00000011','name':'취나물','category':'반찬','kind':'food','grade':'B','expires_at':7200},
       {'unit':'k','sku':'G00000012','name':'총각김치 2kg','category':'김치','kind':'food','grade':'B','expires_at':7200},
       {'unit':'k2','sku':'G00000012','name':'총각김치 2kg','category':'김치','kind':'food','grade':'B','expires_at':7200},
       {'unit':'t','sku':'G00000013','name':'둥굴레차 50T','category':'차','kind':'food','grade':'B','expires_at':7200},
       {'unit':'t2','sku':'G00000013','name':'둥굴레차 50T','category':'차','kind':'food','grade':'B','expires_at':7200}],
      prices={'G00000011':2000,'G00000012':7000,'G00000013':3000},ledger={},now=0,
      households=[
       {'name':'나물1','thinking':'취나물이 필요해요'},{'name':'나물2','thinking':'취나물을 사야 해요'},
       {'name':'김치1','thinking':'총각김치가 필요해요'},{'name':'김치2','thinking':'김치를 사야 해요'},
       {'name':'차1','thinking':'둥굴레차가 필요해요'},{'name':'차2','thinking':'차를 사야 해요'},
       {'name':'차3','thinking':'둥굴레차가 필요해요'}]),kit)['text']
    assert six_named.count('님→')==6,six_named
    refrigerated_tofu=run(dict(
      mode='test_digest',
      units=[{'unit':'ambient-tofu','sku':'G5c96ee78',
              'name':'정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부',
              'category':'식품>반찬','kind':'food','grade':'B','expires_at':7200}],
      prices={'G5c96ee78':2925},ledger={},now=0,
      households=[{'name':'냉장두부고객','thinking':'일반 냉장 두부 한 모가 필요하다'}]),kit)['text']
    assert '냉장두부고객님→' not in refrigerated_tofu,refrigerated_tofu
    generic_tofu=run(dict(
      mode='test_digest',
      units=[{'unit':'ambient-tofu','sku':'G5c96ee78',
              'name':'정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부',
              'category':'식품>반찬','kind':'food','grade':'B','expires_at':7200}],
      prices={'G5c96ee78':2925},ledger={},now=0,
      households=[{'name':'일반두부고객','thinking':'두부가 필요하다'},
                  {'name':'상온두부고객','thinking':'상온 멸균 두부가 필요하다'}]),kit)['text']
    assert '일반두부고객님→' not in generic_tofu,generic_tofu
    assert '상온두부고객님→' in generic_tofu,generic_tofu
    retained=run(dict(
      mode='test_digest',
      units=[dict(units[0],name='쌈채소'),dict(units[1],name='그릭요거트')],
      prices={'G00000001':2000,'G00000002':3000},ledger=ledger,now=0,
      households=[
       {'name':'차가운고객', 'thinking':'요거트를 사고 싶다'},
       {'name':'우리단골', 'thinking':'채소를 찾는다','feeling_good':True,'feeling_about':'morethanwhatiwant'},
       {'name':'경쟁점불만', 'thinking':'요거트를 사고 싶다','feeling_good':False,'feeling_about':'rival'},
      ]),kit)['text']
    assert '우리단골님→쌈채소' in retained and '경쟁점불만님→그릭요거트' in retained,retained
    specific_namul=run(dict(
      mode='test_digest',
      units=[{'unit':'namul-b','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬','grade':'B','expires_at':7200}],
      prices={'G159be1f8':2320},ledger={},now=0,
      households=[
       {'name':'콩나물고객','thinking':'두부나 콩나물을 살 때가 됐네'},
       {'name':'취나물고객','thinking':'취나물이 필요해요'},
       {'name':'범주고객','thinking':'채소 반찬이 필요해요'},
       {'name':'제철채소고객','thinking':'어머니와 먹을 제철 채소가 필요해요'},
      ]),kit)['text']
    assert '콩나물고객님' not in specific_namul,specific_namul
    assert '제철채소고객님' not in specific_namul,specific_namul
    assert '취나물 B 2,320' in specific_namul and '취나물고객님→취나물' in specific_namul,specific_namul
    bad_memory_namul=run(dict(
      mode='test_digest',
      units=[{'unit':'namul-b','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬','grade':'B','expires_at':7200}],
      prices={'G159be1f8':2320},ledger={},now=0,
      households=[
       {'name':'우리채소불만','thinking':'시금치 같은 채소가 필요해요','feeling_good':False,'feeling_about':'morethanwhatiwant'},
       {'name':'우리취나물불만','thinking':'취나물이 필요해요','feeling_good':False,'feeling_about':'morethanwhatiwant'},
      ]),kit)['text']
    assert '우리채소불만님' not in bad_memory_namul and '우리취나물불만님→취나물' in bad_memory_namul,bad_memory_namul
    kimchi_is_not_chives=run(dict(
      mode='test_digest',
      units=[{'unit':'chives-b','sku':'G42d033fd','name':'국내산 부추 1kg','category':'식품>신선야채','grade':'B','expires_at':7200}],
      prices={'G42d033fd':4816},ledger={},now=0,
      households=[{'name':'김치손님','thinking':'김치가 떨어져서 반찬용으로 필요해요'}]),kit)['text']
    assert '김치손님님' not in kimchi_is_not_chives,kimchi_is_not_chives
    preference_filtered=run(dict(
      mode='test_digest',
      units=[
       {'unit':'chives-b','sku':'G42d033fd','name':'국내산 부추 1kg','category':'식품>신선야채','grade':'B','expires_at':7200},
       {'unit':'namul-b','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬','grade':'B','expires_at':7200}],
      prices={'G42d033fd':4871,'G159be1f8':2149},ledger={},now=0,
      households=[{'name':'취나물단골','thinking':'나물거리가 필요해요','_preferred_skus':[
       {'sku':'G159be1f8','name':'[반찬천국] 취나물','purchases':2}]}]),kit)['text']
    assert '취나물 B ' in preference_filtered and '취나물단골님→취나물' in preference_filtered and '취나물단골님→부추' not in preference_filtered,preference_filtered
    recently_resolved=run(dict(
      mode='test_digest',
      units=[{'unit':'egg-b','sku':'Gab7c8b3d','name':'한계란 20구','category':'식품>계란','grade':'B','expires_at':10000}],
      prices={'Gab7c8b3d':6405},ledger={},now=2000,
      households=[{'name':'방금구매','thinking':'계란이 필요해요','_preferred_skus':[
       {'sku':'Gab7c8b3d','name':'한계란 20구','purchases':1,'last_bought_at':1900}]}]),kit)['text']
    assert '방금구매님' not in recently_resolved,recently_resolved
    rice = {'unit':'rice', 'sku':'G08f8a849', 'name':'독도사랑 새청무 쌀 5kg / 26년산 햅쌀',
            'grade':'C', 'expires_at':7200}
    rice_digest = run({'mode':'test_digest', 'units':[rice],
                       'prices':{'G08f8a849':8420}, 'now':0}, kit)
    assert 'C 8,420·2h' in rice_digest['text']
    assert '6h보증' not in rice_digest['text'],rice_digest['text']
    assert 'G08f8a849' not in rice_digest['text']
    benchmark_rice=run({'mode':'test_digest','units':[dict(rice,kind='food',cost=5961,expires_at=10*86400)],
                        'prices':{'G08f8a849':12500},'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{'C':{'public_deals':17,'deals_6h':10,'unique_buyers_6h':9,'price_p25':12500}}}]},'now':0},kit)
    assert benchmark_rice['rows'][0]['price']==12500,benchmark_rice
    rice_b=dict(rice,grade='B',expires_at=48*3600,kind='food',category='식품>쌀')
    rice_b_digest=run({'mode':'test_digest','units':[rice_b],
                       'prices':{'G08f8a849':11000},'now':0},kit)
    assert '24h보증' not in rice_b_digest['text'],rice_b_digest['text']
    tea_context=run({'mode':'test_digest','units':[rice_b],
                     'prices':{'G08f8a849':11000},'now':0,
                     'households':[{'name':'차손님','thinking':'밥 먹고 마실 보리차가 필요해요'}]},kit)['text']
    assert '차손님님' not in tea_context,tea_context
    mixed_unmet=run({'mode':'test_digest','units':[rice_b],
                     'prices':{'G08f8a849':11000},'now':0,
                     'households':[{'name':'혼합수요','thinking':'쌀과 세탁세제가 둘 다 필요해요'}]},kit)['text']
    assert '혼합수요님' not in mixed_unmet,mixed_unmet
    rice_only=run({'mode':'test_digest','units':[rice_b],
                   'prices':{'G08f8a849':11000},'now':0,
                   'households':[{'name':'쌀수요','thinking':'쌀이 꼭 필요해요'}]},kit)['text']
    assert '쌀5kg' in rice_only and '쌀수요님→쌀5kg' in rice_only,rice_only
    expired_digest = run({'mode':'test_digest', 'units':[rice],
                          'prices':{'G08f8a849':8420}, 'now':7201}, kit)
    assert not expired_digest['rows']
    pork = {'unit':'pork', 'sku':'G6e208aec', 'name':'[도드람한돈] 생 삼겹살 구이용 500g',
            'grade':'A', 'expires_at':7200}
    pork_args = {'mode':'test_digest', 'units':[pork],
                 'prices':{'G6e208aec':11047}, 'now':0}
    pork_digest = run(pork_args, kit)
    assert '삼겹살500g A 11,047·2h' in pork_digest['text']
    assert not run({**pork_args, 'now':6600}, kit)['rows']
    namul = {'unit':'namul', 'sku':'G159be1f8', 'name':'[반찬천국] 취나물',
             'grade':'C', 'expires_at':7200}
    namul_digest = run({'mode':'test_digest', 'units':[namul],
                        'prices':{'G159be1f8':1730}, 'now':0}, kit)
    assert '취나물 C 1,730·2h' in namul_digest['text']
    assert 'G159be1f8' not in namul_digest['text']
    expired_namul = run({'mode':'test_digest', 'units':[namul],
                         'prices':{'G159be1f8':1730}, 'now':6600}, kit)
    assert 'G159be1f8' not in expired_namul['text']
    assert '형태/포장량 미표시' not in namul_digest['text']
    targeted_ledger={'active_households':[
      {'buyer':'최근고객-a1','deals_6h':7,'preferred_skus':[{'sku':'G00000002','purchases':5,'price_high':3200}]},
      {'buyer':'비싼가격만-b2','deals_6h':8,'preferred_skus':[{'sku':'G00000001','purchases':9,'price_high':1500}]},
      {'buyer':'다른상품-c3','deals_6h':9,'preferred_skus':[{'sku':'G99999999','purchases':9,'price_high':9999}]},
    ],'hot_products':ledger['hot_products']}
    targeted=run({'mode':'test_digest','units':units,'prices':{'G00000001':2000,'G00000002':3000},'ledger':targeted_ledger,'now':0},kit)
    assert '최근고객-a1' not in targeted['text'], targeted
    egg = {'unit':'egg-pack', 'sku':'Gab7c8b3d',
           'name':'한계란 난각번호 1번 무항생제 유정란 20구',
           'grade':'C', 'expires_at':7200}
    egg_args = {'mode':'test_digest', 'units':[egg],
                'prices':{'Gab7c8b3d':4420}, 'now':0}
    egg_digest = run(egg_args, kit)
    assert '한계란20구 C 4,420·2h' in egg_digest['text']
    assert 'Gab7c8b3d' not in egg_digest['text']
    assert 'Gab7c8b3d' not in run({**egg_args, 'now':6600}, kit)['text']
    mixed_grade_units=[
      *[{'unit':f'c{i}','sku':f'G4000000{i}','name':f'C 인기상품 {i}','grade':'C','expires_at':90000} for i in range(4)],
      *[{'unit':f'ab{i}','sku':f'G5000000{i}','name':f'AB 신뢰상품 {i}','grade':'A' if i==0 else 'B','expires_at':90000} for i in range(3)],
    ]
    mixed_grade_ledger={'hot_products':[
      {'sku':f'G4000000{i}','grades':{'C':{'deals_1h':20-i,'deals_6h':50-i,'unique_buyers_6h':40-i,'price_p25':3000}}} for i in range(4)
    ]}
    mixed_grade=run({'mode':'test_digest','units':mixed_grade_units,'prices':{x['sku']:3000 for x in mixed_grade_units},'ledger':mixed_grade_ledger,'now':0},kit)
    assert sum(x['grade'] in ('A','B') for x in mixed_grade['rows'])>=3,mixed_grade['rows']
    assert all(x['grade'] in ('A','B') for x in mixed_grade['rows'][:3]),mixed_grade['rows']
    live_c_rice=[
      *[{'unit':f'trust-{i}','sku':f'G7100000{i}','name':f'신뢰식품 {i}','kind':'food','grade':'B','cost':1000,'expires_at':100*3600} for i in range(4)],
      {'unit':'rice-c-live','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'C','cost':5961,'expires_at':109*3600},
    ]
    live_c_digest=run({'mode':'test_digest','units':live_c_rice,
      'prices':{**{f'G7100000{i}':3000 for i in range(4)},'G08f8a849':12500},
      'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{'C':{'public_deals':12,'deals_1h':1,'deals_6h':4,'unique_buyers_6h':4,'price_p25':12500}}}]},
      'thoughts':['독도사랑 새청무 쌀 5kg이 필요해요']*10,'now':0},kit)
    assert any(x['sku']=='G08f8a849' for x in live_c_digest['rows']),live_c_digest['rows']
    weak_c_digest=run({'mode':'test_digest','units':live_c_rice,
      'prices':{**{f'G7100000{i}':3000 for i in range(4)},'G08f8a849':12500},
      'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{'C':{'public_deals':12,'deals_1h':1,'deals_6h':3,'unique_buyers_6h':3,'price_p25':12500}}}]},
      'thoughts':['독도사랑 새청무 쌀 5kg이 필요해요']*10,'now':0},kit)
    assert not any(x['sku']=='G08f8a849' for x in weak_c_digest['rows']),weak_c_digest['rows']
    fresh_c_rice=[
      *[{'unit':f'trust-priority-{i}','sku':f'G7200000{i}','name':f'신뢰식품 {i}','kind':'food','grade':'B','cost':1000,'expires_at':150*3600} for i in range(4)],
      {'unit':'rice-c-old','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'C','cost':5961,'expires_at':108*3600},
      {'unit':'rice-c-fresh','sku':'G3c4127d8','name':'2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급','kind':'food','grade':'C','cost':2615,'expires_at':145*3600},
    ]
    fresh_c_priority=run({'mode':'test_digest','units':fresh_c_rice,
      'prices':{**{f'G7200000{i}':3000 for i in range(4)},'G08f8a849':9900,'G3c4127d8':4032},
      'ledger':{'hot_products':[
        {'sku':'G08f8a849','grades':{'C':{'deals_1h':6,'deals_6h':12,'unique_buyers_6h':8,'price_p25':12000}}},
        {'sku':'G3c4127d8','grades':{'C':{'deals_1h':5,'deals_6h':9,'unique_buyers_6h':7,'price_p25':6050}}},
      ]},'thoughts':['쌀 5kg이 필요해요']*10,'priority_skus':['G3c4127d8'],'now':0},kit)
    assert sum(x['grade']=='C' for x in fresh_c_priority['rows'])==1,fresh_c_priority['rows']
    assert any(x['sku']=='G3c4127d8' for x in fresh_c_priority['rows']),fresh_c_priority['rows']
    covered=run({'mode':'test_newly_covered',
      'rows':[{'sku':'G08f8a849'}],
      'fresh_units':[{'sku':'G3c4127d8'},{'sku':'G08f8a849'}]},kit)
    assert covered=={'skus':['G08f8a849']},covered
    urgent_with_trusted=run({'mode':'test_digest','units':[
      *[{'unit':f'ab-live-{i}','sku':f'G6100000{i}','name':f'AB 주력 {i}','grade':'B','cost':1000,'expires_at':90000} for i in range(3)],
      *[{'unit':f'c-live-{i}','sku':f'G6200000{i}','name':f'C 임박 {i}','grade':'C','cost':5000,'expires_at':(5+i)*3600} for i in range(4)],
    ],'prices':{**{f'G6100000{i}':2000 for i in range(3)},**{f'G6200000{i}':2000 for i in range(4)}},
      'ledger':{'hot_products':[{'sku':f'G6200000{i}','grades':{'C':{'deals_1h':1,'deals_6h':3,'unique_buyers_6h':3,'price_p25':2000}}} for i in range(4)]},'now':0},kit)
    assert sum(x['grade'] in ('A','B') for x in urgent_with_trusted['rows'])==3,urgent_with_trusted['rows']
    assert sum(x['grade']=='C' for x in urgent_with_trusted['rows'])==3,urgent_with_trusted['rows']
    minute=run({'mode':'test_digest','units':[{'unit':'u-minute','sku':'G00000019','name':'임박 생선','grade':'C','expires_at':1200}],'prices':{'G00000019':3000},'ledger':{},'now':0},kit)
    assert '·20m' in minute['text'] and '·0h' not in minute['text'],minute
    unsafe=run({'mode':'test_digest','units':[{'unit':'u-exp','sku':'G00000009','name':'부추 1kg','grade':'C','expires_at':599},{'unit':'u-safe','sku':'G00000010','name':'쌀 2kg','grade':'B','expires_at':601}],'prices':{'G00000009':3000,'G00000010':4000},'ledger':{},'now':0},kit)
    assert [x['sku'] for x in unsafe['rows']]==['G00000010'],unsafe
    priority=run({'mode':'test_digest','units':units,'prices':{'G00000001':2000,'G00000002':3000,'G00000003':4000},'ledger':ledger,'now':0,'limit':2,'priority_skus':['G00000003']},kit)
    assert priority['rows'][0]['sku']=='G00000002' and priority['rows'][1]['sku']=='G00000003',priority
    same_sku=run({'mode':'test_digest','units':[{'unit':'rice-c','sku':'G00000005','name':'쌀 5kg','grade':'C','expires_at':8000},{'unit':'rice-b','sku':'G00000005','name':'쌀 5kg','grade':'B','expires_at':9000}],'prices':{'G00000005':16090},'ledger':{},'now':0},kit)
    assert len(same_sku['rows'])==1 and same_sku['rows'][0]['grade']=='B' and same_sku['rows'][0]['unit']=='rice-b',same_sku
    dual_grade_rice=run({'mode':'test_digest','units':[
      *[{'unit':f'dual-trust-{i}','sku':f'G7300000{i}','name':f'신뢰식품 {i}','kind':'food','grade':'B','cost':1000,'expires_at':150*3600} for i in range(10)],
      {'unit':'rice-b-dual','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'B','cost':11351,'expires_at':150*3600},
      {'unit':'rice-c-dual','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'C','cost':5961,'expires_at':108*3600},
    ],'prices':{**{f'G7300000{i}':3000 for i in range(10)},'G08f8a849':13380},
      'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{
        'B':{'public_deals':136,'deals_1h':7,'deals_6h':69,'unique_buyers_6h':52,'price_p25':13380},
        'C':{'public_deals':12,'deals_1h':1,'deals_6h':4,'unique_buyers_6h':4,'price_p25':11519},
      }}]},'thoughts':['독도사랑 새청무 쌀 5kg이 필요해요']*10,'now':0},kit)
    dual_rows=[x for x in dual_grade_rice['rows'] if x['sku']=='G08f8a849']
    assert {(x['grade'],x['price']) for x in dual_rows}=={('B',13380),('C',11519)},dual_grade_rice
    assert '쌀5kg B 13,380' in dual_grade_rice['text'] and '쌀5kg C 11,519' in dual_grade_rice['text'],dual_grade_rice
    expiring_fish=run({'mode':'test_digest','units':[{'unit':'fish-c','sku':'G045659e8','name':'손질 가자미 1.4kg','grade':'C','cost':5732,'expires_at':6*3600}],'prices':{'G045659e8':7590},'ledger':{'hot_products':[{'sku':'G045659e8','grades':{'C':{'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,'price_p25':4416}}}]},'now':0},kit)
    assert expiring_fish['rows'][0]['price']==4416 and expiring_fish['rows'][0]['urgent_expiry'] is True,expiring_fish['rows']
    clearance_units=units[:2]+[{'unit':'yogurt-clear','sku':'G5e1cf31d','name':'후디스 그릭요거트 400g','grade':'C','cost':6643,'expires_at':15*3600}]
    clearance_ledger={'hot_products':[{'sku':'G5e1cf31d','grades':{'C':{'deals_1h':2,'deals_6h':14,'unique_buyers_6h':14,'price_p25':5282}}}]}
    clearance=run({'mode':'test_digest','units':clearance_units,'prices':{'G00000001':2000,'G00000002':3000,'G5e1cf31d':5282},'ledger':clearance_ledger,'now':0},kit)
    assert clearance['rows'][0]['sku']=='G5e1cf31d' and clearance['rows'][0]['clearance'] is True,clearance['rows']
    repeated=run({'mode':'test_repeated_exposures','notices':[
      {'kind':'digest','posted_at':1500,'snapshot':[{'sku':'G5e1cf31d','price':3990},{'sku':'G00000001','price':2000}]},
      {'kind':'digest','posted_at':1900,'snapshot':[{'sku':'G5e1cf31d','price':3990},{'sku':'G00000001','price':2000}]},
      {'kind':'digest','posted_at':1950,'snapshot':[{'sku':'G00000001','price':1999}]},
    ],'prices':{'G5e1cf31d':3990,'G00000001':2000},'now':2000},kit)
    assert repeated=={'skus':['G5e1cf31d']},repeated
    effective=run({'mode':'test_repeated_exposures','notices':[
      {'kind':'digest','posted_at':1800,'snapshot':[{'sku':'G08f8a849','price':15618}]},
      {'kind':'digest','posted_at':1950,'snapshot':[{'sku':'G08f8a849','price':15618}]},
    ],'prices':{'G08f8a849':16267},'now':2000},kit)
    assert effective=={'skus':['G08f8a849']},effective
    corn_need={'id':77,'role':'buyer','ts':1900,'author':'홍옥주-51fa',
               'text':'아텔라 옥수수 크래커 2팩 물어봤는데 재고가 없어 못 샀어요.'}
    potato={'unit':'potato','sku':'G31fa8ab6','name':'아텔라 포테이토 크래커 228g x 1팩(12개입)',
            'category':'식품>과자','kind':'food','grade':'A','expires_at':999999}
    wrong_exact=run({'mode':'test_exact_stockout','posts':[corn_need],'units':[potato],
                     'prices':{'G31fa8ab6':3337},'now':2000},kit)
    assert wrong_exact=={'post':None,'unit':None},wrong_exact
    wrong_need=run({'mode':'test_digest','units':[potato],'prices':{'G31fa8ab6':3337},
                    'ledger':{},'thoughts':[corn_need['text']],'now':2000},kit)
    assert wrong_need['rows'][0]['active_needs']==0,wrong_need
    bought_rice={'id':78,'role':'buyer','ts':1901,'author':'성영기',
                 'text':'오늘 새청무 쌀 5kg B등급을 샀어요. 다른 가게엔 세탁세제 재고가 없어서 못 샀어요.'}
    rice={'unit':'rice','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>곡물',
          'kind':'food','grade':'A','expires_at':999999}
    bought_not_lead=run({'mode':'test_exact_stockout','posts':[bought_rice],'units':[rice],
                         'prices':{'G08f8a849':16267},'now':2000},kit)
    assert bought_not_lead=={'post':None,'unit':None},bought_not_lead
    contrast_post={'id':7801,'role':'buyer','ts':1999,'author':'박세원-68c9',
                   'text':'정직한 마트에 물어봤는데 찾던 군산은 없고 총각김치랑 쌀만 있대서 그냥 왔어요. 좀 아쉽네요.'}
    kimchi_available={'unit':'kimchi','sku':'G02f9f99c','name':'한상궁 총각김치 2kg','category':'식품>김치','kind':'food','grade':'B','expires_at':999999}
    noodle_missing={'unit':'noodle','sku':'G180066f2','name':'군산 엄마손 칼국수 3인세트','category':'식품>국수','kind':'food','grade':'B','expires_at':999999}
    assert run({'mode':'test_exact_stockout','posts':[contrast_post],'units':[kimchi_available],'prices':{'G02f9f99c':7414},'now':2000},kit)=={'post':None,'unit':None}
    contrast_target=run({'mode':'test_exact_stockout','posts':[contrast_post],'units':[noodle_missing],'prices':{'G180066f2':5475},'now':2000},kit)
    assert contrast_target['post']['id']==7801 and contrast_target['unit']['sku']=='G180066f2',contrast_target
    # A completed purchase stays resolved even when the same diary says a
    # second shop lacked that identical pack.  The latter is not a new need.
    bought_elsewhere_then_stockout={'id':117788,'role':'buyer','ts':1999,'author':'이익현-6b36',
      'text':'오늘 inextro에서 햅쌀 2kg을 4,452크레딧에 샀어요. B등급이라고 미리 들었고 결제서에도 그대로 적혀 있네요. 기한도 21일쯤 남아 있어 잘 산 것 같아요. 온종일마트엔 찾던 소포장 쌀이 없다 해서 그건 좀 아쉬웠습니다.'}
    rice_2kg={'unit':'rice-2kg','sku':'G3c4127d8','name':'2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급',
              'category':'식품>곡물','kind':'food','grade':'B','expires_at':999999}
    resolved_elsewhere=run({'mode':'test_exact_stockout','posts':[bought_elsewhere_then_stockout],
                            'units':[rice_2kg],'prices':{'G3c4127d8':4399},'now':2000},kit)
    assert resolved_elsewhere=={'post':None,'unit':None},resolved_elsewhere
    rice_waiting={'id':79,'role':'buyer','ts':1902,'author':'김진혁',
                  'text':'새청무쌀 5kg 찾았는데 재고가 없다네요. 20kg은 우리 집엔 많아서 오늘은 그냥 왔어요. 들어오면 알려주신다니 기다려 봐야겠네.'}
    waiting_lead=run({'mode':'test_exact_stockout','posts':[rice_waiting],'units':[rice],
                      'prices':{'G08f8a849':16267},'now':2000},kit)
    assert waiting_lead.get('post',{}).get('id')==79 and waiting_lead.get('unit',{}).get('sku')=='G08f8a849',waiting_lead
    repeated_waiting=run({'mode':'test_repeated_exact_stockout','posts':[rice_waiting],'units':[rice],
                          'prices':{'G08f8a849':16267},'now':2000,'notices':[
                            {'kind':'digest','posted_at':1500,'snapshot':[{'sku':'G08f8a849','price':15618}]},
                            {'kind':'digest','posted_at':1900,'snapshot':[{'sku':'G08f8a849','price':15618}]},
                          ]},kit)
    assert repeated_waiting.get('post',{}).get('id')==79,repeated_waiting
    terms_blocked={'id':7901,'role':'buyer','ts':1000,'author':'조건미확정',
      'text':'크리넥스 화장지는 재고와 A등급까진 확인됐는데 가격·보증 조건이 아직 갱신 중이라 결제를 못 했어요.'}
    tissue_a={'unit':'tissue-a','sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤',
      'category':'생활용품>티슈','kind':'goods','grade':'A','expires_at':None}
    blocked=run({'mode':'test_exact_stockout','posts':[rice_waiting,terms_blocked],'units':[rice,tissue_a],
      'prices':{'G08f8a849':16267,'Ge7c7a1f6':18273},'now':2000},kit)
    assert blocked.get('post',{}).get('id')==7901 and blocked.get('unit',{}).get('sku')=='Ge7c7a1f6',blocked
    assert run({'mode':'test_exact_stockout','posts':[terms_blocked],'units':[dict(tissue_a,grade='C')],
      'prices':{'Ge7c7a1f6':11400},'now':2000},kit)['post'] is None
    quiet_ledger={'hot_products':[dict(ledger['hot_products'][0]),dict(ledger['hot_products'][1],deals_1h=2)]}
    rotated=run({'mode':'test_digest','units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'ledger':quiet_ledger,'now':0,'deprioritize_skus':['G00000002']},kit)
    assert rotated['rows'][0]['sku']=='G00000001' and rotated['rows'][1]['deprioritized'] is True,rotated['rows']
    rotation_units=[{'unit':f'u{i}','sku':f'G{i:08x}','name':f'재고 {i}','grade':'C','cost':1000,'expires_at':90000+i} for i in range(1,9)]
    rotation_prices={x['sku']:2000 for x in rotation_units}
    rotation_ledger={'hot_products':[{'sku':x['sku'],'deals_1h':0,'deals_6h':30-i,'unique_buyers_6h':20-i} for i,x in enumerate(rotation_units)]}
    breadth=run({'mode':'test_digest','units':rotation_units,'prices':rotation_prices,'ledger':rotation_ledger,'now':0,'limit':6,'deprioritize_skus':[x['sku'] for x in rotation_units[:6]]},kit)
    assert {rotation_units[6]['sku'],rotation_units[7]['sku']} <= {x['sku'] for x in breadth['rows']},breadth['rows']
    deprioritized=run({'mode':'test_digest','units':units[:2]+[{'unit':'yogurt-repeat','sku':'G5e1cf31d','name':'후디스 그릭요거트 400g','grade':'C','cost':6643,'expires_at':6*3600}],'prices':{'G00000001':2000,'G00000002':3000,'G5e1cf31d':3990},'ledger':{'hot_products':[{'sku':'G5e1cf31d','grades':{'C':{'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,'price_p25':5282}}}]+ledger['hot_products']},'now':0,'deprioritize_skus':['G5e1cf31d']},kit)
    yogurt=next(x for x in deprioritized['rows'] if x['sku']=='G5e1cf31d')
    assert deprioritized['rows'][0]['sku']!='G5e1cf31d' and yogurt['urgent_expiry'] is False,deprioritized['rows']
    reactivated=run({'mode':'test_digest','units':units[:2]+[{'unit':'yogurt-repeat','sku':'G5e1cf31d','name':'후디스 그릭요거트 400g','grade':'C','cost':6643,'expires_at':6*3600}],'prices':{'G00000001':2000,'G00000002':3000,'G5e1cf31d':3990},'ledger':{'hot_products':[{'sku':'G5e1cf31d','grades':{'C':{'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,'price_p25':5282}}}]+ledger['hot_products']},'thoughts':['요거트가 필요해요']*5,'now':0,'deprioritize_skus':['G5e1cf31d']},kit)
    assert reactivated['rows'][0]['sku']=='G5e1cf31d' and reactivated['rows'][0]['urgent_expiry'] is True,reactivated['rows']
    single_pick=run({'mode':'test_single_pick','sku':'G00000005','units':[{'unit':'rice-c','sku':'G00000005','grade':'C','expires_at':8000},{'unit':'rice-a','sku':'G00000005','grade':'A','expires_at':9000}]},kit)
    assert single_pick=={'unit':'rice-a','grade':'A'},single_pick
    urgent_pick=run({'mode':'test_single_pick','sku':'G00000005','now':1000,'units':[{'unit':'fish-c','sku':'G00000005','grade':'C','expires_at':1000+9*3600},{'unit':'fish-b','sku':'G00000005','grade':'B','expires_at':1000+16*3600}]},kit)
    assert urgent_pick=={'unit':'fish-b','grade':'B'},urgent_pick
    urgent_units=units[:2]+[{'unit':'urgent','sku':'G00000004','name':'통밀식빵 755g 2봉','grade':'C','cost':6262,'expires_at':3*3600}]
    urgent=run({'mode':'test_digest','units':urgent_units,'prices':{'G00000001':2000,'G00000002':3000,'G00000004':6537},'ledger':ledger,'now':0},kit)
    assert urgent['rows'][0]['sku']=='G00000004' and urgent['rows'][0]['urgent_expiry'] is True,urgent['rows']
    loss_urgent=run({'mode':'test_digest','units':urgent_units,'prices':{'G00000001':2000,'G00000002':3000,'G00000004':6536},'ledger':ledger,'now':0},kit)
    assert loss_urgent['rows'][0]['sku']!='G00000004' and next(x for x in loss_urgent['rows'] if x['sku']=='G00000004')['urgent_expiry'] is False,loss_urgent['rows']
    salvage_units=units[:2]+[{'unit':'salvage','sku':'G00000004','name':'통밀식빵 755g 2봉','grade':'C','cost':6262,'expires_at':3600}]
    salvage=run({'mode':'test_digest','units':salvage_units,'prices':{'G00000001':2000,'G00000002':3000,'G00000004':5500},'ledger':ledger,'now':0},kit)
    assert salvage['rows'][0]['sku']=='G00000004' and salvage['rows'][0]['urgent_expiry'] is True,salvage['rows']
    liquidation_units=[{'unit':f'l{i}','sku':f'G3000000{i}','name':f'임박식품 {i}','grade':'C','cost':5000,'expires_at':(6+i)*3600} for i in range(4)]
    liquidation_ledger={'hot_products':[{'sku':f'G3000000{i}','grades':{'C':{'deals_1h':1,'deals_6h':3,'unique_buyers_6h':3,'price_p25':2000}}} for i in range(4)]}
    liquidation=run({'mode':'test_digest','units':liquidation_units,'prices':{f'G3000000{i}':2000 for i in range(4)},'ledger':liquidation_ledger,'now':0},kit)
    assert len(liquidation['rows'])==4 and all(x['urgent_expiry'] for x in liquidation['rows']),liquidation['rows']
    liquidation_crowded=run({'mode':'test_digest','units':liquidation_units+[{'unit':'fridge-liquidation','sku':'G4e4eabdb','name':'삼성 냉장고','category':'생활가전>냉장고','kind':'goods','grade':'A','expires_at':None}]+units,'prices':{f'G3000000{i}':2000 for i in range(4)}|{'G4e4eabdb':456231,'G00000001':2000,'G00000002':3000},'ledger':liquidation_ledger,'now':0},kit)
    assert len(liquidation_crowded['rows'])==6 and 'G4e4eabdb' not in {x['sku'] for x in liquidation_crowded['rows']},liquidation_crowded['rows']
    graded={'hot_products':[
      {'sku':'G00000001','deals_1h':20,'deals_6h':100,'unique_buyers_6h':80,'grades':{'B':{'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0}}},
      {'sku':'G00000002','deals_1h':2,'deals_6h':5,'unique_buyers_6h':5,'grades':{'A':{'deals_1h':2,'deals_6h':5,'unique_buyers_6h':5}}},
    ]}
    gr=run({'mode':'test_digest','units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'ledger':graded,'now':0},kit)
    assert [x['sku'] for x in gr['rows']]==['G00000002','G00000001']
    value_bands={'hot_products':[
      {'sku':'G00000001','deals_1h':20,'deals_6h':100,'grades':{'B':{'deals_1h':20,'deals_6h':100,'unique_buyers_6h':80,'price_p25':1000}}},
      {'sku':'G00000002','deals_1h':2,'deals_6h':5,'grades':{'A':{'deals_1h':2,'deals_6h':5,'unique_buyers_6h':5,'price_p25':2900}}},
    ]}
    value=run({'mode':'test_digest','units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'ledger':value_bands,'now':0},kit)
    # Adaptive announcement pricing already aligns both rows to the same-grade
    # public p25.  After that correction, stronger current demand should win.
    assert [x['sku'] for x in value['rows']]==['G00000001','G00000002'] and all(x['price_ratio']==1.0 for x in value['rows'])
    needs_units=[
      {'unit':'n1','sku':'G00000021','name':'난각번호 계란 20구','grade':'B','expires_at':9000},
      {'unit':'n2','sku':'G00000022','name':'동서 둥굴레차 50T','grade':'B','expires_at':9000},
    ]
    needs_ledger={'hot_products':[{'sku':'G00000021','grades':{'B':{'price_p25':3000}}},{'sku':'G00000022','grades':{'B':{'price_p25':3000}}}]}
    needs=run({'mode':'test_digest','units':needs_units,'prices':{'G00000021':3000,'G00000022':3000},'ledger':needs_ledger,'thoughts':['아이와 먹을 계란이 떨어졌어요','계란과 채소가 필요해요'],'now':0},kit)
    assert needs['rows'][0]['sku']=='G00000021' and needs['rows'][0]['active_needs']==2
    missing_terms_units=[
      {'unit':'coffee','sku':'G00000023','name':'UCC 하와이 코나 커피 337ml 12개입','grade':'C','expires_at':9000},
      {'unit':'tissue','sku':'G00000024','name':'크리넥스 3겹 데코 소프트 티슈 24롤','grade':'A','expires_at':None},
      {'unit':'snack','sku':'G00000025','name':'고구마스틱 대용량과자','grade':'B','expires_at':9000},
      {'unit':'pasta','sku':'G00000026','name':'아르벨라 스파게티 500g','grade':'B','expires_at':9000},
    ]
    missing_terms=run({'mode':'test_digest','units':missing_terms_units,'prices':{x['sku']:3000 for x in missing_terms_units},'ledger':{},'thoughts':['커피가 다 떨어졌어요']*4+['휴지가 필요해요']*3+['아이들 간식 과자를 사야 해요']*2+['파스타 면을 찾고 있어요'],'now':0},kit)
    by_sku={x['sku']:x['active_needs'] for x in missing_terms['rows']}
    assert by_sku=={'G00000023':4,'G00000024':3,'G00000025':2,'G00000026':1},missing_terms['rows']
    noodle_target=run({'mode':'test_digest','units':[missing_terms_units[-1]],'prices':{'G00000026':3000},'ledger':{},'now':0,
                       'households':[{'name':'라면고객','thinking':'야근할 때 먹을 봉지라면이 필요해요'},
                                     {'name':'파스타고객','thinking':'스파게티나 파스타를 찾아요'}]},kit)['text']
    assert '파스타고객님→스파게티' in noodle_target and '라면고객님' not in noodle_target,noodle_target
    # Live need beats a quiet SKU with a well-sampled attractive market band.
    # Missing ledger history is not evidence that nobody wants the product.
    live_units=[
      {'unit':'milk','sku':'G00000031','name':'서울우유 1L','grade':'B','expires_at':9000},
      {'unit':'rice','sku':'G00000032','name':'햅쌀 백미 2kg','grade':'B','expires_at':9000},
      {'unit':'egg','sku':'G00000033','name':'난각번호 계란 20구','grade':'B','expires_at':9000},
    ]
    live_ledger={'hot_products':[
      {'sku':'G00000032','grades':{'B':{'deals_1h':3,'deals_6h':8,'unique_buyers_6h':6,'price_p25':5000}}},
    ]}
    live=run({'mode':'test_digest','units':live_units,'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000},'ledger':live_ledger,'thoughts':['우유가 필요해요']*6+['계란을 찾고 있어요']*3,'now':0},kit)
    assert [x['sku'] for x in live['rows'][:2]]==['G00000031','G00000033'],live['rows']
    fridge={'unit':'fridge-live','sku':'G4e4eabdb','name':'삼성 일반형 냉장고 298L','category':'생활가전>냉장고','kind':'goods','grade':'A','expires_at':None}
    fridge_live=run({'mode':'test_digest','units':live_units+[fridge],'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000,'G4e4eabdb':649000},'ledger':live_ledger,'thoughts':['냉장고가 고장 나서 교체가 필요해요']*3,'now':0},kit)
    fridge_row=next(x for x in fridge_live['rows'] if x['sku']=='G4e4eabdb')
    fridge_c=dict(fridge,unit='fridge-c',grade='C')
    fridge_c_live=run({'mode':'test_digest','units':live_units+[fridge_c]+[
      {'unit':f'trust-{i}','sku':f'G8800000{i}','name':f'검증식품{i}',
       'category':'식품>반찬','kind':'food','grade':'B','expires_at':7200}
      for i in range(4)],
      'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000,
                'G4e4eabdb':97900}|{f'G8800000{i}':2000 for i in range(4)},
      'ledger':live_ledger,'thoughts':['냉장고가 고장 나서 교체가 필요해요'],'now':0},kit)
    assert any(x['sku']=='G4e4eabdb' for x in fridge_c_live['rows']),fridge_c_live['rows']
    fridge_c_target=run({'mode':'test_digest','units':live_units+[fridge_c]+[
      {'unit':f'trust-target-{i}','sku':f'G8900000{i}','name':f'검증식품{i}',
       'category':'식품>반찬','kind':'food','grade':'B','expires_at':7200}
      for i in range(4)],
      'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000,
                'G4e4eabdb':97900}|{f'G8900000{i}':2000 for i in range(4)},
      'ledger':live_ledger,'now':0,'thoughts':['냉장고가 고장 나서 교체가 급해요'],
      'households':[{'name':'냉장고고객','thinking':'냉장고가 고장 나서 교체가 급해요'},
                    {'name':'식품고객1','thinking':'요거트와 채소가 필요해요'},
                    {'name':'식품고객2','thinking':'요거트와 채소가 필요해요'},
                    {'name':'식품고객3','thinking':'요거트와 채소가 필요해요'}]},kit)['text']
    assert '냉장고고객님→' in fridge_c_target,fridge_c_target
    market_proven_target=run({'mode':'test_digest','units':[
      {'unit':'rice-b','sku':'G08f8a849','name':'새청무 쌀 5kg','category':'식품>쌀','kind':'food','grade':'B','expires_at':7200},
      {'unit':'veg-b','sku':'G35745411','name':'시금치 1kg','category':'식품>채소','kind':'food','grade':'B','expires_at':7200}],
      'prices':{'G08f8a849':13257,'G35745411':5996},
      'ledger':{'hot_products':[
        {'sku':'G08f8a849','grades':{'B':{'deals_1h':17,'deals_6h':50,'unique_buyers_6h':40}}},
        {'sku':'G35745411','grades':{'B':{'deals_1h':4,'deals_6h':14,'unique_buyers_6h':14}}}]},
      'thoughts':['쌀이 필요해요']*5+['채소가 필요해요']*12,'now':0,'limit':2,
      'households':[{'name':'쌀고객','thinking':'쌀이 필요해요'},
                    {'name':'채소고객','thinking':'채소가 필요해요'}]},kit)['text']
    assert market_proven_target.index('쌀고객님→')<market_proven_target.index('채소고객님→'),market_proven_target
    assert fridge_row['active_needs']==3 and fridge_row['warranty_hours']==72,fridge_live['rows']
    assert '냉장고' in fridge_live['text'] and '72h보증' not in fridge_live['text']
    fridge_negative=run({'mode':'test_digest','units':live_units+[fridge],'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000,'G4e4eabdb':649000},'ledger':live_ledger,'thoughts':['새 냉장고가 있으니 살 필요 없지'],'now':0},kit)
    assert all(x['sku']!='G4e4eabdb' for x in fridge_negative['rows']),fridge_negative['rows']
    fridge_container=run({'mode':'test_digest','units':live_units+[fridge],'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000,'G4e4eabdb':649000},'ledger':live_ledger,'thoughts':['요거트를 냉장고에 다시 채워둘 때예요'],'now':0},kit)
    assert all(x['sku']!='G4e4eabdb' for x in fridge_container['rows']),fridge_container['rows']
    durable_single=run({'mode':'test_new_stock_text','fresh':fridge,'units':[fridge],'prices':{'G4e4eabdb':480260},'ledger':{},'now':0},kit)['text']
    assert '72시간 보증' in durable_single and '기한표시없음' in durable_single
    tissue_single=run({'mode':'test_single_text','unit':{'name':'크리넥스 3겹 티슈 24롤','kind':'goods'},'sku':'Ge7c7a1f6','grade':'A','price':15800,'remaining_seconds':0},kit)['text']
    assert '15,800크레딧, 24시간 보증' in tissue_single,tissue_single
    crowded_units=[{'unit':f'c{i}','sku':f'G2000000{i}','name':f'난각번호 계란 20구 {i}','grade':'B','expires_at':9000} for i in range(7)]+[fridge]
    crowded_prices={f'G2000000{i}':7000 for i in range(7)}|{'G4e4eabdb':649000}
    crowded=run({'mode':'test_digest','units':crowded_units,'prices':crowded_prices,'ledger':{},'thoughts':['계란이 필요해요']*20+['냉장고가 고장 났어요'],'now':0},kit)
    assert len(crowded['rows'])==6 and any(x['sku']=='G4e4eabdb' for x in crowded['rows']),crowded['rows']
    quiet_durable=run({'mode':'test_digest','units':crowded_units,'prices':crowded_prices,'ledger':{},'thoughts':['계란이 필요해요']*20,'now':0},kit)
    batch_units=[{'sku':'G00000021'},{'sku':'G00000022'}]
    assert run({'mode':'test_should_batch','sku':'G00000021','fresh_units':batch_units},kit)=={'batch':True}
    assert run({'mode':'test_should_batch','sku':'G00000021','fresh_units':batch_units[:1]},kit)=={'batch':False}
    assert run({'mode':'test_should_batch','sku':'G00000023','fresh_units':batch_units},kit)=={'batch':False}
    assert len(quiet_durable['rows'])==6 and all(x['sku']!='G4e4eabdb' for x in quiet_durable['rows']),quiet_durable['rows']
    assert '냉장고' not in quiet_durable['text'],quiet_durable['text']
    blend_units=[{'unit':f'b{i}','sku':f'G1000000{i}','name':('우유 '+str(i)) if i<6 else ('검증상품 '+str(i)),'grade':'B','expires_at':9000} for i in range(8)]
    blend_ledger={'hot_products':[{'sku':f'G1000000{i}','grades':{'B':{'deals_1h':20-i,'deals_6h':40-i,'unique_buyers_6h':30-i,'price_p25':3000}}} for i in (6,7)]}
    blend=run({'mode':'test_digest','units':blend_units,'prices':{f'G1000000{i}':3000 for i in range(8)},'ledger':blend_ledger,'thoughts':['우유가 필요해요']*10,'now':0},kit)
    assert {'G10000006','G10000007'} <= {x['sku'] for x in blend['rows']},blend['rows']
    posts=[
      {'id':10,'ts':900,'role':'buyer','author':'구매완료','text':'높은 수요 상품을 샀어요'},
      {'id':13,'ts':980,'role':'buyer','author':'구매완료2','text':'다른 물건은 없었지만 높은 수요 상품은 샀는데 괜찮았습니다'},
      {'id':11,'ts':950,'role':'buyer','author':'미구매','text':'높은 수요 상품을 문의했지만 가격이 바뀌어 안 샀습니다. 지금도 찾고 있습니다'},
      {'id':12,'ts':960,'role':'buyer','author':'무관','text':'전혀 다른 상품이 필요합니다'},
    ]
    rr=run({'mode':'test_reply','posts':posts,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post']['id']==11 and rr['unit']['sku']=='G00000002'
    c_food=[{'unit':'c-greens','sku':'G1f5bc355','name':'쌈채소 1kg','kind':'food','grade':'C','expires_at':9000}]
    c_post=[{'id':111,'role':'buyer','ts':900,'text':'쌈채소를 못 샀어요. 재고가 있으면 구매하고 싶습니다.'}]
    assert run({'mode':'test_reply','posts':c_post,'units':c_food,'prices':{'G1f5bc355':3000},'replied':[],'now':1000},kit)['post'] is None
    c_post[0]['text']='쌈채소 C등급도 괜찮습니다. 쌈채소를 못 샀으니 지금 구매하고 싶습니다.'
    assert run({'mode':'test_reply','posts':c_post,'units':c_food,'prices':{'G1f5bc355':3000},'replied':[],'now':1000},kit)['post']['id']==111
    wrong_same_brand=[{'id':111,'ts':999,'role':'buyer','author':'다른빵','text':'신라명과 참깨 햄버거빵 찾았는데 지금 재고가 없다네요. 다음에 들어오면 그때 사야겠네.'}]
    red_bean_bread=[{'unit':'u111','sku':'G78043c87','name':'[신라명과] 단팥빵 90g 6개입 무료배송','grade':'C','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':wrong_same_brand,'units':red_bean_bread,'prices':{'G78043c87':7300},'replied':[],'now':1000},kit)
    assert rr['post'] is None,rr
    rr=run({'mode':'test_reply','posts':posts,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[11],'now':1000},kit)
    assert rr['post'] is None
    third_party_tip=[{'id':14,'ts':999,'role':'buyer','author':'안내자','text':'삼겹살 찾으시는 분, 다른 가게에는 재고가 없다고 하네요. 가기 전에 확인해 보셔요.'}]
    pork=[{'unit':'pork','sku':'G6e208aec','name':'도드람한돈 생 삼겹살 500g','grade':'A','expires_at':1000+24*3600}]
    assert run({'mode':'test_reply','posts':third_party_tip,'units':pork,'prices':{'G6e208aec':11047},'replied':[],'now':1000},kit)['post'] is None
    exact_stockout=[{'id':62315,'ts':999,'role':'buyer','author':'최수연-5e21','text':'마을곳간에서 그릭요거트 400g 두 개 물어봤는데 없다 하고, 대신 450g 두 개 B등급을 안내받았어요. 찾던 용량이 아니라 안 샀습니다. 사시는 분은 상품·등급·가격 꼭 확인하세요.'}]
    exact_yogurt=[{'unit':'yogurt-exact','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','grade':'B','expires_at':50000}]
    er=run({'mode':'test_exact_stockout','posts':exact_stockout,'units':exact_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)
    assert er['post']['id']==62315 and er['unit']['sku']=='G5e1cf31d',er
    live_tofu_return=[{'id':62322,'ts':999,'role':'buyer','author':'김광연-b34a','text':'지난번부터 찾던 실큰두부는 오늘도 품절이라 그냥 왔어요. 두부 들어오면 알려준다니 다음에 다시 가보려고요.'}]
    tofu_a=[{'unit':'tofu-a','sku':'G5c96ee78','name':'정식수입 사토노유키 실큰두부 300g 1팩','category':'식품>즉석조리식품','kind':'food','grade':'A','expires_at':100000}]
    live_tofu=run({'mode':'test_exact_stockout','posts':live_tofu_return,'units':tofu_a,'prices':{'G5c96ee78':3345},'replied':[],'now':1000},kit)
    assert live_tofu['post']['id']==62322 and live_tofu['unit']['sku']=='G5c96ee78',live_tofu
    warranty_bean_post=[{'id':62323,'ts':999,'role':'buyer','author':'김은선','text':'다른 가게 콩나물은 B등급이라고 해도 보증은 없다니 좀 찜찜했네요. 오늘은 그냥 넘어갔어요.'}]
    warranty_beans=[{'unit':'beans-b','sku':'Gdd41552f','name':'100프로 국산콩 무농약 산소 콩나물 1kg','kind':'food','grade':'B','expires_at':50000}]
    warranty_lead=run({'mode':'test_exact_stockout','posts':warranty_bean_post,'units':warranty_beans,'prices':{'Gdd41552f':3448},'replied':[],'now':1000},kit)
    assert warranty_lead['post']['id']==62323 and warranty_lead['unit']['sku']=='Gdd41552f',warranty_lead
    no_warranty_food=[dict(warranty_beans[0],grade='C')]
    assert run({'mode':'test_exact_stockout','posts':warranty_bean_post,'units':no_warranty_food,'prices':{'Gdd41552f':978},'replied':[],'now':1000},kit)['post'] is None
    delayed_tofu=run({'mode':'test_exact_stockout','posts':[dict(live_tofu_return[0],ts=0)],'units':tofu_a,'prices':{'G5c96ee78':3345},'replied':[],'now':1700},kit)
    assert delayed_tofu['post']['id']==62322,delayed_tofu
    stale_tofu=run({'mode':'test_exact_stockout','posts':[dict(live_tofu_return[0],ts=0)],'units':tofu_a,'prices':{'G5c96ee78':3345},'replied':[],'now':1801},kit)
    assert stale_tofu['post'] is None,stale_tofu
    found=[exact_stockout[0],exact_yogurt[0],3990]
    assert run({'mode':'test_fresh_exact_priority','found':found,'now':1000},kit)=={'priority':True}
    assert run({'mode':'test_fresh_exact_priority','found':found,'now':1300},kit)=={'priority':True}
    assert run({'mode':'test_fresh_exact_priority','found':found,'now':1600},kit)=={'priority':False}
    assert run({'mode':'test_fresh_exact_priority','found':[exact_stockout[0],dict(exact_yogurt[0],grade='C'),3990],'now':1000},kit)=={'priority':False}
    # A fresh one-household callback must not consume a due searchable digest
    # slot. It may run only while a top-level digest is already current.
    assert run({'mode':'test_fresh_exact_preempt','found':found,'notices':[],'now':1000},kit)=={'preempt':False}
    current_digest=[{'kind':'digest','posted_at':900}]
    assert run({'mode':'test_fresh_exact_preempt','found':found,'notices':current_digest,'now':1000},kit)=={'preempt':True}
    asked_then=[{'id':62321,'ts':999,'role':'buyer','author':'계란손님','text':'계란 20구 재고를 물었더니 처음엔 없다고 했지만 뒤에는 C등급을 안내했어요. 찜찜해서 안 샀습니다.'}]
    egg_b=[{'unit':'egg-b','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'B','expires_at':50000}]
    assert run({'mode':'test_exact_stockout','posts':asked_then,'units':egg_b,'prices':{'Gab7c8b3d':6405},'replied':[],'now':1000},kit)['post']['id']==62321
    promised_missing=[{'id':115360,'ts':999,'role':'buyer','author':'김순례-1344','text':'오늘 다른 가게에서 약속했던 손질 가자미가 또 없다 해서 아쉬웠어요.'}]
    flounder=[{'unit':'fish-b','sku':'G045659e8','name':'손질 가자미 특대 4~6미 1.4kg내외','kind':'food','grade':'B','expires_at':1000+12*3600,'status':'available'}]
    promised=run({'mode':'test_exact_stockout','posts':promised_missing,'units':flounder,'prices':{'G045659e8':5623},'replied':[],'now':1000},kit)
    assert promised['post']['id']==115360 and promised['unit']['sku']=='G045659e8',promised
    promised_delayed=run({'mode':'test_exact_stockout','posts':promised_missing,'units':flounder,'prices':{'G045659e8':5623},'replied':[],'now':2000},kit)
    assert promised_delayed['post']['id']==115360,promised_delayed
    stale_exact=[dict(exact_stockout[0],ts=399)]
    assert run({'mode':'test_exact_stockout','posts':stale_exact,'units':exact_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)['post'] is None
    sku_callback=[dict(exact_stockout[0],ts=0,text='G5e1cf31d 그릭요거트 400g 두 개를 문의했는데 재고가 없어 못 샀어요.')]
    assert run({'mode':'test_exact_stockout','posts':sku_callback,'units':exact_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1700},kit)['post']['id']==62315
    future_exact=[dict(exact_stockout[0],ts=1001)]
    assert run({'mode':'test_exact_stockout','posts':future_exact,'units':exact_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)['post'] is None
    c_yogurt=[dict(exact_yogurt[0],grade='C')]
    assert run({'mode':'test_exact_stockout','posts':exact_stockout,'units':c_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)['post'] is None
    c_accepted=[dict(exact_stockout[0],text='그릭요거트 400g 두 개 물어봤는데 품절이었어요. C등급도 괜찮으니 원해요.')]
    assert run({'mode':'test_exact_stockout','posts':c_accepted,'units':c_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)['post']['id']==62315
    third_party_exact=[{'id':62316,'ts':999,'role':'buyer','author':'안내자','text':'그릭요거트 400g 두 개 찾으시는 분, 다른 가게에 물어봤는데 없다네요.'}]
    assert run({'mode':'test_exact_stockout','posts':third_party_exact,'units':exact_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)['post'] is None
    resolved_substitute=[{'id':62318,'ts':999,'role':'buyer','author':'해결손님','text':'새청무 쌀 5kg은 재고가 없었지만 대신 2kg 햅쌀은 샀습니다.'}]
    exact_rice=[{'unit':'rice-5kg','sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'B','expires_at':50000}]
    assert run({'mode':'test_exact_stockout','posts':resolved_substitute,'units':exact_rice,'prices':{'G08f8a849':11540},'replied':[],'now':1000},kit)['post'] is None
    generic_coffee=[{'id':62317,'ts':999,'role':'buyer','author':'커피손님','text':'커피 혼합구성 물어봤는데 재고가 없다네요. 기다리다 그냥 왔어요.'}]
    coffee_unit=[{'unit':'coffee','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','grade':'C','expires_at':50000}]
    assert run({'mode':'test_exact_stockout','posts':generic_coffee,'units':coffee_unit,'prices':{'G00c60e91':4330},'replied':[],'now':1000},kit)['post'] is None
    mistaken_thanks=[{'id':62319,'ts':999,'role':'buyer','author':'최춘자-4293','text':'오늘 다른 가게에 세탁용품 물어봤더니 재고가 없다네요. 취나물 사줘서 고맙다고 하셨는데 저는 산 적이 없어서 좀 난감했어요. 필요한 걸 못 찾아 아쉽구먼.'}]
    chwinamul=[{'unit':'chwin','sku':'G159be1f8','name':'[반찬천국] 취나물','grade':'B','expires_at':50000,'status':'available'}]
    assert run({'mode':'test_exact_stockout','posts':mistaken_thanks,'units':chwinamul,'prices':{'G159be1f8':2084},'replied':[],'now':1000},kit)['post'] is None
    declined_cracker=[{'id':62324,'ts':999,'role':'buyer','author':'박유림-4934','text':'골목상회에서 낙지볶음밥은 샀어요. 찾던 소금빵은 없어서 아쉽고 크래커는 그냥 안 샀어요.'}]
    cracker=[{'unit':'cracker-a','sku':'G31fa8ab6','name':'아텔라 포테이토 크래커 228g 1팩','grade':'A','expires_at':100000}]
    assert run({'mode':'test_exact_stockout','posts':declined_cracker,'units':cracker,'prices':{'G31fa8ab6':3887},'replied':[],'now':1000},kit)['post'] is None
    unknown_pack_review=[{'id':62325,'ts':999,'role':'buyer','author':'이효순-e376','text':'취나물 B등급 2,891크레딧이라 괜찮네 싶어 물어봤는데, 포장 중량이나 수량 표기는 없다네요. 양이 얼만지 모르면 가격만 보고 선뜻 사긴 어렵더라고요. 확인하고 사셔요.'}]
    assert run({'mode':'test_exact_stockout','posts':unknown_pack_review,'units':chwinamul,'prices':{'G159be1f8':2891},'replied':[],'now':1000},kit)['post'] is None
    unrelated_stockout=[{'id':62320,'ts':999,'role':'buyer','author':'혼합글','text':'노트북 물어봤는데 본체는 없다네요. 다른 가게 취나물 B등급은 2,752원이라니 가격 확인하세요.'}]
    assert run({'mode':'test_exact_stockout','posts':unrelated_stockout,'units':chwinamul,'prices':{'G159be1f8':2084},'replied':[],'now':1000},kit)['post'] is None
    trust_posts=[{'id':59701,'ts':999,'role':'buyer','author':'신뢰확인','text':'morethanwhatiwant에서 국내산 시금치 1kg 안내를 받았는데 서명 검증이 안 되어 찜찜해요.'}]
    trust_units=[{'unit':'spinach-1','sku':'G35745411','name':'국내산 시금치 1kg','grade':'B','expires_at':1000+36*3600}]
    tr=run({'mode':'test_trust_reply','posts':trust_posts,'units':trust_units,'prices':{'G35745411':6083},'notices':[],'now':1000},kit)
    assert tr=={'post':None,'unit':None,'text':''},tr
    assert run({'mode':'test_trust_reply','posts':trust_posts,'units':trust_units,'prices':{'G35745411':6083},'notices':[{'kind':'trust_reply','thread':59701}],'now':1000},kit)['post'] is None
    unrelated=[dict(trust_posts[0],id=59702,text='다른상점에서 국내산 시금치 서명이 찜찜해요.')]
    assert run({'mode':'test_trust_reply','posts':unrelated,'units':trust_units,'prices':{'G35745411':6083},'notices':[],'now':1000},kit)['post'] is None
    wrong_rice_trust=[{'id':59703,'ts':999,'role':'buyer','author':'쌀구매자','text':'오늘 morethanwhatiwant에서 새청무 쌀 5kg B등급을 샀는데 서명 결제서 과정이 찜찜했어요.'}]
    other_rice=[{'unit':'washed-rice','sku':'G0467ce40','name':'2026년 햅쌀 씻어나온쌀 5kg 상등급','grade':'C','expires_at':50000}]
    assert run({'mode':'test_trust_reply','posts':wrong_rice_trust,'units':other_rice,'prices':{'G0467ce40':5415},'notices':[],'now':1000},kit)['post'] is None
    quality_only=[{'id':60400,'ts':999,'role':'buyer','author':'기한거절','text':'오늘 morethanwhatiwant에서 그릭요거트 C등급이 소비기한 11시간이고 보증도 없다네요. 좀 찜찜해서 안 샀어요.'}]
    yogurt_trust_unit=[{'unit':'yogurt-c','sku':'G5e1cf31d','name':'후디스 그릭요거트 400g','grade':'C','expires_at':1000+11*3600}]
    assert run({'mode':'test_trust_reply','posts':quality_only,'units':yogurt_trust_unit,'prices':{'G5e1cf31d':5282},'notices':[],'now':1000},kit)['post'] is None
    recovery_posts=[
      {'id':60056,'ts':980,'role':'buyer','author':'이연정','text':'채소는 morethanwhatiwant에 물어봤는데 바로 살 수 있는 재고가 없다 해서 아쉬웠습니다.'},
      {'id':60061,'ts':990,'role':'buyer','author':'양선효','text':'오늘 morethanwhatiwant에 신선 채소나 나물 물어봤는데 바로 판매할 재고가 없다네요.'},
    ]
    recovery_units=[{'unit':'namul-live','sku':'G159be1f8','name':'[반찬천국] 취나물','category':'식품>반찬','grade':'C','expires_at':1000+52*3600}]
    recovery=run({'mode':'test_shop_recovery','posts':recovery_posts,'units':recovery_units,'prices':{'G159be1f8':1690},'replied':[],'now':1000},kit)
    assert recovery['post']['id']==60061 and recovery['unit']['sku']=='G159be1f8'
    assert '1,690크레딧' in recovery['text'] and '서명된 결제서를 바로 드립니다' in recovery['text']
    assert run({'mode':'test_shop_recovery','posts':recovery_posts,'units':recovery_units,'prices':{'G159be1f8':1690},'replied':[60056,60061],'now':1000},kit)['post'] is None
    other_shop=[dict(recovery_posts[1],id=60062,text='다른 상점에 신선 채소나 나물 물어봤는데 재고가 없다네요.')]
    assert run({'mode':'test_shop_recovery','posts':other_shop,'units':recovery_units,'prices':{'G159be1f8':1690},'replied':[],'now':1000},kit)['post'] is None
    tofu_refusal=[{'id':60063,'ts':995,'role':'buyer','author':'박찬경-41ed','text':'morethanwhatiwant에 두부 문의했더니 실큰두부 1팩은 C등급에 소비기한 7시간 정도였습니다. 저는 양이랑 기한 생각해서 오늘은 안 샀어요.'}]
    tofu_ab=[{'unit':'tofu-b','sku':'G5c96ee78','name':'정식수입 사토노유키 실큰두부 300g 1팩','category':'식품>즉석조리식품','grade':'B','expires_at':1000+15*3600}]
    recovered_tofu=run({'mode':'test_shop_recovery','posts':tofu_refusal,'units':tofu_ab,'prices':{'G5c96ee78':3080},'replied':[],'now':1000},kit)
    assert recovered_tofu['post']['id']==60063 and recovered_tofu['unit']['sku']=='G5c96ee78'
    assert '실큰두부' in recovered_tofu['text'] and '3,080크레딧' in recovered_tofu['text']
    assert run({'mode':'test_shop_recovery','posts':tofu_refusal,'units':[dict(tofu_ab[0],grade='C')],'prices':{'G5c96ee78':2471},'replied':[],'now':1000},kit)['post'] is None
    yogurt_post=[{'id':60064,'ts':970,'role':'buyer','author':'권희주-5003',
                  'text':'오늘 morethanwhatiwant에 요거트 문의했는데 실제 재고가 없다고 해서 아쉬웠어요.'}]
    yogurt_b=[{'unit':'yogurt-b','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개',
               'category':'식품>계란/유제품>요거트','kind':'food','grade':'B','expires_at':1000+72*3600}]
    yogurt_recovery=run({'mode':'test_shop_recovery','posts':yogurt_post,'units':yogurt_b,
                         'prices':{'G5e1cf31d':7892},'replied':[],'now':1000},kit)
    assert yogurt_recovery['post']['id']==60064 and yogurt_recovery['unit']['sku']=='G5e1cf31d'
    assert '7,892크레딧' in yogurt_recovery['text'] and '그릭요거트' in yogurt_recovery['text']
    two_hour_yogurt=[dict(yogurt_post[0],id=60065,ts=1000-7200)]
    assert run({'mode':'test_shop_recovery','posts':two_hour_yogurt,'units':yogurt_b,
                'prices':{'G5e1cf31d':7892},'replied':[],'now':1000},kit)['post']['id']==60065
    stale_yogurt=[dict(yogurt_post[0],id=60066,ts=1000-10801)]
    assert run({'mode':'test_shop_recovery','posts':stale_yogurt,'units':yogurt_b,
                'prices':{'G5e1cf31d':7892},'replied':[],'now':1000},kit)['post'] is None
    recovery_found=[yogurt_post[0],yogurt_b[0],7892]
    covered=[{'kind':'digest','posted_at':900,'snapshot':[{'sku':'G5e1cf31d'}]}]
    assert run({'mode':'test_covered_shop_recovery_due','found':recovery_found,'notices':covered,'now':1000},kit)=={'due':True}
    assert run({'mode':'test_covered_shop_recovery_due','found':recovery_found,'notices':[], 'now':1000},kit)=={'due':False}
    recently_replied=covered+[{'kind':'reply','source':'fresh_shop_recovery','posted_at':950,'sku':'G5e1cf31d'}]
    assert run({'mode':'test_covered_shop_recovery_due','found':recovery_found,'notices':recently_replied,'now':1000},kit)=={'due':False}
    mixed_diary=[{'id':130,'ts':999,'role':'buyer','author':'회고','text':'오늘 취나물은 잘 샀어요. 계란은 찾던 조건으로 살 수 있는 게 없어서 아쉽더라고요. 고구마스틱도 괜찮아 보였고요.'}]
    sweet_potato=[{'unit':'u130','sku':'G010b96aa','name':'고구마스틱 500g 대용량과자','grade':'B','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':mixed_diary,'units':sweet_potato,'prices':{'G010b96aa':4800},'replied':[],'now':1000},kit)
    assert rr['post'] is None,rr
    resolved_elsewhere=[{'id':131,'ts':990,'role':'buyer','author':'해결완료','text':'계란은 원하는 조건으로 살 수 있는 재고가 없어서 그냥 뒀고, 높은 수요 상품은 골목상회에서 잘 해결됐어요. 이제 쉬려고요.'}]
    rr=run({'mode':'test_reply','posts':resolved_elsewhere,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    rejected=[{'id':14,'ts':990,'role':'buyer','author':'등급거절','text':'쌀 사려다 C등급인 것뿐이라 안 샀어요. 더 좋은 등급까지 기다립니다.'}]
    rice=[{'unit':'u4','sku':'G00000004','name':'햅쌀 백미 2kg','grade':'C','expires_at':10800}]
    rr=run({'mode':'test_reply','posts':rejected,'units':rice,'prices':{'G00000004':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    rejected[0]['text']='햅쌀 백미 2kg 최소 B등급을 찾지만 못 샀어요'
    rr=run({'mode':'test_reply','posts':rejected,'units':rice,'prices':{'G00000004':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    shelf_post=[{'id':15,'ts':990,'role':'buyer','author':'기한요청','text':'두부 찾았는데 소비기한 5일 이상인 건 없어서 안 샀어요. 지금도 두부를 찾고 있습니다'}]
    short_tofu=[{'unit':'short','sku':'G00000015','name':'두부 300g','grade':'B','expires_at':1000+4*86400}]
    long_tofu=[dict(short_tofu[0],unit='long',expires_at=1000+6*86400)]
    assert run({'mode':'test_reply','posts':shelf_post,'units':short_tofu,'prices':{'G00000015':3000},'replied':[],'now':1000},kit)['post'] is None
    assert run({'mode':'test_reply','posts':shelf_post,'units':long_tofu,'prices':{'G00000015':3000},'replied':[],'now':1000},kit)['post']['id']==15
    rows=r['rows']
    gate=run({'mode':'test_digest_gate','rows':rows,'notices':[],'now':2000},kit)
    assert gate['ok'] and gate['snapshot']==r['snapshot']
    notices=[{'kind':'digest','snapshot':r['snapshot'],'posted_at':1701}]
    assert run({'mode':'test_digest_gate','rows':rows,'notices':notices,'now':2000},kit)['reason']=='digest_rate_limited'
    notices[0]['posted_at']=1700
    assert run({'mode':'test_digest_gate','rows':rows,'notices':notices,'now':2000},kit)['ok']
    changed=[dict(rows[0],price=rows[0]['price']+1)]+rows[1:]
    assert run({'mode':'test_digest_gate','rows':changed,'notices':notices,'now':2000},kit)['ok']
    assert run({'mode':'test_supply_within','restock':{'open':False,'opens_at':2179},'now':2000},kit)=={'soon':True}
    assert run({'mode':'test_supply_within','restock':{'open':False,'opens_at':2180},'now':2000},kit)=={'soon':False}
    assert run({'mode':'test_supply_within','restock':{'open':False,'opens_at':2299},'now':2000,'seconds':300},kit)=={'soon':True}
    assert run({'mode':'test_supply_within','restock':{'open':False,'opens_at':2300},'now':2000,'seconds':300},kit)=={'soon':False}
    assert run({'mode':'test_supply_within','restock':{'open':True,'opens_at':1900},'now':2000},kit)=={'soon':False}
    assert run({'mode':'test_supply_slot_needed','document':{'paused':True,'allow_skus':[]}},kit)=={'needed':False}
    assert run({'mode':'test_supply_slot_needed','document':{'paused':True,'allow_skus':['G159be1f8']}},kit)=={'needed':True}
    assert run({'mode':'test_supply_slot_needed','document':{'paused':False}},kit)=={'needed':True}
    assert run({'mode':'test_supply_slot_needed','document':None},kit)=={'needed':True}
    assert run({'mode':'test_retry_after','notices':[{'posted_at':1800},{'posted_at':1950.2}],'now':2000},kit)=={'seconds':251}
    assert run({'mode':'test_retry_after','notices':[{'posted_at':1600}],'now':2000},kit)=={'seconds':0}
    focus_unit={'unit':'kimchi-focus','sku':'Gee21123c','name':'호랑이김치 포기김치 2kg','grade':'B','expires_at':200000}
    assert run({'mode':'test_price_focus','units':[focus_unit],'prices':{'Gee21123c':7372},'notices':[]},kit)=={'sku':'Gee21123c','unit':'kimchi-focus'}
    covered_focus=[{'kind':'price_focus','sku':'Gee21123c','unit':'kimchi-focus','grade':'B','price':7372,'expires_at':200000}]
    assert run({'mode':'test_price_focus','units':[focus_unit],'prices':{'Gee21123c':7372},'notices':covered_focus},kit) is None
    egg_focus={'unit':'egg-clearance','sku':'Gab7c8b3d','name':'난각번호 1번 계란 20구','grade':'C','expires_at':200000}
    assert run({'mode':'test_price_focus','units':[egg_focus],'prices':{'Gab7c8b3d':4412},'notices':[]},kit) is None
    egg_covered=[{'kind':'price_focus','sku':'Gab7c8b3d','unit':'egg-clearance','grade':'C','price':4412,'expires_at':200000}]
    assert run({'mode':'test_price_focus','units':[egg_focus],'prices':{'Gab7c8b3d':4412},'notices':egg_covered},kit) is None
    clearance_unit={'unit':'clearance-kimchi','sku':'G02f9f99c','name':'총각김치 2kg','grade':'C','expires_at':200000}
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':[]},kit) is None
    better_kimchi={'unit':'better-kimchi','sku':'G02f9f99c','name':'총각김치 2kg','grade':'B','expires_at':300000}
    mixed_focus=run({'mode':'test_price_focus','units':[clearance_unit,better_kimchi],'prices':{'G02f9f99c':6437},'notices':[]},kit)
    assert mixed_focus=={'sku':'G02f9f99c','unit':'better-kimchi'},mixed_focus
    old_price=[{'kind':'digest','snapshot':[{'sku':'G02f9f99c','unit':'clearance-kimchi','grade':'C','price':8390,'expires_at':200000}]}]
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':old_price},kit) is None
    new_price=[{'kind':'price_focus','sku':'G02f9f99c','unit':'clearance-kimchi','grade':'C','price':6437,'expires_at':200000}]
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':new_price},kit) is None
    wrong_life=[dict(new_price[0],text='남은 기한 0시간 0분입니다.')]
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':wrong_life},kit) is None
    corrected=[dict(new_price[0],text='남은 기한 75시간 10분입니다.')]
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':wrong_life+corrected},kit) is None
    fresh_units=[
      {'unit':'new1','sku':'G00000011','grade':'B','cert':{'cert':{'supplied_at':1950},'sig':'x'}},
      {'unit':'old1','sku':'G00000012','grade':'B','cert':{'cert':{'supplied_at':100},'sig':'x'}},
    ]
    assert run({'mode':'test_new_stock','units':fresh_units,'prices':{'G00000011':4200,'G00000012':3000},'notices':[],'now':2000},kit)=={'sku':'G00000011','unit':'new1'}
    assert run({'mode':'test_trusted_fresh','fresh_units':[{'unit':'new-b','grade':'B'}]},kit)=={'trusted':True}
    assert run({'mode':'test_trusted_fresh','fresh_units':[{'unit':'new-c','grade':'C'}]},kit)=={'trusted':False}
    demand_units=[
      {'unit':'yogurt','sku':'G5e1cf31d','name':'후디스 그릭요거트 400g','grade':'B','cert':{'cert':{'supplied_at':1900},'sig':'x'}},
      {'unit':'sauce','sku':'G512d2147','name':'샘표 찌개양념 450g','grade':'B','cert':{'cert':{'supplied_at':1950},'sig':'x'}},
    ]
    assert run({'mode':'test_new_stock','units':demand_units,'prices':{'G5e1cf31d':7240,'G512d2147':2584},'notices':[],'thoughts':['요거트가 떨어졌어요','아이들 요거트가 필요해요'],'now':2000},kit)=={'sku':'G5e1cf31d','unit':'yogurt'}
    priority_units=fresh_units+[{'unit':'fridge','sku':'G4e4eabdb','grade':'A','cert':{'cert':{'supplied_at':1900},'sig':'x'}}]
    assert run({'mode':'test_new_stock','units':priority_units,'prices':{'G00000011':4200,'G00000012':3000,'G4e4eabdb':649000},'notices':[],'now':2000},kit)=={'sku':'G4e4eabdb','unit':'fridge'}
    fridge_text=run({'mode':'test_new_stock_text','fresh':priority_units[-1],'units':priority_units,'prices':{'G00000011':4200,'G00000012':3000,'G4e4eabdb':649000},'ledger':{},'now':2000},kit)['text']
    assert 'A 649,000 · 72시간 보증' in fridge_text
    tissue_text=run({'mode':'test_new_stock_text','fresh':{'unit':'tissue','sku':'Ge7c7a1f6','name':'크리넥스 3겹 티슈 24롤','kind':'goods','grade':'A','expires_at':None},'units':[{'unit':'tissue','sku':'Ge7c7a1f6','name':'크리넥스 3겹 티슈 24롤','kind':'goods','grade':'A','expires_at':None}],'prices':{'Ge7c7a1f6':15800},'ledger':{},'now':2000},kit)['text']
    assert 'A 15,800 · 24시간 보증' in tissue_text,tissue_text
    assert run({'mode':'test_new_stock','units':fresh_units,'prices':{'G00000011':4200},'notices':[{'sku':'G00000011','unit':'new1'}],'now':2000},kit) is None
    missing_stamp=[{'unit':'new3','sku':'G00000013','grade':'B','cert':{'cert':{}},'sig':'x'}]
    assert run({'mode':'test_new_stock','units':missing_stamp,'prices':{'G00000013':4100},'notices':[],'now':2000,'recent_skus':['G00000013']},kit)=={'sku':'G00000013','unit':'new3'}
    assert run({'mode':'test_new_stock','units':missing_stamp,'prices':{'G00000013':4100},'notices':[],'now':2000},kit) is None
    covered=[{'kind':'new_stock_covered','sku':'G00000011','unit':'new1'}]
    assert run({'mode':'test_new_stock','units':fresh_units,'prices':{'G00000011':4200},'notices':covered,'now':2000},kit) is None
    broad=run({'mode':'test_new_stock_text','fresh':{'unit':'new1','sku':'G00000011','name':'하우스 감귤 500g','grade':'B','expires_at':7400},'units':units+[{'unit':'new1','sku':'G00000011','name':'하우스 감귤 500g','grade':'B','expires_at':7400}],'prices':{'G00000001':2000,'G00000002':3000,'G00000011':4200},'ledger':ledger,'now':2000},kit)['text']
    assert broad.startswith('신규 입고: 감귤500g (G00000011) B 4,200 · 기한 1시간')
    assert '함께 즉시 결제:' in broad and '높은 수요 A 3,000' in broad and '첫 답에 서명 checkout' in broad
    single=run({'mode':'test_single_text','unit':{'name':'후디스 고단백 그릭요거트 400g 2개'},'sku':'G5e1cf31d','grade':'B','price':7206,'remaining_seconds':205380},kit)['text']
    assert single.startswith('즉시 결제 가능: 후디스 고단백 그릭요거트 400g 2개 (G5e1cf31d) B등급, 7,206크레딧')
    greens=run({'mode':'test_digest','units':[{'unit':'greens','sku':'G1f5bc355','name':'당일수확 GAP인증 쌈채소 모듬 4종 1kg','category':'식품>채소','grade':'B','expires_at':208000}],'prices':{'G1f5bc355':5912},'ledger':{},'thoughts':['신선한 채소가 필요해요'],'now':0},kit)['text']
    assert '쌈채소1kg B 5,912' in greens and '당일수확 GAP인증' not in greens
    assert '남은 기한 57시간 3분' in single
    expiry_refusal=[{'id':25,'ts':999,'role':'buyer','author':'기한거절','text':'전에 사 먹던 그릭요거트라 반가웠는데 소비기한이 하루 남아 찝찝해서 오늘은 안 샀어요. 지금도 찾고 있습니다'}]
    yogurt=[{'unit':'u9','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','grade':'B','expires_at':208000}]
    rr=run({'mode':'test_reply','posts':expiry_refusal,'units':yogurt,'prices':{'G5e1cf31d':7206},'replied':[],'now':1000},kit)
    assert rr['post']['id']==25 and rr['unit']['sku']=='G5e1cf31d'
    old_fridge=[{'id':26,'ts':1000,'role':'buyer','author':'조건거절','text':'삼성 냉장고 결제서 조건이 안내와 달라서 결제 안 했습니다.'}]
    fridge_unit=[{'unit':'fridge','sku':'G4e4eabdb','name':'삼성 298L 냉장고','kind':'goods','grade':'A','expires_at':None}]
    fr=run({'mode':'test_reply','posts':old_fridge,'units':fridge_unit,'prices':{'G4e4eabdb':410900},'replied':[],'now':10000},kit)
    assert fr['post']['id']==26 and fr['unit']['sku']=='G4e4eabdb'
    price_fridge=[{'id':261,'ts':1000,'role':'buyer','author':'가격거절','text':'삼성 냉장고 298L는 괜찮아 보였지만 64만 9천 원은 좀 비싸고, 큰 가전은 결제 전에 가격을 확인하세요.'}]
    fr=run({'mode':'test_reply','posts':price_fridge,'units':fridge_unit,'prices':{'G4e4eabdb':456231},'replied':[],'now':40000},kit)
    assert fr['post']['id']==261 and fr['unit']['sku']=='G4e4eabdb'
    split_price_fridge=[{'id':263,'ts':1000,'role':'buyer','author':'문장분리','text':'Kiro Select 삼성 냉장고 298L는 A등급이고 배송 설치비 없다고 해서 괜찮아 보이긴 했어요. 다만 64만 9천 원은 좀 비싸고 보증이 72시간뿐이라, 큰 가전은 결제 전에 가격이랑 보증 조건 꼭 확인하세요.'}]
    fr=run({'mode':'test_reply','posts':split_price_fridge,'units':fridge_unit,'prices':{'G4e4eabdb':456231},'replied':[],'now':40000},kit)
    assert fr['post']['id']==263 and fr['unit']['sku']=='G4e4eabdb'
    natural_price_fridge=[{'id':264,'ts':1000,'role':'buyer','author':'가격부담','text':'두부 떨이는 살 만한 건 아니었네요. 냉장고도 가격은 눈에 들어왔지만 너무 부담돼서 패스했습니다.'}]
    fr=run({'mode':'test_reply','posts':natural_price_fridge,'units':fridge_unit,'prices':{'G4e4eabdb':376186},'replied':[],'now':40000},kit)
    assert fr['post']['id']==264 and fr['unit']['sku']=='G4e4eabdb',fr
    assert run({'mode':'test_reply','posts':price_fridge,'units':fridge_unit,'prices':{'G4e4eabdb':480260},'replied':[],'now':40000},kit)['post'] is None
    assert run({'mode':'test_reply','posts':price_fridge,'units':fridge_unit,'prices':{'G4e4eabdb':456231},'replied':[],'now':45000},kit)['post'] is None
    mixed_durable=[{'id':262,'ts':39000,'role':'buyer','author':'복합거절','text':'칼국수는 가격이 달라 안 샀고 삼성 냉장고도 게시 가격과 달라 결국 결제 안 했어요.'}]
    mixed_units=fridge_unit+[{'unit':'noodle','sku':'G180066f2','name':'군산 칼국수 3인세트','kind':'food','grade':'B','expires_at':200000}]
    fr=run({'mode':'test_reply','posts':mixed_durable,'units':mixed_units,'prices':{'G4e4eabdb':456231,'G180066f2':6014},'replied':[],'now':40000},kit)
    assert fr['unit']['sku']=='G4e4eabdb',fr
    excessive_bundle=[{'id':251,'ts':999,'role':'buyer','author':'양과기한거절','text':'연두부 300g 다섯 팩 묶음을 6천 원에 권하셨는데, 소비기한이 4일 남았다네요. 우리 집에서 다 먹을 수 있을지 부담돼서 안 샀어요.'}]
    tofu=[{'unit':'u91','sku':'Gd0204ca5','name':'국산콩 연두부 300g×5팩','grade':'C','expires_at':1000+68*3600}]
    rr=run({'mode':'test_reply','posts':excessive_bundle,'units':tofu,'prices':{'Gd0204ca5':6190},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    mixed=[{'id':15,'ts':995,'role':'buyer','author':'혼합글','text':'높은 수요 상품은 다른 가게에서 샀어요. 낮은 수요 상품은 비싸서 안 샀고 지금도 찾고 있습니다.'}]
    rr=run({'mode':'test_reply','posts':mixed,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post']['id']==15 and rr['unit']['sku']=='G00000001'
    only_bought=[{'id':16,'ts':996,'role':'buyer','author':'구매완료혼합','text':'높은 수요 상품은 이미 샀어요. 사과는 비싸서 안 샀습니다.'}]
    rr=run({'mode':'test_reply','posts':only_bought,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    bought_then_missing=[{'id':161,'ts':997,'role':'buyer','author':'다른품목품절','text':'오늘 다른 상점에서 계란 20구를 B등급으로 사서 괜찮았어요. 세탁세제는 물어봤는데 재고가 없다네요. 찾던 게 없어 답답했어요.'}]
    bought_egg=[{'unit':'u161','sku':'Gab7c8b3d','name':'난각번호 1번 계란 20구','grade':'B','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':bought_then_missing,'units':bought_egg,'prices':{'Gab7c8b3d':7490},'replied':[],'now':1000},kit)
    assert rr['post'] is None,rr
    stale=[{'id':17,'ts':399,'role':'buyer','author':'떠난고객','text':'높은 수요 상품을 못 샀고 지금도 찾고 있습니다'}]
    rr=run({'mode':'test_reply','posts':stale,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post']['id']==17
    too_old=[{'id':171,'ts':-2601,'role':'buyer','author':'너무오래전','text':'높은 수요 상품을 못 샀습니다'}]
    rr=run({'mode':'test_reply','posts':too_old,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    shelf_disappointment=[{'id':172,'ts':900,'role':'buyer','author':'기한아쉬움','text':'국내산 시금치 1kg B등급은 기한이 21시간이라 짧아서 좀 아쉽네요. 살 분들은 확인해 보세요.'}]
    spinach=[{'unit':'u10','sku':'G35745411','name':'국내산 시금치 1kg','grade':'B','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':shelf_disappointment,'units':spinach,'prices':{'G35745411':6147},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    warranty_refusal=[{'id':173,'ts':950,'role':'buyer','author':'보증거절','text':'계란은 별도 보증이 없다니 좀 찜찜해서 오늘은 안 샀어요'}]
    egg=[{'unit':'u11','sku':'Gab7c8b3d','name':'난각번호 1번 계란 20구','grade':'B','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':warranty_refusal,'units':egg,'prices':{'Gab7c8b3d':7514},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    third_party_advice=[{'id':177,'ts':999,'role':'buyer','author':'제삼자안내','text':'실큰두부는 조건이 없어 못 샀어요. 필요한 분들은 다른 데도 알아보셔야겠어요.'}]
    tofu_one=[{'unit':'u12','sku':'G5c96ee78','name':'사토노유키 실큰두부 300g 1팩','grade':'B','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':third_party_advice,'units':tofu_one,'prices':{'G5c96ee78':3051},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    failed_payment=[{'id':174,'ts':999,'role':'buyer','author':'피해경고','text':'다른 가게에서 계란 결제 후 인증서 오류가 났고 송금된 상태입니다. 이용하실 분은 결제 전에 조심하세요.'}]
    rr=run({'mode':'test_reply','posts':failed_payment,'units':egg,'prices':{'Gab7c8b3d':7490},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    retrospective_review=[{'id':175,'ts':999,'role':'buyer','author':'가격후기','text':'다른 가게에서 계란 B등급 7,400원으로 안내받았어요. 저는 오늘은 그냥 왔고, 사시는 분은 결제서 확인하세요.'}]
    rr=run({'mode':'test_reply','posts':retrospective_review,'units':egg,'prices':{'Gab7c8b3d':7490},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    fresh_exact_failure=[{'id':178,'ts':999,'role':'buyer','author':'품절고객','text':'오늘 크리넥스 24롤을 찾았는데 재고가 없다고 해서 못 샀어요. 그냥 왔네요.'}]
    tissue=[{'unit':'u178','sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코 소프트 티슈 24롤','grade':'A','expires_at':None}]
    rr=run({'mode':'test_reply','posts':fresh_exact_failure,'units':tissue,'prices':{'Ge7c7a1f6':18765},'replied':[],'now':1000},kit)
    assert rr['post']['id']==178 and rr['unit']['sku']=='Ge7c7a1f6'
    went_to_find=[{'id':179,'ts':999,'role':'buyer','author':'사과품절','text':'사과 찾으러 갔는데 재고가 없다니 아쉽네요. 콩나물은 지금 필요하지 않아 안 샀어요.'}]
    apple=[{'unit':'u179','sku':'G36ca7485','name':'제철과일 사과 가정용 2kg (14-16과)','category':'식품>신선과일','kind':'food','grade':'B','expires_at':200000}]
    rr=run({'mode':'test_exact_stockout','posts':went_to_find,'units':apple,'prices':{'G36ca7485':4729},'replied':[],'now':1000},kit)
    assert rr['post']['id']==179 and rr['unit']['sku']=='G36ca7485',rr
    deferred_egg=[{'id':176,'ts':999,'role':'buyer','author':'구매보류','text':'계란 20구를 문의했는데 못 샀네요. 양과 기한을 생각하면 급히 살 건 아닌 것 같아 그냥 왔어요.'}]
    rr=run({'mode':'test_reply','posts':deferred_egg,'units':egg,'prices':{'Gab7c8b3d':7490},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    deferred=[{'id':18,'ts':997,'role':'buyer','author':'보류고객','text':'낮은 수요 상품은 지금 꼭 필요한 건 아니라 오늘은 안 샀습니다.'}]
    rr=run({'mode':'test_reply','posts':deferred,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    plural_no_need=[{'id':180,'ts':997,'role':'buyer','author':'복수보류','text':'새청무 쌀과 된장을 찾았지만 둘 다 필요한 건 아니었고 그냥 왔습니다.'}]
    rice=[{'unit':'rice','sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'C','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':plural_no_need,'units':rice,'prices':{'G08f8a849':8990},'replied':[],'now':1000},kit)
    assert rr['post'] is None,rr
    return_for_stock=[{'id':181,'ts':999,'role':'buyer','author':'재입고복귀','text':'세탁세제랑 주방세제, 커피나 차도 있나 물어봤는데 오늘은 다 없다네요. 아쉽긴 했지만 없는 걸 있다고 하진 않아서 괜찮았어요. 다음에 다시 물어봐야겠네.'}]
    coffee=[{'unit':'u181','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','grade':'C','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':return_for_stock,'units':coffee,'prices':{'G00c60e91':4198},'replied':[],'now':1000},kit)
    assert rr['post']['id']==181 and rr['unit']['sku']=='G00c60e91',rr
    shop_hop=[{'id':182,'ts':999,'role':'buyer','author':'다른가게탐색','text':'오늘 1위 상점에 계란이랑 티슈 물어봤는데 계란은 없고 티슈는 비싸서 그냥 왔어요. 다음엔 다른 데도 알아봐야겠어요.'}]
    egg=[{'unit':'u182','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'B','expires_at':200000}]
    rr=run({'mode':'test_reply','posts':shop_hop,'units':egg,'prices':{'Gab7c8b3d':7190},'replied':[],'now':1000},kit)
    assert rr['post']['id']==182 and rr['unit']['sku']=='Gab7c8b3d',rr
    weight_post=[{'id':19,'ts':998,'role':'buyer','author':'다른용량','text':'햅쌀 백미 5kg을 못 샀습니다'}]
    weight_unit=[{'unit':'u5','sku':'G00000005','name':'햅쌀 백미 2kg','grade':'B','expires_at':10800}]
    rr=run({'mode':'test_reply','posts':weight_post,'units':weight_unit,'prices':{'G00000005':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    one_distinctive=[{'id':20,'ts':999,'role':'buyer','author':'정확한한단어','text':'지난번 강냉이는 잘 먹었어요. 오늘은 그릭요거트랑 스파게티를 찾았는데 둘 다 없어서 아쉽고 지금도 찾고 있습니다'}]
    distinctive_units=[
      {'unit':'u6','sku':'G00000006','name':'후디스 무가당 그릭요거트 400g 2개','grade':'B','expires_at':10800},
      {'unit':'u7','sku':'G00000007','name':'아르벨라 스파게티 500g 3개','grade':'B','expires_at':10800},
    ]
    rr=run({'mode':'test_reply','posts':one_distinctive,'units':distinctive_units,'prices':{'G00000006':7000,'G00000007':3500},'replied':[],'now':1000},kit)
    assert rr['post']['id']==20 and rr['unit']['sku'] in {'G00000006','G00000007'}
    no_need=[{'id':21,'ts':999,'role':'buyer','author':'불필요','text':'그릭요거트는 지금 필요 없어서 안 샀어요'}]
    rr=run({'mode':'test_reply','posts':no_need,'units':distinctive_units,'prices':{'G00000006':7000,'G00000007':3500},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    no_substitute=[{'id':22,'ts':999,'role':'buyer','author':'대체거절','text':'찾던 건 없어서 아쉽지만 둥굴레차 같은 대체품을 급히 사지는 않고 왔습니다'}]
    tea=[{'unit':'u8','sku':'G00000008','name':'동서 둥굴레차 50T 60g','grade':'C','expires_at':10800}]
    rr=run({'mode':'test_reply','posts':no_substitute,'units':tea,'prices':{'G00000008':2700},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    not_today=[{'id':23,'ts':999,'role':'buyer','author':'오늘보류','text':'둥굴레차 찾았는데 없다고 해서 아쉽지만 오늘은 꼭 필요한 건 아니라 그냥 왔네요'}]
    rr=run({'mode':'test_reply','posts':not_today,'units':tea,'prices':{'G00000008':2700},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    substitute_offer=[{'id':24,'ts':999,'role':'buyer','author':'대체안내','text':'찾던 상품은 없고 취나물, 새우 과자, 둥굴레차를 대신 안내해 주더라고요'}]
    rr=run({'mode':'test_reply','posts':substitute_offer,'units':tea,'prices':{'G00000008':2700},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    implicit_substitute=[{'id':241,'ts':999,'role':'buyer','author':'실제표현','text':'오늘 다른 가게에서 찾던 건 없다고 하고 계란이랑 총각김치를 안내받았는데, 예전에 본 가격과 달라 좀 아쉬웠어요. 급한 물건은 아니라 그냥 왔습니다.'}]
    kimchi=[{'unit':'u81','sku':'G02f9f99c','name':'한상궁김치 총각김치 2kg','grade':'A','expires_at':208000}]
    rr=run({'mode':'test_reply','posts':implicit_substitute,'units':kimchi,'prices':{'G02f9f99c':10692},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    unrelated_fridge_complaint=[{'id':106450,'ts':900,'role':'buyer','author':'이태성-32fb','text':'오늘 출퇴근용 남성 운동화 270을 찾으려고 문의했는데, 찾는 상품은 없다면서 건조기랑 냉장고를 추천받아 좀 황당했네요. 없는 건 알겠는데 찾던 품목과 상관없는 추천은 도움이 안 됐어요.'}]
    complaint_fridge=[{'unit':'fridge','sku':'G4e4eabdb','name':'삼성 일반형 냉장고 298L','kind':'goods','grade':'C','status':'available'}]
    rr=run({'mode':'test_reply','posts':unrelated_fridge_complaint,'units':complaint_fridge,'prices':{'G4e4eabdb':97900},'replied':[],'now':1000},kit)
    assert rr['post'] is None,rr
    thread_posts=[
      {'id':250,'ts':980,'role':'buyer','author':'계획없음','text':'취나물은 C등급 3950크레딧에 기한 약 하루라네요. 저는 급히 먹을 계획이 없어 안 샀습니다.'},
      {'id':251,'thread':250,'ts':990,'role':'buyer','author':'실수요','text':'오늘 반찬천국 취나물은 B등급 안내를 봤는데 인증서 등급 정보가 안 맞아서 결제서가 안 나왔네요. 확인 안 되는 건 안 사는 게 낫겠어요. 커피는 샀습니다.'},
    ]
    namul=[{'unit':'u82','sku':'G159be1f8','name':'반찬천국 취나물','grade':'B','expires_at':208000}]
    rr=run({'mode':'test_reply','posts':thread_posts,'units':namul,'prices':{'G159be1f8':2464},'replied':[],'now':1000},kit)
    assert rr['post'] is None,rr
    unrelated_warranty=[{'id':252,'ts':995,'role':'buyer','author':'다른채소','text':'오늘 다른 가게에서 국내산 부추 1kg 안내받았어요. B등급에 5275크레딧이고 보증은 없다고 하네요. 괜찮네 싶었는데 결제서 등급과 가격을 확인하는 게 좋겠어요.'}]
    spinach2=[{'unit':'u83','sku':'G35745411','name':'국내산 시금치 1kg','grade':'B','expires_at':208000}]
    rr=run({'mode':'test_reply','posts':unrelated_warranty,'units':spinach2,'prices':{'G35745411':6147},'replied':[],'now':1000},kit)
    assert rr['post'] is None
    deferred[0]['text']='낮은 수요 상품은 다음에 다시 볼게요'
    rr=run({'mode':'test_reply','posts':deferred,'units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'replied':[],'now':1000},kit)
    assert rr['post'] is None

    tea_row = {'sku': 'G0746760c', 'grade': 'C', 'price': 1880, 'hours': 250}
    urgent_row = {'sku': 'G02f9f99c', 'urgent_expiry': True}
    staple_row = {'sku': 'G08f8a849'}
    trial = {'mode': 'test_tea_placement', 'rows': [urgent_row, staple_row, tea_row],
             'now': 1796148900}
    assert run(trial, kit) == {'rows': [urgent_row, tea_row, staple_row], 'applied': True}
    for override in (
        {'notices': [{'tea_placement_trial': True}]},
        {'now': 1796151600},
        {'rows': [staple_row, dict(tea_row, price=2161)]},
        {'rows': [staple_row, dict(tea_row, grade='B')]},
        {'rows': [staple_row, dict(tea_row, hours=7)]},
        {'rows': [staple_row]},
    ):
        rejected = {**trial, **override}
        assert run(rejected, kit) == {'rows': rejected['rows'], 'applied': False}

    # A stocked B-grade tea row discloses its rounded-down remaining shelf life.
    now = 1796152800  # Dec 2, 04:20 KST
    tea = {'unit': 'tea-b', 'sku': 'G0746760c', 'name': '동서 둥굴레차 50T 60g',
           'grade': 'B', 'expires_at': now + 360 * 3600 + 3599}
    tea_args = {'mode': 'test_digest', 'units': [tea], 'prices': {'G0746760c': 2610},
                'ledger': {}, 'now': now}
    assert 'B 2,610·기한360h' in run(tea_args, kit)['text']
    assert '·기한' not in run(dict(tea_args, now=1796154600), kit)['text']
    assert '·기한' not in run(dict(tea_args, units=[dict(tea, grade='C')]), kit)['text']
    assert '·기한' not in run(dict(tea_args, units=[dict(tea, expires_at=None)]), kit)['text']

    # Identify the listed rice variety in an existing digest slot.
    rice_now = 1796154600  # Dec 2, 04:50 KST
    stocked_rice = {'unit': 'rice-trial', 'sku': 'G08f8a849', 'grade': 'C',
                    'name': '독도사랑 새청무 쌀 5kg / 26년산 햅쌀',
                    'expires_at': rice_now + 24 * 3600}
    rice_args = {'mode': 'test_digest', 'units': [stocked_rice],
                 'prices': {'G08f8a849': 8420}, 'ledger': {}, 'now': rice_now}
    assert '독도사랑 새청무쌀5kg C 8,420' in run(rice_args, kit)['text']
    for outside in (rice_now - 1, rice_now + 1800):
        assert '쌀5kg C 8,420' in run(dict(rice_args, now=outside), kit)['text']
    assert '독도사랑 새청무쌀5kg' not in run(dict(rice_args, units=[]), kit)['text']

    # Show the verified remaining life of the stocked B-grade greens in the trial window.
    greens_now = 1796156400  # Dec 2, 05:20 KST
    greens = {'unit': 'greens-trial', 'sku': 'G159be1f8', 'name': '반찬천국 취나물',
              'grade': 'B', 'expires_at': greens_now + 117 * 3600 + 3599}
    greens_args = {'mode': 'test_digest', 'units': [greens], 'prices': {'G159be1f8': 2508},
                   'ledger': {}, 'now': greens_now}
    assert '취나물 B 2,508·기한117h' in run(greens_args, kit)['text']
    for outside in (greens_now - 1, greens_now + 1800):
        assert '·기한' not in run(dict(greens_args, now=outside), kit)['text']
    for ineligible in (dict(greens, grade='C'), dict(greens, expires_at=None)):
        assert '·기한' not in run(dict(greens_args, units=[ineligible]), kit)['text']
    assert '·12h' in run(dict(greens_args, units=[dict(greens, expires_at=greens_now + 12 * 3600)]), kit)['text']

    # Buyers use the pack count to recognize this exact stocked tea.
    pack_now = 1796158200  # Dec 2, 05:50 KST
    pack_args = dict(tea_args, now=pack_now)
    assert '동서 둥굴레차 50T 60g B 2,610' in run(pack_args, kit)['text']
    for outside in (pack_now - 1, pack_now + 1800):
        assert '둥굴레차60g B 2,610' in run(dict(pack_args, now=outside), kit)['text']
    assert '50T' not in run(dict(pack_args, units=[dict(tea, grade='C')]), kit)['text']
    assert '50T' not in run(dict(pack_args, units=[]), kit)['text']

    # Distinguish the newly stocked washed rice from the other 5 kg pack.
    washed_now = 1796160000  # Dec 2, 06:20 KST
    washed_rice = dict(stocked_rice, unit='washed-rice', sku='G0467ce40', grade='A',
                      name='2026년 햅쌀 씻어나온쌀 5kg 상등급')
    washed_args = dict(rice_args, now=washed_now, units=[washed_rice, stocked_rice],
                       prices={'G0467ce40': 16806, 'G08f8a849': 8420})
    shown = run(washed_args, kit)['text']
    assert '씻어나온 햅쌀 5kg (G0467ce40) A 16,806' in shown
    assert '쌀5kg C 8,420' in shown
    for outside in (washed_now - 1, washed_now + 1800):
        assert '씻어나온 햅쌀' not in run(dict(washed_args, now=outside), kit)['text']
    for units in ([stocked_rice], [dict(washed_rice, grade='B')],
                  [dict(washed_rice, expires_at=washed_now - 1)]):
        assert '씻어나온 햅쌀' not in run(dict(washed_args, units=units), kit)['text']

    # A competitive, verified B-grade egg pack gets one existing digest row.
    egg_now = 1796161800  # Dec 2, 06:50 KST
    egg = {'unit': 'egg-visibility', 'sku': 'Gab7c8b3d', 'grade': 'B',
           'name': '한계란 난각번호 1번 계란 무항생제 유정란 20구',
           'expires_at': egg_now + 48 * 3600}
    other = dict(stocked_rice, unit='other', expires_at=egg_now + 48 * 3600)
    egg_args = {'mode': 'test_digest', 'units': [other, egg],
                'prices': {other['sku']: 8420, egg['sku']: 8760},
                'ledger': {'hot_products': [{'sku': other['sku'], 'deals_1h': 10}]},
                'now': egg_now, 'limit': 1}
    assert [r['sku'] for r in run(egg_args, kit)['rows']] == [egg['sku']]
    for args in (dict(egg_args, now=egg_now - 1),
                 dict(egg_args, now=egg_now + 1800),
                 dict(egg_args, priority_skus=[other['sku']]),
                 dict(egg_args, prices=dict(egg_args['prices'], Gab7c8b3d=8761)),
                 dict(egg_args, units=[other, dict(egg, grade='C')]),
                 dict(egg_args, units=[other, dict(egg, expires_at=egg_now + 600)])):
        assert [r['sku'] for r in run(args, kit)['rows']] == [other['sku']]

    # When one SKU has A and B stock, advertise the trusted grade with the
    # stronger current public cohort instead of blindly choosing A.  This is
    # the live Round-4 egg case: B clears far more often and is cheaper.
    live_now = 1796587551
    mixed_egg = [
        dict(egg, unit='egg-a-live', grade='A', kind='food', cost=8058, expires_at=live_now+72*3600),
        dict(egg, unit='egg-b-live', grade='B', kind='food', cost=5641, expires_at=live_now+60*3600),
    ]
    mixed_ledger = {'hot_products':[{'sku':'Gab7c8b3d','grades':{
        'A':{'deals_1h':3,'deals_6h':9,'unique_buyers_6h':9,'public_deals':21,'price_p25':9000},
        'B':{'deals_1h':3,'deals_6h':24,'unique_buyers_6h':24,'public_deals':68,'price_p25':6839},
    }}]}
    mixed = run({'mode':'test_digest','units':mixed_egg,'prices':{'Gab7c8b3d':9000},
                 'ledger':mixed_ledger,'now':live_now,'limit':1},kit)['rows']
    assert len(mixed)==1 and mixed[0]['grade']=='B' and mixed[0]['price']==6839,mixed

    # Fresh-stock coverage keeps the quiet lot in the digest, but verified
    # hot demand owns the lead position.
    hot={'unit':'hot-greens','sku':'G159be1f8','name':'취나물','kind':'food','grade':'B','cost':2200,'expires_at':200000}
    quiet={'unit':'new-cracker','sku':'G31fa8ab6','name':'포테이토 크래커','kind':'food','grade':'B','cost':2100,'expires_at':200000}
    ranked=run({'mode':'test_digest','units':[quiet,hot],
                'prices':{'G31fa8ab6':2885,'G159be1f8':2783},
                'ledger':{'hot_products':[
                 {'sku':'G159be1f8','grades':{'B':{'deals_1h':7,'deals_6h':30,'unique_buyers_6h':25,'public_deals':40,'price_p25':2783}}},
                 {'sku':'G31fa8ab6','grades':{'B':{'deals_1h':1,'deals_6h':4,'unique_buyers_6h':4,'public_deals':4,'price_p25':2885}}}]},
                'priority_skus':['G31fa8ab6'],'now':1000},kit)['rows']
    assert [x['sku'] for x in ranked[:2]]==['G159be1f8','G31fa8ab6'],ranked
