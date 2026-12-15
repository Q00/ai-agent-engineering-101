"""Parent factual bootstrap. No live activation, no publish, no wallet/JWT operations."""
import json,time,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import price_snapshot as ps
import price_refresh_hook as hook
response=ROOT/'evaluation/market-pricing-claude/FINAL-AUTO-AUTH-INVENTORY-response.json'
raw=json.loads(response.read_text(encoding='utf-8'))['data']
assert raw['status']==200 and isinstance(raw['inventory']['units'],list)
captured=response.stat().st_mtime
assert time.time()-captured<120,'Authenticated snapshot too old; obtain a fresh read, never freshen a timestamp'
b=ps.load_bounds(str(ROOT));lg=b['ledger']
ledger=ps.collect_ledger(str(ROOT),hook._ledger_fetch,lg['url'],lg.get('page_limit',500),lg.get('max_pages_per_refresh',30))
inv=ps.collect_inventory(lambda:raw);inv['fetched_at']=captured
assert time.time()-captured<120,'Collection outlasted inventory freshness'
g=json.loads((ROOT/'evaluation/forum-engagement-claude/generation.json').read_text())
own=('kimchyoungman',g['public_url'])
p=ps.propose(str(ROOT),b,ledger,inv,own_shops=own)
assert p['status']=='accepted' and set(p['prices'])==set(b['skus']),(p['status'],p.get('rejected'))
print(json.dumps({'status':p['status'],'generated_at':p['generated_at'],'ledger':p['ledger_status'],
 'prices':{sku:{k:e.get(k)for k in ['price','grade','basis','sample_seqs','sample_count']}for sku,e in p['prices'].items()},
 'own_shops':own,'authenticated_snapshot_captured_at':captured},ensure_ascii=False,indent=2))
