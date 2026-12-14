import json
import os
from pathlib import Path

def run(args, kit):
    result = {
        'observed': None,
        'state': None,
        'summary': {
            'balance_credits': None,
            'credit_wei': None,
            'catalog_skus': [],
            'stock_units': [],
            'service_incidents': [],
            'demand_signals': [],
            'errors': []
        }
    }
    
    obs_path = Path('state/shop/observed.json')
    state_path = Path('state/shop/state.json')
    
    # Read observed.json (from shop_discover)
    if obs_path.exists():
        try:
            with open(obs_path) as f:
                observed = json.load(f)
                result['observed'] = observed
                # Extract key data
                if 'money' in observed:
                    result['summary']['balance_credits'] = observed['money'].get('balance_wei')
                    result['summary']['credit_wei'] = observed['money'].get('credit_wei')
                if 'catalog' in observed:
                    result['summary']['catalog_skus'] = list(observed['catalog'].keys())
                if 'units' in observed:
                    result['summary']['stock_units'] = observed['units']
                if 'service' in observed and 'unresolved' in observed['service']:
                    result['summary']['service_incidents'] = observed['service']['unresolved']
                if 'demand_signals' in observed:
                    result['summary']['demand_signals'] = observed['demand_signals']
        except Exception as e:
            result['summary']['errors'].append(f'observed.json error: {str(e)}')
    else:
        result['summary']['errors'].append('observed.json not found')
    
    # Read state.json (shop's persistent state)
    if state_path.exists():
        try:
            with open(state_path) as f:
                state = json.load(f)
                result['state'] = state
        except Exception as e:
            result['summary']['errors'].append(f'state.json error: {str(e)}')
    
    return result