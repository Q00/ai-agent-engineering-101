import json
import httpx


def run(args, kit):
    r = httpx.get(kit.market.rstrip('/') + '/api/catalog', timeout=20)
    raw = r.content
    ctype = r.headers.get('content-type', '')
    charset = ''
    if 'charset=' in ctype.lower():
        charset = ctype.lower().split('charset=')[-1].split(';')[0].strip()
    def names(enc):
        try:
            data = json.loads(raw.decode(enc))
        except Exception as e:
            return {'error': str(e)[:200]}
        rows = data.get('rows', []) if isinstance(data, dict) else data
        return [x.get('name', '') for x in rows[:3]]
    return {
        'content_type': ctype,
        'charset': charset,
        'bytes': len(raw),
        'head_hex': raw[:160].hex(),
        'utf8_names': names('utf-8'),
        'cp949_names': names('cp949'),
    }
