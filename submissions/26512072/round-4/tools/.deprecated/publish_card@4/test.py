def test(run,kit):
 x=run({},kit)
 assert 'TrueGrade Market' in x['description']
 assert x['version']=='4.2.0'
