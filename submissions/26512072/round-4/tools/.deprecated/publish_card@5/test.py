def test(run,kit):
 x=run({},kit)
 assert x['description'].startswith('새청무 쌀 5kg A 18,236 / B 17,363')
 assert '기준가' in x['description']
