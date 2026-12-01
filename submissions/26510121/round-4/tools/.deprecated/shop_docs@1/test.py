def test(run,kit):
 assert run({'file':'other'},kit)['error']=='invalid file'
