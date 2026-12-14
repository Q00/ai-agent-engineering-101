import json, time, httpx
from pathlib import Path

def run(args, kit):
    base = kit.market
    out = {'observed_at': int(time.time()), 'errors': [], 'cards': {}}
    try:
        d = httpx.get(base + '/.well-known/agent-card.json', timeout=20).json()
        out['cards']['directory'] = d
    except Exception as e:
        return {'ok': False, 'error': 'directory: %s' % e}
    for ent in d.get('entities', []):
        try:
            out['cards'][ent['id']] = httpx.get(ent['card'], timeout=20).json()
        except Exception as e:
            out['errors'].append('%s: %s' % (ent.get('id'), e))
    doc = ''
    try:
        url = d.get('documentation') or (base + '/ROUND4.md')
        doc = httpx.get(url, timeout=20).text
    except Exception as e:
        out['errors'].append('doc: %s' % e)
    out['doc'] = doc
    p = Path('state/shop'); p.mkdir(parents=True, exist_ok=True)
    (p / 'cards.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    ent = args.get('entity')
    if ent:
        return {'ok': True, 'card': out['cards'].get(ent), 'errors': out['errors']}
    summary = {}
    for k, c in out['cards'].items():
        if k == 'directory' or not isinstance(c, dict):
            continue
        summary[k] = {'url': c.get('url'), 'skills': [{'id': s.get('id'), 'desc': (s.get('description') or '')[:300]} for s in c.get('skills', []) if isinstance(s, dict)]}
    n = int(args.get('doc_chars') or 6000)
    return {'ok': True, 'summary': summary, 'doc': doc[:n], 'doc_len': len(doc), 'errors': out['errors']}
