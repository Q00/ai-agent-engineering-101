from urllib.parse import urlsplit, urljoin
import httpx

CARD = '/.well-known/agent-card.json'
IDS = {'orders', 'clearing', 'wholesale', 'forum', 'board', 'bank'}
FIELDS = ('sku', 'name', 'category', 'grade', 'expires_at', 'list_price')

def origin(url):
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or p.hostname != 'market.ourolabs.ai' or p.username is not None or p.password is not None:
        raise ValueError()
    return p.scheme, p.hostname, p.port or (80 if p.scheme == 'http' else 443)

def run(args, kit):
    op = args.get('op')
    if op not in ('cards', 'inventory'):
        return {'error': 'unsupported_op'}
    try:
        base = kit.market.rstrip('/') + '/'
        expected = origin(base)
        with httpx.Client(follow_redirects=False, trust_env=False, timeout=2) as client:
            def url(ref):
                if not isinstance(ref, str) or '\\' in ref or any(ord(c) <= 32 or ord(c) == 127 for c in ref):
                    raise ValueError()
                target = urljoin(base, ref)
                if origin(target) != expected or urlsplit(target).fragment:
                    raise ValueError()
                return target

            def get(ref, authenticated=False):
                target = url(ref)
                headers = {'Authorization': 'Bearer ' + kit.token('shop')} if authenticated else {}
                response = client.get(target, headers=headers)
                if not 200 <= response.status_code < 300:
                    raise httpx.HTTPStatusError('GET failed', request=response.request, response=response)
                obj = response.json()
                if not isinstance(obj, dict):
                    raise ValueError()
                return obj

            def contracts(card):
                result = []
                for skill in card.get('skills', []):
                    spec = skill.get('http')
                    if not isinstance(spec, dict) or spec.get('method') != 'GET':
                        continue
                    path = spec.get('path')
                    if not isinstance(path, str) or not path.startswith('/') or path.startswith('//'):
                        raise ValueError()
                    url(path)
                    auth = spec.get('auth')
                    auth = auth if auth in ('shop token', 'buyer token', 'none', 'public', None) else 'unspecified'
                    result.append({'id': skill.get('id'), 'method': 'GET', 'path': path, 'auth': auth})
                return result

            directory = get(CARD)
            entities = {}
            for entity in directory['entities']:
                ident = entity['id']
                if ident not in IDS:
                    continue
                if ident in entities:
                    raise ValueError()
                entities[ident] = entity['card']
            if op == 'cards':
                if set(entities) != IDS:
                    return {'error': 'incomplete_directory', 'missing': sorted(IDS - set(entities))}
                return {'directory': {'path': CARD, 'entities': sorted(entities)}, 'entities': [{'id': ident, 'skills': contracts(get(entities[ident]))} for ident in sorted(entities)]}
            matches = [s for s in contracts(get(entities['wholesale'])) if s['id'] == 'inventory' and s['auth'] == 'shop token']
            if len(matches) != 1:
                return {'error': 'inventory_get_contract_required'}
            units = []
            for row in get(matches[0]['path'], authenticated=True)['units']:
                summary = {key: row.get(key) for key in FIELDS}
                if summary['category'] is None:
                    summary['category'] = row.get('kind')
                units.append(summary)
            return {'units': units}
    except httpx.HTTPStatusError as exc:
        return {'error': 'http_status', 'status': exc.response.status_code}
    except httpx.HTTPError:
        return {'error': 'http_transport'}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {'error': 'invalid_market_contract'}
