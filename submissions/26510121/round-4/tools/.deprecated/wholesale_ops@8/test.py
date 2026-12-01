def test(run,kit):
 for op in ['catalog','demand','restock','prices','inventory']:
  assert 'ok' in run({'op':op},kit)
 assert run({'op':'pay','quote':{}},kit)['ok'] is False
