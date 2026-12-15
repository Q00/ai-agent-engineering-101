def test(run, kit):
 r=run({},kit)
 assert isinstance(r,dict)
 assert 'error' in r or isinstance(r.get('reservations'),dict)
