def test(run,kit):
 assert not run({'unit':'nonexistent','price':250},kit)['ok']
 assert not run({'unit':'nonexistent','price':100},kit)['ok']
