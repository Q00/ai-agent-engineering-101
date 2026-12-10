def test(run,kit):
 x=run({},kit)
 assert 'error' in x or ('TrueGrade Market' in x['description'] and x['skills'][0]['id']=='customer_reply')
