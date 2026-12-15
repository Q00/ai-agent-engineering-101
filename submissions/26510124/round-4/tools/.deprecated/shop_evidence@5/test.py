def test(run,kit):
    r=run({'raw_chars':100},kit)
    assert isinstance(r,dict) and 'errors' in r
    from pathlib import Path
    import json
    p=Path('state/shop/evidence.json'); assert p.exists() and p.stat().st_size<500000
    x=json.loads(p.read_text()); assert x['round']==4 and 'raw' not in x
    for z in ('launch','money','fees','rules'): assert z in x
    assert 'balance_wei' in x['money']
