import json

def run(args, kit):
    policy = args.get('policy', args)
    if not isinstance(policy, dict) or 'allow_restock' not in policy or 'cash_floor_credits' not in policy:
        return {'ok': False, 'error': '정책에 allow_restock와 cash_floor_credits가 필요합니다'}
    with open('policy.json', 'w', encoding='utf-8') as f:
        json.dump(policy, f, ensure_ascii=False, separators=(',', ':'))
    return {'ok': True, 'policy': policy}
