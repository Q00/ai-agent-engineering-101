import httpx,json
from pathlib import Path
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();i=r.json();return {'fish':[u for u in i['units'] if '가자미' in u.get('name','')], 'config':json.loads(Path('test_o35_config.json').read_text())}
