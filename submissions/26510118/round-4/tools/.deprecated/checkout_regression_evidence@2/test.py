from logic import select,morning,epoch

def test(run,k):
 t=epoch('09:00');n='fixture';tok='AAAAAAAA.BBBBBBBB.CCCCCCCCCCCCCCCCCC';h='a3'*32
 x=[{'ts':t,'from':n,'text':'다시 '+tok,'reply':'확인'},{'ts':t,'from':'other','text':'다른 고객','reply':'확인'}];z={'at':t,'sku':'G12345678','jwt':tok,'price':200,'claimed_name':n,'digest':h};c={'at':t+10,'sku':z['sku'],'price':200,'name':n,'checkout_digest':h}
 r=select(x,[z],t,n,0);assert r['turn_count']==1 and '[가림]' in r['turns'][0]['text'] and tok not in str(r) and not r['settlement_verified']
 assert select(x,[z],t,n,1)['turns']==[]
 m=morning(x,[z],[c],0);assert m['matched_count']==1 and m['matches'][0]['message_candidate_count']==1 and all(v not in str(m) for v in (h,tok,n,'다른 고객'));assert m['talk_link'].startswith('unverified')
 for zz,cc in (([z,z],[c]),([z],[c,c]),([z],[dict(c,price=201)]),([dict(z,claimed_name='other')],[c]),([z],[dict(c,at=epoch('12:00'))])):assert not morning(x,zz,cc,0)['matches']
 for a in ({'case':0},{'case':True},{'case':1,'path':'spec.md'},{'op':'morning_success','case':1}):
  try:run(a,k)
  except ValueError:continue
  raise AssertionError(a)