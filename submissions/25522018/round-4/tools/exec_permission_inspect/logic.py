import os

def run(args,kit):
 root=os.path.dirname(os.path.dirname(os.path.dirname(os.getcwd())))
 names=('agent_kit.py','forge_runner.py'); found={n:[] for n in names}
 for base,dirs,files in os.walk(root):
  depth=base[len(root):].count(os.sep)
  dirs[:]=[d for d in dirs if d not in ('.git','.venv313','node_modules','__pycache__','submissions') and depth<5][:100]
  for n in names:
   if n in files:
    p=os.path.join(base,n)
    try:
     with open(p,encoding='utf-8') as f: lines=f.readlines()
     found[n].append({'path':p,'hits':[{'line':i+1,'text':s.rstrip()[:500]} for i,s in enumerate(lines) if 'exec' in s.lower() or 'subprocess' in s.lower()][:100]})
    except Exception as e: found[n].append({'path':p,'error':repr(e)})
 return {'root':root,'found':found,'warning':'bounded accessible search'}
