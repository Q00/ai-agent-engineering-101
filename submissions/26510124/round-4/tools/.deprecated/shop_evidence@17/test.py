def test(run,kit):
    r=run({'raw_chars':100},kit)
    assert isinstance(r,dict) and 'errors' in r
    import json
    from pathlib import Path
    x=json.loads(Path('state/shop/evidence.json').read_text())
    assert x['round']==4 and 'raw' not in x
    assert 'raw' in json.loads(Path('state/shop/observed.json').read_text())
    for q in ('money','fees','rules','launch'): assert q in x
    assert 'balance_wei' in x['money']
