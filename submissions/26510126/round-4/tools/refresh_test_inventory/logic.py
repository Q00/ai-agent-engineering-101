import json
from pathlib import Path
import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); r.raise_for_status(); d=r.json(); p=Path('test_inventory_check.json' if kit.testing else 'test_handler_inventory.json'); p.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8'); return {'units':len(d.get('units',[])),'file':str(p)}
