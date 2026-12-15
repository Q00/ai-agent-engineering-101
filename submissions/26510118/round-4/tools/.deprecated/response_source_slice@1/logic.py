from pathlib import Path
import os,re

def paths(root,part):
 n=0
 for d,dirs,files in os.walk(root,followlinks=False):
  depth=len(Path(d).relative_to(root).parts)
  dirs[:]=[s for s in dirs if not s.startswith('.') and s not in {'data','__pycache__','node_modules','venv'} and depth<5]
  n+=1
  if n>180:return
  if part+'.py' in files and any(re.fullmatch(r'shop_response(?:[@_-].*)?',s) for s in Path(d).relative_to(root).parts):
   p=Path(d)/(part+'.py')
   if p.is_file() and not p.is_symlink() and p.stat().st_size<=32000:yield p

def run(a,k):
 p=a.get('part');o=a.get('offset',0)
 if p not in ('logic','test') or type(o)!=int or o<0:raise ValueError()
 root=Path('.').resolve();ps=list(paths(root,p))
 if not ps:return {'ok':False,'error':'source_not_in_workspace'}
 f=max(ps,key=lambda x:x.stat().st_mtime_ns);s=f.read_text();e=min(len(s),o+2900)
 return {'ok':True,'path':str(f.relative_to(root)),'text':s[o:e],'next_offset':e if e<len(s) else None}
