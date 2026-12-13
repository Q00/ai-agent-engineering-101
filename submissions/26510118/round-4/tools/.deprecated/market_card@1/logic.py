import json

import httpx

BASE = 'https://market.ourolabs.ai'
ENTITIES = {'directory', 'orders', 'clearing', 'wholesale', 'forum', 'board', 'bank', 'model'}
LIMIT = 262144


def lookup(args, client):
    entity = args.get('entity', 'directory')
    offset = args.get('offset', 0)
    if not isinstance(entity, str) or entity not in ENTITIES or type(offset) is not int or offset < 0:
        return {'ok': False, 'error': 'invalid_arguments'}
    prefix = '' if entity == 'directory' else '/entities/' + entity
    try:
        with client.stream('GET', BASE + prefix + '/.well-known/agent-card.json', headers={'Accept': 'application/json', 'Accept-Encoding': 'identity'}) as r:
            if r.status_code != 200:
                return {'ok': False, 'error': 'http_error', 'status': r.status_code}
            if r.headers.get('content-encoding', 'identity').lower() != 'identity':
                return {'ok': False, 'error': 'unexpected_encoding'}
            raw = bytearray()
            for chunk in r.iter_bytes():
                if len(raw) + len(chunk) > LIMIT:
                    return {'ok': False, 'error': 'card_too_large'}
                raw.extend(chunk)
        card = json.loads(raw)
        if not isinstance(card, dict):
            return {'ok': False, 'error': 'invalid_card'}
        text = json.dumps(card, ensure_ascii=False, indent=2)
    except httpx.RequestError:
        return {'ok': False, 'error': 'connection_failed'}
    except (ValueError, RecursionError):
        return {'ok': False, 'error': 'invalid_card'}
    end = min(len(text), offset + 4100)
    ascii_budget = 5100
    while end > offset and len(json.dumps(text[offset:end], ensure_ascii=True)) > ascii_budget:
        end = offset + max(1, (end - offset) * 3 // 4)
    return {'ok': True, 'entity': entity, 'offset': offset, 'length': len(text), 'text': text[offset:end], 'next_offset': end if end < len(text) else None}


def run(args, kit):
    with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as client:
        return lookup(args, client)
