def test(run,kit):
 r=run({'limit':3},kit)
 assert 'logs/talk.jsonl' in r and 'notes.md' in r