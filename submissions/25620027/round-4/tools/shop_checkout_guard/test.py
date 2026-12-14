def test(run,kit):
    checks=run({'op':'p1_clearance_fixture'},kit)
    assert checks == {'regular':[], 'requested':['c'], 'declined':[],
                      'thirty':[], 'three_hours':['c'], 'ab':['b']}
    assert run({'op':'scope','text':'송금했지만 못 받았습니다. 환불 부탁합니다.'},kit)=={
        'named_skus':[],'scope_skus':[],'groups':{}}
    assert run({'op':'guard','text':'기존 송금 확인 부탁드립니다. 환불해 주세요.',
                'offers':[{'sku':'G0746760c','digest':'fixture'}]},kit)=={'allow':[],'scope_skus':[]}


previous_90=test

def test(run,kit):
    previous_90(run,kit)
    import logic
    assert callable(logic.run)


previous_followup=test
def test(run,kit):
    previous_followup(run,kit)
    blocked=run({'op':'guard','text':'결제서는 보내지 말아 주세요. 우유 재고만 알려주세요.',
                 'offers':[{'sku':'Ge0830546','digest':'fixture'}]},kit)
    assert blocked['allow']==[] and blocked['scope_skus']==[]


prior_latest=test

def test(run,kit):
    prior_latest(run,kit)
    from logic import payment_replacement_attested
    offer={'unit':'u','digest':'2'*64}
    hold={'u':{'task':'same','reissued_at':100,'until':600,'reissued_from':'1'*64}}
    assert payment_replacement_attested(offer,hold,'same',100,100)
    assert not payment_replacement_attested(offer,hold,'other',100,100)
    assert not payment_replacement_attested(offer,hold,'same',101,101)
    assert not payment_replacement_attested({**offer,'digest':'1'*64},hold,'same',100,100)
    assert not payment_replacement_attested(offer,{},'same',100,100)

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
