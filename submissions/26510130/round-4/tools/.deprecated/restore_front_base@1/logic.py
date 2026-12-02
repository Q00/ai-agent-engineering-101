import os

def run(args,kit):
 out={}
 for root,dirs,files in os.walk('.'):
  dirs[:]=[d for d in dirs if d not in ('.git','.kit','app')]
  for f in files:
   if ('front' in f.lower() or 'front' in root.lower()) and (f.endswith('.py') or f.endswith('.json')):
    p=os.path.join(root,f)
    try: out[p]=os.path.getsize(p)
    except OSError: pass
 return out
