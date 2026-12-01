import json,time
from pathlib import Path
def run(a,k):
 d=json.loads(Path('inventory_diag.json').read_text()); inv=next(v['json'] for x,v in d.items() if x.endswith('/api/inventory')); locks=json.loads(Path('checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; return [{'unit':u.get('unit'),'name':u.get('name'),'grade':u.get('grade'),'expiry':u.get('expires_at'),'locked':u.get('unit') in locks,'held':u.get('unit') in held} for u in inv['units'] if u.get('sku')==a.get('sku')]
