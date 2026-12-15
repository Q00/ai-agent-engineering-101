import json
import httpx
import time
import os
from pathlib import Path

def run(args, kit):
    base = kit.market
    now = int(time.time())
    obs = {
        'round': 4,
        'at': now,
        'observed_at': now,
        'source': base,
        'errors': [],
        'money': {'credit_wei': 1, 'balance_wei': 0, 'gas_reserve_wei': 0, 'pending_outgoing_wei': 0},
        'fees': {'seller_bps': 100, 'seller_fixed': 10, 'buyer_bps': 100, 'buyer_fixed': 10},
        'catalog': {},
        'units': [],
        'demand_signals': [],
        'service': {'unresolved': []},
        'rules': {},
        'entity_cards': {}
    }
    
    # 1. Get directory
    try:
        r = httpx.get(f"{base}/.well-known/agent-card.json", timeout=15)
        r.raise_for_status()
        directory = r.json()
        obs['entity_cards']['directory'] = directory
    except Exception as e:
        obs['errors'].append(f'directory: {e}')
        Path('state/shop').mkdir(parents=True, exist_ok=True)
        with open('state/shop/observed.json', 'w') as f:
            json.dump(obs, f, ensure_ascii=False, indent=2)
        return {'ok': False, 'error': str(e)}
    
    # 2. Fetch entity cards
    entities = {}
    for ent in directory.get('entities', []):
        ent_id = ent.get('id')
        if ent_id:
            try:
                r = httpx.get(ent['card'], timeout=15)
                r.raise_for_status()
                entities[ent_id] = r.json()
                obs['entity_cards'][ent_id] = r.json()
            except Exception as e:
                obs['errors'].append(f'entity {ent_id}: {e}')
    
    # 3. Get wallet balance from chain
    try:
        token = kit.token('shop')
        h = {'Authorization': f'Bearer {token}'}
        r = httpx.get(f"{base}/api/chain", headers=h, timeout=15)
        r.raise_for_status()
        chain = r.json()
        shop_addr = kit.address('shop')
        balance_wei = chain.get('balance', {}).get(shop_addr, 0)
        credit_wei = chain.get('credit_wei', 1)
        obs['money'] = {
            'address': shop_addr,
            'balance_wei': balance_wei,
            'credit_wei': credit_wei,
            'gas_reserve_wei': 0,
            'pending_outgoing_wei': 0
        }
    except Exception as e:
        obs['errors'].append(f'chain: {e}')
    
    # 4. Get fees
    try:
        if 'clearing' in entities:
            clearing_card = entities['clearing']
            for skill in clearing_card.get('skills', []):
                if skill['id'] == 'fee_structure':
                    h = {'Authorization': f'Bearer {kit.token("shop")}'}
                    r = httpx.post(f"{base}/entities/clearing/fee_structure", headers=h, json={}, timeout=15)
                    if r.status_code == 200:
                        obs['fees'] = r.json()
                    break
    except Exception as e:
        obs['errors'].append(f'fees: {e}')
    
    # 5. Get wholesale catalog
    try:
        if 'wholesale' in entities:
            wholesale_card = entities['wholesale']
            for skill in wholesale_card.get('skills', []):
                if skill['id'] == 'catalog':
                    h = {'Authorization': f'Bearer {kit.token("shop")}'}
                    r = httpx.post(f"{base}/entities/wholesale/catalog", headers=h, json={}, timeout=15)
                    if r.status_code == 200:
                        cat_data = r.json()
                        obs['catalog'] = cat_data.get('skus', {})
                        obs['rules'] = cat_data.get('rules', {})
                    break
    except Exception as e:
        obs['errors'].append(f'catalog: {e}')
    
    # 6. Write to state/shop/observed.json
    Path('state/shop').mkdir(parents=True, exist_ok=True)
    try:
        with open('state/shop/observed.json', 'w') as f:
            json.dump(obs, f, ensure_ascii=False, indent=2)
    except Exception as e:
        obs['errors'].append(f'write: {e}')
        return {'ok': False, 'write_error': str(e)}
    
    return {'ok': True, 'at': now, 'entities': len(entities), 'catalog_skus': len(obs['catalog'])}
