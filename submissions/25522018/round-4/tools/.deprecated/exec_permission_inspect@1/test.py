def test(run,kit):
 r=run({},kit)
 assert set(r)=={'agent_kit','forge_runner'}
 assert all('available' in v for v in r.values())
