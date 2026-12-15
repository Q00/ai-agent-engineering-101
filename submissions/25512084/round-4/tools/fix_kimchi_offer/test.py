def test(run,kit):
 import os
 os.makedirs('data',exist_ok=True)
 p='data/merchant_v59.py'
 old=open(p,encoding='utf8').read() if os.path.exists(p) else None
 try:
  open(p,'w',encoding='utf8').write("if op<=p and net(op)>0 and ((s=='g0746760c' and ug=='C' and op>=1900) or (op>=int(p*0.70))):")
  assert run({},kit)['updated']
  assert "s=='g02f9f99c' and ug=='C' and op>=4700" in open(p,encoding='utf8').read()
  assert run({},kit)['already']
 finally:
  if old is None: os.remove(p)
  else: open(p,'w',encoding='utf8').write(old)
