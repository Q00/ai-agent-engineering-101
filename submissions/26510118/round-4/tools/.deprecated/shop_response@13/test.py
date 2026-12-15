from pathlib import Path
from hashlib import sha256

EXTRA=r'''
 saved_add=g['add'];audit=[]
 g['add']=lambda n,**kw:audit.append((n,kw))
 for name,expected in [('시험 손님-913b','시험 손님-913b'),('',None),('bad\nname',None),(' padded ',None),('a'*101,None)]:
  lk={};before=len(audit)
  result=D(None,k,r,p,{},lk,t,X,set(),name,'customer-test',text)
  token=result['data']['checkout_jwt'];assert set(lk)=={'zinus'}
  assert name not in str(result) if name else True
  event,fields=audit[before];assert event=='checkouts' and len(audit)==before+1
  assert fields.get('claimed_name')==expected and fields['digest']==g['hashlib'].sha256(token.encode()).hexdigest()
  assert token!=fields['digest'] and token==lk['zinus']['j'] and fields['price']==347850
  assert token==D(None,k,r,p,{},lk,t,X,set(),name,'customer-test',text)['data']['checkout_jwt'] and len(audit)==before+1
 g['add']=saved_add
'''

def test(run,kit):
 b=Path('data/response_v12_test.py').read_bytes();assert sha256(b).hexdigest()=='4d14fc2aa5546dc7fe2eb8a049d83fd3abaee8dd162cee6cf69aed2530293f55'
 s=b.decode();anchor=' units[:]=[u]\n';assert s.count(anchor)==1
 ns={};exec(compile(s.replace(anchor,EXTRA+anchor,1),'<customer-log-regression>','exec'),ns);return ns['test'](run,kit)