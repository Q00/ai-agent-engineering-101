def test(run,kit):
 import os
 ns=run.__globals__['source']()
 path='market-expansion-regression-snapshot/v1-test.py'
 with open(path,encoding='utf-8') as f: code=compile(f.read(),path,'exec')
 t={}; exec(code,t); t['test'](ns['run'],kit)
 result=run({},kit)
 assert 'error' in result
