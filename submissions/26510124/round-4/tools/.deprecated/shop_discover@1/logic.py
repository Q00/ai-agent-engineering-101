import json
import httpx
import time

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
        return obs
    
    # Try orders desk
    try:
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
        obs['wallet'] = {
            'address': kit.address('shop'),
            'balance_wei': chain.get('balance', {}).get(kit.address('shop'), 0),
            'credit_wei': chain.get('credit_wei', 0)
        }
    except Exception as e:
        obs['errors'].append(f"chain: {e}")
    
    return obs