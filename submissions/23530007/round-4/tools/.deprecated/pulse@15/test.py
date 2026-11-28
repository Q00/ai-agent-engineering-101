def test(run, kit):
    src = open('state/pulse_base.py', encoding='utf-8').read()
    assert src.count("    if not isinstance(rows, list): rows = []\n    n1 = rev1") == 1
    r = run({}, kit)
    assert isinstance(r, dict) and 'error' not in r, str(r)[:300]
    return True