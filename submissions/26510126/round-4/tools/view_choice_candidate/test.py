def test(run,kit):
 assert 'def run' in run({'start':0,'end':100},kit)['code']
