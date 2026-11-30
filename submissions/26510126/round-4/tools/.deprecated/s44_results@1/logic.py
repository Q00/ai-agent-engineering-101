import json
from pathlib import Path
def run(args,kit):
 for p in Path('.').glob('*compar*json'):
  try:
   x=json.loads(p.read_text()); print(str(p),str(x)[:1200])
  except:pass
 return {'ok':True}
