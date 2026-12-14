import builtins
import io
import json

def test(run, kit):
    g = run.__globals__
    old_exists = g['os'].path.isfile
    old_open = builtins.open
    sample = {'observed_at':'2026-12-11T10:00:00+09:00','rows':[{'household':'가구-1','sku':'G12345678','source':'official','value':'확인'}]}
    try:
        g['os'].path.isfile = lambda path: path == 'market_input/market-evidence.json'
        builtins.open = lambda *a, **k: io.StringIO(json.dumps(sample, ensure_ascii=False))
        result = run({'household':'가구-1','sku':'G12345678','limit':10}, kit)
        assert result['ok'] is True and result['available'] is True
        assert any(row.get('household') == '가구-1' and row.get('sku') == 'G12345678' for row in result['evidence'])
        assert run({}, kit)['ok'] is False
    finally:
        g['os'].path.isfile = old_exists
        builtins.open = old_open
    return {'lookup_match': True, 'requires_query': True, 'read_only_test': True}
