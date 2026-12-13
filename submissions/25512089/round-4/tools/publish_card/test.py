def test(run,kit):
 r=run({},kit)
 assert isinstance(r,dict) and 'ok' in r
 if r.get('ok'):
  import json
  card=json.load(open('card.json',encoding='utf8'))
  assert 'description' in card and 'skills' in card
