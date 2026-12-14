from logic import PERSONAL_START, GAP

def test(run,kit):
    assert PERSONAL_START==1795879200 and GAP==10800
    from logic import strip_purchases
    assert strip_purchases({'checkout_jwt':'x','meta':[{'checkout_jwt':'y','note':'safe'}]})=={'meta':[{'note':'safe'}]}

before_notice_80_test=test
def test(run,kit):
    before_notice_80_test(run,kit)
    scope=run.__globals__
    assert len(scope['OWNER_REFUND_NOTICES_80'])==2
    assert sum(a['credits'] for a in scope['OWNER_REFUND_NOTICES_80'])==14239


previous_test_84 = test

def test(run,kit):
    previous_test_84(run,kit)
    import logic
    result={'reply':'어떤 품목을 찾으시는지 한 번 더 말씀해 주세요.', 'data':{}}
    checked=logic.certificate_reply_84(result, {'certificate_grade_ok_84':lambda *_:False})
    assert '시장 인증서' in checked['reply']
    assert '어떤 품목' not in checked['reply']
    assert not checked['data']


before_84_final = test

def test(run,kit):
    before_84_final(run,kit)
    import logic
    assert callable(logic.exact_request_reply_84) and callable(logic.latest_information_reply)


before_87_test=test

def test(run,kit):
    before_87_test(run,kit)
    import logic
    scope={'unit_intent_ok':lambda *_:False}
    request={'text':'새청무 쌀 5kg A등급 18,200원 결제서를 보내 주세요.','task_id':'fixture'}
    result=logic.selected_offer_reply_87(request,kit,lambda _:None,scope,None,1000,{},[],
                  {'sku':'g08f8a849','label':'새청무 쌀 5kg','grade':'A','price':18200,'minutes':None})
    assert '18,200원' in result['reply'] and '확인하지 못했습니다' in result['reply']
    assert not result['data']


previous_88=test

def test(run,kit):
    previous_88(run,kit)
    import logic
    assert callable(logic.advertised_rice_and_sides_88)


previous_89=test

def test(run,kit):
    previous_89(run,kit)
    import logic
    assert logic.assembled_reply_89(['정보 안내'],[])['data'] is None
    assert logic.assembled_reply_89(['안내'],[{'checkout_jwt':'mock'}])['data']['checkout_jwt']=='mock'
    assert callable(logic.rice_with_information_89) and callable(logic.tea_and_eggs_89)


previous_90=test

def test(run,kit):
    previous_90(run,kit)
    import logic
    assert callable(logic.reply_for_turn_scope)


previous_followup=test
def test(run,kit):
    previous_followup(run,kit)
    from logic import checkout_life_profile
    args={'r4_customer_profile':{'variant':'V1','earliest_expiry':172900}}
    assert checkout_life_profile(args,None,('milk','우유'),'우유',None,100)==args


prior_inbox92 = test
def test(run,kit):
    prior_inbox92(run,kit)
    from logic import reply
    answer=reply({'text':'이 결제서로 결제하면 정산이 정상적으로 확정되는지 확인해 주세요.'},kit,
                 lambda _: {'reply':'잘못된 발급','data':{'checkout_jwt':'fixture'}})
    assert not answer.get('data')
    assert '정산 성공' in answer['reply']


pre95 = test
def test(run,kit):
    pre95(run,kit)
    from logic import remove_refused_substitute_reply
    from pathlib import Path
    import re
    intent={'refused_substitute_targets':lambda raw:(('fruit','감귤'),),'CODE':re.compile('G[0-9a-f]{8}')}
    answer={'reply':'임박 할인: 제주 감귤 3,720원\n세탁세제는 지금 없습니다.'}
    filtered=remove_refused_substitute_reply(answer,intent,'감귤은 사과 대신 사지는 않겠습니다.',Path('fixtures'))
    assert filtered['reply']=='세탁세제는 지금 없습니다.'


prior_latest=test

def test(run,kit):
    prior_latest(run,kit)
    from logic import reply_for_payment_replacement
    result=reply_for_payment_replacement({},kit,{},None,0,{'allowed':{('meat','삼겹살'):'삼겹살'}})
    assert not result.get('data') and '추가 송금' in result['reply'] and '대조' in result['reply']

preserved_forge_test=test

def test(run,kit):
    preserved_forge_test(run,kit)
    import runpy
    from logic import explicit_form_scope_95, form_catalog_target_95
    intent=runpy.run_path('tools/shop_checkout_intent_filter/logic.py')
    fresh='집 찌개랑 반찬에 쓸 신선야채 조금 찾는데요. 감자나 양파, 당근 같은 거 실제 재고 있나요? 상품명, 가격, 등급이랑 소비기한 알려주시고, 조건 맞으면 서명된 결제서 부탁드립니다.'
    scope=explicit_form_scope_95(fresh,intent,intent['turn_checkout_scope'](fresh))
    target=next(iter(scope['evidence_forms_95']))
    side={'sku':'G159be1f8','name':'취나물','kind':'food','category':'식품>김치/반찬/즉석요리>반찬/젓갈'}
    leaf={'sku':'G35745411','name':'국내산 시금치','kind':'food','category':'식품>야채/과일>신선야채(부패주의)'}
    assert form_catalog_target_95(side,target,scope,intent) is None
    assert form_catalog_target_95(leaf,target,scope,intent)==('sku','g35745411')
    for raw in ('가공 생선하고 차 찾고 있어요. 결제서 부탁합니다.',
                '신선 채소와 가공 생선 결제서를 부탁합니다.',
                '신선 채소는 시장 확인서상 등급을 확인해 주세요.',
                '신선 채소 소비기한 24시간 이상인 것만 결제서 주세요.',
                '신선 채소 C등급만 결제서 주세요.',
                '신선 채소 세 개 결제서 주세요.',
                '취나물 반찬 결제서 주세요.'):
        base=intent['turn_checkout_scope'](raw)
        assert explicit_form_scope_95(raw,intent,base) is base
