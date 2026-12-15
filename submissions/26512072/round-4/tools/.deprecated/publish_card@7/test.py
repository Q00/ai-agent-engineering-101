def test(run,kit):
 x=run({},kit)
 assert 'TrueGrade Market' in x['description']
 assert '7%' not in x['description']
 assert x['skills'][0]['id']=='customer_reply'
