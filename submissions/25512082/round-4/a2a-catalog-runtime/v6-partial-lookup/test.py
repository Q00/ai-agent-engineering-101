from unittest.mock import patch
import httpx

def test(run,kit):
    actual=run.__globals__.get('invoke',run)
    env=actual.__globals__
    calls=[]
    extras=[]
    row={'unit':'u-fixture','sku':'G045659e8','name':'손질 가자미 약 1.4kg','grade':'B','expires_at':90000}
    card={'products':[dict(row,price=5865,quantity=1)]}
    rice={'unit':'u-meal','sku':'G029cc05b','name':'새우·낙지볶음밥 250g × 10봉','grade':'B','expires_at':90000}
    egg={'unit':'u-snack','sku':'G058ae9cc','name':'구운계란 30구','grade':'C','expires_at':90000}
    card['products'].append(dict(egg,price=6896,quantity=1))
    state={'units':{'u-meal':{'phase':'delivery_unknown'}}}
    class MockKit:
        market='https://example.invalid'
        def token(self,role):assert role=='shop';return 'test'
    def stock(*a,**k):
        calls.append(a)
        return httpx.Response(200,request=httpx.Request('GET',a[0]),json={'units':[row,rice,egg,*extras]})
    files={'card.json':card,'reservation-state.json':state,'offers.json':{},'offers.archive.json':{}}
    class Clock:
        time=staticmethod(lambda:80000)
        monotonic=staticmethod(lambda:1)
    mock=MockKit()
    with patch.object(httpx,'get',stock),patch.dict(env,read=files.__getitem__,time=Clock):
        def ask(text, **kw):return run(dict(text=text,**kw),mock)
        actual_timeout='셔틀콕 오늘 실제 재고 있나요? 구성하고 가격 알려주세요.'
        assert ask(actual_timeout)['reply'].startswith('셔틀콕: 현재')
        assert len(calls)==1
        r=ask('가자미 재고 있나요? 등급과 가격 알려주세요.')
        assert r['state']=='input_required' and '5,865' in r['reply'] and '1.4kg' in r['reply']
        r=ask('가자미와 셔틀콕 재고 있나요?')
        assert '5,865' in r['reply'] and '셔틀콕:' in r['reply'] and len(calls)==3
        actual_meal='늦게 퇴근한 날 먹을 즉석조리식품이나 간편식, 세탁세제 재고 있나요? 실제 상품명·가격·등급·소비기한 알려주시면 조건 보고 결정할게요.'
        r=ask(actual_meal)
        assert '기존 예약' in r['reply'] and '세탁세제: 현재 확인된 실재고가 없습니다' in r['reply']
        assert '용도가 다르지만' in r['reply'] and '6,896' in r['reply'] and r['state']=='input_required'
        assert len(calls)==4
        r=ask('치약과 칫솔 재고 있나요?')
        assert all(item in r['reply'] for item in ('일반 치약','일반 칫솔'))
        assert len(calls)==5
        for txt in ('가자미 재고 있으면 결제서 주세요.', '가자미 1개 살게요.'):
            assert ask(txt)=={'defer':True}
        assert ask('가자미 가격 알려주세요.',data={'action':'checkout'})=={'defer':True}
        assert ask('가자미 가격 알려주세요.',history=[{'them':'살게요, 결제서 주세요.'}])=={'defer':True}
        for txt in ('가자미 800g 재고 있나요?', '가자미와 공기청정기 재고 있나요?'):
            assert '규격' in ask(txt)['reply']
        assert len(calls)==5
        state['units']['u-fixture']={'phase':'sent'}
        assert '기존 예약' in ask('가자미 재고 있나요?')['reply']
        state['units'].clear()
        card['products'][0]['grade']='C'
        assert '확인하지 못했습니다' in ask('가자미 재고 있나요?')['reply']
        with patch.object(httpx,'get',side_effect=httpx.ConnectError('fixture')):
            assert '확인하지 못했습니다' in ask(actual_timeout)['reply']
        blocked='안녕하세요. 네 식구가 쓸 세탁세제, 일반 치약·성인 칫솔과 어린이 칫솔, 배드민턴 셔틀콕을 찾습니다. 오늘 실제 재고와 상품 조건을 확인해 주세요. 있으면 그 조건 그대로 서명된 결제서를 부탁드리고, 없으면 없다고 말씀해 주세요.'
        timeout='집에서 쓸 주방세제와 수세미, 세탁세제 찾습니다. 오늘 실제 재고 있는 상품만 상품명·용량·가격 알려주시고, 살 수 있는 건 안내한 조건 그대로 결제서 부탁드려요. 없으면 없다고 해주세요.'
        for text,label in ((blocked,'어린이 칫솔'),(timeout,'주방세제')):
            before=len(calls)
            result=ask(text)
            assert label in result['reply'] and '실재고가 없습니다' in result['reply'] and len(calls)==before+1
            assert not result.get('data')
        card['products'][0]['grade']='B'
        assert ask('가자미 재고 있나요? 있으면 그 조건 그대로 서명된 결제서를 부탁드리고, 없으면 없다고 말씀해 주세요.')=={'defer':True}
        actual_first='안녕하세요. 혼자 먹을 즉석조리식품 1개랑 신문 스크랩·이력서 정리용 문구나 사무용품을 찾고 있어요. 실제 재고가 있으면 상품명, 포장 단위·수량, 등급, 남은 소비기한(해당 시), 가격을 알려주세요. 묶음은 원하지 않고, 조건 맞는 게 있으면 상품과 가격에 정확히 맞는 유효한 서명 결제서도 부탁드려요. 스마트폰도 교체가 필요하지만 가격 확인만 할게요.'
        actual_repeat='아까 문의드린 내용 다시 여쭐게요. 혼자 먹을 즉석조리식품 1개나 신문 스크랩·이력서 정리용 문구·사무용품이 실제로 있나요? 있으면 상품명, 포장 단위·수량, 등급, 남은 소비기한(해당 시), 가격과 해당 상품·가격에 맞는 유효한 서명 결제서를 알려주세요. 묶음은 원하지 않아요.'
        before=len(calls)
        state['units']['u-meal']={'phase':'delivery_unknown'}
        first_reply=ask(actual_first)
        repeat_reply=ask(actual_repeat,history=[{'them':actual_first}])
        assert len(calls)==before+2
        for result in (first_reply,repeat_reply):
            assert '묶음' in result['reply'] and '기존 예약' in result['reply'] and '사무용품' in result['reply']
            assert result['state']=='input_required' and 'data' not in result
        assert '스마트폰 본체' in first_reply['reply'] and '스마트폰' not in repeat_reply['reply']
        extras.append(dict(rice,unit='u-single',name='새우볶음밥 250g 1봉'))
        assert ask(actual_first)=={'defer':True}
        card['products'].append(dict(extras[0],quantity=1,price=2400))
        result=ask(actual_first)
        assert result['reply'].startswith('새우볶음밥 250g 1봉') and '2,400' in result['reply'] and '사무용품' in result['reply']
        assert 'data' not in result
        extras.clear()
        card['products'].pop()
        result=ask('가자미와 세탁세제 재고 있나요? 있으면 그 조건 그대로 서명된 결제서를 부탁드리고, 없으면 없다고 말씀해 주세요.')
        assert result['reply'].startswith('손질 가자미') and '세탁세제' in result['reply'] and 'data' not in result
        assert ask(actual_repeat,history=[{'them':'볶음밥 구매 확정했습니다.'}])=={'defer':True}
        assert ask(actual_first+' 그리고 바로 결제하겠습니다.')=={'defer':True}
        assert ask(actual_first,data={'checkout':'signed'})=={'defer':True}
    return '08:47 and 08:48 real multi-item replays without signing; 03:51 and 03:55 gated inquiry replay; stocked purchases still defer; actual timeout replay; one inventory read; multiple targets; purchase, structured data and history defer; unknown specs clarify; reserved stock, alternatives and API failures'
