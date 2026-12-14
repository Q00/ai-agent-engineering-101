import json
import httpx
import time
from pathlib import Path

def run(args, kit):
    base = kit.market
    shop_addr = kit.address('shop')
    token = kit.token('shop')
    now = int(time.time())
    result = {
        'at': now,
        'shop_addr': shop_addr,
        'balance_wei': 0,
        'credit_wei': 1000000000000000,
        'errors': []
    }
    
    # 1. Get bank card
    try:
        h = {'Authorization': f'Bearer {token}'}
        # Try direct bank card fetch
        r = httpx.get(f"{base}/entities/bank/.well-known/agent-card.json", headers=h, timeout=15)
        r.raise_for_status()
        bank_card = r.json()
        result['bank_card_skills'] = [s.get('id') for s in bank_card.get('skills', [])]
        
        # Look for balance/wallet skill
        for skill in bank_card.get('skills', []):
            skill_id = skill.get('id')
            if skill_id in ['balance', 'wallet', 'account', 'fund']:
                # Try POST skill endpoint
                try:
                    payload = {'address': shop_addr} if 'address' in str(skill) else {}
                    r = httpx.post(
                        f"{base}/entities/bank/{skill_id}",
                        headers=h,
                        json=payload,
                        timeout=15
                    )
                    result[f'{skill_id}_status'] = r.status_code
                    if r.status_code == 200:
                        resp = r.json()
                        result[f'{skill_id}_response'] = resp
                        # Try to extract balance
                        if isinstance(resp, dict):
                            if 'balance' in resp:
                                result['balance_wei'] = resp.get('balance', 0)
                            elif 'balance_wei' in resp:
                                result['balance_wei'] = resp.get('balance_wei', 0)
                            elif shop_addr in resp:
                                val = resp[shop_addr]
                                if isinstance(val, dict) and 'balance' in val:
                                    result['balance_wei'] = val['balance']
                                elif isinstance(val, int):
                                    result['balance_wei'] = val
                except Exception as e:
                    result['errors'].append(f'{skill_id}: {str(e)[:100]}')
    except Exception as e:
        result['errors'].append(f'bank_card: {str(e)[:100]}')
    
    # 2. Fallback: try /api/wallet endpoint
    try:
        if result['balance_wei'] == 0:
            h = {'Authorization': f'Bearer {token}'}
            r = httpx.get(f"{base}/api/wallet", headers=h, timeout=15)
            result['api_wallet_status'] = r.status_code
            if r.status_code == 200:
                wallet = r.json()
                result['wallet_response'] = wallet
                if isinstance(wallet, dict):
                    if 'balance' in wallet:
                        result['balance_wei'] = wallet.get('balance', 0)
                    elif shop_addr in wallet:
                        result['balance_wei'] = wallet[shop_addr]
    except Exception as e:
        result['errors'].append(f'api_wallet: {str(e)[:100]}')
    
    Path('state/shop').mkdir(parents=True, exist_ok=True)
    with open('state/shop/balance.json', 'w') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return {'ok': True, 'balance_wei': result['balance_wei'], 'at': now}
