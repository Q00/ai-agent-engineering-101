import os


def test(run, kit):
    p = 'data/_t_brief.py'
    src = (
        "def f(m):\n"
        "    s='g02f9f99c';g='C';p=14500\n"
        "    if (s,g.lower()) in m.GRADE_CAP:p=min(p,m.GRADE_CAP[(s,g.lower())])\n"
        "    return p\n"
    )
    os.makedirs('data', exist_ok=True)
    with open(p, 'w', encoding='utf-8') as fh:
        fh.write(src)
    r = run({'path': p}, kit)
    assert r['ok'] and r['found'] == 1 and r['applied'] == 1, r
    txt = open(p, encoding='utf-8').read()
    assert '(s,g) in m.GRADE_CAP' in txt and 'g.lower()' not in txt, txt
    r2 = run({'path': p}, kit)
    assert r2['ok'] is False and r2['found'] == 0, r2
    try:
        os.remove(p)
        os.remove(p + '.bak_brief')
    except OSError:
        pass
    return True
