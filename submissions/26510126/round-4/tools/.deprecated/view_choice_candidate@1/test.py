def test(run,kit):
 r=run({},kit);assert 'def run' in r['logic'] and 'def test' in r['test']
