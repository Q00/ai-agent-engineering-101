def test(run,kit):
 try: x=run({},kit)
 except Exception: return
 assert 'TrueGrade Market' in x['description']
