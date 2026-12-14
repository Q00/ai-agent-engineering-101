def test(run,kit):
    result=run({'raw_chars':100},kit)
    assert isinstance(result,dict) and 'errors' in result
    import json
    from pathlib import Path
    evidence=json.loads(Path('state/shop/evidence.json').read_text())
    assert evidence['round']==4 and 'raw' not in evidence
    for field in ('money','fees','rules','launch'): assert field in evidence
    assert 'balance_wei' in evidence['money']
