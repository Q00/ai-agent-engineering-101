import re


def test(run, kit):
    p = 'data/_v59_t.py'
    open(p, 'w', encoding='utf-8').write("import re\n\nNAMES=('크리넥스','계란')\n\ndef _score(q,name,sku):\n q=str(q or '');sc=0\n if sku and sku.lower() in q.lower():sc+=100\n nm=str(name or '')\n for tok in NAMES:\n  if tok in q and tok in nm:sc+=20\n for w in re.findall(r'[가-힣]{2,}',q):\n  if w in nm:sc+=5\n return sc\n\ndef tail():\n return 2\n")
    r = run({'mode': 'apply', 'path': p}, kit)
    assert r['ok'] and r.get('applied'), r
    src = open(p, encoding='utf-8').read()
    assert 'SYN_GROUPS=' in src and 'def tail' in src
    ns = {}
    exec(compile(src, p, 'exec'), ns)
    sc = ns['_score']
    assert sc('휴지 있나요? 하나 살게요', '크리넥스 3겹 데코 와이드 35mX24롤', 'ge7c7a1f6') > 0
    assert sc('달걀 20구 하나 살게요', '한계란 난각번호 1번 계란 무항생제 유정란 20구', 'gab7c8b3d') > 0
    assert sc('콩나물 주세요', '[반찬천국] 취나물', 'g159be1f8') == 0
    r3 = run({'mode': 'apply', 'path': p}, kit)
    assert r3['ok'] and r3.get('changed') is False
