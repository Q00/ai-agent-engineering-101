import json
from pathlib import Path
def run(args,kit):
 x=json.loads(Path('test_compare_signing.json').read_text()); out=[]
 for r in x['rows']:
  if any(r[k].get('ok') is False for k in ('live','candidate')) or abs(r['ts']-1796045637.4)<1:
   out.append({'index':r['index'],'text':r['text'],'live':r['live'].get('ok'),'candidate':r['candidate'].get('ok'),'item':(r['candidate'].get('payload') or {}).get('item')})
 return {'counts':x['counts'],'rows':out}
