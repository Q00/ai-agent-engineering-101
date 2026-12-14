def test(run,kit):
 import logic
 assert logic.run({'dry_run':True},kit).get('ok')
