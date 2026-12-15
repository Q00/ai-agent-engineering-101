def test(run, kit):
    r=run({'spend':0},kit)
    assert isinstance(r['balance'],int) and r['floor']>=20000
    big=run({'spend':10**12},kit)
    assert big['ok'] is False and big['why']
    return r
