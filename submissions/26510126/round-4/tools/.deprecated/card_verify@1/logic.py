import json,httpx
from pathlib import Path
def run(a,k):
 c=json.loads(Path('card.json').read_text()); r=httpx.get(k.market+'/api/shops',timeout=12);r.raise_for_status(); s=next(x for x in r.json()['shops'] if x.get('name')==k.name); x=c.get('stock',{});y=s.get('stock',{});return {'equal':x==y,'card':x,'shops':y,'different':{z:[x.get(z,0),y.get(z,0)] for z in set(x)|set(y) if x.get(z,0)!=y.get(z,0)}}