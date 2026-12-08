def test(run,kit):
 import os
 os.makedirs('data',exist_ok=True)
 p='data/merchant_v59.py'
 old=open(p,encoding='utf8').read() if os.path.exists(p) else None
 try:
  open(p,'w',encoding='utf8').write("if op<=p and op>=int(p*0.70) and net(op)>0 and (urgent or net(op)>=int(u.get('cost',0) or 0) or (s=='g0746760c' and ug=='C' and op>=2200)):")
  assert run({},kit)['updated']
  assert 'op>=1900' in open(p,encoding='utf8').read()
 finally:
  if old is not None:open(p,'w',encoding='utf8').write(old)
  else:os.remove(p)
