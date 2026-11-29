def test(run,kit):
 import json
 json.dump({'stock':[{'sku':'G36ca7485','name':'박수진 사과','quantity':2,'unit':'ua','cost':5000},{'sku':'G045659e8','name':'이난임 가자미','quantity':2,'unit':'uf','cost':6000},{'sku':'G02f9f99c','name':'총각김치','quantity':2,'unit':'uk','cost':8000}]},open('test_card.json','w'));json.dump({},open('test_catalog.json','w'));json.dump({},open('test_checkout_locks.json','w'))
 assert run({'text':'박수진 사과 구매','claimed_from':'x'},kit)['data']['item']=='G36ca7485'
 assert run({'text':'김민서 단단한 두부 연두부 말고','claimed_from':'q'},kit).get('data') is None
 assert run({'text':'고의중 우유 소량 조건 확인 전에는 결제서 보내지 마세요','claimed_from':'q'},kit).get('data') is None
 assert run({'text':'이승화 김치','claimed_from':'z'},kit)['data']['item']=='G02f9f99c'