def test(run,kit):
 now=1000000000
 units=[{'unit':'s1','sku':'spin','name':'국내산 시금치 1kg','category':'채소','list_price':10900,'cost':7000,'grade':'A','expires_at':now+86400,'cert':{'cert':{'grade':None}}},{'unit':'e1','sku':'egg','name':'특란 20구','category':'계란','list_price':10000,'cost':5000,'grade':'B','expires_at':now+86400},{'unit':'c1','sku':'coffee','name':'원두 커피 500g','category':'커피','list_price':12000,'cost':5000,'grade':'A','expires_at':now+86400},{'unit':'t1','sku':'tea','name':'녹차 20개입','category':'차','list_price':5000,'cost':1000,'expires_at':now+86400}]
 def m(q,history=None):
  a={'_test':True,'text':q,'units':units,'catalog':[],'now':now}
  if history:a['history']=history
  return run(a,kit)
 assert m('커피 사주세요 계란은 빼고')['selected']['sku']=='coffee'
 assert m('계란 10구 말고')['selected'] is None
 assert m('시금치 주세요')['selected']['sku']=='spin'
 assert m('grade와 만료일은?', [{'text':'국내산 시금치 1kg 상품 안내'}])['selected']['sku']=='spin'
 assert m('채소 아무거나 골라줘')['selected']['sku']=='spin'
 x=m('시금치 주세요');assert 'grade=A' in x['details'] and 'cert grade=정보 없음' in x['details'] and '만료' in x['details']
 assert 'cert서류 보증' not in x['details']
 assert x['payload']['private'] is True
 assert m('녹차 부탁')['selected']['sku']=='tea'
