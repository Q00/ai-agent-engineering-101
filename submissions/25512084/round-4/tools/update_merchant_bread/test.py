def test(run,kit):
 assert kit.testing
 assert run({'mode':'spinach'},kit)['ok']
 assert not run({'mode':'unknown'},kit)['ok']
