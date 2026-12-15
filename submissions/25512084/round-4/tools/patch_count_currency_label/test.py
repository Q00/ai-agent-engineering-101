def test(run,kit):
    g=run.__globals__
    fixture=r'''_SKU=re.compile(r'G[0-9a-f]{8}',re.I)
_GRADE=re.compile(r'([ABC])\s*등급',re.I)
_BAD=re.compile(r'말고|예산|크레딧|\d\s*원')
_COUNT_WORDS=r'수량'
_COUNT_NO_BUY=r'요청은 아닙니다'
def _canon_sku(s):return 'G'+s[1:].lower()
def _sku_count_request(text,ids):
    if len(ids)!=1 or not re.search(_COUNT_WORDS,text) or not re.search(_COUNT_NO_BUY,text):return None
'''+g['OLD']+'''
    gs=list(dict.fromkeys(g.upper() for g in _GRADE.findall(text))) or ['A','B','C']
    return _canon_sku(ids[0][0]),gs
'''
    out=g['candidate'](fixture)
    assert g['candidate'](out)==out
    assert g['verify'](out)==10