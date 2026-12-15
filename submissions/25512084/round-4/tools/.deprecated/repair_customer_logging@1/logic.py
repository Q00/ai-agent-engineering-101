import os,tempfile
def run(args,kit):
 p='data/merchant_v59.py'
 with open(p,encoding='utf8') as f:s=f.read()
 old='import httpx,re,time,uuid,datetime\n';new='import httpx,re,time,uuid,datetime,json\n'
 if s.startswith(new):return {'ok':True,'status':'already_fixed'}
 if not s.startswith(old):return {'ok':False,'error':'unexpected source; no change'}
 t=new+s[len(old):];compile(t,p,'exec')
 fd,tmp=tempfile.mkstemp(dir='data',prefix='.merchantfix_')
 try:
  with os.fdopen(fd,'w',encoding='utf8') as f:f.write(t);f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
 return {'ok':True,'status':'fixed'}
