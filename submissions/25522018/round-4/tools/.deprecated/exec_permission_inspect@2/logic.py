import os,sys,importlib.util

def run(args,kit):
 names=('agent_kit.py','forge_runner.py'); found={n:[] for n in names}; roots=[]
 for p in [os.getcwd(),os.path.dirname(os.getcwd()),*sys.path,'/app','/opt','/workspace']:
  if p and os.path.isdir(p):
   p=os.path.realpath(p)
   if p not in roots and p not in ('/','/usr','/usr/local','/usr/local/lib'): roots.append(p)
 for root in roots[:20]:
  for base,dirs,files in os.walk(root):
   depth=base[len(root):].count(os.sep)
   dirs[:]=[d for d in dirs if d not in ('.git','node_modules','site-packages','__pycache__') and depth<3][:100]
   for n in names:
    if n in files and len(found[n])<5:
     p=os.path.join(base,n)
     try:
      with open(p,encoding='utf-8') as f: lines=f.readlines()
      found[n].append({'path':p,'hits':[{'line':i+1,'text':s.rstrip()[:500]} for i,s in enumerate(lines) if 'exec' in s.lower() or 'subprocess' in s.lower()][:100]})
     except Exception as e: found[n].append({'path':p,'error':repr(e)})
 return {'roots':roots,'found':found,'warning':'limited accessible search; absence is not proof of nonexistence'}
