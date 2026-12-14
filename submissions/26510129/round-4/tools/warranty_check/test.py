def test(run,kit):
 r=run({'order':'o-test'},kit); assert 'sealed' in r and 'matches' in r and 'chain' in r