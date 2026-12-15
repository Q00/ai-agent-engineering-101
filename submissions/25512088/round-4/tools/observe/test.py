def test(run,kit):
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
 assert timing['opens_in_seconds']==70 and timing['safe_sleep_seconds']==50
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
 assert ordinary['next_action']=='announce_before_sleep' and 'announce_stock' in ordinary['instruction']

def test_card_description(run,kit):
 now=__import__('time').time()
 units=[
  {'sku':'G00000001','name':'낮은 수요 상품','grade':'C'},
  {'sku':'G00000002','name':'국내산 시금치 1kg','grade':'B'},
  {'sku':'G00000003','name':'방금 입고 감귤 500g','grade':'B','cert':{'cert':{'supplied_at':now},'sig':'x'}},
 ]
 ledger={'hot_products':[{'sku':'G00000002','deals_1h':7,'deals_6h':20},{'sku':'G00000001','deals_1h':1,'deals_6h':2}]}
 d=run({'mode':'test_card','units':units,'prices':{'G00000001':3000,'G00000002':6147,'G00000003':4239},'ledger':ledger},kit)['description']
 assert d.startswith('현재 결제 가능한 3종: 시금치1kg B 6,147 · 낮은 수요 상품 C 3,000 · 감귤500g B 4,239.')
 assert '서명 checkout을 첫 답변에 드립니다' in d and '원하지 않은 상품으로 대체하지 않습니다' in d and len(d)<=600
 value=run({'mode':'test_card','units':[{'sku':'G00000010','name':'생수 2L','grade':'B'},{'sku':'G00000011','name':'쌀 5kg','grade':'B'}],'prices':{'G00000010':3000,'G00000011':5000},'ledger':{'hot_products':[{'sku':'G00000010','grades':{'B':{'price_p25':3200}}},{'sku':'G00000011','grades':{'B':{'price_p25':4900}}}]}},kit)['description']
 assert value.startswith('현재 결제 가능한 2종 · 공개 원장 같은 등급 하위 25% 가격 이하 1종:'),value
 proof=run({'mode':'test_card','units':[{'sku':'G00000010','name':'생수 2L','grade':'B'}],'prices':{'G00000010':3000},'ledger':{},'verified_sales':142},kit)['description']
 assert proof.startswith('공식 정산 검증 142건 · 현재 결제 가능한 1종:'),proof
 duplicate=run({'mode':'test_card','units':[{'sku':'G00000004','name':'쌀 5kg','grade':'C'},{'sku':'G00000004','name':'쌀 5kg','grade':'B'}],'prices':{'G00000004':16090},'ledger':{}},kit)['description']
 assert '쌀5kg B 16,090' in duplicate and '쌀5kg C' not in duplicate
 quiet_fridge=run({'mode':'test_card','units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'A','cert':{'cert':{'supplied_at':now},'sig':'x'}},{'sku':'G00000004','name':'쌀 5kg','grade':'B'}],'prices':{'G4e4eabdb':376186,'G00000004':16090},'ledger':{}},kit)['description']
 assert quiet_fridge.startswith('현재 결제 가능한 2종: 쌀5kg B 16,090 · 삼성 냉장고 298L A 376,186 72h보증.'),quiet_fridge
 active_fridge=run({'mode':'test_card','units':[{'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'A','cert':{'cert':{'supplied_at':now},'sig':'x'}},{'sku':'G00000004','name':'쌀 5kg','grade':'B'}],'prices':{'G4e4eabdb':376186,'G00000004':16090},'ledger':{'hot_products':[{'sku':'G4e4eabdb','deals_1h':1,'deals_6h':1}]}},kit)['description']
 assert active_fridge.startswith('현재 결제 가능한 2종: 삼성 냉장고 298L A 376,186 72h보증'),active_fridge
 crowded=[{'sku':f'G{i:08d}','name':f'식품{i}','grade':'B'} for i in range(13)]
 crowded.append({'sku':'G4e4eabdb','name':'삼성 냉장고 298L','grade':'A'})
 crowded_prices={u['sku']:3000 for u in crowded};crowded_prices['G4e4eabdb']=376186
 crowded_card=run({'mode':'test_card','units':crowded,'prices':crowded_prices,'ledger':{}},kit)['description']
 assert '삼성 냉장고 298L A 376,186 72h보증' in crowded_card,crowded_card
 quality_first=run({'mode':'test_card','units':[{'sku':'G00000005','name':'부추 1kg','grade':'C'},{'sku':'G00000006','name':'사과 2kg','grade':'B','cert':{'cert':{'supplied_at':now},'sig':'x'}}],'prices':{'G00000005':3900,'G00000006':4900},'ledger':{'hot_products':[{'sku':'G00000005','deals_1h':20,'deals_6h':100},{'sku':'G00000006','deals_1h':1,'deals_6h':5}]},'thoughts':['부추가 필요해요']*20,'now':now},kit)['description']
 assert quality_first.startswith('현재 결제 가능한 2종: 부추1kg C 3,900 · 사과2kg B 4,900'),quality_first
 expiring={'sku':'G045659e8','grade':'C','expires_at':1000+4*3600}
 fish_ledger={'hot_products':[{'sku':'G045659e8','grades':{'C':{'price_p25':4416}}}]}
 assert run({'mode':'test_public_unit_price','unit':expiring,'listed':7590,'ledger':fish_ledger,'now':1000},kit)=={'price':4416}
 assert run({'mode':'test_public_unit_price','unit':dict(expiring,expires_at=1000+13*3600),'listed':7590,'ledger':fish_ledger,'now':1000},kit)=={'price':7590}
 active_food=run({'mode':'test_card','units':[{'sku':'G00000006','name':'동서 둥굴레차 50T','grade':'A'},{'sku':'G00000007','name':'실큰두부 300g','grade':'C'},{'sku':'G00000008','name':'손질 가자미 1.4kg','grade':'B'}],'prices':{'G00000006':3270,'G00000007':1150,'G00000008':7590},'ledger':{},'thoughts':['두부가 필요해요']*7+['생선을 찾습니다']*5},kit)['description']
 assert active_food.startswith('현재 결제 가능한 3종: 두부300g C 1,150 · 가자미1.4kg B 7,590 · 둥굴레차 A 3,270.'),active_food
 separated_dairy=run({'mode':'test_card','units':[{'sku':'G00000015','name':'그릭요거트 400g','grade':'C'},{'sku':'G00000016','name':'흰우유 200ml','grade':'B'}],'prices':{'G00000015':3990,'G00000016':9000},'ledger':{},'thoughts':['우유가 떨어졌어요']*5},kit)['description']
 assert separated_dairy.startswith('현재 결제 가능한 2종: 우유200ml B 9,000 · 그릭요거트400g C 3,990.'),separated_dairy
 water_false_positive=run({'mode':'test_card','units':[{'sku':'G00000009','name':'생수 2L','grade':'B'},{'sku':'G00000007','name':'실큰두부 300g','grade':'C'}],'prices':{'G00000009':3221,'G00000007':1150},'ledger':{},'thoughts':['음식물 쓰레기를 정리해야 해요']*10+['두부가 필요해요']*2},kit)['description']
 assert water_false_positive.startswith('현재 결제 가능한 2종: 두부300g C 1,150 · 생수2L B 3,221.'),water_false_positive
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
 unsupported=run({'mode':'test_aligned_prices','units':[{'sku':'G00000007','grade':'C','cost':3079}],'prices':{'G00000007':4380},'ledger':{'hot_products':[{'sku':'G00000007','grades':{'C':{'deals_6h':1,'price_p25':3260}}}]}},kit)['prices']
 assert unsupported['G00000007']==4380,unsupported
 fast_c=run({'mode':'test_aligned_prices','units':[{'sku':'G00000008','grade':'C','cost':5940}],'prices':{'G00000008':7410},'ledger':{'hot_products':[{'sku':'G00000008','deals_1h':7,'unique_buyers_6h':61,'grades':{'C':{'deals_6h':3,'price_p25':4412}}}]}},kit)['prices']
 assert fast_c['G00000008']==4412,fast_c
 dominant_c=run({'mode':'test_aligned_prices','units':[{'sku':'G08f8a849','grade':'C','cost':12153}],'prices':{'G08f8a849':13745},'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':18,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18,'price_p25':9600,'price_median':13745}}}]}},kit)['prices']
 assert dominant_c['G08f8a849']==9600,dominant_c
 dominant_undercut=run({'mode':'test_aligned_prices','units':[{'sku':'G08f8a849','grade':'C','cost':12153}],'prices':{'G08f8a849':8990},'ledger':{'hot_products':[{'sku':'G08f8a849','deals_1h':18,'unique_buyers_6h':49,'grades':{'C':{'deals_6h':18,'price_p25':9600,'price_median':13745}}}]}},kit)['prices']
 assert dominant_undercut['G08f8a849']==8990,dominant_undercut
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
 fridge=run({'mode':'test_aligned_prices','units':[{'sku':'G4e4eabdb','grade':'A','cost':451459}],'prices':{'G4e4eabdb':480260},'ledger':{'hot_products':[{'sku':'G4e4eabdb','grades':{'A':{'deals_6h':8,'price_p25':558140}}}]}},kit)['prices']
 assert fridge['G4e4eabdb']==480260,fridge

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
 assert len(merged['added'])==1 and merged['added'][0]['target_qty']==2 and len(merged['merged']['entries'])==2,merged

_old_test=test
def test(run,kit):
 _old_test(run,kit)
 test_inventory_compaction(run,kit)
 test_card_description(run,kit)
 test_sealed_reconciliation(run,kit)
