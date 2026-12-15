import json

ALIASES = {'쌀': 'rice', '물': 'water', '계란': 'egg', '달걀': 'egg', '우유': 'milk'}

def _items(kit):
    return json.loads(kit.inventory_json()) if hasattr(kit, 'inventory_json') else []

def _find(text, items):
    hits = [it for it in items if it.get('name', '') and it['name'] in text]
    for alias, key in ALIASES.items():
        if alias in text:
            hits += [it for it in items if key in it.get('sku', '')]
    return hits

def run(args, kit):
    text = (args.get('text') or '').strip()
    items = _items(kit)
    if not text:
        return {'reply': '무엇을 찾으세요? 쌀, 우유, 계란 등 있는 식품을 말씀해 주세요.', 'state': 'input_required'}
    hits = _find(text, items)
    if not hits:
        return {'reply': '말씀하신 물건은 지금 없습니다. 있는 식품은 매장에 문의해 주세요.', 'state': 'completed'}
    it = hits[0]
    return {'reply': f"{it.get('name')} 지금 있습니다. 처음 값은 안내드리겠습니다.", 'state': 'completed'}
