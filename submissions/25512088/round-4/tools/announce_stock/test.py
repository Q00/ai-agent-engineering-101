def test(run,kit):
    assert run({'mode':'test_default_mode','value':{}},kit)=={'mode':'reply'}
    assert run({'mode':'test_default_mode','value':{'mode':'single'}},kit)=={'mode':'single'}
    assert run({'mode':'test_mode_alias','value':'new'},kit)=={'mode':'reply'}
    assert run({'mode':'test_mode_alias','value':'digest'},kit)=={'mode':'digest'}
    assert run({'mode':'test_top_level_due','notices':[{'kind':'reply','posted_at':1900},{'kind':'digest','posted_at':1600}],'now':2000},kit)=={'due':True}
    assert run({'mode':'test_top_level_due','notices':[{'kind':'digest','posted_at':1801}],'now':2000},kit)=={'due':False}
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
    assert '높은 수요 A 3,000·3h' in r['text'] and '첫 답에 서명 checkout' in r['text']
    assert '\n' not in r['text'] and len(r['text'])<=300
    assert r['text'].startswith('[morethanwhatiwant] 지금 재고·가격(크레딧)')
    assert 'buy에 가게 이름 morethanwhatiwant' in r['text']
    assert all(x['format']==5 for x in r['snapshot'])
    assert 'G00000003' not in r['text']
    targeted_ledger={'active_households':[
      {'buyer':'최근고객-a1','deals_6h':7,'preferred_skus':[{'sku':'G00000002','purchases':5,'price_high':3200}]},
      {'buyer':'비싼가격만-b2','deals_6h':8,'preferred_skus':[{'sku':'G00000001','purchases':9,'price_high':1500}]},
      {'buyer':'다른상품-c3','deals_6h':9,'preferred_skus':[{'sku':'G99999999','purchases':9,'price_high':9999}]},
    ],'hot_products':ledger['hot_products']}
    targeted=run({'mode':'test_digest','units':units,'prices':{'G00000001':2000,'G00000002':3000},'ledger':targeted_ledger,'now':0},kit)
    assert targeted['targets']==[{'buyer':'최근고객-a1','sku':'G00000002'}],targeted
    assert '최근고객-a1님: 최근 구매하신 동일 SKU 재고 있음' in targeted['text'],targeted['text']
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
    minute=run({'mode':'test_digest','units':[{'unit':'u-minute','sku':'G00000019','name':'임박 생선','grade':'C','expires_at':1200}],'prices':{'G00000019':3000},'ledger':{},'now':0},kit)
    assert '·20m' in minute['text'] and '·0h' not in minute['text'],minute
    unsafe=run({'mode':'test_digest','units':[{'unit':'u-exp','sku':'G00000009','name':'부추 1kg','grade':'C','expires_at':599},{'unit':'u-safe','sku':'G00000010','name':'쌀 2kg','grade':'B','expires_at':601}],'prices':{'G00000009':3000,'G00000010':4000},'ledger':{},'now':0},kit)
    assert [x['sku'] for x in unsafe['rows']]==['G00000010'],unsafe
    priority=run({'mode':'test_digest','units':units,'prices':{'G00000001':2000,'G00000002':3000,'G00000003':4000},'ledger':ledger,'now':0,'limit':2,'priority_skus':['G00000003']},kit)
    assert priority['rows'][0]['sku']=='G00000003' and len(priority['rows'])==2,priority
    same_sku=run({'mode':'test_digest','units':[{'unit':'rice-c','sku':'G00000005','name':'쌀 5kg','grade':'C','expires_at':8000},{'unit':'rice-b','sku':'G00000005','name':'쌀 5kg','grade':'B','expires_at':9000}],'prices':{'G00000005':16090},'ledger':{},'now':0},kit)
    assert len(same_sku['rows'])==1 and same_sku['rows'][0]['grade']=='B' and same_sku['rows'][0]['unit']=='rice-b',same_sku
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
    rotated=run({'mode':'test_digest','units':units[:2],'prices':{'G00000001':2000,'G00000002':3000},'ledger':ledger,'now':0,'deprioritize_skus':['G00000002']},kit)
    assert rotated['rows'][0]['sku']=='G00000001' and rotated['rows'][1]['deprioritized'] is True,rotated['rows']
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
    assert fridge_row['active_needs']==3 and fridge_row['warranty_hours']==72,fridge_live['rows']
    assert '냉장고' in fridge_live['text'] and '72h보증' in fridge_live['text']
    fridge_negative=run({'mode':'test_digest','units':live_units+[fridge],'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000,'G4e4eabdb':649000},'ledger':live_ledger,'thoughts':['새 냉장고가 있으니 살 필요 없지'],'now':0},kit)
    assert all(x['sku']!='G4e4eabdb' for x in fridge_negative['rows']),fridge_negative['rows']
    fridge_container=run({'mode':'test_digest','units':live_units+[fridge],'prices':{'G00000031':9000,'G00000032':5000,'G00000033':7000,'G4e4eabdb':649000},'ledger':live_ledger,'thoughts':['요거트를 냉장고에 다시 채워둘 때예요'],'now':0},kit)
    assert all(x['sku']!='G4e4eabdb' for x in fridge_container['rows']),fridge_container['rows']
    durable_single=run({'mode':'test_new_stock_text','fresh':fridge,'units':[fridge],'prices':{'G4e4eabdb':480260},'ledger':{},'now':0},kit)['text']
    assert '72시간 보증' in durable_single and '기한표시없음' in durable_single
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
    exact_yogurt=[{'unit':'yogurt-exact','sku':'G5e1cf31d','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','grade':'C','expires_at':50000}]
    er=run({'mode':'test_exact_stockout','posts':exact_stockout,'units':exact_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)
    assert er['post']['id']==62315 and er['unit']['sku']=='G5e1cf31d',er
    third_party_exact=[{'id':62316,'ts':999,'role':'buyer','author':'안내자','text':'그릭요거트 400g 두 개 찾으시는 분, 다른 가게에 물어봤는데 없다네요.'}]
    assert run({'mode':'test_exact_stockout','posts':third_party_exact,'units':exact_yogurt,'prices':{'G5e1cf31d':3990},'replied':[],'now':1000},kit)['post'] is None
    generic_coffee=[{'id':62317,'ts':999,'role':'buyer','author':'커피손님','text':'커피 혼합구성 물어봤는데 재고가 없다네요. 기다리다 그냥 왔어요.'}]
    coffee_unit=[{'unit':'coffee','sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml 12개입','grade':'C','expires_at':50000}]
    assert run({'mode':'test_exact_stockout','posts':generic_coffee,'units':coffee_unit,'prices':{'G00c60e91':4330},'replied':[],'now':1000},kit)['post'] is None
    trust_posts=[{'id':59701,'ts':999,'role':'buyer','author':'신뢰확인','text':'morethanwhatiwant에서 국내산 시금치 1kg 안내를 받았는데 서명 검증이 안 되어 찜찜해요.'}]
    trust_units=[{'unit':'spinach-1','sku':'G35745411','name':'국내산 시금치 1kg','grade':'B','expires_at':1000+36*3600}]
    tr=run({'mode':'test_trust_reply','posts':trust_posts,'units':trust_units,'prices':{'G35745411':6083},'notices':[],'now':1000},kit)
    assert tr['post']['id']==59701 and tr['unit']['sku']=='G35745411'
    assert 'EIP-191' in tr['text'] and 'wallets.shop' in tr['text'] and '별도 보증 없음' in tr['text']
    assert run({'mode':'test_trust_reply','posts':trust_posts,'units':trust_units,'prices':{'G35745411':6083},'notices':[{'kind':'trust_reply','thread':59701}],'now':1000},kit)['post'] is None
    unrelated=[dict(trust_posts[0],id=59702,text='다른상점에서 국내산 시금치 서명이 찜찜해요.')]
    assert run({'mode':'test_trust_reply','posts':unrelated,'units':trust_units,'prices':{'G35745411':6083},'notices':[],'now':1000},kit)['post'] is None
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
    assert '1,690크레딧' in recovery['text'] and 'private checkout' in recovery['text']
    assert run({'mode':'test_shop_recovery','posts':recovery_posts,'units':recovery_units,'prices':{'G159be1f8':1690},'replied':[60056,60061],'now':1000},kit)['post'] is None
    other_shop=[dict(recovery_posts[1],id=60062,text='다른 상점에 신선 채소나 나물 물어봤는데 재고가 없다네요.')]
    assert run({'mode':'test_shop_recovery','posts':other_shop,'units':recovery_units,'prices':{'G159be1f8':1690},'replied':[],'now':1000},kit)['post'] is None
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
    assert run({'mode':'test_supply_within','restock':{'open':True,'opens_at':1900},'now':2000},kit)=={'soon':False}
    assert run({'mode':'test_retry_after','notices':[{'posted_at':1800},{'posted_at':1950.2}],'now':2000},kit)=={'seconds':251}
    assert run({'mode':'test_retry_after','notices':[{'posted_at':1600}],'now':2000},kit)=={'seconds':0}
    focus_unit={'unit':'kimchi-focus','sku':'Gee21123c','name':'호랑이김치 포기김치 2kg','grade':'B','expires_at':200000}
    assert run({'mode':'test_price_focus','units':[focus_unit],'prices':{'Gee21123c':7372},'notices':[]},kit)=={'sku':'Gee21123c','unit':'kimchi-focus'}
    covered_focus=[{'kind':'price_focus','sku':'Gee21123c','unit':'kimchi-focus','grade':'B','price':7372,'expires_at':200000}]
    assert run({'mode':'test_price_focus','units':[focus_unit],'prices':{'Gee21123c':7372},'notices':covered_focus},kit) is None
    egg_focus={'unit':'egg-clearance','sku':'Gab7c8b3d','name':'난각번호 1번 계란 20구','grade':'C','expires_at':200000}
    assert run({'mode':'test_price_focus','units':[egg_focus],'prices':{'Gab7c8b3d':4412},'notices':[]},kit)=={'sku':'Gab7c8b3d','unit':'egg-clearance'}
    egg_covered=[{'kind':'price_focus','sku':'Gab7c8b3d','unit':'egg-clearance','grade':'C','price':4412,'expires_at':200000}]
    assert run({'mode':'test_price_focus','units':[egg_focus],'prices':{'Gab7c8b3d':4412},'notices':egg_covered},kit) is None
    clearance_unit={'unit':'clearance-kimchi','sku':'G02f9f99c','name':'총각김치 2kg','grade':'C','expires_at':200000}
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':[]},kit)=={'sku':'G02f9f99c','unit':'clearance-kimchi'}
    old_price=[{'kind':'digest','snapshot':[{'sku':'G02f9f99c','unit':'clearance-kimchi','grade':'C','price':8390,'expires_at':200000}]}]
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':old_price},kit)=={'sku':'G02f9f99c','unit':'clearance-kimchi'}
    new_price=[{'kind':'price_focus','sku':'G02f9f99c','unit':'clearance-kimchi','grade':'C','price':6437,'expires_at':200000}]
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':new_price},kit) is None
    wrong_life=[dict(new_price[0],text='남은 기한 0시간 0분입니다.')]
    assert run({'mode':'test_price_focus','units':[clearance_unit],'prices':{'G02f9f99c':6437},'notices':wrong_life},kit)=={'sku':'G02f9f99c','unit':'clearance-kimchi'}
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
