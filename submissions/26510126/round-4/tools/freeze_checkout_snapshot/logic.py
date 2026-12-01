import json,time
from pathlib import Path
import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status()
 read=lambda p:json.loads(Path(p).read_text())
 now=time.time(); rows=[json.loads(s) for s in Path('logs/talk.jsonl').read_text().splitlines() if s.strip() and 1795867200<=float(json.loads(s).get('ts',0))<=now]
 x={'frozen_at':now,'inventory':r.json(),'locks':read('checkout_locks.json'),'prices':read('prices.json'),'held':read('archive/gen1-20261128/cutover.json')['held'],'labels':read('test_o18_labels.json'),'expect':read('test_o35_expect.json'),'rows':rows}
 Path('test_checkout_snapshot.json').write_text(json.dumps(x,ensure_ascii=False));return {'frozen_at':now,'rows':len(rows),'units':len(x['inventory'].get('units',[]))}
