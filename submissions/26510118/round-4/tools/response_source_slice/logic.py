from pathlib import Path
from hashlib import sha256
import re
P=('logic','test')
R='shop_response';S='shop_supply';U='shop_publicity';T='checkout_retry_test'
MAP={'archive_v10':(R,'response_v10_','00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da','86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'),'archive_v12':(R,'response_v12_','8138b56fd009b61980b243844da0d857a61e05113ed79c93d2ccf612904b4a33','4d14fc2aa5546dc7fe2eb8a049d83fd3abaee8dd162cee6cf69aed2530293f55'),'archive_v13':(R,'response_v13_','9a8e7ddb703abcf13ead1cf1f00f3a72d09fdd31154fd6be7aa2edfea27acf31','eeabf5f16a2d9b9f91b9628388c12d693c80c89277ba43ad6e6f066e890cfd13'),'archive_v16':(R,'response_v16_','45aed7dfe803eba838b1c6cb19e7048853f03ed9980c3613dbb9b75054b9858b','af81e74bead0dd989599b368f7e52afedd394d4826fe21dc8bcf243498e548d6'),'archive_supply_v4':(S,'supply_v4_','11d52ec4a45ce7c9eeb98ce1e6ac491a8b620b4132aee4feab51e486d854c6ce','eb865dd0eef3b6d729b28f8b815828cdf9c171deabb13078617bf39b56ae10a04'),'archive_supply_v5':(S,'supply_v5_','dcb1c2024e4ec8324cd375f1f072f4113235db42caedb7fb6293baacf778eec5','a47190e3ad0533b9e6ad0f176b9cdb558a5ce36afa5493ba636069565cab2fc0'),'archive_publicity_v3':(U,'publicity_v3_'),'archive_retry_v9':(T,'retry_v9_'),'archive_retry_v13':(T,'retry_v13_','b89c1d0a2791f88f045070d5b656cf1a5e39df1c6b8ace78d2966fc267c100ed','83e32649acba52ca96ed2df0f4b0299ca3891b95eac0b7d3f75dac2a585fdfd6'),'archive_retry_v15':(T,'retry_v15_','d4d889bc42844e2b3c7ce3a398489a3b67a150ebda31a0943cf6bbc54b5d5428','c5f8396d94ced08fc46910294f7a35ebed718635d2531545144b7c9597cb5c9f'),'archive_retry_v16':(T,'retry_v16_','86f1dc2c4c53ea0066432c297cb52c8ec105d64112933e2a05ca7f732dd0751c','71db403d3407b16b308190ddd81a5ab3563b5cb550e75db5a709ac8cd8718e67'),'archive_retry_v22':(T,'retry_v22_','7bbad971752bbbb6348a378733183a85114e45c76d6b62327b8a67afd0ddafe8','c1ddf6923619e28fd1bd6497e05dd496cbf1e67fbb19c6455eac4433e1c4aa1f')}
DEFAULT={R:'archive_v10',S:'archive_supply_v4',U:'archive_publicity_v3',T:'archive_retry_v9'}
OLDER={(R,12):'archive_v12',(R,13):'archive_v13',(R,16):'archive_v16',(S,4):'archive_supply_v4',(S,5):'archive_supply_v5',(T,9):'archive_retry_v9',(T,13):'archive_retry_v13',(T,15):'archive_retry_v15',(T,16):'archive_retry_v16',(T,22):'archive_retry_v22'}
PATH_RE=re.compile(r'(?:tools/[a-z0-9_]+/logic|data/[a-zA-Z0-9_-]+_logic)\.py')
def safe(f):
 if f.resolve()!=Path.cwd()/f:raise ValueError('unsafe path')
 return f
def read(f):
 f=safe(f)
 if not f.is_file() or f.stat().st_size>48000:raise ValueError('source unavailable')
 return f.read_bytes()
def search(a):
 q=a.get('q');regex=a.get('regex',False);file=a.get('file');ctx=a.get('context',2);limit=a.get('limit',5);after=a.get('after')
 if not isinstance(q,str) or not 1<=len(q)<=160 or type(regex) is not bool or type(ctx) is not int or not 0<=ctx<=4 or type(limit) is not int or not 1<=limit<=8:raise ValueError('invalid search')
 if file is not None and (not isinstance(file,str) or not PATH_RE.fullmatch(file)):raise ValueError('invalid source path')
 start=('',0)
 if after is not None:
  if not isinstance(after,dict) or not isinstance(after.get('file'),str) or not PATH_RE.fullmatch(after['file']) or (file and file!=after['file']) or type(after.get('line')) is not int or after['line']<1:raise ValueError('invalid cursor')
  start=(after['file'],after['line'])
 try:pat=re.compile(q if regex else re.escape(q))
 except re.error:raise ValueError('invalid regex') from None
 root=Path('.')
 fs=[Path(file)] if file else sorted([*root.glob('tools/*/logic.py'),*root.glob('data/*_logic.py')],key=str)
 out=[];size=0;skipped=0
 for f in fs:
  name=str(f)
  if not PATH_RE.fullmatch(name) or name<start[0]:continue
  try:
   f=safe(f)
   if not f.is_file() or f.stat().st_size>262144:raise ValueError('source unavailable')
   lines=f.read_text(encoding='utf-8').splitlines()
  except (ValueError,OSError):
   skipped+=1;continue
  for i in range(start[1] if name==start[0] else 0,len(lines)):
   match=pat.search(lines[i])
   if not match:continue
   rows=[]
   for j in range(max(0,i-ctx),min(len(lines),i+ctx+1)):
    s=lines[j];col=match.start() if j==i else 0;begin=max(0,col-80);end=begin+210
    rows.append(dict(line=j+1,text=('…' if begin else '')+s[begin:end]+('…' if len(s)>end else '')))
   item=dict(file=name,line=i+1,column=match.start()+1,lines=rows)
   cost=sum(len(r['text'])+70 for r in rows)+240
   if out and (len(out)>=limit or size+cost>3400):return dict(ok=True,matches=out,next_after={k:out[-1][k] for k in ('file','line')},skipped=skipped)
   out.append(item);size+=cost
 return dict(ok=True,matches=out,next_after=None,skipped=skipped)
def run(a,k):
 t=a.get('tool',R);op=a.get('op');archive=a.get('archive',False)
 if op=='search':return search(a)
 if t not in DEFAULT:raise ValueError('invalid tool')
 if op=='fingerprint' or op in MAP:
  prefix=None;expected=None
  if op in MAP:
   t,prefix,*hashes=MAP[op];expected=dict(zip(P,hashes)) if hashes else a.get('sha256')
   if not isinstance(expected,dict) or set(expected)!=set(P) or not all(isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) for v in expected.values()):raise ValueError('fingerprint required')
  blobs={p:read(Path('tools')/t/(p+'.py')) for p in P};dig={p:sha256(b).hexdigest() for p,b in blobs.items()}
  if prefix:
   if expected!=dig:return dict(ok=False,error='unexpected_version',sha256=dig)
   files={p:safe(Path('data')/(prefix+p+'.py')) for p in P}
   for p,f in files.items():
    if f.exists() and read(f)!=blobs[p]:raise ValueError('archive differs')
   if not k.testing:
    for p,f in files.items():
     if not f.exists():
      with f.open('xb') as out:out.write(blobs[p])
  return dict(ok=True,sha256=dig,written=bool(prefix and not k.testing))
 p=a.get('part');o=a.get('offset',0)
 if p not in P or type(o) is not int or not 0<=o<=48000:raise ValueError('invalid slice')
 ref=None
 if archive is True:ref=DEFAULT[t]
 elif type(archive) is int and (t,archive) in OLDER:ref=OLDER[t,archive]
 elif archive is not False:raise ValueError('invalid archive')
 if ref:
  _,prefix,*hashes=MAP[ref];b=read(Path('data')/(prefix+p+'.py'))
 else:hashes=[];b=read(Path('tools')/t/(p+'.py'))
 z=sha256(b).hexdigest()
 if hashes and z!=hashes[P.index(p)]:raise ValueError('archive fingerprint mismatch')
 s=b.decode();return dict(ok=True,sha256=z,text=s[o:o+3000],next_offset=o+3000 if o+3000<len(s) else None)
