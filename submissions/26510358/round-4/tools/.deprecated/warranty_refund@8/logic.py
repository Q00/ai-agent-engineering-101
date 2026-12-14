import httpx

def run(args, kit):
    try:
        if not isinstance(args, dict):
            return {'ok': False, 'error': 'invalid_args', 'warranty_ready': False}
        mode = args.get('mode', 'discover')
        if mode == 'refund':
            order = args.get('order')
            if not isinstance(order, str) or not order.strip():
                return {'ok': False, 'error': 'invalid_order', 'order': order, 'warranty_ready': False}
            return {'ok': False, 'error': 'refund_not_implemented_fail_closed', 'order': order, 'warranty_ready': False}
        if mode != 'discover':
            return {'ok': False, 'error': 'unknown_mode', 'warranty_ready': False}
        urls = {'clearing': '/entities/clearing/.well-known/agent-card.json', 'bank': '/entities/bank/.well-known/agent-card.json'}
        entity = args.get('entity')
        if entity is not None and entity not in urls:
            return {'ok': False, 'error': 'invalid_entity', 'warranty_ready': False}
        cards = {}
        with httpx.Client(timeout=10, follow_redirects=False) as client:
            for name, path in urls.items():
                if entity is not None and entity != name:
                    continue
                response = client.get(kit.market.rstrip('/') + path)
                response.raise_for_status()
                card = response.json()
                if args.get('skills_only'):
                    card = {'name': card.get('name'), 'skills': card.get('skills', [])}
                cards[name] = card
        return {'ok': True, 'warranty_ready': False, 'cards': cards}
    except Exception as exc:
        return {'ok': False, 'error': str(exc), 'warranty_ready': False}
