import httpx


def test(run, kit):
    base = kit.market.rstrip('/')
    r = httpx.get(base + '/api/ledger?after=-500', timeout=10)
    r.raise_for_status()
    obj = r.json()
    if isinstance(obj, dict):
        rows = obj.get('rows', obj.get('ledger', obj.get('items', [])))
    else:
        rows = obj
    if not isinstance(rows, list):
        rows = []
    buyers = [row.get('data', {}).get('buyer') for row in rows if isinstance(row, dict) and row.get('kind') == 'settle' and isinstance(row.get('data'), dict) and row['data'].get('buyer')]
    assert buyers, 'expected at least one settle buyer in recent ledger'
    result = run({'customer': buyers[-1]}, kit)
    assert result.get('found') is True, result
    assert result.get('recent_purchases'), result
    return True
