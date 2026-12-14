import importlib.util, os

def run(args,kit):
 out={}
 for name in ('agent_kit','forge_runner'):
  try:
   spec=importlib.util.find_spec(name)
   path=spec.origin if spec else None
   if not path or not os.path.isfile(path):
    out[name]={'available':False,'path':path}; continue
   with open(path,encoding='utf-8') as f: lines=f.readlines()
   hits=[{'line':i+1,'text':s.rstrip()[:500]} for i,s in enumerate(lines) if 'exec' in s.lower() or 'subprocess' in s.lower()]
   out[name]={'available':True,'path':path,'hits':hits[:100]}
  except Exception as e: out[name]={'available':False,'error':repr(e)}
 return out
