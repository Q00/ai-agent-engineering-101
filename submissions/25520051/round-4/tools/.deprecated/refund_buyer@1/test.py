def test(run,kit):
    r=run({'to':'0x9ece00e1c0cb1019b8a108e4a4ae8696f9448d28','wei':2321000000000000000},kit)
    assert r == {'ok':True,'test':True,'to':'0x9ece00e1c0cb1019b8a108e4a4ae8696f9448d28','wei':2321000000000000000}
