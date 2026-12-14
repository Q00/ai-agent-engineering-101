import json

def test(run, kit):
    out = run({'override': {'X1': 1000}, 'median': {'X1': 1200, 'X2': None}, 'dry': True}, kit)
    if isinstance(out, str):
        out = json.loads(out)
    assert out.get('ok') is True
    assert out.get('dry') is True
    assert out['prices']['override'].get('X1') == 1000
    assert out['prices']['median'].get('X1') == 1200
    assert 'X2' not in out['prices']['median']
    return True
