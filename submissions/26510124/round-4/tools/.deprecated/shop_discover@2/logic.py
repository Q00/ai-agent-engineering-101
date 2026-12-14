import json
import httpx
import time
import os
from pathlib import Path

def run(args, kit):
    base = kit.market
    now = int(time.time())
    obs = {'round': 4, 'at': now, 'errors': []}
    
    try:
        # Directory
        r = httpx.get(f"{base}/.well-known/agent-card.json", timeout=10)
        r.raise_for_status()
        obs['directory'] = r.json()
    except Exception as e:
        obs['errors'].append(f"directory: {e}")
        # Still try to write what we have
    
    # Try orders desk
    try:
        if 'directory' in obs:
            for ent in obs['directory'].get('entities', []):
                if ent['id'] == 'orders':
                    r = httpx.get(ent['card'], timeout=10)
                    r.raise_for_status()
                    obs['orders_card'] = r.json()
                    break
    except Exception as e:
        obs['errors'].append(f"orders: {e}")
    
    # Try wallet balance via chain endpoint
    try:
        h = {'Authorization': f"Bearer {kit.token('shop')}"}
        r = httpx.get(f"{base}/api/chain", headers=h, timeout=10)
        r.raise_for_status()
        chain = r.json()
        obs['chain'] = chain
        obs['money'] = {
            'address': kit.address('shop'),
            'balance_wei': chain.get('balance', {}).get(kit.address('shop'), 0),
            'credit_wei': chain.get('credit_wei', 0)
        }
    except Exception as e:
        obs['errors'].append(f"chain: {e}")
    
    # Create state/shop dir if needed and write to observed.json
    Path('state/shop').mkdir(parents=True, exist_ok=True)
    try:
        with open('state/shop/observed.json', 'w') as f:
            json.dump(obs, f, ensure_ascii=False, indent=2)
    except Exception as e:
        obs['errors'].append(f"write observed.json: {e}")
    
    return {'ok': True, 'at': now, 'entries_discovered': len([k for k in obs.keys() if k not in ['round', 'at', 'errors']])}
