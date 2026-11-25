import json
def test(run, kit):
    try: s = json.load(open('ops/params.json', encoding='utf-8')).get('shelf', {})
    except Exception: s = {}
    exp = int(min(s.get('max_units', 320), max(s.get('min_units', 160), s.get('rival_ratio', 0.8) * 373)))
    r = run({'_top': 373}, kit)
    sh = r['shelf']
    assert sh['top'] == 373 and sh['target'] == exp, (sh, s)
    if sh['units'] < sh['target']:
        assert sh['missing'] > 0 and sh['planned_new'] > 0, sh
        assert any(p[2].startswith('shelf') for p in r['plan']) or r['plan_n'] > 14, r['plan']
    assert r['plan_n'] <= 40
