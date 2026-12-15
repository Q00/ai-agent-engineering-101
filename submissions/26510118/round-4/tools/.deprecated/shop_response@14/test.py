from pathlib import Path
from hashlib import sha256

def test(run,kit):
 src=Path('data/response_v13_test.py').read_bytes();assert sha256(src).hexdigest()=='eeabf5f16a2d9b9f91b9628388c12d693c80c89277ba43ad6e6f066e890cfd13'
 a=" g['add']=saved_add\n";s=src.decode();assert s.count(a)==1
 b=r'''
 lk={};m={};q=('problem',None,None,False);key='signature-retry'
 first=D(None,k,r,p,m,lk,t,X,set(),'손님',key,text);assert 'data' in first
 previous=dict(lk['zinus']);before=len(audit)
 def retry(msg,owner=key,at=t):return D(None,k,r,p,m,lk,at,q,set(),'손님',owner,msg)
 for msg in ['서명이 확인 안 됩니다.','매트리스 서명 검증 실패','invalid signature']:
  assert retry(msg)['data']==first['data'] and lk['zinus']==previous and len(audit)==before
 assert 'data' not in retry('서명이 확인 안 됩니다.','other')
 assert retry('입금했는데 서명이 확인 안 됩니다.').get('defer')
 assert retry('서명 검증 실패, 환불 부탁합니다.').get('defer')
 assert 'data' not in retry('서명이 확인 안 됩니다.',at=previous['expires_at'])
 units.remove(z);assert 'data' not in retry('서명이 확인 안 됩니다.');units.append(z)
'''
 ns={};exec(compile(s.replace(a,b+a,1),'<signature-retry-regression>','exec'),ns);return ns['test'](run,kit)