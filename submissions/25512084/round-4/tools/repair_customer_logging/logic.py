import os,tempfile
def run(args,kit):
 p='data/merchant_v59.py';s=open(p,encoding='utf8').read();t=s
 old='import httpx,re,time,uuid,datetime\n';new='import httpx,re,time,uuid,datetime,json\n'
 if t.startswith(old):t=new+t[len(old):]
 a="'outcome':'checkout_issued','SKU':u['sku'],'price':p";b="'outcome':('checkout_issued' if BUY.search(q) and not COND.search(q) else 'information_provided'),'SKU':u['sku'],'price':p"
 if a in t:t=t.replace(a,b,1)
 elif b not in t:return {'ok':False,'error':'unexpected log source; no change'}
 if not t.startswith(new):return {'ok':False,'error':'unexpected imports; no change'}
 if t==s:return {'ok':True,'status':'already_fixed'}
 compile(t,p,'exec');fd,tmp=tempfile.mkstemp(dir='data',prefix='.merchantfix_')
 try:
  with os.fdopen(fd,'w',encoding='utf8') as f:f.write(t);f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
 return {'ok':True,'status':'fixed'}
