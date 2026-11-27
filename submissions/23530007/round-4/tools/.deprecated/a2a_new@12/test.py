import re

def test(run, kit):
    g = run.__globals__
    assert isinstance(g.get('SIM'), str), type(g.get('SIM'))
    assert isinstance(g.get('SIMRE'), re.Pattern)
    for t in ['우유 주세요', '계란 있나요?', '쌀 있나요?']:
        r = run({'text': t, 'data': {}, 'claimed_from': '시험손님v12'}, kit)
        assert isinstance(r, dict) and r.get('reply'), (t, r)
        assert 'Traceback' not in str(r.get('reply'))
