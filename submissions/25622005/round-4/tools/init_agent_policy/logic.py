import json

def run(args, kit):
    policy = {
        'updated': args.get('updated', '2026-11-28'),
        'rules': args.get('rules', []),
        'purchase_limits': args.get('purchase_limits', {'total_qty': 18, 'per_sku_qty': 2, 'cost_total': 250000}),
        'buy_targets': args.get('buy_targets', []),
    }
    raw = json.dumps(policy, ensure_ascii=False, separators=(',', ':'))
    if len(raw) > 1500:
        return {'ok': False, 'error': f'too long: {len(raw)}'}
    with open('agent_policy.json', 'w', encoding='utf-8') as f:
        f.write(raw)
    return {'ok': True, 'length': len(raw), 'content': policy}
