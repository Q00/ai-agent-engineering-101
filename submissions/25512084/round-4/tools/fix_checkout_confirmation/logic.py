import re

def run(args,kit):
 p='data/merchant_v59.py'
 s=open(p,encoding='utf8').read()
 old="nn=nz(q);szs=set(m.group(0).lower() for m in SZ.finditer(q))"
 new="nn=nz(q); sizeq=re.sub(r'(?<![\\d.])1\\s*개(?=\\s*(?:에\\s*대한|를|만|구매|주문|결제|$))', '한 개', q); szs=set(m.group(0).lower() for m in SZ.finditer(sizeq))"
 if new in s:return {'ok':True,'changed':False}
 if s.count(old)!=1:return {'ok':False,'error':'expected source not found uniquely'}
 s=s.replace(old,new)
 compile(s,p,'exec')
 open(p,'w',encoding='utf8').write(s)
 return {'ok':True,'changed':True}
