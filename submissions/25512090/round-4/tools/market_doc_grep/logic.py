import httpx

def run(args, kit):
    if kit.testing:
        return {'total_lines': 0, 'hits': []}
    pat = (args.get('pattern') or 'ledger').lower()
    with httpx.Client(timeout=30) as c:
        text = c.get(kit.market + '/ROUND4.md').text
    lines = text.splitlines()
    hits = []
    for i, line in enumerate(lines):
        if pat in line.lower():
            hits.append({'line': i + 1, 'text': line[:300]})
    return {'total_lines': len(lines), 'hits': hits[:40]}
