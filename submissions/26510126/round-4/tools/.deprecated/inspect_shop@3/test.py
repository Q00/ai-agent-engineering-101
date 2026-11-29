def test(run,kit):
 r=run({},kit);assert isinstance(r,dict) and '/.well-known/agent-card.json' in r
