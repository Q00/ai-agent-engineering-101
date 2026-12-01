def test(run,kit):
    for op in ['catalog','demand','restock','prices','inventory']:
        x=run({'op':op},kit); assert isinstance(x,dict) and 'ok' in x
    x=run({'op':'pay','quote':{}},kit); assert x['ok'] is False
