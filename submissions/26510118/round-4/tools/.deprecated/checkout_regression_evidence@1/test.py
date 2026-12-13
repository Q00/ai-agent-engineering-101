from logic import select

def test(run,k):
 t=10000;n='fixture';tok='AAAAAAAA.BBBBBBBB.CCCCCCCCCCCCCCCCCC';x=[{'ts':t,'from':n,'text':'다시 '+tok,'reply':'확인'},{'ts':t,'from':'other','text':'다른 고객','reply':'확인'},{'ts':t-1801,'from':n,'text':'범위 밖','reply':'확인'}];c=[{'at':t,'sku':'G12345678','jwt':tok}];r=select(x,c,t,n,0)
 assert r['turn_count']==1 and '[가림]' in r['turns'][0]['text'] and tok not in str(r) and not r['settlement_verified']
 assert select(x,c,t,n,1)['turns']==[]
 for a in ({'case':0},{'case':True},{'case':1,'path':'spec.md'}):
  try:run(a,k)
  except ValueError:continue
  raise AssertionError(a)
