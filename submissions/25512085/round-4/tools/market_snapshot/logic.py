import json
import time
import httpx


def run(args, kit):
    try:
        with open("policy.json", encoding="utf-8") as f:
            p = json.load(f)
    except (OSError, ValueError):
        p = {}
    if isinstance(p, dict) and p.get("allow_restock") is False:
        return {"ok": False, "blocked": "allow_restock=false", "message": '사장님이 사입을 꺼 두었습니다. 다시 켜질 때까지 supply_stock·restock 관련 조회를 하지 말고 손님 응대와 판매에 집중하세요.'}
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    paths = {
        'catalog': '/api/catalog',
        'village': '/api/village',
        'demand': '/api/demand',
        'supply_prices': '/api/supply-prices',
        'restock': '/api/restock',
        'inventory': '/api/inventory',
    }
    result = {}
    timeout = httpx.Timeout(connect=8.0, read=12.0, write=8.0, pool=8.0)
    with httpx.Client(timeout=timeout) as client:
        for key, path in paths.items():
            last_error = None
            for attempt in range(3):
                try:
                    response = client.get(base + path, headers=headers if key == 'inventory' else None)
                    entry = {'status': response.status_code, 'attempt': attempt + 1}
                    if response.is_success:
                        try:
                            entry['data'] = response.json()
                        except ValueError:
                            entry['error'] = 'invalid_json: ' + response.text[:300]
                    else:
                        entry['error'] = response.text[:500]
                    result[key] = entry
                    break
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = str(exc)
                    if attempt < 2:
                        time.sleep(0.4 * (attempt + 1))
                except Exception as exc:
                    last_error = str(exc)
                    break
            else:
                result[key] = {'error': last_error or 'request_failed', 'attempt': 3}
            if key not in result:
                result[key] = {'error': last_error or 'request_failed'}
    result['ok'] = any('data' in value for value in result.values() if isinstance(value, dict))
    return result
