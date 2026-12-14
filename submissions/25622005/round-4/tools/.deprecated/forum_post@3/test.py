def test(run,kit):
 assert run({'text':'','refs':[]},kit).get('error')=='invalid text'
 assert run({'text':'안녕하세요','refs':['1']},kit).get('error')
