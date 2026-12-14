def test(run,kit):
 r=run({},kit);assert '/api/restock' in r and 'reservations' in r
