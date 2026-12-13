import hashlib
from pathlib import Path
B=Path('data/owner_code');N=3500
def run(a,k):
 f=sorted(p.name for p in B.glob('*') if p.is_file()) if B.is_dir() else []
 n=a.get('name')
 if not n:return {'files':[{'name':x,'size':len((B/x).read_text(encoding='utf-8')),'sha':hashlib.sha256((B/x).read_bytes()).hexdigest()[:16]} for x in f]}
 if n not in f:return {'error':'no such file','files':f}
 t=(B/n).read_text(encoding='utf-8');o=a.get('offset',0)
 if type(o)!=int or not 0<=o<=len(t):return {'error':'bad offset','size':len(t)}
 return {'name':n,'size':len(t),'offset':o,'next':o+N if o+N<len(t) else None,'sha':hashlib.sha256((B/n).read_bytes()).hexdigest()[:16],'text':t[o:o+N]}
