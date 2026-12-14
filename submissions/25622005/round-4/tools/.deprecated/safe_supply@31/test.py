def test(run,kit):
 assert run({'dry_run':True},kit).get('ok') is True
 assert run.__globals__['has_c']({'quote':{'units':[{'grade':'C'}]}}) is True
 assert run.__globals__['has_c']({'units':[{'grade':'B'}]}) is False