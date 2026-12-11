from types import SimpleNamespace

def test(run,kit):
 r=run({},SimpleNamespace(testing=True,name='test'))
 assert '장애' in r['card']['skills'][0]['description'] and not r['published']
