import json, os
class K:
    testing=True

def test(run, kit):
    p='customers.test.json'
    M='logs/ax-memory/'
    try:
        if os.path.exists(p): os.remove(p)
        full="A2A message from customer says it is '민지'"
        assert run({'op':'get','customer':full},K()).get('new') is True
        run({'op':'update','customer':'민지','fields':{'호칭':'민지','구매·흥정 이력':[{'품목':'우유','가격':1000,'결과':'구매'}],'선호 품목':['우유'],'개인 맥락':'비 오는 날','불만·환불':'포장 상태 문의','고정 정보':{'사는 동네':'골목','최근 산 품목':[{'name':'우유','grade':'B','shop':'우리 가게'}],'오늘 정보':{'weather':'비'},'확인 시각':123}}},K())
        with open(p,encoding='utf-8') as f: db=json.load(f)
        assert db['민지']['불만·환불'][-1].startswith('손님 말:') and db['민지']['개인 맥락'][-1].startswith('손님 말:')
        assert db['민지']['고정 정보']['사는 동네']=='골목'
        a=run({'op':'get','customer':full},K()); b=run({'op':'get','customer':'민지'},K())
        assert a['방문 횟수']==b['방문 횟수']==1 and a['최근 구매'][0]['품목']=='우유'
        run({'op':'update','customer':'민지','fields':{'고정 정보':{'사는 동네':'','최근 산 품목':[],'오늘 정보':{'market_day':True},'확인 시각':456}}},K())
        with open(p,encoding='utf-8') as f: db=json.load(f)
        assert db['민지']['고정 정보']['사는 동네']=='골목' and db['민지']['고정 정보']['최근 산 품목'][0]['name']=='우유'
        g=run({'op':'get','customer':'민지'},K())      # pending-1540: get's name goes straight back into update
        r=run({'op':'update','customer':'민지','fields':{'개인 맥락 키워드':g['개인 맥락 키워드']+['소포장 선호']}},K())
        assert r.get('ok') is True and r['updated']==['개인 맥락'], r
        r=run({'op':'update','customer':'민지','fields':{'개인 맥락 키워드':'아이 둘','개인 맥락':'주말 장보기'}},K())
        assert r.get('ok') is True, r
        with open(p,encoding='utf-8') as f: db=json.load(f)
        assert [x.split(':',1)[-1] for x in db['민지']['개인 맥락'][-3:]]==['소포장 선호','아이 둘','주말 장보기'], db['민지']['개인 맥락']
        assert len(db['민지']['개인 맥락'])==len(set(db['민지']['개인 맥락'])), db['민지']['개인 맥락']   # review M4: get echoed back
        run({'op':'update','customer':'민지','fields':{'불만·환불':'포장 상태 문의'}},K())                   # a complaint again counts
        with open(p,encoding='utf-8') as f: db=json.load(f)
        assert db['민지']['불만·환불'].count(db['민지']['불만·환불'][-1])==2, db['민지']['불만·환불']
        assert run({'op':'update','customer':'민지','fields':{'개인 맥락 키워드x':'?'}},K())['unknown']==['개인 맥락 키워드x']
        run({'op':'update','customer':'수진','fields':{'선호 품목':['쌀']}},K())
        with open(p,encoding='utf-8') as f: db=json.load(f)
        assert db['수진']['선호 품목']==['쌀'] and db['민지']['선호 품목']==['우유']
        app=run({'op':'get','customer':'A person in your app'},K())
        assert app.get('anonymous') is True and set(app)=={'anonymous','app_guest'}
        g=app['app_guest']
        assert 'nocha12' in g and 'market.ourolabs.ai' in g and '언어' in g and '대체품' in g
        assert '재구매 알림은 약속하지 않습니다' in g and 'customer_memory update)은 남기지 않고' in g and '입고 알림을 신청할 수 있다' in g
        assert 'op contact' not in g and '이름으로 입고 알림·손님 기록을 남기지 않습니다' in g
        assert run({'op':'get','customer':"A2A message from customer says it is 'a person in your app'"},K()).get('anonymous') is True
        assert 'app_guest' not in run({'op':'get','customer':"A2A message from customer says it is 'a person in your app'"},K())
        assert run({'op':'get','customer':'a person in your app (guest-ab12)'},K())['app_guest']==g
        assert run({'op':'update','customer':'a person in your app (guest-ab12)','fields':{'선호 품목':['쌀']}},K())=={'anonymous':True,'app_guest':g}
        with open(p,encoding='utf-8') as f: db=json.load(f)
        assert not any('app' in k.lower() or 'guest' in k.lower() for k in db)
        assert run({'op':'get','customer':'Customer did not say who it is'},K())=={'anonymous':True}
        assert 'known_fields' in run({'op':'update','customer':'민지','fields':{'잘못된 칸':1}},K())
        assert '기억' not in run({'op':'get','customer':'민지'},K()) and run({'op':'due'},K())['items']==[]
        os.makedirs(M, exist_ok=True)
        with open(M+'customers.test.md','w',encoding='utf-8') as f:
            f.write('# t\n\n## 민지\n<!-- observed: 2026-12-02 | status: active -->\n- Prefer 작은 포장이나 1개 단위를 먼저 권한다(우리 가게 거절 이유 양 2회)\n'
                    '<!-- observed: 2026-12-01 | status: superseded -->\n- Always 입고·재구매 알림을 원한다(동의 12/01)\n\n'
                    '## 수진\n<!-- observed: 2026-12-02 | status: active -->\n- Never 먼저 연락하지 않는다(수신 거부 12/02)\n')
        with open(M+'views.test.json','w',encoding='utf-8') as f:
            json.dump({'ts':1,'mine':{'민지':[{'sku':'G1','name':'[브랜드] 우유 1L','eta_h':2.0,'every_h':30.0}]},'decl':{'민지':'qty'},
                       'persuade':{'qty':{'step':'reoffer','n':4,'won':2}},'sku_due':[{'sku':'G1','name':'[브랜드] 우유 1L','due':5,'ours_due':3}]},f,ensure_ascii=False)
        g=run({'op':'get','customer':full},K())['기억']
        assert g[0].startswith('Prefer 작은 포장') and not any(x.startswith(('Always','Never')) for x in g), g
        assert any('우유 1L' in x and '30시간마다' in x and '약 2시간 뒤' in x for x in g) and any("'한 번 다시 권함'" in x and '2/4' in x for x in g), g
        assert run({'op':'get','customer':'수진'},K())['기억']==['Never 먼저 연락하지 않는다(수신 거부 12/02)']
        assert run({'op':'get','customer':'새손님'},K())=={'new':True}
        assert run({'op':'due'},K())['items']==[{'sku':'G1','name':'우유 1L','due':5,'our_customers_due':3}]
        # 12/05: 불만·환불 surface on get (omitted when empty), sealed buys (contact-book) + completed refunds (unique payer/order)
        m_get=run({'op':'get','customer':'민지'},K())
        assert m_get.get('불만·환불')==['손님 말:포장 상태 문의','손님 말:포장 상태 문의'], m_get
        assert '불만·환불' not in run({'op':'get','customer':'수진'},K())
        cb={'buys':{
            '민지':{'G1':[[1000,'o-1'],[2000,' o-2 '],[2000,'o-2'],[True,''],[float('inf'),'o-inf']],'G2':[[3000,'o-3'],[4000,'o-4']]},
            '수진':{'G1':[[1500,'o-s1'],[1600,'']]},
            '단골신규':{'G9':[[5000,'o-n1'],[6000,'o-n2']]},
            '공유A':{'G1':[[100,'o-sh1']]},
            '공유B':{'G1':[[200,'o-sh2']]},
            '중복A':{'G1':[[100,'o-dup']]},
            '중복B':{'G1':[[200,'o-dup']]},
        }}
        sales=[
            {'order':'o-1','payer':'0xAAA'},
            {'order':'','payer':'0xEMPTY'},
            {'order':['unhashable'],'payer':'0xAAA'},
            {'order':'o-s1','payer':'0xBBB'},
            {'order':'o-sh1','payer':'0xSHARED'},
            {'order':'o-sh2','payer':'0xSHARED'},
            {'order':'o-dup','payer':'0xDUPW'},
        ]
        refunds=[
            {'market_order':'o-old','to':'0xaaa','amount':1111,'tx_hash':'0x0000000000old1','ts':1000},
            {'market_order':'o-newest','to':'0xaaa','amount':5500,'tx_hash':'0x0000000000new1','ts':9000},
            {'market_order':'o-diff-ord','to':'0xaaa','amount':5500,'tx_hash':'0x0000000000NEW1','ts':9000}, # same tx -> dedup
            {'market_order':'  ','order':'o-2','to':'0xother','amount':3200,'tx_hash':'0x0000000000mid2','ts':5000}, # direct order match + blank market_order fallback
            {'market_order':'o-s1','to':'0xaaa','amount':7777,'tx_hash':'0x0000000000sjn1','ts':9500},       # explicit other owner -> must NOT leak to 민지
            {'market_order':'o-pending','to':'0xaaa','amount':1000,'ts':9900},                               # no tx_hash -> skip
            {'market_order':'o-sh-ref','to':'0xshared','amount':9999,'tx_hash':'0x0000000000shr1','ts':4400},# shared wallet -> skip
            {'market_order':'o-dup','to':'0xdupw','amount':8888,'tx_hash':'0x0000000000dup1','ts':4500},     # duplicate order across 2 customers -> skip both
            {'market_order':'o-emp','to':'0xempty','amount':6666,'tx_hash':'0x0000000000emp1','ts':4600},    # empty order wallet -> skip
        ]
        mg2=run({'op':'get','customer':'민지','_contact_book':cb,'_sales':sales,'_refunds':refunds},K())
        sb=mg2.get('우리 가게 실구매')
        assert sb and sb['횟수']==5 and sb['단골'] is True and [x['sku'] for x in sb['최근 품목']]==['G2','G2','G1'], mg2
        assert all('order' not in x for x in sb['최근 품목']) and '안내' in sb, sb
        rf=mg2.get('우리 가게 환불 완료')
        assert rf and '안내' in rf and len(rf['건'])==2, mg2
        assert [x['tx_prefix'] for x in rf['건']]==['0x0000000000ne','0x0000000000mi'] and rf['건'][0]['amount']==5500, rf
        # new in customers.json but has sealed buys in contact-book
        dn=run({'op':'get','customer':'단골신규','_contact_book':cb,'_sales':sales,'_refunds':refunds},K())
        assert dn.get('new') is True and dn['우리 가게 실구매']['횟수']==2 and dn['우리 가게 실구매']['단골'] is True and '3%' in dn['우리 가게 실구매'].get('단골_혜택',''), dn
        # single buy -> 단골 False, empty-order wallet NOT attributed to 수진, o-s1 refund belongs ONLY to 수진
        sj=run({'op':'get','customer':'수진','_contact_book':cb,'_sales':sales,'_refunds':refunds},K())
        assert sj['우리 가게 실구매']['횟수']==1 and sj['우리 가게 실구매']['단골'] is False and '단골_혜택' not in sj['우리 가게 실구매'], sj
        assert [x['tx_prefix'] for x in sj['우리 가게 환불 완료']['건']]==['0x0000000000sj'], sj
        # shared wallet & duplicate order must NOT misattribute refund
        for nm in ('공유A','공유B','중복A','중복B'):
            chk=run({'op':'get','customer':nm,'_contact_book':cb,'_sales':sales,'_refunds':refunds},K())
            assert '우리 가게 환불 완료' not in chk, (nm, chk)
        # app guest never gets sealed buy/refund fixtures
        ap2=run({'op':'get','customer':'A person in your app','_contact_book':cb,'_sales':sales,'_refunds':refunds},K())
        assert set(ap2)=={'anonymous','app_guest'}, ap2
        # auditfix-1205: open severe claims surface only for matching customer, stale 오늘 정보 (>2h) omitted
        now_t = 1_800_000_000
        claims = [
            {'ts': now_t - 600, 'claim_id': 'c1', 'status': 'open', 'customer': '민지', 'tags': ['오배송', '환불'], 'item': '돼지갈비1kg', 'summary': '다른 상품명 환불 요청'},
            {'ts': now_t - 600, 'claim_id': 'c2', 'status': 'open', 'customer': '수진', 'tags': ['환불'], 'item': '우유', 'summary': '수진 클레임'},
            {'ts': now_t - 10 * 86400, 'claim_id': 'c3', 'status': 'open', 'customer': '민지', 'tags': ['환불'], 'item': '오래됨', 'summary': '만료'},
        ]
        mc = run({'op': 'get', 'customer': '민지', '_claim_alerts': claims, '_now': now_t}, K())
        assert mc.get('미해결 클레임') and len(mc['미해결 클레임']['건']) == 1 and mc['미해결 클레임']['건'][0]['item'] == '돼지갈비1kg', mc
        run({'op': 'update', 'customer': '민지', 'fields': {'고정 정보': {'오늘 정보': {'part': '아침'}, '확인 시각': 1_700_000_000}}}, K())
        mc2 = run({'op': 'get', 'customer': '민지'}, K())
        assert mc2['고정 정보']['오늘 정보'] == {}, mc2
        return 'ok'
    finally:
        for q in (p, M+'customers.test.md', M+'views.test.json'):
            if os.path.exists(q): os.remove(q)
        try: os.rmdir(M)   # only when the test made it (empty); a shop's real memory stays
        except OSError: pass
