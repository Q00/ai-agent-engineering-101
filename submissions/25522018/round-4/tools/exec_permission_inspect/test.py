def test(run,kit):
 r=run({},kit)
 assert set(r['found'])=={'agent_kit.py','forge_runner.py'}
