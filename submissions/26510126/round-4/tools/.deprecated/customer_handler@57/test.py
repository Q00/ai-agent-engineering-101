def test(run,kit):
 import json
 json.dump({'stock':[{'sku':'G36ca7485','name':'박수진 사과','quantity':2,'unit':'ua','cost':5000},{'sku':'G045659e8','name':'이난임 가자미','quantity':2,'unit':'uf','cost':6000},{'sku':'G02f9f99c','name':'총각김치','quantity':2,'unit':'uk','cost':8000},{'sku':'G35745411','name':'시금치','quantity':2,'unit':'us','cost':6000}]},open('test_card.json','w'));json.dump({},open('test_catalog.json','w'));json.dump({},open('test_checkout_locks.json','w'))
 assert run({'text':'박수진 사과 구매','claimed_from':'x'},kit)['data']['item']=='G36ca7485'
 assert run({'text':'이난임 22:51 가자미','claimed_from':'y'},kit)['data']['item']=='G045659e8'
 assert run({'text':'이승화 김치','claimed_from':'z'},kit)['data']['item']=='G02f9f99c'
 for x in ['김민서 단단한 두부 연두부 말고','남정욱 빵','남정욱 돼지고기 1kg','김세호 두부 계란','박석연 라면 김치','김규현 계란','김의현 혼합22곡','유태희 세탁세제']:
  assert 'data' not in run({'text':x,'claimed_from':'q'},kit)