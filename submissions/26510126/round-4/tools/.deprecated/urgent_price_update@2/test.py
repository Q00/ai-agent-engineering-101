def test(run,kit):
 assert run({'unit':'nonexistent','price':250},kit)['ok']==False
 assert run({'unit':'nonexistent','price':100},kit)['ok']==False
