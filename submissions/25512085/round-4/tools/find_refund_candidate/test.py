def test(run, kit):
    out=run({'query':'이선희-37a2'},kit)
    assert out['ok'] is True
    assert isinstance(out['matches'],list)
    assert out['count']==0
