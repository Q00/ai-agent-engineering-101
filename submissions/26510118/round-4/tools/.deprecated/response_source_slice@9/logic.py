from pathlib import Path
from hashlib import sha256
P=('logic','test'); H={'response_v10_':('00c3649ecc9797eddb04ec913029edc4ddd7260590fed7652bbe6ffe080416da','86381166202fe97c1bc7bef163c2b2c09b6904a2c53bd05db887510b00aa1cd1'),'response_v12_':('8138b56fd009b61980b243844da0d857a61e05113ed79c93d2ccf612904b4a33','4d14fc2aa5546dc7fe2eb8a049d83fd3abaee8dd162cee6cf69aed2530293f55'),'response_v13_':('9a8e7ddb703abcf13ead1cf1f00f3a72d09fdd31154fd6be7aa2edfea27acf31','eeabf5f16a2d9b9f91b9628388c12d693c80c89277ba43ad6e6f066e890cfd13'),'supply_v4_':('11d52ec4a45ce7c9eeb98ce1e6ac491a8b620b4132aee4feab51e486d854c6ce','eb865dd0eef3b6d729b28f8b815828cdf9c171deabb13078716bf39b56ae10a04')}
def checked(f):
 if f.resolve()!=Path.cwd()/f:raise ValueError('unsafe path')
 return f
def read(f):
 f=checked(f)
 if not f.is_file() or f.stat().st_size>48000:raise ValueError('source unavailable')
 return f.read_bytes()
def h(b):return sha256(b).hexdigest()
def src(t,p):return Path('tools')/t/(p+'.py')
def arc(prefix,p):return Path('data')/(prefix+p+'.py')
def run(a,k):
 t=a.get('tool','shop_response');op=a.get('op');ops={'archive_v10':'response_v10_','archive_v12':'response_v12_','archive_v13':'response_v13_','archive_supply_v4':'supply_v4_'}
 if t not in ('shop_response','shop_supply'):raise ValueError('invalid tool')
 if op=='fingerprint' or op in ops:
  prefix=ops.get(op)
  if prefix:t='shop_supply' if prefix.startswith('supply') else 'shop_response'
  v={p:read(src(t,p)) for p in P};z={p:h(v[p]) for p in P}
  if prefix:
   if tuple(z.values())!=H[prefix]:return dict(ok=False,error='unexpected_version',sha256=z)
   files=[checked(arc(prefix,p)) for p in P]
   for p,f in zip(P,files):
    if f.exists() and read(f)!=v[p]:raise ValueError('archive differs')
   if not k.testing:
    for p,f in zip(P,files):
     if not f.exists():
      with f.open('xb') as out:out.write(v[p])
  return dict(ok=True,sha256=z,written=bool(prefix and not k.testing))
 p=a.get('part');o=a.get('offset',0);v=a.get('archive',False)
 if p not in P or type(o) is not int or not 0<=o<=48000:raise ValueError('invalid slice')
 prefix=None
 if v is True:prefix='response_v10_' if t=='shop_response' else 'supply_v4_'
 elif t=='shop_response' and type(v) is int and v in (12,13):prefix=f'response_v{v}_'
 elif v is not False:raise ValueError('invalid archive')
 b=read(arc(prefix,p) if prefix else src(t,p));z=h(b)
 if prefix and z!=H[prefix][P.index(p)]:raise ValueError('archive fingerprint mismatch')
 s=b.decode();return dict(ok=True,sha256=z,text=s[o:o+3000],next_offset=o+3000 if o+3000<len(s) else None)