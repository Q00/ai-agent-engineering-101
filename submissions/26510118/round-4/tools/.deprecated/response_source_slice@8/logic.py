from pathlib import Path
from hashlib import sha256
D=Path('data');H={'logic':'00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da','test':'86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'};V={'logic':'8138b56fd009b61980b243844da0d857a61e05113ed79c93d2ccf612904b4a33','test':'4d14fc2aa5546dc7fe2eb8a049d83fd3abaee8dd162cee6cf69aed2530293f55'}
def checked(f):
 if f.resolve()!=Path.cwd()/f:raise ValueError('unsafe path')
 return f
def archived(t,p,v12=False):return checked(D/(('response_v12_' if v12 else 'response_v10_')+p+'.py' if t=='shop_response' else 'supply_v4_'+p+'.py'))
def read(t,p,archive=False):
 f=archived(t,p) if archive else checked(Path('tools')/t/(p+'.py'))
 if not f.is_file() or f.stat().st_size>32000:raise ValueError('source unavailable')
 b=f.read_bytes()
 if archive and t=='shop_response' and sha256(b).hexdigest()!=H[p]:raise ValueError('archive fingerprint mismatch')
 return b
def run(a,k):
 op=a.get('op');t=a.get('tool','shop_response')
 if t not in ('shop_response','shop_supply'):raise ValueError('invalid tool')
 if op in ('fingerprint','archive_v10','archive_v12','archive_supply_v4'):
  if op in ('archive_v10','archive_v12'):t='shop_response'
  if op=='archive_supply_v4':t='shop_supply'
  v={p:read(t,p) for p in H};z={p:sha256(b).hexdigest() for p,b in v.items()}
  if op!='fingerprint':
   if op=='archive_v10' and z!=H or op=='archive_v12' and z!=V:raise ValueError('fingerprint mismatch')
   for p,b in v.items():
    f=archived(t,p,op=='archive_v12')
    if f.exists():
     if f.read_bytes()!=b:raise ValueError('archive differs')
    elif not k.testing:
     with f.open('xb') as out:out.write(b)
  return {'sha256':z,'testing':k.testing}
 p=a.get('part');o=a.get('offset',0)
 if p not in H or type(o) is not int or o<0:raise ValueError('invalid slice')
 b=read(t,p,a.get('archive') is True);s=b.decode();e=min(len(s),o+3000)
 return {'ok':True,'sha256':sha256(b).hexdigest(),'text':s[o:e],'next_offset':e if e<len(s) else None}