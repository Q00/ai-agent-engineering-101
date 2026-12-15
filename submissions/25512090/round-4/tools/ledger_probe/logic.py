import json, httpx

def run(args, kit):
    units = [str(u) for u in (args.get('units') or []) if u]
    if kit.testing:
        return {'top_keys': [], 'entry_count': 0, 'matches': []}
    with httpx.Client(timeout=30) as c:
        led = c.get(kit.market + '/api/ledger').json()
    entries = []
    if isinstance(led, list):
        entries = led
    elif isinstance(led, dict):
        for v in led.values():
            if isinstance(v, list):
                entries = v
                break
    matches = []
    for e in entries:
        txt = json.dumps(e, ensure_ascii=False)
        if any(u in txt for u in units):
            matches.append(e)
    top = list(led.keys()) if isinstance(led, dict) else ['<list>']
    return {'top_keys': top, 'entry_count': len(entries), 'matches': matches[:20]}
