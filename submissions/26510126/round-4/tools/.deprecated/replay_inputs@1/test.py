def test(run,kit):
 r=run({},kit)
 assert isinstance(r,dict) and 'logs/talk.jsonl' in r
