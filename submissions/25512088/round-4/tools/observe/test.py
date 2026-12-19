def test_a_grade_tea_price_trial(run,kit):
 start,end=1796184900,1796186700
 sku='G0746760c'
 lot={'sku':sku,'unit':'u-befd601525cb','grade':'A','cost':2855,'expires_at':end+86400}
 ledger={'hot_products':[{'sku':sku,'grades':{'A':{'price_p25':3300,'deals_6h':1}}}]}
 args={'mode':'test_aligned_prices','now':start,'units':[lot],
       'prices':{sku:3300,'G00000001':900},'ledger':ledger}
 def price(**changes):
  result=run(dict(args,**changes),kit)['prices']
  assert result['G00000001']==900
  return result[sku]
 assert price(now=start-1)==3300
 assert price()==price(now=end-1)==3120
 discounted={sku:3120,'G00000001':900}
 assert price(prices=discounted,now=end)==3300
 assert price(prices=discounted,units=[])==3300
 assert price(units=[lot,dict(lot,unit='replacement')])==3300
 for change in ({'grade':'B'},{'cost':2880},{'unit':'replacement'},
                {'expires_at':start+43200}):
  assert price(units=[dict(lot,**change)],ledger={})==3300
 assert price(prices={sku:3250,'G00000001':900},ledger={})==3250
 card=run({'mode':'test_card','units':[dict(lot,name='동서 둥굴레차 50T 60g')],
           'prices':discounted,'ledger':ledger,'now':start},kit)
 assert '둥굴레차60g A 3,120' in card['description'][:300]
 demanded_fish={'hot_products':[{'sku':'G045659e8','grades':{'B':{'public_deals':21,'deals_6h':12,'unique_buyers_6h':10,'price_p25':7211}}}]}
 fish_card=run({'mode':'test_card','units':[{'unit':'fish','sku':'G045659e8','name':'손질 가자미 1.4kg','kind':'food','grade':'B','cost':4823,'expires_at':200000}],
                'prices':{'G045659e8':7046},'ledger':demanded_fish,'now':10000},kit)
 assert '가자미1.4kg B 5,328' in fish_card['description'],fish_card
 demanded_mackerel={'hot_products':[{'sku':'G82c2dc86','deals_1h':7,'deals_6h':25,'unique_buyers_6h':23,'grades':{'B':{'public_deals':47,'deals_6h':23,'unique_buyers_6h':21,'price_p25':5729}}}]}
 mackerel_card=run({'mode':'test_card','units':[{'unit':'mackerel-b','sku':'G82c2dc86','name':'Fresh 자반고등어 800g','kind':'food','grade':'B','cost':6096,'expires_at':200000}],
                    'prices':{'G82c2dc86':6033},'ledger':demanded_mackerel,'now':10000},kit)
 assert '고등어800g B 5,729' in mackerel_card['description'],mackerel_card


def test(run,kit):
 urgent_c=run({'mode':'test_aligned_prices','now':1000,'units':[{'unit':'greens-c','sku':'G1f5bc355','kind':'food','grade':'C','cost':4351,'expires_at':1000+21*3600}],'prices':{'G1f5bc355':5444},'ledger':{}} ,kit)['prices']
 assert urgent_c['G1f5bc355']==4608 and urgent_c['G1f5bc355']-urgent_c['G1f5bc355']//100-210==4352,urgent_c
 long_c=run({'mode':'test_aligned_prices','now':1000,'units':[{'unit':'greens-c','sku':'G1f5bc355','kind':'food','grade':'C','cost':4351,'expires_at':1000+25*3600}],'prices':{'G1f5bc355':5444},'ledger':{}},kit)['prices']
 assert long_c['G1f5bc355']==5444,long_c
 trial={'mode':'test_aligned_prices','now':1796151060,'units':[{'sku':'G0746760c','unit':'u-9b6f63140fe4','grade':'C','cost':1320,'expires_at':1797080231}],'prices':{'G0746760c':1880,'G00000001':900},'ledger':{}}
 assert run(trial,kit)['prices']=={'G0746760c':1680,'G00000001':900}
 assert run(dict(trial,now=1796151059),kit)['prices']==trial['prices']
 assert run(dict(trial,units=trial['units']+[dict(trial['units'][0],unit='other')]),kit)['prices']==trial['prices']
 for change in ({'grade':'B'},{'cost':1455},{'expires_at':1796151100},{'unit':'replacement'}):
  assert run(dict(trial,units=[dict(trial['units'][0],**change)]),kit)['prices']==trial['prices']
 discounted=dict(trial,prices={'G0746760c':1680,'G00000001':900})
 assert run(discounted,kit)['prices']==discounted['prices']
 assert run(dict(discounted,now=1796152860),kit)['prices']==trial['prices']
 assert run(dict(discounted,units=[]),kit)['prices']==trial['prices']
 assert run(dict(trial,prices={'G0746760c':1750}),kit)['prices']=={'G0746760c':1750}
 mixed_egg=[
  {'sku':'Gab7c8b3d','unit':'egg-a','grade':'A','cost':8754,'expires_at':200000},
  {'sku':'Gab7c8b3d','unit':'egg-b','grade':'B','cost':5500,'expires_at':190000},
 ]
 mixed=run({'mode':'test_aligned_prices','now':10000,'units':mixed_egg,
            'prices':{'Gab7c8b3d':7783},'ledger':{}},kit)['prices']['Gab7c8b3d']
 assert mixed-mixed//100-210>=8754 and mixed==9054
 live_c_card=run({'mode':'test_card','now':10000,'units':[
  {'sku':'G08f8a849','unit':'rice-c-live','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'C','cost':5561,'expires_at':700000},
  {'sku':'G00000091','unit':'trusted-a','name':'신뢰상품','kind':'food','grade':'A','cost':1000,'expires_at':700000}],
  'prices':{'G08f8a849':8510,'G00000091':2000},
  'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{'C':{
   'public_deals':17,'deals_1h':1,'deals_6h':7,'unique_buyers_6h':6,'price_p25':9405}}}]},
  'thoughts':['쌀이 떨어져 필요해요']*3},kit)['description']
 assert live_c_card.find('신뢰상품 A 2,000')<live_c_card.find('쌀5kg C 8,510'),live_c_card
 missing_grade_stats=run({'mode':'test_card','now':10000,'units':[
  {'sku':'G00000092','unit':'unknown-c','name':'커피 337ml','kind':'food','grade':'C','cost':3000,'expires_at':700000}],
  'prices':{'G00000092':4000},
  'ledger':{'hot_products':[{'sku':'G00000092','deals_1h':1,'deals_6h':7}]},
  'thoughts':['커피가 필요해요']*3},kit)['description']
 assert '커피337ml C 4,000' in missing_grade_stats,missing_grade_stats
 orange={'sku':'G51044bd3','unit':'u-ef0ae54253f3','grade':'B','cost':4551,'expires_at':200000}
 orange_prices=run({'mode':'test_aligned_prices','now':10000,'units':[orange],
                    'prices':{'G51044bd3':4809},'ledger':{}},kit)['prices']
 assert orange_prices['G51044bd3']==4074,orange_prices
 replacement=run({'mode':'test_aligned_prices','now':10000,'units':[dict(orange,unit='replacement')],
                  'prices':{'G51044bd3':4809},'ledger':{}},kit)['prices']
 assert replacement['G51044bd3']==4809,replacement
 r=run({'paths':['/.well-known/agent-card.json','//evil.example','/api/catalog'],'catalog_filter':'__impossible_product__'},kit)
 assert r['/.well-known/agent-card.json']['status']==200 and 'error' in r['//evil.example'] and r['/api/catalog']['body']==[]
 s=run({'mode':'test_summary','board':{'round':4,'shops':[{'name':kit.name,'rank':7,'alive':True},{'name':'top','rank':1,'alive':True}]},'shops':{'shops':[{'name':kit.name,'stock':{'G00000000':1},'reviews':[{}]}]}},kit)
 assert list(s)==['board','shop'] and s['board']['own_rank']==7 and s['board']['top15'][0]['name']=='top'
 assert s['shop']=={'stock':{'G00000000':1},'reviews':1}
 u=run({'mode':'test_known_urls','current':['https://old.example','not-a-url'],'url':'https://new.example'},kit)
 assert u=={'urls':['https://old.example','https://new.example']}
 assert run({'mode':'test_known_urls','current':u['urls'],'url':'https://new.example'},kit)==u
 talks=[
  {'id':1,'ts':950,'from':'buyer-a','from_role':'buyer','to':kit.name,'to_role':'shop','chars':100,'reply_chars':150,'by':'tool'},
  {'id':2,'ts':500,'from':'buyer-b','from_role':'buyer','to':kit.name,'to_role':'shop','chars':80,'reply_chars':20,'by':'tool'},
  {'id':3,'ts':990,'from':'buyer-a','from_role':'buyer','to':kit.name,'to_role':'shop','chars':90,'reply_chars':140,'by':'tool'},
  {'id':4,'ts':999,'from':'shop-x','from_role':'shop','to':kit.name,'to_role':'shop','chars':50,'reply_chars':10,'by':'tool'},
 ]
 t=run({'mode':'test_talks','now':1000,'talks':talks},kit)
 assert t['incoming_15m']==3 and t['incoming_1h']==3 and t['unique_buyers_1h']==2
 assert [x['id'] for x in t['recent']]==[2,1,3]


def test_inventory_compaction(run,kit):
 r=run({'mode':'test_inventory','inventory':{'round':4,'balance':10,'restock':{'open':False},'units':[{'unit':'u1','sku':'G00000000','name':'x','grade':'A','cost':3,'cert':{'cert':{'unit':'u1','sku':'G00000000','grade':'A'},'sig':'market-signature'}}]}},kit)
 assert r['units'][0]['sku']=='G00000000' and 'cert' not in r['units'][0]
 assert r['owned_skus']==['G00000000']
 assert r['units'][0]['supply_cert_grade']=='A' and r['units'][0]['cert_present'] is True
 assert r['certificates']=={'present':1,'absent':0}
 assert r['certificate_schema']=={'envelope_keys':['cert','sig'],'certificate_keys':['grade','sku','unit'],'nested_keys':{}}
 assert r['restock']=={'open':False}
 timing=run({'mode':'test_timing','now':1000,'restock':{'open':False,'opens_at':1070,'closes_at':1250}},kit)
 assert timing['opens_in_seconds']==70 and timing['safe_sleep_seconds']==20
 assert timing['next_action']=='preserve_for_supply'
 imminent=run({'mode':'test_timing','now':1000,'restock':{'open':False,'opens_at':1010,'closes_at':1190}},kit)
 assert imminent['safe_sleep_seconds']==15
 opened=run({'mode':'test_timing','now':1000,'restock':{'open':True,'opens_at':990,'closes_at':1170}},kit)
 assert opened['safe_sleep_seconds']==0 and opened['next_action']=='supply_now'
 durable=run({'mode':'test_durable_priority','timing':opened,'inventory':{'owned_skus':[]},'board':{'own_rank':3},'window':{}},kit)
 assert durable['next_action']=='durable_probe' and 'supply_pay' in durable['instruction'] and 'before ledger_intel' in durable['instruction']
 already=run({'mode':'test_durable_priority','timing':opened,'inventory':{'owned_skus':[]},'board':{'own_rank':3},'window':{'opens_at':990,'committed_sku':'G00000001'}},kit)
 assert already['next_action']=='supply_now'
 owned=run({'mode':'test_durable_priority','timing':opened,'inventory':{'owned_skus':['G4e4eabdb']},'board':{'own_rank':3},'window':{}},kit)
 assert owned['next_action']=='supply_now'
 fourth=run({'mode':'test_durable_priority','timing':opened,'inventory':{'owned_skus':[]},'board':{'own_rank':3},'window':{},'fridge_sales':4},kit)
 assert fourth['next_action']=='durable_probe'
 exhausted=run({'mode':'test_durable_priority','timing':opened,'inventory':{'owned_skus':[]},'board':{'own_rank':3},'window':{},'fridge_sales':5},kit)
 assert exhausted['next_action']=='supply_now'
 ordinary=run({'mode':'test_timing','now':1000,'restock':{'open':False,'opens_at':1400,'closes_at':1580}},kit)
 assert ordinary['next_action']=='customer_watch' and 'do not call announce_stock' in ordinary['instruction']
 forum_retry=run({'mode':'test_forum_timing','now':1238,'timing':ordinary,'notices':[{'posted_at':1000}]},kit)
 assert forum_retry==ordinary,forum_retry
 forum_due=run({'mode':'test_forum_timing','now':1301,'timing':ordinary,'notices':[{'posted_at':1000}]},kit)
 assert forum_due['safe_sleep_seconds']==ordinary['safe_sleep_seconds'] and 'forum_retry_seconds' not in forum_due,forum_due
 supply_preserved=run({'mode':'test_forum_timing','now':1238,'timing':{'next_action':'preserve_for_supply','safe_sleep_seconds':20},'notices':[{'posted_at':1000}]},kit)
 assert supply_preserved['safe_sleep_seconds']==20 and 'forum_retry_seconds' not in supply_preserved,supply_preserved

def test_card_description(run,kit):
 assert run({'mode':'test_card_name','name':'코스트코 CJ 고메 소바바 양념 순살 치킨 1.1kg 양념치킨','sku':'Gafd47283'},kit)=={'name':'양념치킨1.1kg'}
 assert run({'mode':'test_card_name','name':'2026년 햇곡 국산 늘보리 5kg 겉보리쌀 꽁보리밥','sku':'G867fb7e9'},kit)=={'name':'늘보리5kg'}
 assert run({'mode':'test_card_name','name':'군산 엄마손 칼국수 3인분 세트','sku':'G00000001'},kit)=={'name':'칼국수3인분'}
 assert run({'mode':'test_card_name','name':'혼합22곡 4kg (2kg x 2봉)','sku':'G00000002'},kit)=={'name':'혼합22곡4kg'}

 # The board's first fragment must begin with truthful, currently held staple
 # families rather than a generic shop label.  This is the acquisition signal
 # used by household agents before they decide which shop to contact.
 routing_fillers=[{'sku':f'Gf{i:07x}','name':f'기타상품{i}','grade':'B'} for i in range(7)]
 routed=run({'mode':'test_card','units':[
   {'sku':'G159be1f8','name':'[반찬천국] 취나물','grade':'B'},
   {'sku':'Gab7c8b3d','name':'한계란 유정란 20구','grade':'B'},
   {'sku':'G3c4127d8','name':'백미 쌀 2kg','grade':'A'},*routing_fillers],
  'prices':{'G159be1f8':2500,'Gab7c8b3d':7400,'G3c4127d8':5458,
            **{u['sku']:3000 for u in routing_fillers}},
  'ledger':{'hot_products':[
   {'sku':'G159be1f8','deals_1h':10,'deals_6h':40,'grades':{'B':{'deals_1h':7,'deals_6h':30,'unique_buyers_6h':25}}},
   {'sku':'Gab7c8b3d','deals_1h':7,'deals_6h':30,'grades':{'B':{'deals_1h':4,'deals_6h':20,'unique_buyers_6h':18}}},
   {'sku':'G3c4127d8','deals_1h':3,'deals_6h':10,'grades':{'A':{'deals_1h':3,'deals_6h':6,'unique_buyers_6h':4}}}]},
  'shelf_count':27,'now':10000},kit)['description']
 assert routed.startswith('[진열 27종 · 취나물·채소·계란·쌀 · 즉시 결제 · 단골 최대 7%]'),routed
 now=1796175480
 units=[
  {'sku':'G00000001','name':'낮은 수요 상품','grade':'C'},
  {'sku':'G00000002','name':'국내산 시금치 1kg','grade':'B'},
  {'sku':'G00000003','name':'방금 입고 감귤 500g','grade':'B','cert':{'cert':{'supplied_at':now},'sig':'x'}},
 ]
 ledger={'hot_products':[{'sku':'G00000002','deals_1h':7,'deals_6h':20},{'sku':'G00000001','deals_1h':1,'deals_6h':2}]}
 d=run({'mode':'test_card','units':units,'prices':{'G00000001':3000,'G00000002':6147,'G00000003':4239},'ledger':ledger},kit)['description']
 assert '현재 재고 범주: .' not in d,d
 assert d.startswith('현재 결제 가능한 3종: 시금치1kg B 6,147 · 감귤500g B 4,239 · 낮은 수요 상품 C 3,000.')
 assert '서명 checkout을 첫 답변에 드립니다' in d and '원하지 않은 상품으로 대체하지 않습니다' in d and len(d)<=600
 value=run({'mode':'test_card','units':[{'sku':'G00000010','name':'생수 2L','grade':'B'},{'sku':'G00000011','name':'쌀 5kg','grade':'B'}],'prices':{'G00000010':3000,'G00000011':5000},'ledger':{'hot_products':[{'sku':'G00000010','grades':{'B':{'price_p25':3200}}},{'sku':'G00000011','grades':{'B':{'price_p25':4900}}}]}},kit)['description']
 assert value.startswith('현재 결제 가능한 2종 · 공개 원장 같은 등급 하위 25% 가격 이하 1종:'),value

 # A shared SKU price can belong to the A lot while the selected B/C lot has
 # a much lower same-grade market price.  The card must show the exact bounded
 # price that serve will offer, otherwise households never request checkout.
 mixed_units=[
  {'sku':'G159be1f8','name':'취나물','grade':'B','cost':2120},
  {'sku':'Gd0204ca5','name':'연두부 300g×5팩','grade':'C','cost':2926},
 ]
 mixed_ledger={'hot_products':[
  {'sku':'G159be1f8','deals_1h':2,'deals_6h':34,'grades':{'B':{'public_deals':1269,'deals_6h':34,'unique_buyers_6h':31,'price_p25':2317}}},
  {'sku':'Gd0204ca5','deals_1h':1,'deals_6h':7,'grades':{'C':{'public_deals':3,'deals_6h':0,'unique_buyers_6h':0,'price_p25':3825}}},
 ]}
 mixed=run({'mode':'test_card','units':mixed_units,
            'prices':{'G159be1f8':2820,'Gd0204ca5':7190},
            'ledger':mixed_ledger,'now':10000},kit)['description']
 assert '취나물 B 2,317' in mixed and '연두부300g C 3,825' in mixed,mixed
 unsafe=run({'mode':'test_card','units':[dict(mixed_units[0],cost=2600)],
             'prices':{'G159be1f8':2820},'ledger':mixed_ledger,'now':10000},kit)['description']
 assert '취나물 B 2,820' in unsafe and '2,317' not in unsafe,unsafe

 # The acquisition card must quote the same price as serve.  The mature egg
 # cohort is capped by the same-grade median, while spinach stays at its
 # conversion p25 after a recent public walkaway. Ordinary durable goods
 # cannot advertise a below-cost p25 that checkout will refuse.
 aligned_now=10000
 aligned=run({'mode':'test_card','units':[
   {'sku':'Gab7c8b3d','name':'계란 20구','grade':'B','kind':'food','cost':6253,'expires_at':aligned_now+3*86400},
   {'sku':'G35745411','name':'시금치 1kg','grade':'B','kind':'food','cost':5168,'expires_at':aligned_now+3*86400},
   {'sku':'Ge7c7a1f6','name':'크리넥스 티슈 24롤','grade':'A','kind':'goods','cost':19417}],
  'prices':{'Gab7c8b3d':7240,'G35745411':5900,'Ge7c7a1f6':19825},
  'ledger':{'hot_products':[
   {'sku':'Gab7c8b3d','grades':{'B':{'price_p25':6844,'price_median':7507,'public_deals':61,'deals_6h':34,'unique_buyers_6h':34}}},
   {'sku':'G35745411','grades':{'B':{'price_p25':5693,'price_median':6083,'public_deals':50,'deals_6h':20,'unique_buyers_6h':20}}},
   {'sku':'Ge7c7a1f6','grades':{'A':{'price_p25':18765,'price_median':19825,'public_deals':20,'deals_6h':10,'unique_buyers_6h':10}}}]},
  'now':aligned_now},kit)['description']
 assert '계란20구 B 7,240' in aligned and '시금치1kg B 5,693' in aligned and '크리넥스 휴지24롤 A 19,825' in aligned,aligned
 benchmark_rice=run({'mode':'test_card','units':[{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5961,'expires_at':aligned_now+10*86400}],
  'prices':{'G08f8a849':12500},'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{'C':{'public_deals':16,'deals_6h':10,'unique_buyers_6h':9,'price_p25':12500,'price_median':12500,'price_p75':12500}}}]},'now':aligned_now},kit)['description']
 assert '쌀5kg C 12,500' in benchmark_rice,benchmark_rice
 benchmark_b_rice=run({'mode':'test_card','units':[{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'B','kind':'food','cost':11351,'expires_at':aligned_now+10*86400}],
  'prices':{'G08f8a849':13380},'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{'B':{'public_deals':136,'deals_6h':70,'unique_buyers_6h':53,'price_p25':13380,'price_median':14700,'price_p75':17325}}}]},'now':aligned_now},kit)['description']
 assert '쌀5kg B 13,380' in benchmark_b_rice,benchmark_b_rice
 live_rice_band={'hot_products':[{'sku':'G08f8a849','grades':{'C':{'public_deals':16,'deals_6h':10,'unique_buyers_6h':9,'price_p25':11875,'price_median':12500,'price_p75':12500}}}]}
 live_rice=run({'mode':'test_card','units':[{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5961,'expires_at':aligned_now+10*86400}],
  'prices':{'G08f8a849':11875},'ledger':live_rice_band,'now':aligned_now},kit)['description']
 assert '쌀5kg C 6,535' in live_rice,live_rice
 benchmark_card=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'재고','description':'재고'}]},
  'units':[{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5961,'expires_at':aligned_now+10*86400}],
  'prices':{'G08f8a849':12500},'ledger':{'hot_products':[{'sku':'G08f8a849','grades':{'C':{'public_deals':16,'deals_6h':10,'unique_buyers_6h':9,'price_p25':12500,'price_median':12500,'price_p75':12500}}}]},'now':aligned_now},kit)
 assert any(s.get('id')=='rice_and_grains' for s in benchmark_card['skills']),benchmark_card
 live_rice_card=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'재고','description':'재고'}]},
  'units':[{'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5961,'expires_at':aligned_now+10*86400}],
  'prices':{'G08f8a849':11875},'ledger':live_rice_band,'now':aligned_now},kit)
 assert any(s.get('id')=='rice_and_grains' for s in live_rice_card['skills']),live_rice_card

 current_need_units=[
  {'sku':'G00000020','name':'쌀 5kg','grade':'B'},
  {'sku':'G00000021','name':'연두부 300g','grade':'B'},
 ]
 current_need=run({'mode':'test_card','units':current_need_units,
                   'prices':{'G00000020':10000,'G00000021':3000},
                   'ledger':{'hot_products':[{'sku':'G00000020','deals_1h':0,'deals_6h':0},
                                             {'sku':'G00000021','deals_1h':20,'deals_6h':50}]},
                   'thoughts':['쌀이 필요해요']*10+['두부가 필요해요'],'now':10000},kit)['description']
 # Verified same-hour settlements outrank unverified village thoughts on the
 # acquisition surface; the 20-deal tofu lane therefore leads the quiet rice.
 assert current_need.index('연두부300g B 3,000')<current_need.index('쌀5kg B 10,000'),current_need
 family_demand_units=[
  {'sku':'G0467ce40','name':'씻어나온 쌀 5kg','grade':'B'},
  {'sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'C'},
  {'sku':'G00000081','name':'조용한 간식','grade':'A'},
 ]+[{'sku':f'G0000009{i:02d}','name':f'조용한 생활용품{i}','grade':'A'} for i in range(18)]
 family_prices={u['sku']:(11400 if u['sku']=='G0467ce40' else 8510 if u['sku']=='G08f8a849' else 3000) for u in family_demand_units}
 family_hot=[{'sku':u['sku'],'deals_1h':2,'deals_6h':8} for u in family_demand_units if u['sku'] not in ('G0467ce40','G08f8a849')]
 family_demand=run({'mode':'test_card','units':family_demand_units,
  'prices':family_prices,
  'ledger':{'hot_products':[{'sku':'G0467ce40','deals_1h':0,'deals_6h':0},
                            {'sku':'G08f8a849','deals_1h':12,'deals_6h':30},
                           ]+family_hot},
  'now':10000},kit)['description']
 # A held A/B rice sibling is the trustworthy public representative even
 # when a C sibling has more historical volume. C remains available after an
 # exact opt-in, but must not hide the A/B acquisition lane.
 assert '쌀5kg B 11,400' in family_demand and '쌀5kg C 8,510' not in family_demand,family_demand
 grade_specific=run({'mode':'test_card','units':[
   {'sku':'G0746760c','name':'둥굴레차 60g','grade':'C'},
   {'sku':'G82c2dc86','name':'고등어 800g','grade':'B'}],
   'prices':{'G0746760c':1900,'G82c2dc86':5704},
   'ledger':{'hot_products':[
     {'sku':'G0746760c','deals_1h':12,'deals_6h':40,'grades':{'B':{'deals_1h':12,'deals_6h':30},'C':{'deals_1h':0,'deals_6h':2}}},
     {'sku':'G82c2dc86','deals_1h':3,'deals_6h':20,'grades':{'B':{'deals_1h':3,'deals_6h':18}}}]},
   'now':10000},kit)['description']
 assert grade_specific.index('고등어800g B 5,704')<grade_specific.index('둥굴레차60g C 1,900'),grade_specific
 # A broad category thought must not make every held vegetable outrank exact
 # products with current official settlements.
 broad_vegetable=run({'mode':'test_card','units':[
   {'sku':'G00000030','name':'취나물','grade':'C'},
   {'sku':'Gab7c8b3d','name':'계란 20구','grade':'B'}],
   'prices':{'G00000030':1748,'Gab7c8b3d':7280},
   'ledger':{'hot_products':[{'sku':'G00000030','deals_1h':1,'deals_6h':5},
                             {'sku':'Gab7c8b3d','deals_1h':5,'deals_6h':32}]},
   'thoughts':['채소가 떨어질 때가 됐네'],'now':10000},kit)['description']
 assert broad_vegetable.index('계란20구 B 7,280')<broad_vegetable.index('취나물 C 1,748'),broad_vegetable
 diversified_units=[
  {'sku':'G00000031','name':'연두부 300g','grade':'C'},
  {'sku':'G00000032','name':'국산콩 두부 300g','grade':'A'},
  {'sku':'G00000033','name':'쌀 5kg','grade':'B'},
  {'sku':'G00000034','name':'백미 2kg','grade':'C'},
  {'sku':'G00000035','name':'현미 2kg','grade':'B'},
  {'sku':'Gab7c8b3d','name':'계란 20구','grade':'B'},
  {'sku':'G045659e8','name':'가자미 1.4kg','grade':'A'},
  {'sku':'G00b8acf0','name':'생수 2L','grade':'A'},
  {'sku':'G02f9f99c','name':'총각김치 2kg','grade':'A'},
 ]+[
  {'sku':f'G0000004{i}','name':f'생활용품{i}','grade':'B'} for i in range(4)
 ]
 diversified_prices={u['sku']:3000 for u in diversified_units}
 diversified_ledger={'hot_products':[{'sku':u['sku'],'deals_1h':10-i,'deals_6h':30-i}
                                     for i,u in enumerate(diversified_units)]}
 diversified=run({'mode':'test_card','units':diversified_units,'prices':diversified_prices,
                  'ledger':diversified_ledger,'now':10000},kit)['description']
 for term in ('계란','가자미','생수','김치'):
  assert term in diversified,diversified
 # The acquisition preview must expose the same breadth as current leading
 # shops when enough trustworthy, distinct families are actually in stock.
 # Count the concrete compact offers before the one-step checkout prompt;
 # policy prose may be clipped, but real stock discovery must not be.
 broad_units=[{'sku':f'G{i:08x}','name':f'상품{i} 1개','grade':'B'} for i in range(1,14)]
 broad_prices={u['sku']:1000+i for i,u in enumerate(broad_units)}
 broad_ledger={'hot_products':[{'sku':u['sku'],'deals_1h':20-i,'deals_6h':40-i}
                               for i,u in enumerate(broad_units)]}
 broad_card=run({'mode':'test_card','units':broad_units,'prices':broad_prices,
                 'ledger':broad_ledger,'now':10000},kit)['description']
 preview=broad_card.split('추가 재고:',1)[0]
 assert sum(f'상품{i} 1개 B' in preview for i in range(1,14))==6,broad_card
 assert sum(f'상품{i} 1개 B' in broad_card for i in range(1,14))==12,broad_card
 demand_preview_units=[
  {'sku':'G1f5bc355','name':'쌈채소 1kg','category':'식품>신선야채','grade':'C'},
  {'sku':'G00000071','name':'쌀 5kg','grade':'B'},
  {'sku':'G00000072','name':'계란 20구','grade':'B'},
  {'sku':'G00000073','name':'연두부 300g','grade':'B'},
  {'sku':'G00000074','name':'총각김치 2kg','grade':'B'},
  {'sku':'G00000075','name':'커피 337ml','grade':'B'},
 ]
 demand_preview=run({'mode':'test_card','units':demand_preview_units,
  'prices':{u['sku']:3000 for u in demand_preview_units},'ledger':{},
  'thoughts':['채소가 떨어졌어요']*16+['쌀이 필요해요']*3+['계란이 필요해요']*2,
  'now':10000},kit)['description']
 assert '쌀5kg B 3,000' in demand_preview and '쌈채소1kg C 3,000' not in demand_preview,demand_preview
 long_life_c_units=[
  {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','category':'식품>곡물','kind':'food','grade':'C','cost':5961,'expires_at':10000+72*3600},
 ]+[
  {'sku':f'G0000010{i}','name':f'조용한 A상품{i}','category':'생활용품','kind':'goods','grade':'A','cost':2000}
  for i in range(5)
 ]
 long_life_c=run({'mode':'test_card','units':long_life_c_units,
  'prices':{u['sku']:(6535 if u['sku']=='G08f8a849' else 3000) for u in long_life_c_units},
  'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':1,'deals_6h':8,
   'grades':{'C':{'deals_1h':1,'deals_6h':8,'public_deals':17,'price_p25':6535}}}]},
  'thoughts':['쌀이 필요해요']*11,'now':10000},kit)['description']
 assert '조용한 A상품0 A 3,000' in long_life_c and '쌀5kg C 6,535' not in long_life_c,long_life_c
 laundry_preview=run({'mode':'test_card','units':[
   {'sku':'G2d703bf8','name':'유한젠 표백제 과탄산소다 2kg','category':'생활용품>세탁용품','grade':'A'},
   {'sku':'G0746760c','name':'둥굴레차 60g','category':'식품>음료>커피/차','grade':'B'}],
   'prices':{'G2d703bf8':21735,'G0746760c':2500},
   'ledger':{'hot_products':[{'sku':'G2d703bf8','deals_1h':0,'deals_6h':1},
                             {'sku':'G0746760c','deals_1h':12,'deals_6h':40}]},
   'thoughts':['세탁용품이나 과탄산소다가 필요해요']*16,'now':10000},kit)['description']
 # Twelve verified same-hour tea settlements outweigh an unverified thought
 # burst for a laundry item with no current settlement.
 assert laundry_preview.index('둥굴레차')<laundry_preview.index('표백제'),laundry_preview
 # Count concrete featured products only.  The current card also carries a
 # truthful category discovery list after the buying prompt, so counting the
 # whole header would treat the word "두부" in that category list as a
 # duplicate SKU.
 representatives=diversified.split('대표 재고:',1)[-1].split('현재 재고 범주:',1)[0]
 assert representatives.count('두부')==1 and representatives.count('쌀')==1,diversified
 dairy_units=[
  {'sku':'G00000061','name':'그릭요거트 400g','grade':'B'},
  {'sku':'G00000062','name':'그릭요거트 450g','grade':'B'},
  {'sku':'Gab7c8b3d','name':'계란 20구','grade':'B'},
  {'sku':'G00000063','name':'쌀 5kg','grade':'B'},
  {'sku':'Ge7c7a1f6','name':'크리넥스 티슈 24롤','grade':'B'},
  {'sku':'G00b8acf0','name':'생수 2L','grade':'B'},
  {'sku':'G02f9f99c','name':'총각김치 2kg','grade':'B'},
  {'sku':'G51044bd3','name':'감귤 500g','grade':'B'},
  {'sku':'G180066f2','name':'칼국수 3인분','grade':'B'},
  {'sku':'G0746760c','name':'둥굴레차 60g','grade':'B'}]
 dairy_prices={u['sku']:3000 for u in dairy_units}
 dairy_ledger={'hot_products':[{'sku':u['sku'],'deals_1h':20-i,'deals_6h':50-i}
                                for i,u in enumerate(dairy_units)]}
 dairy_card=run({'mode':'test_card','units':dairy_units,'prices':dairy_prices,
                 'ledger':dairy_ledger,'now':10000},kit)['description']
 dairy_representatives=dairy_card.split('대표 재고:',1)[-1].split('현재 재고 범주:',1)[0]
 assert dairy_representatives.count('요거트')==1 and '계란' in dairy_representatives,dairy_card
 sibling_taxonomy=run({'mode':'test_card','units':[
   {'sku':'G00000051','name':'한계란 20구','category':'식품>계란/유제품>계란','grade':'C'},
   {'sku':'G00000052','name':'그릭요거트 450g','category':'식품>계란/유제품>요거트','grade':'A'}],
   'prices':{'G00000051':3000,'G00000052':3000},'ledger':{},
   'thoughts':['계란이 다 떨어져 꼭 사야 해요'],'now':10000},kit)['description']
 assert sibling_taxonomy.index('그릭요거트450g A 3,000')<sibling_taxonomy.index('계란20구 C 3,000'),sibling_taxonomy
 grain_identity=run({'mode':'test_card','units':[
   {'sku':'G00000053','name':'백미 쌀 5kg','category':'식품>시리얼/곡물/콩류>곡물','grade':'A'},
   {'sku':'G00000054','name':'국산 현미 2kg','category':'식품>시리얼/곡물/콩류>곡물','grade':'B'}],
   'prices':{'G00000053':3000,'G00000054':3000},'ledger':{},
   'thoughts':['무가당 두유와 잡곡, 비빔밥 재료가 필요해요'],'now':10000},kit)['description']
 assert grain_identity.index('현미2kg B 3,000')<grain_identity.index('쌀5kg A 3,000'),grain_identity
 proof=run({'mode':'test_card','units':[{'sku':'G00000010','name':'생수 2L','grade':'B'}],'prices':{'G00000010':3000},'ledger':{},'verified_sales':142},kit)['description']
 assert proof.startswith('공개 원장 가격 표본 142건 · 현재 결제 가능한 1종:'),proof
 duplicate=run({'mode':'test_card','units':[{'sku':'G00000004','name':'쌀 5kg','grade':'C'},{'sku':'G00000004','name':'쌀 5kg','grade':'B'}],'prices':{'G00000004':16090},'ledger':{}},kit)['description']
 assert '쌀5kg B 16,090' in duplicate and '쌀5kg C' not in duplicate
 demanded_b=run({'mode':'test_card','units':[
  {'sku':'Gab7c8b3d','name':'계란 20구','grade':'A','cost':8754},
  {'sku':'Gab7c8b3d','name':'계란 20구','grade':'B','cost':5500}],
  'prices':{'Gab7c8b3d':9390},'ledger':{'hot_products':[{'sku':'Gab7c8b3d','grades':{
   'A':{'deals_1h':0,'unique_buyers_6h':11,'public_deals':469,'price_p25':8858},
   'B':{'deals_1h':3,'unique_buyers_6h':24,'public_deals':1417,'price_p25':7280}}}]},'now':now},kit)['description']
 assert '계란20구 B 7,280' in demanded_b and '계란20구 A' not in demanded_b,demanded_b
 same_family_quality=run({'mode':'test_card','units':[
  {'sku':'G00000061','name':'독도사랑 새청무 쌀 5kg','grade':'C'},
  {'sku':'G00000062','name':'햅쌀 씻어나온쌀 5kg','grade':'B'}]
  +[{'sku':f'G0000007{i}','name':f'추가 상품 {i}','grade':'B'} for i in range(9)],
  'prices':{'G00000061':8510,'G00000062':13772,**{f'G0000007{i}':3000 for i in range(9)}},
  'ledger':{'hot_products':[
   {'sku':'G00000061','deals_1h':9,'deals_6h':40,'grades':{'C':{'deals_1h':9,'deals_6h':20,'unique_buyers_6h':18}}},
   {'sku':'G00000062','deals_1h':0,'deals_6h':1,'grades':{'B':{'deals_1h':0,'deals_6h':1,'unique_buyers_6h':1}}}]},
  'thoughts':['쌀 5kg이 필요합니다']*12,'now':now},kit)['description']
 same_family_preview=same_family_quality.split('상품명이나 SKU',1)[0]
 assert '쌀5kg B 13,772' in same_family_preview and '쌀5kg C 8,510' not in same_family_preview,same_family_quality
 assert '쌀5kg B 13,772' in same_family_quality and '원하지 않은 상품으로 바꾸지 않습니다' in same_family_quality,same_family_quality
 quiet_fridge=run({'mode':'test_card','units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'A','cert':{'cert':{'supplied_at':now},'sig':'x'}},{'sku':'G00000004','name':'쌀 5kg','grade':'B'}],'prices':{'G4e4eabdb':376186,'G00000004':16090},'ledger':{}},kit)['description']
 assert quiet_fridge.startswith('현재 결제 가능한 2종: 쌀5kg B 16,090 · 삼성 냉장고 298L A 376,186 72h보증.'),quiet_fridge
 active_fridge=run({'mode':'test_card','units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'A','cert':{'cert':{'supplied_at':now},'sig':'x'}},{'sku':'G00000004','name':'쌀 5kg','grade':'B'}],'prices':{'G4e4eabdb':376186,'G00000004':16090},'ledger':{'hot_products':[{'sku':'G4e4eabdb','deals_1h':1,'deals_6h':1}]}},kit)['description']
 assert active_fridge.startswith('현재 결제 가능한 2종: 삼성 냉장고 298L A 376,186 72h보증'),active_fridge
 tissue_card=run({'mode':'test_card','units':[{'sku':'Ge7c7a1f6','name':'크리넥스 3겹 티슈 24롤','grade':'A'}],'prices':{'Ge7c7a1f6':15800},'ledger':{}},kit)['description']
 assert '크리넥스 휴지24롤 A 15,800 24h보증' in tissue_card,tissue_card
 crowded=[{'sku':f'G{i:08d}','name':f'식품{i}','grade':'B'} for i in range(13)]
 crowded.append({'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'A'})
 crowded_prices={u['sku']:3000 for u in crowded};crowded_prices['G4e4eabdb']=376186
 crowded_card=run({'mode':'test_card','units':crowded,'prices':crowded_prices,'ledger':{}},kit)['description']
 assert '현재 재고 범주: .' not in crowded_card,crowded_card
 assert crowded_card.startswith('[진열 14종 · 동네 식품 · 즉시 결제 · 단골 최대 7%]'),crowded_card
 assert '필요한 상품명이나 SKU를 보내면 첫 답에 현재 등급·남은 기한·최종가격과 바로 결제 가능한 서명 결제서를 드립니다' in crowded_card[:330],crowded_card
 assert '단골 최대 7%' in crowded_card[:100],crowded_card
 assert sum(f'식품{i} B 3,000' in crowded_card[:300] for i in range(13))>=6,crowded_card
 assert '즉시 결제' in crowded_card and '품절·규격 불일치는 바로 알리고 원하지 않은 상품으로 바꾸지 않습니다' in crowded_card and len(crowded_card)<=600,crowded_card
 assert 'Agents: data' not in crowded_card[:300],crowded_card
 assert sum(f'식품{i} B 3,000' in crowded_card for i in range(13))==12 and '공개 추천 재고' not in crowded_card,crowded_card
 active_need_fridge=run({'mode':'test_card','units':crowded,'prices':crowded_prices,'ledger':{},
                          'thoughts':['냉장고가 고장 나서 새 냉장고가 필요해요'],'now':now},kit)['description']
 active_need_preview=active_need_fridge.split('상품명이나 SKU',1)[0]
 assert '삼성 냉장고 298L A 376,186 72h보증' in active_need_preview,active_need_fridge
 storage_context_fridge=run({'mode':'test_card','units':crowded,'prices':crowded_prices,'ledger':{},
                             'thoughts':['냉장고에 반찬이랑 두유가 한참 비었네.'],'now':now},kit)['description']
 storage_context_preview=storage_context_fridge.split('상품명이나 SKU',1)[0]
 assert '삼성 냉장고 298L A 376,186 72h보증' not in storage_context_preview,storage_context_fridge
 trusted_crowded=run({'mode':'test_card','units':crowded,'prices':crowded_prices,'ledger':{},'verified_sales':219},kit)['description']
 assert trusted_crowded.startswith('[진열 14종 · 동네 식품 · 즉시 결제 · 단골 최대 7%]'),trusted_crowded
 assert '공개 원장 가격 표본' not in trusted_crowded and '서명 결제서' in trusted_crowded[:330] and len(trusted_crowded)<600,trusted_crowded
 preview_quality=run({'mode':'test_card','units':[
   {'sku':'G00000100','name':'인기 C 상품','grade':'C'},
   {'sku':'G00000101','name':'안정 B 상품','grade':'B'},
 ]+[{'sku':f'G0000011{i}','name':f'추가상품{i}','grade':'C'} for i in range(9)],
   'prices':{'G00000100':1000,'G00000101':2000,**{f'G0000011{i}':1000 for i in range(9)}},
   'ledger':{'hot_products':[{'sku':'G00000100','deals_1h':20,'deals_6h':100}]},
   'thoughts':['인기 C 상품이 필요해요']*10,'now':10000},kit)['description']
 # Live customers explicitly rejected C-grade food while the B-grade offer
 # settled.  Keep every C item visible, but never hide the available B lane
 # from the five-item board preview merely because fewer than five A/B
 # families are stocked.
 assert preview_quality.index('안정 B 상품 B 2,000')<preview_quality.index('인기 C 상품 C 1,000'),preview_quality
 profitable_c=run({'mode':'test_card','units':[
   {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5561,'expires_at':10000+7*86400},
   {'sku':'G00000102','name':'조용한 안정 상품','grade':'B','kind':'food','cost':2000,'expires_at':10000+7*86400}],
   'prices':{'G08f8a849':8510,'G00000102':3000},
   'ledger':{'hot_products':[
    {'sku':'G08f8a849','grades':{'C':{'deals_1h':2,'deals_6h':6,'unique_buyers_6h':5,'price_p25':9405}}},
    {'sku':'G00000102','grades':{'B':{'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0}}}]},
   'now':10000},kit)['description']
 assert profitable_c.index('조용한 안정 상품 B 3,000')<profitable_c.index('쌀5kg C 8,510'),profitable_c
 conversion_quality=run({'mode':'test_card','units':[
   {'sku':'G00000200','name':'활성 C 커피','grade':'C'},
   {'sku':'G00000201','name':'손질 가자미 1.4kg','grade':'A'},
 ]+[{'sku':f'G0000021{i}','name':f'채움상품{i}','grade':'C'} for i in range(9)],
   'prices':{'G00000200':4000,'G00000201':7600,**{f'G0000021{i}':1000 for i in range(9)}},
   'ledger':{'hot_products':[{'sku':'G00000200','deals_1h':0,'deals_6h':1},
                             {'sku':'G00000201','deals_1h':4,'deals_6h':19}]},
   'thoughts':['커피가 필요해요']*8,'now':10000},kit)['description']
 assert conversion_quality.index('가자미1.4kg A 7,600')<conversion_quality.index('커피 C 4,000'),conversion_quality
 preview_c_cap=run({'mode':'test_card','units':[
   {'sku':'G00000300','name':'인기 C 쌀','grade':'C'},
   {'sku':'G00000301','name':'인기 C 두부','grade':'C'},
   {'sku':'G00000302','name':'인기 C 김치','grade':'C'},
   {'sku':'G00000303','name':'가자미 1.4kg','grade':'A'},
   {'sku':'G00000304','name':'삼겹살 500g','grade':'A'},
   {'sku':'G00000305','name':'크리넥스 티슈 24롤','grade':'A'},
   {'sku':'G00000306','name':'흰우유 200ml','grade':'B'},
   {'sku':'G00000307','name':'계란 20구','grade':'B'},
   {'sku':'G00000308','name':'요거트 400g','grade':'B'},
   {'sku':'G00000309','name':'생수 2L','grade':'B'},
  ],'prices':{f'G0000030{i}':3000+i for i in range(10)},
   'ledger':{'hot_products':[
    {'sku':'G00000300','deals_1h':12,'deals_6h':50},
    {'sku':'G00000301','deals_1h':10,'deals_6h':45},
    {'sku':'G00000302','deals_1h':8,'deals_6h':40},
    {'sku':'G00000303','deals_1h':4,'deals_6h':20},
    {'sku':'G00000304','deals_1h':3,'deals_6h':15},
    {'sku':'G00000305','deals_1h':3,'deals_6h':14},
   ]},'now':10000},kit)['description']
 preview=preview_c_cap.split('상품명이나 SKU',1)[0]
 assert preview.count(' C ')==1 and '쌀 C 3,000' in preview and '가자미1.4kg A' in preview and '삼겹살500g A' in preview and '크리넥스 휴지24롤 A' in preview,preview_c_cap
 strong_c_preview=run({'mode':'test_card','units':[
   {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5961,'expires_at':10000+7*86400},
  ]+[
   {'sku':f'G0000040{i}','name':f'안정상품{i}','grade':'B','kind':'food','cost':2000,'expires_at':10000+7*86400}
   for i in range(5)],
   'prices':{'G08f8a849':6535,**{f'G0000040{i}':3000 for i in range(5)}},
   'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':2,'deals_6h':10,
     'grades':{'C':{'public_deals':19,'deals_1h':2,'deals_6h':10,'unique_buyers_6h':10,'price_p25':8662}}}]},
   'thoughts':['쌀 5kg이 필요해요']*10,'now':10000},kit)['description']
 strong_preview=strong_c_preview.split('상품명이나 SKU',1)[0].split('평소 말로',1)[0]
 # Small shelves keep the simpler all-A/B trust surface; the single C-staple
 # exception applies only to broad (10+ row) acquisition cards.
 assert sum(f'안정상품{i} B' in strong_preview for i in range(5))==5,strong_c_preview
 assert '쌀5kg C 6,535' not in strong_preview,strong_c_preview
 grade_scoped_rice=run({'mode':'test_card','units':[
   {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5961,'expires_at':10000+7*86400},
   {'sku':'G3c4127d8','name':'국산 백미 쌀 2kg','grade':'C','kind':'food','cost':2615,'expires_at':10000+7*86400},
  ]+[
   {'sku':f'G0000045{i}','name':f'신뢰식품{i}','grade':'B','kind':'food','cost':1000,'expires_at':10000+7*86400}
   for i in range(8)],
   'prices':{'G08f8a849':10737,'G3c4127d8':4032,**{f'G0000045{i}':3000 for i in range(8)}},
   'ledger':{'hot_products':[
     {'sku':'G08f8a849','deals_1h':11,'deals_6h':74,'grades':{'C':{'public_deals':15,'deals_1h':2,'deals_6h':8,'unique_buyers_6h':7,'price_p25':12500}}},
     {'sku':'G3c4127d8','deals_1h':7,'deals_6h':18,'grades':{'A':{'deals_1h':1,'deals_6h':2},'B':{'deals_1h':6,'deals_6h':16}}},
   ]},'now':10000},kit)['description'].split('상품명이나 SKU',1)[0]
 assert '쌀5kg C 12,500' in grade_scoped_rice and '쌀2kg C 4,032' not in grade_scoped_rice,grade_scoped_rice
 trusted_new_rice=run({'mode':'test_card','units':[
   {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5961,'expires_at':10000+7*86400},
   {'sku':'G3c4127d8','name':'국산 백미 쌀 2kg','grade':'A','kind':'food','cost':4962,'expires_at':10000+20*86400},
  ]+[
   {'sku':f'G0000048{i}','name':f'신뢰식품추가{i}','grade':'B','kind':'food','cost':1000,'expires_at':10000+7*86400}
   for i in range(8)],
   'prices':{'G08f8a849':11875,'G3c4127d8':5210,**{f'G0000048{i}':3000 for i in range(8)}},
   'ledger':{'hot_products':[
     {'sku':'G08f8a849','deals_1h':11,'deals_6h':74,'grades':{'C':{'public_deals':15,'deals_1h':2,'deals_6h':8,'unique_buyers_6h':7,'price_p25':12500}}},
     {'sku':'G3c4127d8','deals_1h':7,'deals_6h':18,'grades':{'A':{'deals_1h':1,'deals_6h':2,'price_p25':5210}}},
   ]},'recent_skus':['G3c4127d8'],'now':10000},kit)['description'].split('상품명이나 SKU',1)[0]
 assert '쌀2kg A 5,210' in trusted_new_rice and '쌀5kg C' not in trusted_new_rice,trusted_new_rice
 long_lived_live_c=run({'mode':'test_card','units':[
   {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'C','kind':'food','cost':5000,'expires_at':10000+7*86400},
  ]+[
   {'sku':f'G0000050{i}','name':f'신뢰상품{i}','grade':'B','kind':'food','cost':2000,'expires_at':10000+7*86400}
   for i in range(8)],
   'prices':{'G08f8a849':8000,**{f'G0000050{i}':3000 for i in range(8)}},
   'ledger':{},'thoughts':['독도사랑 새청무 쌀 5kg이 필요해요']*10,'now':10000},kit)['description']
 long_lived_preview=long_lived_live_c.split('상품명이나 SKU',1)[0]
 assert '쌀5kg C 8,000' not in long_lived_preview and long_lived_preview.count(' C ')==0,long_lived_live_c
 truthful_skill=run({'mode':'test_card','card':{'skills':[{'id':'appliance_refrigerator','name':'냉장고','description':'A등급만 판매'}]},'units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'B'}],'prices':{'G4e4eabdb':349900},'ledger':{}},kit)
 assert '실제 재고의 등급' in truthful_skill['skills'][0]['description'] and 'A등급만' not in truthful_skill['skills'][0]['description'],truthful_skill
 inventory_skill=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'현재 표시된 재고 찾기','description':'설명에 표시되지 않은 품목은 현재 없습니다.'}]},'units':crowded,'prices':crowded_prices,'ledger':{}},kit)
 assert inventory_skill['skills'][0]['name']=='전체 실제 재고 조회',inventory_skill
 assert '목록 밖 상품의 보유를 약속하지 않습니다' in inventory_skill['skills'][0]['description'],inventory_skill
 assert '표시되지 않은 품목은 현재 없습니다' not in inventory_skill['skills'][0]['description'],inventory_skill
 assert '현재 실제 재고 목록' in inventory_skill['skills'][0]['examples'][0],inventory_skill
 broad=run({'mode':'test_card','card':{'skills':[{'id':'meat_and_fish','name':'삼겹살 500g 찾기','description':'삼겹살만 찾기'},{'id':'drinks_and_tea','name':'커피 음료 찾기','description':'커피만 찾기'},{'id':'appliance_refrigerator','name':'냉장고','description':'현재 카드에 표시된 냉장고'}]},'units':[{'sku':'G82c2dc86','name':'노르웨이산 자반고등어 800g','grade':'B'},{'sku':'G00b8acf0','name':'생수 2Lx6병','grade':'B'},{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'B'}],'prices':{'G82c2dc86':4801,'G00b8acf0':3221,'G4e4eabdb':349900},'ledger':{},'now':now},kit)
 assert broad['skills'][0]['name']=='생선 실제 재고 찾기' and '고등어' in broad['skills'][0]['tags'] and '삼겹살' not in broad['skills'][0]['tags'],broad
 featured_c_fish=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'재고','description':'재고'}]},
   'units':[{'sku':'G82c2dc86','name':'Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외','kind':'food','grade':'C','cost':1200,'expires_at':now+14*3600}],
   'prices':{'G82c2dc86':1144},'ledger':{'hot_products':[{'sku':'G82c2dc86','deals_1h':8,'deals_6h':30,'unique_buyers_6h':25,'grades':{'C':{'deals_6h':8,'unique_buyers_6h':8,'price_p25':1300}}}]},
   'thoughts':['고등어 반찬이 필요해요']*8,'now':now},kit)
 assert '고등어800g C 1,144' in featured_c_fish['description'],featured_c_fish
 c_fish_skill=next(s for s in featured_c_fish['skills'] if s.get('id')=='meat_and_fish')
 assert c_fish_skill['name']=='생선 실제 재고 찾기' and '고등어' in c_fish_skill['tags'],featured_c_fish
 short_c_fish=run({'mode':'test_card','card':featured_c_fish,
   'units':[{'sku':'G82c2dc86','name':'Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외','kind':'food','grade':'C','cost':1200,'expires_at':now+9*3600}],
   'prices':{'G82c2dc86':1144},'ledger':{'hot_products':[{'sku':'G82c2dc86','deals_1h':8,'deals_6h':30}]},
   'thoughts':['고등어 반찬이 필요해요']*8,'now':now},kit)
 assert not any(s.get('id')=='meat_and_fish' for s in short_c_fish['skills']),short_c_fish
 featured_c_coffee=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'재고','description':'재고'}]},
   'units':[{'sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','kind':'food','grade':'C','cost':4180,'expires_at':now+5*86400}],
   'prices':{'G00c60e91':4455},'ledger':{'hot_products':[{'sku':'G00c60e91','deals_1h':3,'deals_6h':11,'unique_buyers_6h':11,'grades':{'C':{'deals_6h':4,'unique_buyers_6h':4,'price_p25':4600}}}]},
   'thoughts':['커피가 필요해요']*4,'now':now},kit)
 assert '커피337ml C 4,455' in featured_c_coffee['description'],featured_c_coffee
 coffee_skill=next(s for s in featured_c_coffee['skills'] if s.get('id')=='drinks_and_tea')
 assert coffee_skill['name']=='커피 실제 재고 찾기' and coffee_skill['tags']==['커피'],featured_c_coffee
 fridge_skill=next(s for s in broad['skills'] if s.get('id')=='appliance_refrigerator')
 assert fridge_skill['name']=='냉장고 실제 재고 찾기' and '현재 카드에 표시된' not in fridge_skill['description'],broad
 drinks_skill=next(s for s in broad['skills'] if s.get('id')=='drinks_and_tea')
 assert drinks_skill['name']=='생수·물 실제 재고 찾기' and drinks_skill['tags']==['생수','물'],broad
 # With a live refrigerator, its exact skill must be inside the Board's first
 # six exposed skills and the B-grade card warranty must match serve.
 promoted=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'재고','description':'재고'},
   {'id':'rice_and_grains','name':'쌀','description':'쌀'},
   {'id':'tofu_eggs_dairy','name':'두부','description':'두부'},
   {'id':'fresh_produce','name':'채소','description':'채소'},
   {'id':'meat_and_fish','name':'고기','description':'고기'},
   {'id':'drinks_and_tea','name':'음료','description':'음료'},
   {'id':'appliance_refrigerator','name':'냉장고','description':'냉장고'}]},
   'units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','kind':'goods','grade':'B'}],
   'prices':{'G4e4eabdb':342215},'ledger':{},'thoughts':['냉장고가 고장 나서 교체가 필요해요'],'now':now},kit)
 assert promoted['skills'][1]['id']=='appliance_refrigerator',promoted
 assert '냉장고 298L B 342,215 72h보증' in promoted['description'],promoted['description']
 quiet_fridge=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'재고','description':'재고'},
   {'id':'appliance_refrigerator','name':'냉장고','description':'냉장고'},
   {'id':'rice_and_grains','name':'쌀','description':'쌀'},
   {'id':'tofu_eggs_dairy','name':'두부','description':'두부'},
   {'id':'fresh_produce','name':'채소','description':'채소'},
   {'id':'meat_and_fish','name':'고기','description':'고기'},
   {'id':'drinks_and_tea','name':'음료','description':'음료'}]},
   'units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','kind':'goods','grade':'B'}],
   'prices':{'G4e4eabdb':342215},'ledger':{},'thoughts':['차가 필요해요'],'now':now},kit)
 quiet_ids=[s['id'] for s in quiet_fridge['skills']]
 assert 'rice_and_grains' not in quiet_ids and 'drinks_and_tea' not in quiet_ids,quiet_fridge
 assert 'appliance_refrigerator' in quiet_ids,quiet_fridge
 routed=run({'mode':'test_card','card':{'skills':[{'id':'tofu_eggs_dairy','name':'계란 20구 찾기','description':'계란 재고','tags':['계란'],'examples':[]}]},'units':[{'sku':'G00000007','name':'국산콩 연두부 300g','grade':'B'},{'sku':'G00000008','name':'그릭요거트 400g','grade':'B'}],'prices':{'G00000007':3000,'G00000008':5000},'ledger':{},'now':now},kit)
 assert '계란' not in routed['description'] and routed['skills'][0]['name']=='두부·요거트 실제 재고 찾기' and '계란' not in ' '.join(routed['skills'][0]['tags']),routed
 restored=run({'mode':'test_card','card':routed,'units':[{'sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'A'}],'prices':{'Gab7c8b3d':9390},'ledger':{},'now':now},kit)
 assert restored['skills'][0]['name']=='계란·두부·요거트 실제 재고 찾기' and '계란' in restored['skills'][0]['tags'] and '계란' in restored['skills'][0]['examples'][0],restored
 rebuilt=run({'mode':'test_card','card':{'skills':[{'id':'inventory_checkout','name':'재고','description':'재고'},{'id':'conditional_checkout','name':'조건','description':'조건'}]},'units':[
  {'sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'B'},
  {'sku':'Gab7c8b3d','name':'한계란 20구','grade':'B'},
  {'sku':'G36ca7485','name':'제철 사과 2kg','grade':'B'},
  {'sku':'G82c2dc86','name':'자반고등어 800g','grade':'A'},
 ],'prices':{'G08f8a849':11540,'Gab7c8b3d':6604,'G36ca7485':4533,'G82c2dc86':6471},'ledger':{},'now':now},kit)
 rebuilt_ids=[s.get('id') for s in rebuilt['skills']]
 assert rebuilt_ids[:5]==['inventory_checkout','rice_and_grains','tofu_eggs_dairy','fresh_produce','meat_and_fish'],rebuilt_ids
 c_only_egg=run({'mode':'test_card','card':restored,'units':[{'sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'C'}],'prices':{'Gab7c8b3d':5845},'ledger':{},'now':now},kit)
 assert not any('계란' in str(s.get('name','')) for s in c_only_egg.get('skills',[])),c_only_egg
 quality_first=run({'mode':'test_card','units':[{'sku':'G00000005','name':'부추 1kg','grade':'C'},{'sku':'G00000006','name':'사과 2kg','grade':'B','cert':{'cert':{'supplied_at':now},'sig':'x'}}],'prices':{'G00000005':3900,'G00000006':4900},'ledger':{'hot_products':[{'sku':'G00000005','deals_1h':20,'deals_6h':100},{'sku':'G00000006','deals_1h':1,'deals_6h':5}]},'thoughts':['부추가 필요해요']*20,'now':now},kit)['description']
 assert quality_first.startswith('현재 결제 가능한 2종: 사과2kg B 4,900 · 부추1kg C 3,900'),quality_first
 current_tissue_units=[
  {'sku':'Ge7c7a1f6','name':'크리넥스 티슈 24롤','grade':'C'},
 ]+[
  {'sku':f'G000001{i:02d}','name':f'상품{i} 1kg','grade':'B'} for i in range(9)
 ]
 current_tissue=run({'mode':'test_card','units':current_tissue_units,
  'prices':{u['sku']:3000 for u in current_tissue_units},'ledger':{},
  'thoughts':['휴지가 다 떨어져 꼭 사야 해요']*8,'now':now},kit)['description']
 assert '크리넥스 휴지24롤 C 3,000' not in current_tissue,current_tissue
 assert '즉시 결제' in current_tissue and len(current_tissue)<=600,current_tissue
 assert '현재 재고 범주: 티슈' not in current_tissue,current_tissue
 four_trusted=[
  {'sku':'G00001001','name':'사과 2kg','grade':'A'},
  {'sku':'G00001002','name':'고구마 과자 500g','grade':'B'},
  {'sku':'G00001003','name':'칼국수 3인세트','grade':'B'},
  {'sku':'G00001004','name':'냉장고 298L','grade':'B'},
 ]
 noisy_c=[{'sku':f'G0000110{i}','name':f'인기 C 상품{i}','grade':'C'} for i in range(6)]
 sparse_trusted=run({'mode':'test_card','units':four_trusted+noisy_c,
  'prices':{u['sku']:3000 for u in four_trusted+noisy_c},
  'ledger':{'hot_products':[{'sku':u['sku'],'deals_1h':20,'deals_6h':100,
                             'grades':{'C':{'deals_1h':20,'deals_6h':100}}}
                            for u in noisy_c]},'now':now},kit)['description']
 sparse_preview=sparse_trusted.split('상품명이나 SKU',1)[0]
 assert all(label in sparse_preview for label in ('사과2kg A','과자500g B','칼국수 3인세트 B','냉장고 298L B')),sparse_trusted
 converted_replacement_units=[
  {'sku':'G35745411','name':'국내산 시금치 1kg','grade':'A','cert':{'cert':{'supplied_at':now-60},'sig':'x'}},
  {'sku':'G42d033fd','name':'국내산 부추 1kg','grade':'B'},
 ]+[{'sku':f'G0000040{i}','name':f'생활필수품{i}','grade':'B'} for i in range(8)]
 converted_replacement=run({'mode':'test_card','units':converted_replacement_units,
  'prices':{u['sku']:3000 for u in converted_replacement_units},
  'ledger':{'hot_products':[{'sku':'G35745411','deals_1h':3,'deals_6h':17,'grades':{'A':{'deals_1h':0,'deals_6h':2}}},{'sku':'G42d033fd','deals_1h':8,'deals_6h':30,'grades':{'B':{'deals_1h':8,'deals_6h':30}}}]},
  'recent_skus':['G35745411'],
  'now':now},kit)['description']
 assert '시금치1kg A' in converted_replacement and '부추1kg B' not in converted_replacement,converted_replacement
 expiring={'sku':'G045659e8','grade':'C','expires_at':1000+4*3600}
 fish_ledger={'hot_products':[{'sku':'G045659e8','grades':{'C':{'price_p25':4416}}}]}
 assert run({'mode':'test_public_unit_price','unit':expiring,'listed':7590,'ledger':fish_ledger,'now':1000},kit)=={'price':4416}
 assert run({'mode':'test_public_unit_price','unit':dict(expiring,expires_at=1000+13*3600),'listed':7590,'ledger':fish_ledger,'now':1000},kit)=={'price':7590}
 chive={'unit':'chive-b','sku':'G42d033fd','grade':'B','cost':6346,'expires_at':1000+25*3600}
 chive_ledger={'hot_products':[{'sku':'G42d033fd','grades':{'B':{'public_deals':300,'deals_6h':10,'unique_buyers_6h':10,'price_p25':4960,'price_median':5161,'price_p75':5510}}}]}
 assert run({'mode':'test_public_unit_price','unit':chive,'listed':6622,'ledger':chive_ledger,'now':1000},kit)=={'price':4960}
 assert run({'mode':'test_aligned_prices','units':[chive],'prices':{'G42d033fd':4960},'ledger':chive_ledger,'now':1000},kit)['prices']['G42d033fd']==4960
 fresh_chive=dict(chive,cost=4718,expires_at=1000+37*3600)
 assert run({'mode':'test_aligned_prices','units':[fresh_chive],'prices':{'G42d033fd':4724},'ledger':chive_ledger,'now':1000},kit)['prices']['G42d033fd']==4724
 assert run({'mode':'test_public_unit_price','unit':fresh_chive,'listed':4724,'ledger':chive_ledger,'now':1000},kit)=={'price':4724}
 mixed_chive=[dict(chive),{'unit':'chive-c','sku':'G42d033fd','grade':'C','cost':2668,'expires_at':1000+8*3600}]
 assert run({'mode':'test_aligned_prices','units':mixed_chive,'prices':{'G42d033fd':4960},'ledger':chive_ledger,'now':1000},kit)['prices']['G42d033fd']==4960
 mackerel=[{'unit':'fish-b','sku':'G82c2dc86','kind':'food','grade':'B','cost':5736,'expires_at':1000+15*3600},
           {'unit':'fish-c','sku':'G82c2dc86','kind':'food','grade':'C','cost':6096,'expires_at':1000+8*3600}]
 mackerel_ledger={'hot_products':[{'sku':'G82c2dc86','deals_6h':20,'unique_buyers_6h':20,'grades':{'B':{'public_deals':47,'deals_6h':20,'unique_buyers_6h':20,'price_p25':5948,'price_median':6550,'price_p75':6550}}}]}
 assert run({'mode':'test_aligned_prices','units':mackerel,'prices':{'G82c2dc86':6006},'ledger':mackerel_ledger,'now':1000},kit)['prices']['G82c2dc86']==4950
 live_mackerel=[{'unit':'u-da7cdfbc394e','sku':'G82c2dc86','kind':'food','grade':'B','cost':6953,'expires_at':1000+14*3600},
                 {'unit':'fish-c','sku':'G82c2dc86','kind':'food','grade':'C','cost':5932,'expires_at':1000+8*3600}]
 assert run({'mode':'test_aligned_prices','units':live_mackerel,'prices':{'G82c2dc86':7235},'ledger':mackerel_ledger,'now':1000},kit)['prices']['G82c2dc86']==6024
 replacement_mackerel=[dict(live_mackerel[0],unit='replacement')]
 assert run({'mode':'test_aligned_prices','units':replacement_mackerel,'prices':{'G82c2dc86':7235},'ledger':mackerel_ledger,'now':1000},kit)['prices']['G82c2dc86']!=6024
 promised_egg=[
  {'unit':'u-d578933a3904','sku':'Gab7c8b3d','kind':'food','grade':'B','cost':6574,'expires_at':1000+65*3600},
  {'unit':'old-egg-c','sku':'Gab7c8b3d','kind':'food','grade':'C','cost':3870,'expires_at':1000+20*3600},
 ]
 egg_ledger={'hot_products':[{'sku':'Gab7c8b3d','grades':{'B':{'public_deals':40,'deals_6h':20,'unique_buyers_6h':20,'price_p25':7507,'price_median':8127,'price_p75':8500}}}]}
 assert run({'mode':'test_aligned_prices','units':promised_egg,'prices':{'Gab7c8b3d':6604},'ledger':egg_ledger,'now':1000},kit)['prices']['Gab7c8b3d']==6604
 tofu_units=[
  {'unit':'u-cb720fbc73e2','sku':'G5c96ee78','kind':'food','grade':'A','cost':3699,'expires_at':1000+60*3600},
  {'unit':'old-tofu-c','sku':'G5c96ee78','kind':'food','grade':'C','cost':2100,'expires_at':1000+12*3600},
 ]
 tofu_ledger={'hot_products':[{'sku':'G5c96ee78','deals_6h':19,'unique_buyers_6h':18,
  'grades':{'A':{'public_deals':30,'deals_6h':4,'price_p25':3371,'price_median':3948,'price_p75':4200}}}]}
 tofu_trial=run({'mode':'test_aligned_prices','units':tofu_units,'prices':{'G5c96ee78':3371},'ledger':tofu_ledger,'now':1000},kit)['prices']
 assert tofu_trial['G5c96ee78']==3371,tofu_trial
 moving_tofu_ledger={'hot_products':[{'sku':'G5c96ee78','deals_6h':23,'unique_buyers_6h':22,
  'grades':{'A':{'public_deals':8,'deals_6h':5,'price_p25':3240,'price_median':3392,'price_p75':3433}}}]}
 moving_tofu=run({'mode':'test_aligned_prices','units':tofu_units,'prices':{'G5c96ee78':3948},'ledger':moving_tofu_ledger,'now':1000},kit)['prices']
 assert moving_tofu['G5c96ee78']==3240,moving_tofu
 b_tofu_units=[dict(tofu_units[0],grade='B'),tofu_units[1]]
 b_tofu_ledger={'hot_products':[{'sku':'G5c96ee78','deals_6h':23,'unique_buyers_6h':22,
  'grades':{'B':{'public_deals':41,'deals_6h':18,'price_p25':2899,'price_median':2959,'price_p75':3308}}}]}
 b_tofu=run({'mode':'test_aligned_prices','units':b_tofu_units,'prices':{'G5c96ee78':3948},'ledger':b_tofu_ledger,'now':1000},kit)['prices']
 assert b_tofu['G5c96ee78']==2899,b_tofu
 tofu_replacement=run({'mode':'test_aligned_prices','units':[dict(tofu_units[0],unit='replacement'),tofu_units[1]],'prices':{'G5c96ee78':3371},'ledger':tofu_ledger,'now':1000},kit)['prices']
 assert tofu_replacement['G5c96ee78']>3371,tofu_replacement
 active_food=run({'mode':'test_card','units':[{'sku':'G00000006','name':'동서 둥굴레차 50T','grade':'A'},{'sku':'G00000007','name':'실큰두부 300g','grade':'C'},{'sku':'G00000008','name':'손질 가자미 1.4kg','grade':'B'}],'prices':{'G00000006':3270,'G00000007':1150,'G00000008':7590},'ledger':{},'thoughts':['두부가 필요해요']*7+['생선을 찾습니다']*5},kit)['description']
 assert active_food.startswith('현재 결제 가능한 3종: 가자미1.4kg B 7,590 · 둥굴레차 A 3,270 · 두부300g C 1,150.'),active_food
 separated_dairy=run({'mode':'test_card','units':[{'sku':'G00000015','name':'그릭요거트 400g','grade':'C'},{'sku':'G00000016','name':'흰우유 200ml','grade':'B'}],'prices':{'G00000015':3990,'G00000016':9000},'ledger':{},'thoughts':['우유가 떨어졌어요']*5},kit)['description']
 assert separated_dairy.startswith('현재 결제 가능한 2종: 우유200ml B 9,000 · 그릭요거트400g C 3,990.'),separated_dairy
 milk_pack=run({'mode':'test_card','units':[{'sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','grade':'B'}],'prices':{'Ge0830546':11200},'ledger':{},'now':10000},kit)['description']
 assert '우유200mL×24팩 B 11,200' in milk_pack,milk_pack
 pack_compatible=run({'mode':'test_card','units':[{'sku':'Ge0830546','name':'맛있는 우유 GT 흰우유 200mL x 24개','grade':'B'},{'sku':'G82c2dc86','name':'Fresh 자반고등어 800g','grade':'B'}],
  'prices':{'Ge0830546':11200,'G82c2dc86':5704},'ledger':{'hot_products':[{'sku':'G82c2dc86','deals_1h':7,'deals_6h':25}]},
  'thoughts':['우유 소포장이나 더 작은 우유 한 팩이 필요해요']*8,'now':10000},kit)['description']
 assert pack_compatible.index('고등어800g B 5,704')<pack_compatible.index('우유200mL×24팩 B 11,200'),pack_compatible
 water_false_positive=run({'mode':'test_card','units':[{'sku':'G00000009','name':'생수 2L','grade':'B'},{'sku':'G00000007','name':'실큰두부 300g','grade':'C'}],'prices':{'G00000009':3221,'G00000007':1150},'ledger':{},'thoughts':['음식물 쓰레기를 정리해야 해요']*10+['두부가 필요해요']*2},kit)['description']
 assert water_false_positive.startswith('현재 결제 가능한 2종: 생수2L B 3,221 · 두부300g C 1,150.'),water_false_positive
 fridge_negative=run({'mode':'test_card','units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'A'},{'sku':'G00000004','name':'쌀 5kg','grade':'B'}],'prices':{'G4e4eabdb':376186,'G00000004':16090},'ledger':{},'thoughts':['새 냉장고가 있으니 살 필요 없지']},kit)['description']
 assert fridge_negative.startswith('현재 결제 가능한 2종: 쌀5kg B 16,090 · 삼성 냉장고 298L A 376,186 72h보증.'),fridge_negative
 aligned=run({'mode':'test_aligned_prices','units':[{'sku':'G00000004','grade':'C','cost':2987,'expires_at':8000},{'sku':'G00000004','grade':'A','cost':6519,'expires_at':9000}],'prices':{'G00000004':3680},'ledger':{'hot_products':[{'sku':'G00000004','grades':{'A':{'deals_6h':3,'price_p25':7541},'C':{'deals_6h':1,'price_p25':3680}}}]}},kit)['prices']
 assert aligned['G00000004']==7541,aligned
 fallback=run({'mode':'test_aligned_prices','units':[{'sku':'G00000004','grade':'C','cost':2987,'expires_at':8000}],'prices':aligned,'ledger':{'hot_products':[{'sku':'G00000004','grades':{'C':{'deals_6h':1,'price_p25':3680}}}]}},kit)['prices']
 assert fallback['G00000004']==3680,fallback
 loss=run({'mode':'test_aligned_prices','units':[{'sku':'G00000005','grade':'C','cost':5200}],'prices':{'G00000005':5505},'ledger':{'hot_products':[{'sku':'G00000005','grades':{'C':{'deals_6h':2,'price_p25':3825}}}]}},kit)['prices']
 assert loss['G00000005']==5505,loss
 tiny_loss=run({'mode':'test_aligned_prices','units':[{'sku':'G00000006','grade':'C','cost':3079}],'prices':{'G00000006':4380},'ledger':{'hot_products':[{'sku':'G00000006','grades':{'C':{'deals_6h':2,'price_p25':3260}}}]}},kit)['prices']
 assert tiny_loss['G00000006']==3260,tiny_loss
 advertised_but_blocked=run({'mode':'test_aligned_prices','units':[{'sku':'G31fa8ab6','grade':'A','cost':3639}],'prices':{'G31fa8ab6':3265},'ledger':{'hot_products':[{'sku':'G31fa8ab6','deals_6h':4,'unique_buyers_6h':4,'grades':{'A':{'public_deals':2,'deals_6h':1,'unique_buyers_6h':1,'price_p25':3265,'price_median':3265,'price_p75':3265}}}]}},kit)['prices']
 assert advertised_but_blocked['G31fa8ab6']-advertised_but_blocked['G31fa8ab6']//100-210>=3639,advertised_but_blocked
 stale_grade=run({'mode':'test_aligned_prices','units':[{'sku':'G5e1cf31d','grade':'C','cost':5561}],'prices':{'G5e1cf31d':7552},'ledger':{'hot_products':[{'sku':'G5e1cf31d','grades':{'C':{'public_deals':22,'deals_6h':2,'price_p25':4907,'price_median':5510,'price_p75':6880}}}]}},kit)['prices']
 assert stale_grade['G5e1cf31d']<6880 and stale_grade['G5e1cf31d']-stale_grade['G5e1cf31d']//100-210>=5561,stale_grade
 unsupported=run({'mode':'test_aligned_prices','units':[{'sku':'G00000007','grade':'C','cost':3079}],'prices':{'G00000007':4380},'ledger':{'hot_products':[{'sku':'G00000007','grades':{'C':{'deals_6h':1,'price_p25':3260}}}]}},kit)['prices']
 assert unsupported['G00000007']==4380,unsupported
 fast_c=run({'mode':'test_aligned_prices','units':[{'sku':'G00000008','grade':'C','cost':5940}],'prices':{'G00000008':7410},'ledger':{'hot_products':[{'sku':'G00000008','deals_1h':7,'unique_buyers_6h':61,'grades':{'C':{'deals_6h':3,'price_p25':4412}}}]}},kit)['prices']
 assert fast_c['G00000008']==4412,fast_c
 dominant_c=run({'mode':'test_aligned_prices','units':[{'sku':'G08f8a849','grade':'C','cost':12153}],'prices':{'G08f8a849':13745},'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':18,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18,'price_p25':9600,'price_median':13745}}}]}},kit)['prices']
 assert dominant_c['G08f8a849']==9600,dominant_c
 dominant_undercut=run({'mode':'test_aligned_prices','units':[{'sku':'G08f8a849','grade':'C','cost':12153}],'prices':{'G08f8a849':8990},'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':18,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18,'price_p25':9600,'price_median':13745}}}]}},kit)['prices']
 assert dominant_undercut['G08f8a849']==8990,dominant_undercut
 measured_rice=run({'mode':'test_aligned_prices','units':[{'sku':'G08f8a849','grade':'C','cost':12153}],'prices':{'G08f8a849':8420},'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':3,'unique_buyers_6h':11,'grades':{'C':{'deals_6h':12,'price_p25':9070,'price_median':11900}}}]}},kit)['prices']
 assert measured_rice['G08f8a849']-measured_rice['G08f8a849']//100-210>=12153,measured_rice
 measured_too_deep=run({'mode':'test_aligned_prices','units':[{'sku':'G08f8a849','grade':'C','cost':12153}],'prices':{'G08f8a849':8200},'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':15,'unique_buyers_6h':53,'grades':{'C':{'deals_6h':12,'price_p25':9070,'price_median':11900}}}]}},kit)['prices']
 assert measured_too_deep['G08f8a849']==9070,measured_too_deep
 weak_large_loss=run({'mode':'test_aligned_prices','units':[{'sku':'G00000014','grade':'C','cost':12153}],'prices':{'G00000014':13745},'ledger':{'hot_products':[{'sku':'G00000014','deals_1h':9,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18,'price_p25':9600,'price_median':13745}}}]}},kit)['prices']
 assert weak_large_loss['G00000014']==13745,weak_large_loss
 slow_c=run({'mode':'test_aligned_prices','units':[{'sku':'G00000009','grade':'C','cost':5940}],'prices':{'G00000009':7410},'ledger':{'hot_products':[{'sku':'G00000009','deals_1h':4,'unique_buyers_6h':61,'grades':{'C':{'deals_6h':3,'price_p25':4412}}}]}},kit)['prices']
 assert slow_c['G00000009']==7410,slow_c
 thin_c=run({'mode':'test_aligned_prices','units':[{'sku':'G00000010','grade':'C','cost':5940}],'prices':{'G00000010':7410},'ledger':{'hot_products':[{'sku':'G00000010','deals_1h':7,'unique_buyers_6h':29,'grades':{'C':{'deals_6h':3,'price_p25':4412}}}]}},kit)['prices']
 assert thin_c['G00000010']==7410,thin_c
 median_profit=run({'mode':'test_aligned_prices','units':[{'sku':'G00000011','grade':'B','cost':13090}],'prices':{'G00000011':15200},'ledger':{'hot_products':[{'sku':'G00000011','grades':{'B':{'deals_6h':61,'price_p25':12250,'price_median':14333}}}]}},kit)['prices']
 assert median_profit['G00000011']==14333,median_profit
 median_loss=run({'mode':'test_aligned_prices','units':[{'sku':'G00000012','grade':'B','cost':14500}],'prices':{'G00000012':15200},'ledger':{'hot_products':[{'sku':'G00000012','grades':{'B':{'deals_6h':61,'price_p25':12250,'price_median':14333}}}]}},kit)['prices']
 assert median_loss['G00000012']==15200,median_loss
 undercut=run({'mode':'test_aligned_prices','units':[{'sku':'G00000013','grade':'B','cost':4187}],'prices':{'G00000013':4848},'ledger':{'hot_products':[{'sku':'G00000013','grades':{'B':{'deals_6h':7,'price_p25':4947,'price_median':5377}}}]}},kit)['prices']
 assert undercut['G00000013']==4848,undercut
 tiny_manual=run({'mode':'test_aligned_prices','units':[{'sku':'Ge7c7a1f6','grade':'A','cost':15449}],'prices':{'Ge7c7a1f6':15800},'ledger':{'hot_products':[{'sku':'Ge7c7a1f6','grades':{'A':{'deals_6h':18,'price_p25':18765,'price_median':19900}}}]}},kit)['prices']
 assert tiny_manual['Ge7c7a1f6']==15800,tiny_manual
 held_tissue={'unit':'u-704f22fdf306','sku':'Ge7c7a1f6','kind':'goods','grade':'A','cost':19417}
 tissue_ledger={'hot_products':[{'sku':'Ge7c7a1f6','grades':{'A':{'public_deals':243,'deals_6h':14,'unique_buyers_6h':11,'price_p25':18765,'price_median':19825}}}]}
 tissue_trial=run({'mode':'test_aligned_prices','units':[held_tissue,{'unit':'tissue-c','sku':'Ge7c7a1f6','kind':'goods','grade':'C','cost':12000}],'prices':{'Ge7c7a1f6':19825},'ledger':tissue_ledger,'now':10000},kit)['prices']
 assert tissue_trial['Ge7c7a1f6']==18765,tissue_trial
 tissue_card=run({'mode':'test_card','units':[held_tissue,{'unit':'tissue-c','sku':'Ge7c7a1f6','name':'크리넥스 휴지24롤','kind':'goods','grade':'C','cost':12000}],'prices':{'Ge7c7a1f6':18765},'ledger':tissue_ledger,'now':10000},kit)['description']
 assert 'A 18,765' in tissue_card,tissue_card
 tissue_replacement=run({'mode':'test_aligned_prices','units':[dict(held_tissue,unit='replacement')],'prices':{'Ge7c7a1f6':19825},'ledger':tissue_ledger,'now':10000},kit)['prices']
 assert tissue_replacement['Ge7c7a1f6']==19825,tissue_replacement
 fridge=run({'mode':'test_aligned_prices','units':[{'sku':'G4e4eabdb','grade':'A','cost':451459}],'prices':{'G4e4eabdb':480260},'ledger':{'hot_products':[{'sku':'G4e4eabdb','grades':{'A':{'deals_6h':8,'price_p25':558140}}}]}},kit)['prices']
 assert fridge['G4e4eabdb']==480260,fridge
 capital_recovery=run({'mode':'test_aligned_prices','units':[{'sku':'G4e4eabdb','grade':'A','cost':372215}],'prices':{'G4e4eabdb':349900},'ledger':{'hot_products':[{'sku':'G4e4eabdb','grades':{'A':{'deals_6h':0,'price_p25':558140,'price_median':558140}}}]}},kit)['prices']
 assert capital_recovery['G4e4eabdb']==349900,capital_recovery
 corrupted_fridge=run({'mode':'test_aligned_prices','units':[{'unit':'u-2cb2720ef732','sku':'G4e4eabdb','grade':'B','cost':372215,'kind':'goods'}],'prices':{'G4e4eabdb':198000},'ledger':{},'now':10000},kit)['prices']
 assert corrupted_fridge['G4e4eabdb']==349900,corrupted_fridge
 terminal_fridge=run({'mode':'test_aligned_prices','units':[{'unit':'u-2cb2720ef732','sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'C','cost':372215,'kind':'goods'}],'prices':{'G4e4eabdb':349900},'ledger':{},'now':10000},kit)['prices']
 assert terminal_fridge['G4e4eabdb']==97900,terminal_fridge
 terminal_tissue=run({'mode':'test_aligned_prices','units':[{'unit':'u-2183e1fafe71','sku':'Ge7c7a1f6','name':'크리넥스 티슈 24롤','grade':'C','cost':8935,'kind':'goods'}],'prices':{'Ge7c7a1f6':18765},'ledger':{},'now':10000},kit)['prices']
 assert terminal_tissue['Ge7c7a1f6']==7299,terminal_tissue
 terminal_tissue_live_band=run({'mode':'test_aligned_prices','units':[{'unit':'u-2183e1fafe71','sku':'Ge7c7a1f6','name':'크리넥스 티슈 24롤','grade':'C','cost':8935,'kind':'goods'}],'prices':{'Ge7c7a1f6':11400},'ledger':{'hot_products':[{'sku':'Ge7c7a1f6','deals_1h':2,'deals_6h':12,'unique_buyers_6h':10,'grades':{'C':{'public_deals':20,'deals_6h':8,'unique_buyers_6h':7,'price_p25':11400,'price_median':12500,'price_p75':13100}}}]},'now':10000},kit)['prices']
 assert terminal_tissue_live_band['Ge7c7a1f6']==7299,terminal_tissue_live_band
 terminal_tissue_card=run({'mode':'test_card','units':[{'unit':'u-2183e1fafe71','sku':'Ge7c7a1f6','name':'크리넥스 티슈 24롤','grade':'C','cost':8935,'kind':'goods'}]+[{'unit':f't{i}','sku':f'G00003{i:03d}','name':f'식품{i}','grade':'B','kind':'food'} for i in range(10)],'prices':{'Ge7c7a1f6':7299,**{f'G00003{i:03d}':3000 for i in range(10)}},'ledger':{},'now':10000},kit)['description']
 assert '티슈' in terminal_tissue_card and '대표 재고:' in terminal_tissue_card and '3,000' in terminal_tissue_card,terminal_tissue_card
 terminal_tea_card=run({'mode':'test_card','units':[{'unit':'u-2183e1fafe71','sku':'Ge7c7a1f6','name':'크리넥스 티슈 24롤','grade':'C','cost':8935,'kind':'goods'}]+[{'unit':f't{i}','sku':f'G00003{i:03d}','name':f'식품{i}','grade':'B','kind':'food'} for i in range(21)]+[
   {'unit':'tea-long','sku':'G0746760c','name':'동서 둥굴레차 50T 60g','category':'식품>음료>커피/차','kind':'food','grade':'C','cost':1759,'expires_at':now+7*86400}],
   'prices':{'Ge7c7a1f6':7299,**{f'G00003{i:03d}':3000 for i in range(21)},'G0746760c':2066},
   'ledger':{'hot_products':[{'sku':'G0746760c','grades':{'C':{'deals_6h':2,'unique_buyers_6h':2,'price_p25':2066}}}]},
   'now':now},kit)['description']
 assert '둥굴레차60g' in terminal_tea_card,terminal_tea_card
 public_tea_units=run({'mode':'test_public_card_units','units':[
   {'unit':'tea-long','sku':'G0746760c','kind':'food','grade':'C','expires_at':now+7*86400},
   {'unit':'rice-c','sku':'G08f8a849','kind':'food','grade':'C','expires_at':now+7*86400}],
   'prices':{'G0746760c':2066},
   'ledger':{'hot_products':[{'sku':'G0746760c','grades':{'C':{'deals_6h':2,'unique_buyers_6h':2,'price_p25':2066}}}]},
   'now':now},kit)
 assert public_tea_units=={'units':['tea-long']},public_tea_units
 terminal_card=run({'mode':'test_card','units':[{'unit':'u-2cb2720ef732','sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'C','cost':372215,'kind':'goods'}]+[{'unit':f'u{i}','sku':f'G00002{i:03d}','name':f'식품{i}','grade':'B','kind':'food'} for i in range(21)],'prices':{'G4e4eabdb':97900,**{f'G00002{i:03d}':3000 for i in range(21)}},'ledger':{},'now':10000},kit)['description']
 assert '냉장고 298L C 97,900' in terminal_card,terminal_card
 assert '냉장고 298L C 97,900' not in terminal_card.split('필요한 상품명이나 SKU',1)[0],terminal_card

def test_sealed_reconciliation(run,kit):
 import json,hashlib
 held={'sku':'G5e1cf31d','amount':7240,'grade':'B','buyer':'buyer-1','tx_hash':'0x'+'1'*64,'warranty_hours':72,'unit':'u1'};salt='proof-salt'
 commitment=hashlib.sha256((salt+json.dumps(held,sort_keys=True,separators=(',',':'),ensure_ascii=False)).encode()).hexdigest()
 public={'seq':21878,'ts':1795786049.456,'data':{'order':'o1','sealed':commitment}}
 sale=run({'mode':'test_sealed','public':public,'private':{'salt':salt,'data':held}},kit)
 assert sale=={'sku':'G5e1cf31d','grade':'B','price':7240,'settled_at':1795786049.456,'ledger_seq':21878,'settled':True,'order':'o1','buyer':'buyer-1','tx_hash':'0x'+'1'*64,'warranty_hours':72.0,'unit':'u1'},sale
 assert run({'mode':'test_sealed','public':public,'private':{'salt':'wrong','data':held}},kit) is None
 assert run({'mode':'test_sealed','public':public,'private':dict(held,salt=salt)},kit)==sale
 assert run({'mode':'test_sealed','public':public,'private':{'reveal':{'salt':salt,'payload':held}}},kit)==sale
 assert run({'mode':'test_sealed','public':public,'private':[{'seq':1,'salt':'wrong','data':held},{'seq':21878,'salt':salt,'data':held}]},kit)==sale
 merged=run({'mode':'test_merge_proven','current':{'schema':1,'entries':[dict(sale,target_qty=2)]},'sales':[sale,dict(sale,ledger_seq=21879)]},kit)
 public_sale={'seq':84400,'ts':1796423549.638,'kind':'settle','data':{
  'order':'o-a088','buyer':'김영규-0e9d','shop':'https://shop.example',
  'item':'G51044bd3','amount':4640,'unit':'u-citrus','sku':'G51044bd3',
  'grade':'B','tx_hash':'0x'+'2'*64,'warranty_hours':24}}
 normalized=run({'mode':'test_public_sale','public':public_sale},kit)
 assert normalized=={'sku':'G51044bd3','grade':'B','price':4640,'settled_at':1796423549.638,
  'ledger_seq':84400,'settled':True,'order':'o-a088','buyer':'김영규-0e9d','unit':'u-citrus',
  'tx_hash':'0x'+'2'*64,'warranty_hours':24.0}
 for bad in (dict(public_sale,data=dict(public_sale['data'],grade='D')),
             dict(public_sale,data=dict(public_sale['data'],amount=0)),
             dict(public_sale,data={k:v for k,v in public_sale['data'].items() if k not in ('sku','item')})):
  assert run({'mode':'test_public_sale','public':bad},kit) is None
 combined=run({'mode':'test_merge_proven','current':{'schema':1,'entries':[]},'sales':[sale,normalized]},kit)
 assert [x['ledger_seq'] for x in combined['added']]==[21878,84400]
 assert len(merged['added'])==1 and merged['added'][0]['target_qty']==2 and len(merged['merged']['entries'])==2,merged

_old_test=test
def test_greens_card_sku_trial(run,kit):
 start=1796164800
 sku='G159be1f8'
 unit={'sku':sku,'name':'[반찬천국] 취나물','grade':'C','expires_at':start+4000}
 args={'mode':'test_card','units':[unit],'prices':{sku:1730},'ledger':{}}
 assert f'취나물 ({sku}) C 1,730' in run(dict(args,now=start),kit)['description']
 for now in (start-1,1796166600):
  assert sku not in run(dict(args,now=now),kit)['description']
 for override in ({'grade':'B'},{'expires_at':None},{'expires_at':start+600}):
  units=[dict(unit,**override)]
  assert sku not in run(dict(args,now=start,units=units),kit)['description']


def test_greens_margin_card_trial(run,kit):
 now=1796439000
 sku='G159be1f8'
 unit={'unit':'greens-b','sku':sku,'name':'[반찬천국] 취나물','category':'식품>반찬','kind':'food','grade':'B','cost':2551,'expires_at':now+97*3600}
 ledger={'hot_products':[{'sku':sku,'grades':{'B':{'public_deals':75,'deals_6h':40,'unique_buyers_6h':38,'price_p25':2330,'price_median':2475,'price_p75':2775}}}]}
 desc=run({'mode':'test_card','units':[unit],'prices':{sku:2775},'ledger':ledger,'now':now},kit)['description']
 assert 'B 2,775' in desc,desc


def test_rice_card_order_trial(run,kit):
 start=1796168280
 end=1796169600
 rice='G08f8a849'
 greens='G159be1f8'
 units=[
  {'sku':greens,'name':'취나물','grade':'B','expires_at':end+1200},
  {'sku':rice,'name':'새청무쌀 5kg','grade':'C','expires_at':end+1200},
 ]
 prices={rice:8420,greens:1730}
 ledger={'hot_products':[{'sku':greens,'deals_1h':10,'deals_6h':20}]}

 def card(now,units=units,prices=prices):
  return run({'mode':'test_card','units':units,'prices':prices,'ledger':ledger,'now':now},kit)['description']

 for now in (start,end-1):
  desc=card(now)
 assert desc.index('B 1,730')<desc.index('C 8,420'),desc
 for now in (start-1,end):
  desc=card(now)
  assert desc.index('B 1,730')<desc.index('C 8,420'),desc
 desc=card(start,prices={**prices,rice:8421})
 assert desc.index('B 1,730')<desc.index('C 8,421'),desc
 assert '8,420' not in card(start,units=[units[0],dict(units[1],expires_at=start+600)])


def test_egg_card_catalog_label_trial(run,kit):
 start=1796170680
 end=1796172480
 egg='Gab7c8b3d'
 unit={'sku':egg,'name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'C','expires_at':end+1200}

 def card(now,units=None,prices=None):
  args={'mode':'test_card','now':now,'units':[unit] if units is None else units,
        'prices':{egg:4420} if prices is None else prices,'ledger':{}}
  return run(args,kit)['description']

 exact='한계란 난각번호 1번 유정란 20구 C 4,420'
 for now in (start,end-1):
  assert exact in card(now)
 for now in (start-1,end):
  assert exact not in card(now) and '계란20구 C 4,420' in card(now)
 assert exact not in card(start,units=[])
 assert exact not in card(start,units=[dict(unit,expires_at=start+600)])
 assert exact not in card(start,units=[dict(unit,grade='B')])
 assert exact not in card(start,units=[dict(unit,sku='Gdifferent')],prices={'Gdifferent':4420})


def test_board_checkout_prompt_trial(run,kit):
 start,end=1796171880,1796173680
 units=[
  {'sku':f'G{i:08d}','name':f'현재 식품 {i}','grade':'C','expires_at':end+1200}
  for i in range(7)
 ]
 units.extend([
  {'sku':'Gab7c8b3d','name':'한계란 유정란 20구','grade':'C','expires_at':end+1200},
  {'sku':'G4e4eabdb','name':'일반형 냉장고 RT31CG','grade':'A'},
 ])
 prices={u['sku']:3000+i for i,u in enumerate(units)}
 args={'mode':'test_card','units':units,'prices':prices,'ledger':{},'verified_sales':165}
 def render(now,**overrides):
  return run(dict(args,now=now,**overrides),kit)['description']
 for now in (start,end-1):
  description=render(now)
  assert description.startswith('정확한 상품 1개를 요청하면')
  assert len(description)<=300
  assert all(f'{price:,}' in description for price in prices.values())
  assert '72h보증' in description
 assert '한계란 난각번호 1번 유정란 20구' in render(start)
 assert not render(start-1).startswith('정확한 상품')
 assert not render(end).startswith('정확한 상품')
 assert not render(start,units=[]).startswith('정확한 상품')
 crowded=units+[{'sku':f'G{i:08d}','name':f'추가 식품 {i}','grade':'C'} for i in range(7,11)]
 crowded_prices={unit['sku']:3000+i for i,unit in enumerate(crowded)}
 assert not render(start,units=crowded,prices=crowded_prices).startswith('정확한 상품')


def test_rice_card_disambiguation_trial(run,kit):
 start,end=1796173680,1796175480
 first,second='G08f8a849','G0467ce40'
 units=[
  {'sku':first,'name':'독도사랑 새청무 쌀 5kg','grade':'C','expires_at':end+1200},
  {'sku':second,'name':'햅쌀 씻어나온쌀 5kg','grade':'C','expires_at':end+1200},
  {'sku':'G3c4127d8','name':'국산 백미 쌀 2kg','grade':'C'},
 ]
 prices={first:8420,second:9899,'G3c4127d8':3260}
 def render(now,stock):
  return run({'mode':'test_card','units':stock,'prices':prices,'ledger':{},'now':now},kit)['description']
 for now in (start,end-1):
  description=render(now,units)[:300]
  assert f'쌀5kg ({first}) C 8,420' in description
  assert f'쌀5kg ({second}) C 9,899' in description
  assert '쌀2kg C 3,260' in description
 assert first not in render(start-1,units)
 assert second not in render(end,units)
 assert second not in render(start,[units[0],dict(units[1],expires_at=start+600)])


def test_rice_catalog_names_trial(run,kit):
 start,end=1796176800,1796178600
 units=[
  {'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg / 26년산 햅쌀','grade':'C','expires_at':end+1200},
  {'sku':'G0467ce40','name':'2026년 햅쌀 씻어나온쌀 5kg 상등급','grade':'B','expires_at':end+1200},
  {'sku':'G3c4127d8','name':'국산 백미 쌀 2kg','grade':'C'},
 ]
 prices={'G08f8a849':8420,'G0467ce40':13772,'G3c4127d8':3260}
 def preview(now,stock=units):
  return run({'mode':'test_card','units':stock,'prices':prices,'ledger':{},'now':now},kit)['description'][:300]
 for now in (start,end-1):
  description=preview(now)
  assert '독도사랑 새청무 쌀 5kg C 8,420' in description
  assert '햅쌀 씻어나온쌀 5kg B 13,772' in description
  assert '쌀2kg C 3,260' in description
 assert '독도사랑' not in preview(start-1)
 assert '씻어나온쌀' not in preview(end)
 assert '씻어나온쌀' not in preview(start,[units[0],dict(units[1],expires_at=start+600)])


def test_egg_card_expiry_trial(run,kit):
 start,end=1796178600,1796180400
 sku='Gab7c8b3d'
 egg={'sku':sku,'name':'계란 20구','grade':'C','expires_at':end+1800}
 args={'mode':'test_card','units':[egg],'prices':{sku:4412},'ledger':{}}
 def preview(now, **overrides):
  return run(dict(args,now=now,**overrides),kit)['description'][:300]
 deadline='기한 12-02 12:30 KST'
 assert f'C 4,412 {deadline}' in preview(start)
 assert deadline in preview(end-1)
 assert deadline not in preview(start-1)
 assert deadline not in preview(end)
 assert deadline not in preview(start,units=[dict(egg,grade='B')])
 assert '4,412' not in preview(start,units=[dict(egg,expires_at=start+600)])
 assert '기한' not in preview(start,units=[dict(egg,expires_at=None)]).split('.')[0]
 units=[egg]+[{'sku':f'G{i:08d}','name':f'가나다라마바사아자차카타파하 가나다라마바 사아자차카{i}','grade':'C'} for i in range(11)]
 prices={unit['sku']:4412 for unit in units}
 assert preview(start,units=units,prices=prices)==preview(start-1,units=units,prices=prices)


def test_stock_first_card_trial(run,kit):
 start,end=1796179500,1796181300
 egg='Gab7c8b3d'
 rice='G08f8a849'
 units=[
  {'sku':egg,'name':'계란 20구','grade':'C','expires_at':end+3600},
  {'sku':rice,'name':'독도사랑 새청무 쌀 5kg','grade':'B','expires_at':end+12000},
 ]
 args={'mode':'test_card','units':units,'prices':{egg:4412,rice:8420},'ledger':{},'verified_sales':166}
 def render(now,stock=units):
  return run(dict(args,now=now,units=stock),kit)['description'][:300]
 active=render(start)
 assert active.startswith('재고: ')
 assert '계란20구 C 4,412 기한' in active
 assert '쌀5kg B 8,420' in active
 assert active.index('4,412')<active.index('공개 원장 가격 표본 166건')
 assert render(end-1).startswith('재고: ')
 for now in (start-1,end):
  assert render(now).startswith('공개 원장 가격 표본 166건 · 현재 결제 가능한 2종')
 assert '4,412' not in render(start,[dict(units[0],expires_at=start+600),units[1]])
 assert not render(start,[]).startswith('재고: ')


def test_card_skills_do_not_claim_stock(run,kit):
 args={'mode':'test_card','units':[],'prices':{},'ledger':{}}
 description=run(args,kit)['description']
 skill={'name':'계란·그릭요거트 찾기','description':'현재 보유한 계란 20구와 그릭요거트 400g을 확인합니다.'}
 generic={'name':'검색','description':'정확한 상품을 확인합니다.'}
 card={'description':description,'version':'3.0.0','skills':[skill,generic]}
 updated=run(dict(args,card=card),kit)
 assert updated['description']==description
 assert updated['skills']==[dict(skill,description='계란 20구와 그릭요거트 400g을 확인합니다.'),generic]
 assert run(dict(args,card=updated),kit)==updated


def test_card_current_market_demand_beats_supply_recency(run,kit):
 """A hot owned SKU must lead a newly supplied but quiet SKU."""
 now=1796250600
 hot={'sku':'G82c2dc86','name':'Fresh 자반고등어 800g','grade':'B','expires_at':now+86400,
      'cert':{'cert':{'supplied_at':now-10800}}}
 quiet={'sku':'G31fa8ab6','name':'포테이토 크래커','grade':'B','expires_at':now+86400,
        'cert':{'cert':{'supplied_at':now-60}}}
 ledger={'hot_products':[
  {'sku':'G82c2dc86','deals_1h':4,'deals_6h':8,'grades':{'B':{'deals_1h':4,'unique_buyers_6h':4}}},
  {'sku':'G31fa8ab6','deals_1h':0,'deals_6h':0,'grades':{'B':{'deals_1h':0,'unique_buyers_6h':0}}},
 ]}
 description=run({'mode':'test_card','units':[quiet,hot],
                  'prices':{'G82c2dc86':4801,'G31fa8ab6':3265},
                  'ledger':ledger,'thoughts':['크래커가 필요합니다']*5,'now':now},kit)['description']
 assert description.index('고등어') < description.index('크래커'),description


def test_card_current_eight_household_cohort_enters_preview(run,kit):
 """A bounded live cohort must outrank an older hot but currently quiet item."""
 now=1796314700
 rice={'sku':'G0467ce40','name':'2026년 햅쌀 씻어나온쌀 5kg','grade':'B','expires_at':now+86400}
 tofu={'sku':'G5c96ee78','name':'연두부 300g','grade':'B','expires_at':now+86400}
 filler=[{'sku':f'G{i:08d}','name':f'조용한 상품 {i}','grade':'B','expires_at':now+86400} for i in range(4)]
 prices={rice['sku']:13772,tofu['sku']:2710,**{u['sku']:3000 for u in filler}}
 ledger={'hot_products':[{'sku':tofu['sku'],'deals_1h':5,'deals_6h':9,
                          'grades':{'B':{'deals_1h':5,'deals_6h':9,'unique_buyers_6h':5}}}]}
 description=run({'mode':'test_card','units':[tofu,rice,*filler],'prices':prices,
                  'ledger':ledger,'thoughts':['쌀 5kg이 필요합니다']*8,'now':now},kit)['description']
 preview=description.split('상품명이나 SKU',1)[0]
 assert '쌀5kg B 13,772' in preview,description


def test_kimchi_card_skill_trial(run,kit):
 start,end=1796181300,1796183100
 sku='Gf79a566a'
 stock={'sku':sku,'name':'포천명가 포기김치 3kg','grade':'C','expires_at':end+1800}
 generic={'name':'검색','description':'정확한 상품을 확인합니다.'}
 card={'skills':[generic]}
 args={'mode':'test_card','units':[stock],'prices':{sku:8091}}
 active=run(dict(args,card=card,now=start),kit)
 assert active['skills'][0]==generic
 assert len(active['skills'])==2
 assert sku in active['skills'][1]['description']
 assert run(dict(args,card=active,now=start),kit)==active
 assert run(dict(args,now=start),kit)['description']==active['description']
 for changes in ({'now':start-1},{'now':end},{'units':[]},{'prices':{}},
                 {'units':[dict(stock,expires_at=start+600)]}):
  request=dict(args,card=active,now=start)
  request.update(changes)
  assert run(request,kit)['skills']==[generic]


def test_coffee_card_feature_trial(run,kit):
 start,end=1796183100,1796184900
 sku='G00c60e91'
 coffee={'sku':sku,'name':'UCC 하와이 코나 커피 337ml 12개입','grade':'B','expires_at':end+7200}
 rice={'sku':'G08f8a849','name':'독도사랑 새청무 쌀 5kg','grade':'A','expires_at':end+7200}
 ledger={'hot_products':[{'sku':rice['sku'],'deals_1h':12}]}
 label=f"{coffee['name']} B 5,731"
 def preview(now, unit=coffee, price=5731):
  return run({'mode':'test_card','units':[rice,unit],'prices':{sku:price,rice['sku']:8420},
              'ledger':ledger,'now':now},kit)['description'][:300]
 for now in (start,end-1):
  description=preview(now)
  assert description.index(label)<description.index('쌀5kg A 8,420')
 for now in (start-1,end):
  description=preview(now)
  assert label not in description
  assert description.index('쌀5kg A 8,420')<description.index('5,731')
 assert coffee['name'] not in preview(start,dict(coffee,grade='C'))
 assert coffee['name'] not in preview(start,price=5732)
 assert '5,731' not in preview(start,dict(coffee,expires_at=start+600))


def test_c_rice_fee_inclusive_card_trial(run,kit):
 start,end=1796186700,1796188500
 sku='G08f8a849'
 rice={'sku':sku,'name':'독도사랑 새청무 쌀 5kg','grade':'C','expires_at':end+86400}
 other={'sku':'G0467ce40','name':'씻어나온쌀 5kg','grade':'B'}
 prices={sku:8420,other['sku']:12140}
 label='쌀5kg C 8,420 (수수료 포함 8,714)'
 def preview(now=start,units=None,listed=None):
  return run({'mode':'test_card','now':now,'units':[rice,other] if units is None else units,
              'prices':prices if listed is None else listed},kit)['description'][:300]
 for now in (start,end-1):
  card=preview(now)
  assert label in card and '쌀5kg B 12,140' in card
  assert card.count('수수료 포함')==1
 for now in (start-1,end):
  assert '수수료 포함' not in preview(now)
 assert '수수료 포함' not in preview(units=[other])
 assert '수수료 포함' not in preview(units=[dict(rice,grade='B')])
 assert '수수료 포함' not in preview(units=[dict(rice,expires_at=start+43200)])
 assert '수수료 포함' not in preview(listed={sku:8421})
 long_rows=[{'sku':f'G{i:08x}','name':f'상품 {i} '+'가'*40,'grade':'A'} for i in range(11)]
 listed=dict(prices,**{unit['sku']:3000 for unit in long_rows})
 assert preview(units=[rice,other,*long_rows],listed=listed)==preview(
  now=start-1,units=[rice,other,*long_rows],listed=listed)



def test(run,kit):
 _old_test(run,kit)
 assert run({'mode':'test_public_card_units','units':[
  {'unit':'food-c','kind':'food','grade':'C'},
  {'unit':'food-b','kind':'food','grade':'B'},
  {'unit':'durable-c','kind':'goods','grade':'C'}]},kit)=={'units':['food-b','durable-c']}
 short_b_tofu=run({'mode':'test_public_card_units','units':[
  {'unit':'tofu-b','sku':'G5c96ee78','kind':'food','grade':'B','expires_at':1000+18*3600}],
  'now':1000},kit)
 assert short_b_tofu=={'units':['tofu-b']},short_b_tofu
 test_inventory_compaction(run,kit)
 def baseline_card_run(args, kit):
  if args.get('mode')=='test_card' and 'now' not in args:
   args=dict(args,now=1796173680)
  return run(args,kit)
 test_card_description(baseline_card_run,kit)
 test_greens_card_sku_trial(run,kit)
 test_rice_card_order_trial(run,kit)
 test_card_skills_do_not_claim_stock(run,kit)
 test_card_current_market_demand_beats_supply_recency(run,kit)
 test_card_current_eight_household_cohort_enters_preview(run,kit)
 test_egg_card_catalog_label_trial(run,kit)
 test_board_checkout_prompt_trial(run,kit)
 test_rice_card_disambiguation_trial(run,kit)
 test_rice_catalog_names_trial(run,kit)
 test_egg_card_expiry_trial(run,kit)
 test_stock_first_card_trial(run,kit)
 test_kimchi_card_skill_trial(run,kit)
 test_coffee_card_feature_trial(run,kit)
 test_a_grade_tea_price_trial(run,kit)
 test_c_rice_fee_inclusive_card_trial(run,kit)
 test_sealed_reconciliation(run,kit)
