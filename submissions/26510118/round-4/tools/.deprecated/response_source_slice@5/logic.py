from pathlib import Path
from hashlib import sha256
R=Path('tools/shop_response');D=Path('data');H={'logic':'00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da','test':'86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'}
def checked(f):
 if f.resolve()!=Path.cwd()/f:raise ValueError('unsafe path')
 return f
def read(p):
 f=checked(R/(p+'.py'))
 if not f.is_file() or f.stat().st_size>32000:raise ValueError('source unavailable')
 return f.read_bytes()
def run(a,k):
 if a.get('op') in ('fingerprint','archive_v10'):
  v={p:read(p) for p in H};z={p:sha256(b).hexdigest() for p,b in v.items()}
  if a['op']=='archive_v10':
   if z!=H:raise ValueError('v10 fingerprint mismatch: '+str(z))
   for p,b in v.items():checked(D/('response_v10_'+p+'.py')).write_bytes(b)
  return {'sha256':z,'testing':k.testing}
 p=a.get('part');o=a.get('offset',0)
 if p not in H or type(o)!=int or o<0:raise ValueError()
 b=read(p);s=b.decode();e=min(len(s),o+2900)
 return {'ok':True,'sha256':sha256(b).hexdigest(),'text':s[o:e],'next_offset':e if e<len(s) else None}
