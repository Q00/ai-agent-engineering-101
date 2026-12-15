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
        return 'ok'
    finally:
        for q in (p, M+'customers.test.md', M+'views.test.json'):
            if os.path.exists(q): os.remove(q)
        try: os.rmdir(M)   # only when the test made it (empty); a shop's real memory stays
        except OSError: pass
