def test(run,k):
 assert isinstance(run({},k)['files'],list)
 assert run({'name':'../agent.json'},k)['error']=='no such file'
 return True
