"""Explicit read-only dependency closure of the price wrappers for isolated fixtures (never live state)."""
import hashlib, json, os, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
FROZEN = {'evaluation/price-and-demand-claude/frozen-checkout-v9.py': 'f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7',
          'evaluation/price-and-demand-claude/frozen-card-publisher.py': '3d37cf4592cecaf2f12ccf5a51f4d6742a96247c62285a38ce27177ad0d9fa9f'}


def install(d, price=None):
    """Copy the hash-pinned frozen sources and write a fixture price policy (default: the fixture catalog's
    14500, env PRICE_FIXTURE overrides) into scratch dir d."""
    price = int(os.environ.get('PRICE_FIXTURE', 14500)) if price is None else price
    for rel, digest in FROZEN.items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == digest, rel
        (Path(d) / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, Path(d) / rel)
    (Path(d) / 'kimchi_price_policy.json').write_text(json.dumps(
        {'schema': 'kimchi-price-policy-v1', 'sku': 'G02f9f99c', 'price': price, 'currency': 'credits',
         'owner_request': 'fixture'}), encoding='utf-8')
