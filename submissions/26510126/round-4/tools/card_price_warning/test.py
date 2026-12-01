def test(run,kit):
 r=run({},kit);assert r['file']=='test_card_warning.json' and '임박 할인 금액은 결제서에 반영되지 않습니다.' not in r['description']
