def test(run,kit):
 r=run({},kit)
 assert 'error' in r or (r['ok'] and all(x['가격']>=x['하한'] and x['하한']*.99-x['원가']-210>=299.99 for x in r['prices']))