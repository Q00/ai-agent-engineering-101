def test(run,kit):
 assert run({'file':'other'},kit)['error']=='invalid file'

 assert 'pending_supply' in run({'file':'recovery'},kit)['text']
