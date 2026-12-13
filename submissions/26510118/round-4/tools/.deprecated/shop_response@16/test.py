from pathlib import Path
from hashlib import sha256

def test(run,kit):
 src=Path('data/response_v13_test.py').read_bytes();assert sha256(src).hexdigest()=='eeabf5f16a2d9b9f91b9628388c12d693c80c89277ba43ad6e6f066e890cfd13'
 a=" g['add']=saved_add\n";s=src.decode();assert s.count(a)==1
 b=r'''
 from copy import deepcopy
 type(k).address=lambda self,role:g['SHOP_WALLET']
 keep=units[:];fr=dict(f,unit='kimchi',name='삼성 김치냉장고 298L')
 cases=[(z,'매트리스','조건 괜찮아 구매하려 합니다. 가게 지갑 주소만 알려 주세요.','지갑 주소',True),(z,'매트리스','이 매트리스 보증 기간을 확인해 주세요.','매트리스',False),(fr,'냉장고','이 김치냉장고 배송은 어떻게 되나요?','냉장고',False)]
 for v,kind,question,parsed,wallet in cases:
  units[:]=[v];ll={};mm={};key='follow-fixture';nm='표시 이름'
  init=D(None,k,r,p,mm,ll,t,('ask',kind,None,False),set(),nm,key,kind+' 결제서 보내 주세요.');assert init.get('data'),('initial',init)
  before=deepcopy(ll);end=ll[v['unit']]['expires_at'];count=len(audit)
  def follow(msg=question,key=key,at=t,parsed=parsed,fn=D,context=mm,intent='ask'):return fn(None,k,r,p,context,ll,at,(intent,parsed,None,True),set(),nm,key,msg)
  old=follow(fn=g['legacy_decide'],context=deepcopy(mm));assert not old.get('data') and r['msg']['window_open'] in old.get('reply',''),('legacy',old)
  y=follow()
  if wallet:
   assert y==dict(state='completed',reply='Kiro Select 가게 지갑 주소: '+g['SHOP_WALLET']),y
  else:
   diag={q:g['re'].findall(r['patterns'][q],question) for q in ('scope','constraints','negative','report')}
   assert y.get('data')==init['data'] and v['name'] in y['reply'],('follow',v['unit'],diag,y)
   assert not follow(key='same-name-other-context').get('data')
   assert not follow(at=end).get('data')
   assert not follow('그 소파 보증 기간 확인해 주세요.',parsed='소파').get('data')
   assert not follow('결제서 받았지만 안 살게요.').get('data')
   assert follow('돈을 이미 보냈는데 지갑 주소만 알려 주세요.').get('defer')
   assert follow('서명이 확인 안 됩니다.',parsed=None,intent='problem').get('data')==init['data']
   assert not follow('서명이 확인 안 됩니다.',key='other',parsed=None,intent='problem').get('data')
   assert follow('서명 검증 실패, 환불 부탁합니다.',parsed=None,intent='problem').get('defer')
   units.clear();assert not follow().get('data');units.append(dict(v,grade='B'));assert not follow().get('data');units[:]=[v]
   pv=g['verify'];g['verify']=lambda *a:False;assert not follow().get('data');g['verify']=pv
  assert ll==before and sum(n=='checkouts' for n,_ in audit[:count])==sum(n=='checkouts' for n,_ in audit)
 old_read=g['read'];chair=dict(z,sku='G2cb8041b',unit='chair',name='클라우드백 책상 의자 T800MQ');desk=dict(z,sku='G0a6afe01',unit='desk',name='파로마 솔트 전동책상 1400')
 units[:]=[chair];g['read']=lambda c,path,**kw:{'units':units,'restock':{'open':True}} if path=='inventory' else {'items':[chair,desk]}
 def deskcall(msg):return D(None,k,r,p,{}, {},t,('ask','책상',None,False),set(),'fixture','desk',msg)
 assert r['msg']['window_open'] in deskcall('책상 있나요?')['reply'] and chair['name'] in deskcall('책상 의자 있나요?')['reply']
 units.append(desk);assert desk['name'] in deskcall('책상 있나요?')['reply'] and chair['name'] not in deskcall('책상 있나요?')['reply']
 units[:]=keep;g['read']=old_read
'''
 ns={};exec(compile(s.replace(a,b+a,1),'<follow-up-regressions>','exec'),ns);return ns['test'](run,kit)