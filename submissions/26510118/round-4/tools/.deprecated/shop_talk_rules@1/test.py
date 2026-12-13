def test(run,kit):
 import json,re
 from unittest.mock import patch
 g=run.__globals__;r=g['R'];saved=[]
 with patch.dict(g,{'store':lambda:saved.append(json.loads(json.dumps(r,ensure_ascii=False)))}):
  x=run({'op':'install'},kit)
 assert x['ok'] and len(x['cases'])==len(set(x['cases']))==9 and saved==[r]
 for p in r['patterns'].values():re.compile(p)
 assert re.search(r['patterns']['payment'],dict(r['cases'])['signature'])
 assert '{window}' in r['msg']['absent']
