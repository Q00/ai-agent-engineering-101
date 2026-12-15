import re


def test(run, kit):
    p = 'data/_v59_t.py'
    open(p, 'w', encoding='utf-8').write("import re\n\nNAMES=('크리넥스','계란')\n\n\ndef net(p):\n return int(p)-int(p)//100-210\n\n\ndef _live(inv,now):\n out=[]\n for u in inv or []:\n  if not isinstance(u,dict):continue\n  try:e=float(u.get('expires_at'))\n  except (TypeError,ValueError):continue\n  if e>now:out.append((u,e))\n return out\n\n\ndef _score(q,name,sku):\n q=str(q or '');sc=0\n if sku and sku.lower() in q.lower():sc+=100\n nm=str(name or '')\n for tok in NAMES:\n  if tok in q and tok in nm:sc+=20\n for w in re.findall(r'[가-힣]{2,}',q):\n  if w in nm:sc+=5\n return sc\n")
    r = run({'mode': 'apply', 'path': p}, kit)
    assert r['ok'] and r.get('applied'), r
    src = open(p, encoding='utf-8').read()
    assert 'SYN_GROUPS=' in src and 'NO_EXPIRY' in src
    ns = {}
    exec(compile(src, p, 'exec'), ns)
    inv = [{'sku': 'Ge7c7a1f6', 'name': '크리넥스 3겹 데코 와이드 24롤', 'expires_at': None, 'list_price': 26500},
           {'sku': 'Gx', 'name': '만료상품', 'expires_at': 1.0, 'list_price': 1000}]
    live = ns['_live'](inv, 500.0)
    assert len(live) == 1 and live[0][0]['sku'] == 'Ge7c7a1f6'
    assert ns['_score']('휴지 있나요? 하나 살게요', '크리넥스 3겹 데코 와이드 24롤', 'Ge7c7a1f6') > 0
    assert ns['_score']('콩나물 주세요', '[반찬천국] 취나물', 'g159be1f8') == 0
