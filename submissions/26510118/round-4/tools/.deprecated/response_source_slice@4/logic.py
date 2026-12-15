from pathlib import Path
import hashlib
R=Path('tools/shop_response')
def read(p):
 f=R/(p+'.py')
 if f.resolve()!=Path.cwd()/f or not f.is_file() or f.stat().st_size>32000:raise ValueError('source unavailable')
 return f.read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
def run(a,k):
 if a=={'op':'fingerprint'}:
  v={}
  for p in ('logic','test'):
   b=read(p);v[p]={'bytes':len(b),'sha256':sha(b)}
  return {'testing':k.testing,'files':v}
 p=a.get('part');o=a.get('offset',0)
 if p not in ('logic','test') or type(o)!=int or o<0:raise ValueError()
 b=read(p);s=b.decode();e=min(len(s),o+2900)
 return dict(ok=True,sha256=sha(b),text=s[o:e],next_offset=e if e<len(s) else None)
