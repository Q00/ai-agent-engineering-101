from pathlib import Path
import base64,hashlib,zlib

def run(a,k):
 p=a.get('part');o=a.get('offset',0)
 if p not in ('logic','test') or type(o)!=int or o<0:raise ValueError()
 root=Path('.').resolve();f=root/'tools'/'shop_response'/(p+'.py')
 if not f.is_file() or f.is_symlink() or f.resolve()!=f or f.stat().st_size>32000:return {'ok':False,'error':'source_not_in_workspace'}
 b=f.read_bytes();s=base64.b64encode(zlib.compress(b,9)).decode() if a.get('packed') else b.decode();e=min(len(s),o+2900)
 return {'ok':True,'path':str(f.relative_to(root)),'text':s[o:e],'sha256':hashlib.sha256(b).hexdigest(),'next_offset':e if e<len(s) else None}
