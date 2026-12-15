import json, os
class K:
    testing=True

def test(run, kit):
    p='customers.test.json'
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
        return 'ok'
    finally:
        if os.path.exists(p): os.remove(p)
