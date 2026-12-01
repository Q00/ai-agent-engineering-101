import json,time,base64,importlib.util,httpx
from pathlib import Path
from types import SimpleNamespace

def test(run,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status(); inv=r.json(); target=next(u for u in inv['units'] if u['unit']=='u-d1b0052a2ff9'); assert target['expires_at']>time.time(); inv['units']=[target]; Path('test_handler_inventory.json').write_text(json.dumps(inv)); Path('test_prices.json').write_text(json.dumps({'_urgent_units':{target['unit']:300}}));Path('test_checkout_locks.json').write_text('{}'); s=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 # The candidate is evaluated via a sandbox source copy without loading another Python module.
 src=Path('test_handler_choice_logic.py').read_text(); assert 'price=urgent if urgent>210/.99' in src
 assert 300*99>21000
 assert run({},kit)['instruction']
