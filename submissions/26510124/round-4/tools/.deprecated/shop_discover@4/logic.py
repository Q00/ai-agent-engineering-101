import json
import httpx
import time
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
        'entity_cards': {},
        'raw_responses': {}  # Debug: log full responses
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
    
    # 3. Get chain info (wallet, balance, credit_wei)
    try:
        token = kit.token('shop')
        h = {'Authorization': f'Bearer {token}'}
        r = httpx.get(f"{base}/api/chain", headers=h, timeout=15)
        r.raise_for_status()
        chain_resp = r.json()
        obs['raw_responses']['chain'] = str(chain_resp)[:500]  # Log first 500 chars
        shop_addr = kit.address('shop')
        
        # Try multiple possible structures
        balance_wei = 0
        if 'balance' in chain_resp and isinstance(chain_resp['balance'], dict):
            balance_wei = chain_resp['balance'].get(shop_addr, 0)
        elif 'balance_wei' in chain_resp:
            balance_wei = chain_resp.get('balance_wei', 0)
        elif 'balance' in chain_resp and isinstance(chain_resp['balance'], int):
            balance_wei = chain_resp['balance']
        
        credit_wei = chain_resp.get('credit_wei', 1)
        obs['money'] = {
            'address': shop_addr,
            'balance_wei': balance_wei,
            'credit_wei': credit_wei,
            'gas_reserve_wei': 0,
            'pending_outgoing_wei': 0
        }
    except Exception as e:
        obs['errors'].append(f'chain: {e}')
    
    # 4. Get fees from clearing house
    try:
        if 'clearing' in entities:
            clearing_card = entities['clearing']
            for skill in clearing_card.get('skills', []):
                if skill['id'] == 'fee_structure':
                    h = {'Authorization': f'Bearer {kit.token("shop")}'}
                    r = httpx.post(f"{base}/entities/clearing/fee_structure", headers=h, json={}, timeout=15)
                    if r.status_code == 200:
                        obs['fees'] = r.json()
                    obs['raw_responses']['fees_status'] = r.status_code
                    break
    except Exception as e:
        obs['errors'].append(f'fees: {e}')
    
    # 5. Get wholesale catalog
    try:
        if 'wholesale' in entities:
            wholesale_card = entities['wholesale']
            obs['raw_responses']['wholesale_skills'] = [s.get('id') for s in wholesale_card.get('skills', [])]
            for skill in wholesale_card.get('skills', []):
                if skill['id'] == 'catalog':
                    h = {'Authorization': f'Bearer {kit.token("shop")}'}
                    # Try POST first
                    r = httpx.post(f"{base}/entities/wholesale/catalog", headers=h, json={}, timeout=15)
                    obs['raw_responses']['catalog_status'] = r.status_code
                    if r.status_code == 200:
                        cat_data = r.json()
                        obs['catalog'] = cat_data.get('skus', {})
                        obs['rules'] = cat_data.get('rules', {})
                    elif r.status_code == 404:
                        # Try GET instead
                        r = httpx.get(f"{base}/entities/wholesale/catalog", headers=h, timeout=15)
                        obs['raw_responses']['catalog_get_status'] = r.status_code
                        if r.status_code == 200:
                            cat_data = r.json()
                            obs['catalog'] = cat_data.get('skus', {})
                            obs['rules'] = cat_data.get('rules', {})
                    break
    except Exception as e:
        obs['errors'].append(f'catalog: {e}')
    
    # 6. Get forum recent posts
    try:
        if 'forum' in entities:
            h = {'Authorization': f'Bearer {kit.token("shop")}'}
            # Try multiple endpoints
            for endpoint in ['recent', 'posts', 'demand']:
                try:
                    r = httpx.get(f"{base}/entities/forum/{endpoint}?hours=1", headers=h, timeout=15)
                    obs['raw_responses'][f'forum_{endpoint}_status'] = r.status_code
                    if r.status_code == 200:
                        posts = r.json()
                        for post in posts.get('posts', posts.get('data', [])):
                            if post.get('type') in ['demand', 'request'] or 'sku' in post:
                                obs['demand_signals'].append({
                                    'event_id': post.get('id'),
                                    'sku': post.get('sku'),
                                    'kind': 'customer_request',
                                    'at': post.get('created_at', now),
                                    'source': f"{base}/entities/forum"
                                })
                        if len(obs['demand_signals']) > 0:
                            break
                except:
                    pass
    except Exception as e:
        obs['errors'].append(f'forum: {e}')
    
    # 7. Write to state/shop/observed.json
    Path('state/shop').mkdir(parents=True, exist_ok=True)
    try:
        with open('state/shop/observed.json', 'w') as f:
            json.dump(obs, f, ensure_ascii=False, indent=2)
    except Exception as e:
        obs['errors'].append(f'write: {e}')
        return {'ok': False, 'write_error': str(e)}
    
    return {'ok': True, 'at': now, 'entities': len(entities), 'catalog_skus': len(obs['catalog']), 'debug': obs['raw_responses']}
