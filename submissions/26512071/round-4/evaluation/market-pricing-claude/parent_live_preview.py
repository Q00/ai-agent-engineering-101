"""Parent read-only real-market preview. Never activates or signs a checkout."""
import json, pathlib, shutil, sys
import httpx
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import price_snapshot as ps
HERE = pathlib.Path(__file__).resolve().parent
PREVIEW = HERE / 'parent-live-preview-v2'
PREVIEW.mkdir(exist_ok=True)
if not (PREVIEW / ps.BOUNDS).exists():
    shutil.copyfile(ROOT / ps.BOUNDS, PREVIEW / ps.BOUNDS)
response = json.loads((HERE / 'LIVE-INVENTORY-PREVIEW-response.json').read_text(encoding='utf-8'))
inventory = response['data']['inventory']
assert inventory['round'] == 4
with httpx.Client(timeout=25) as client:
    def fetch(url, params):
        result = client.get(url, params=params)
        result.raise_for_status()
        return result.json()
    rec = ps.run_stage(PREVIEW, fetch, lambda: {'status': 200, 'inventory': inventory},
                       own_shops=['kimchyoungman', 'https://reconstruction-hundreds-nicholas-pickup.trycloudflare.com'])
print(json.dumps({'status': rec['status'], 'prices': rec['prices'], 'rejected': rec['rejected'],
                  'ledger': rec['ledger_status'], 'source': 'authenticated actual inventory + public ledger; NOT activated'},
                 ensure_ascii=False))
