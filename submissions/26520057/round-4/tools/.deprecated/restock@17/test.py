def test(run, kit):
    g=run.__globals__
    st=g['STAPLE']
    for s in ['G17d416cc','G5e1cf31d','G53c53244','G6d1c997b','Ge27b5835','Gab7c8b3d','G0467ce40']:
        assert s in st, s
    assert len(st)==len(set(st))
    assert st.index('G17d416cc')<st.index('G0467ce40')
    assert 'G0011e806' not in st
    assert callable(run)
